"""AI-generated: real pretrained sentence embeddings and normalized cosine search."""
import hashlib
import threading
import numpy as np
from .config import DATA, MODEL_NAME, MODEL_REVISION, MODEL_KEY
from .db import connect

_model = None
_lock = threading.Lock()

def text_for(movie: dict) -> str:
    # Only English synopses are imported, independent of original film language.
    return f"{movie['title']}. {movie['genres'].replace('|', ', ')}. {movie['overview']}"

def text_hash(movie: dict) -> str:
    # A change to the title, genres or synopsis changes this fingerprint and makes the
    # old vector stale.
    return hashlib.sha256(('en-US:'+text_for(movie)).encode()).hexdigest()

def encoder():
    global _model
    # Loading the encoder is expensive. The lock lets concurrent requests share one
    # initialized model.
    with _lock:
        if _model is None:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION, cache_folder=str(DATA/'models'),device='cpu')
    return _model

def prepare(catalog: list, path=None, batch_size=32) -> int:
    """Cache vectors by model name and input hash, recomputing changed text only."""
    eligible = [m for m in catalog if len(m.get('overview') or '') >= 20]
    with connect(path) as con:
        stored = {row['movie_id']:row['text_hash'] for row in con.execute('SELECT * FROM embeddings WHERE model=?',(MODEL_KEY,))}
    # Skip the encoder entirely when the stored fingerprint already matches every
    # eligible film.
    pending = [m for m in eligible if stored.get(m['id']) != text_hash(m)]
    if not pending:
        return 0
    # The encoder turns each description into a list of numbers. Store these as float32
    # bytes for later searches.
    vectors = encoder().encode([text_for(m) for m in pending],batch_size=batch_size,
                               normalize_embeddings=True,show_progress_bar=False)
    with connect(path,write=True) as con:
        for m, v in zip(pending,vectors):
            con.execute('INSERT OR REPLACE INTO embeddings VALUES (?,?,?,?)',
                        (m['id'],MODEL_KEY,text_hash(m),np.asarray(v,dtype=np.float32).tobytes()))
    return len(pending)

def similar(mid: int, catalog: list, limit=8, hidden=None, path=None) -> list:
    by_id = {m['id']:m for m in catalog}
    vectors = {}
    with connect(path) as con:
        for row in con.execute('SELECT * FROM embeddings WHERE model=?',(MODEL_KEY,)):
            m = by_id.get(row['movie_id'])
            # Use a vector only if the associated movie and its current text still
            # match the cached entry.
            if m and row['text_hash'] == text_hash(m):
                vectors[m['id']] = np.frombuffer(row['vector'],dtype=np.float32)
    if mid not in vectors:
        return []
    target = vectors[mid]
    results = []
    for other, vec in vectors.items():
        if other == mid or other in (hidden or set()):
            continue
        # Cosine similarity compares vector directions. A score closer to one means the
        # encoder placed the two texts in similar directions.
        denom = np.linalg.norm(target)*np.linalg.norm(vec)
        score = float(np.dot(target,vec)/denom) if denom else 0
        results.append(dict(by_id[other],similarity=score))
    return sorted(results,key=lambda m:(-m['similarity'],m['id']))[:limit]
