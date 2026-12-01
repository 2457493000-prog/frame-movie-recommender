"""AI-generated: biased matrix factorization and transactional online SGD.

Historical users exist only in the offline trainer. App user IDs are a separate
namespace. New ratings update immediately; edits/deletions replay current ratings
from the immutable baseline so old ratings are not counted twice.
"""
import copy
import hashlib
import numpy as np
from .db import connect, get_state, put_state

# DIM is the length of each learned vector. LR sets the step size and REG limits how
# large the learned values grow.
DIM = 24
LR = 0.025
REG = 0.035

def vector(key: str) -> list:
    # The same key produces the same starting vector. Replaying a user's ratings can
    # therefore reproduce the same updates.
    seed = int(hashlib.sha256(key.encode()).hexdigest()[:8],16)
    return np.random.default_rng(seed).normal(0,0.12,DIM).tolist()

def empty_model() -> dict:
    # Before any training, use 3.5 stars as the starting mean and leave the user and
    # movie tables empty.
    return {'mu':3.5,'users':{},'items':{},'revision':0,'trained':False}

def ensure(model: dict, uid: int, mid: int):
    # Each user and movie gets a bias (b) and a vector (v) when first needed. String
    # IDs survive JSON storage.
    model['users'].setdefault(str(uid), {'b':0.0,'v':vector('app:'+str(uid))})
    model['items'].setdefault(str(mid), {'b':0.0,'v':vector('movie:'+str(mid))})

def predict(model: dict, uid: int, mid: int, clipped=True) -> float:
    user = model['users'].get(str(uid), {'b':0,'v':vector('app:'+str(uid))})
    item = model['items'].get(str(mid), {'b':0,'v':vector('movie:'+str(mid))})
    # Start with the global mean. The two biases adjust for the user and film, and the
    # dot product measures how well their learned features match.
    result = model['mu'] + user['b'] + item['b'] + float(np.dot(user['v'],item['v']))
    return float(np.clip(result,1,5)) if clipped else result

def learn(model: dict, uid: int, mid: int, rating: float):
    """One SGD step; both vector gradients use pre-update vectors."""
    ensure(model,uid,mid)
    user, item = model['users'][str(uid)], model['items'][str(mid)]
    p, q = np.array(user['v']), np.array(item['v'])
    # A positive error means the actual rating exceeded the prediction. The next four
    # lines adjust both biases and both vectors from this one example.
    error = rating - predict(model,uid,mid,clipped=False)
    user['b'] += LR*(error-REG*user['b'])
    item['b'] += LR*(error-REG*item['b'])
    user['v'] = (p+LR*(error*q-REG*p)).tolist()
    item['v'] = (q+LR*(error*p-REG*q)).tolist()

def replay(con, base=None):
    # Start with a copy of the historical movie model. Apply the remaining app ratings
    # in sequence to rebuild the current model.
    model = copy.deepcopy(base or get_state(con,'baseline',empty_model()))
    model['users'] = {}
    for row in con.execute('SELECT * FROM ratings ORDER BY sequence,user_id,movie_id'):
        learn(model,row['user_id'],row['movie_id'],row['rating'])
    return model

def rate(uid: int, mid: int, rating: float | None, path=None) -> bool:
    """Persist feedback and the updated model atomically. None deletes a rating."""
    if rating is not None and (not np.isfinite(rating) or rating < 1 or rating > 5):
        raise ValueError('Rating must be between 1 and 5.')
    with connect(path,write=True) as con:
        old = con.execute('SELECT rating FROM ratings WHERE user_id=? AND movie_id=?',(uid,mid)).fetchone()
        # Saving the same score twice should teach the model only once. Return before
        # changing the model or its revision.
        if (old and old[0] == rating) or (not old and rating is None):
            return False
        model = get_state(con,'live',get_state(con,'baseline',empty_model()))
        revision = model.get('revision',0)+1
        if rating is None:
            con.execute('DELETE FROM ratings WHERE user_id=? AND movie_id=?',(uid,mid))
        else:
            # An edit gets a new sequence number so replay can reproduce the order of
            # the latest feedback.
            seq = get_state(con,'sequence',0)+1
            put_state(con,'sequence',seq)
            con.execute('INSERT INTO ratings(user_id,movie_id,rating,sequence) VALUES (?,?,?,?) '
                        'ON CONFLICT(user_id,movie_id) DO UPDATE SET rating=excluded.rating, '
                        'sequence=excluded.sequence,updated_at=CURRENT_TIMESTAMP',(uid,mid,rating,seq))
        # Editing or deleting an existing score requires replay to remove its old
        # influence. A brand-new score needs just one learning step.
        if old:
            model = replay(con)
        else:
            learn(model,uid,mid,rating)
        model['revision'] = revision
        put_state(con,'live',model)
    return True

