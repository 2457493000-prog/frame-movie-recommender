"""AI-assisted poster retrieval for the homepage. Only decoded images become cards."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
import re

from PIL import Image
import requests

from .config import ROOT
from .tmdb import TMDB, TMDBError

FOLDER = ROOT / 'assets' / 'posters'
_workers = ThreadPoolExecutor(max_workers=5, thread_name_prefix='frame-poster')
_lock = Lock()
_jobs = {}
_retry_after = {}


@lru_cache(maxsize=4096)
def _valid_jpeg(path: Path, modified: int, size: int) -> bool:
    # The file timestamp and size invalidate this result when a poster is replaced.
    try:
        with Image.open(path) as image:
            if image.format != 'JPEG':
                return False
            image.load()
        return True
    except (OSError, ValueError, Image.DecompressionBombError):
        return False


def cached_ids(folder: Path, ids: list[int]) -> set[int]:
    ready = set()
    for mid in ids:
        path = folder / f'{mid}.jpg'
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        if _valid_jpeg(path, stat.st_mtime_ns, stat.st_size):
            ready.add(mid)
    return ready


def _download(path: str, target: Path) -> bool:
    if not re.fullmatch(r'/[a-zA-Z0-9_-]+\.jpg', path or ''):
        return False
    response = requests.get('https://image.tmdb.org/t/p/w342' + path, timeout=(3, 6))
    if response.status_code == 404:
        return False
    response.raise_for_status()
    # Each download has its own temporary file. Renderers see only complete JPEGs,
    # including when multiple app processes share the same poster directory.
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False, suffix='.part') as tmp:
        temporary = Path(tmp.name)
    try:
        temporary.write_bytes(response.content)
        try:
            with Image.open(temporary) as image:
                if image.format != 'JPEG':
                    return False
                image.load()
        except (OSError, ValueError, Image.DecompressionBombError):
            return False
        temporary.replace(target)
        return True
    finally:
        temporary.unlink(missing_ok=True)


def fetch_poster(movie: dict, client: TMDB, folder: Path) -> bool:
    mid = movie['id']
    target = folder / f'{mid}.jpg'
    known = movie.get('poster') or ''
    try:
        if known and _download(known, target):
            return True
        if client.token:
            # Use only the poster field. Fetching artwork should not rewrite film metadata.
            path = client.get(f'movie/{mid}').get('poster_path')
            return bool(path and path != known and _download(path, target))
    except (TMDBError, requests.RequestException, OSError, ValueError, Image.DecompressionBombError):
        pass
    return False


def queue_missing(selected: list, ready: set[int], client: TMDB) -> set[int]:
    """Return selected movie IDs that are downloading or waiting for a worker."""
    now = monotonic()
    pending = set()
    just_saved = set()
    with _lock:
        for key, job in list(_jobs.items()):
            if job.done():
                del _jobs[key]
                if job.exception() or not job.result():
                    _retry_after[key] = now + 300
                else:
                    just_saved.add(key)
        for key, expiry in list(_retry_after.items()):
            if expiry <= now:
                del _retry_after[key]
        for movie in selected:
            mid = movie['id']
            if mid in ready or mid in _retry_after or not (movie.get('poster') or client.token):
                continue
            # When the shared queue is full, leave this slot loading. The next
            # fragment tick will try again with the same selected movie.
            pending.add(mid)
            # A worker may have finished just after the caller checked the directory.
            if mid not in just_saved and mid not in _jobs and len(_jobs) < 50:
                _jobs[mid] = _workers.submit(fetch_poster, movie, TMDB(client.token, client.path), FOLDER)
    return pending