# The three shelves store personal choices separately from the explicit star ratings
# used for training.
def set_list(uid: int, mid: int, kind: str, enabled: bool, path=None):
    if kind not in {'watchlist','watched','hidden'}:
        raise ValueError('Unknown list.')
    with connect(path,write=True) as con:
        if enabled:
            con.execute('INSERT OR IGNORE INTO lists(user_id,movie_id,kind) VALUES (?,?,?)',(uid,mid,kind))
        else:
            con.execute('DELETE FROM lists WHERE user_id=? AND movie_id=? AND kind=?',(uid,mid,kind))

def profile(uid: int | None, path=None) -> dict:
    with connect(path) as con:
        # Map each rated film ID to its score. Sets of IDs make it easy to check
        # whether a film is on a particular shelf.
        ratings = {r['movie_id']:r['rating'] for r in con.execute('SELECT * FROM ratings WHERE user_id=?',(uid,))}
        lists = {k:set() for k in ('watchlist','watched','hidden')}
        for row in con.execute('SELECT * FROM lists WHERE user_id=?',(uid,)):
            lists[row['kind']].add(row['movie_id'])
    return {'ratings':ratings, **lists}

def quality(movie: dict) -> float:
    """Bayesian average avoids boosting titles with one enthusiastic vote."""
    if movie.get('ml_count',0):
        n = movie['ml_count']
        # Treat 3.5 as the score of 30 extra votes. One five-star vote then gives (5 +
        # 30*3.5)/31, about 3.55.
        return (n*movie['ml_average']+30*3.5)/(n+30)
    # TMDB ratings use ten points. Divide by two to work in stars and use 200 reference
    # votes for this source.
    n = movie.get('vote_count',0) or 0
    return (n*(movie.get('vote_average') or 7)/2+200*3.5)/(n+200)

def recommend(catalog: list, uid=None, limit=10, refresh=0, path=None) -> list:
    """Rank unseen candidates and rotate a high-quality pool with genre diversity."""
    p = profile(uid,path)
    excluded = set(p['ratings']) | p['watched'] | p['hidden']
    with connect(path) as con:
        model = get_state(con,'live',get_state(con,'baseline',empty_model()))
    ranked = []
    for m in catalog:
        if m['id'] in excluded:
            continue
        # Use the personal prediction when the viewer has rated something and this film
        # has a learned vector. Otherwise, rank by the public rating estimate.
        has_factor = str(m['id']) in model['items']
        score = 0.8*predict(model,uid,m['id'])+0.2*quality(m) if p['ratings'] and has_factor else quality(m)
        ranked.append((score,m))
    ranked.sort(key=lambda pair:(-pair[0],pair[1]['id']))
    # Rank the entire catalogue before rotating, so refresh can reach more than
    # the same top 50 films. Diversify only a bounded window on each request.
    pool = ranked
    if pool:
        offset = (refresh*limit)%len(pool)
        pool = pool[offset:]+pool[:offset]
    window = max(limit*5,50)
    result, deferred, genre_count = [], [], {}
    for score,m in pool[:window]:
        genre = m['genres'].split('|')[0]
        entry = dict(m, recommendation_score=score)
        # Hold extra films of the same primary genre until later in the list. They can
        # still fill unused spots.
        if genre_count.get(genre,0) >= max(2,limit//3):
            deferred.append(entry)
        else:
            result.append(entry)
            genre_count[genre] = genre_count.get(genre,0)+1
    return (result + deferred)[:limit]
