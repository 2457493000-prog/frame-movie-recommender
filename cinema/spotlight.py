"""Select recent popular releases whose posters are ready to show on the homepage."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
from threading import Lock
from time import time

from . import db, posters
from .tmdb import TMDB, TMDBError

COUNT = 3
REFRESH_SECONDS = 6 * 3600
CACHE_KEY = 'home:recent-popular:v1'
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='frame-spotlight')
_jobs = {}
_lock = Lock()


def _recent(day, today):
    try:
        released = date.fromisoformat(day)
    except (ValueError, TypeError):
        return False
    return today - timedelta(days=29) <= released <= today


def _read_saved(path, folder, today):
    with db.connect(path) as con:
        row = con.execute('SELECT value, expires FROM cache WHERE key=?', (CACHE_KEY,)).fetchone()
    if not row:
        return [], 0
    saved = json.loads(row['value'])
    current = [m for m in saved if _recent(m['release_date'], today)]
    ready = posters.cached_ids(folder, [m['id'] for m in current])
    films = [m for m in current if m['id'] in ready]
    # An expired release or a deleted/corrupt JPEG should trigger a new selection.
    return films, row['expires'] if len(films) == len(saved) else 0


def refresh(client, folder, today, previous):
    """Walk the TMDB ranking until three distinct films have real local JPEGs."""
    films, seen = [], set()
    page = 1
    try:
        while len(films) < COUNT:
            result = client.get('discover/movie', {
                'primary_release_date.gte': (today - timedelta(days=29)).isoformat(),
                'primary_release_date.lte': today.isoformat(),
                'sort_by': 'popularity.desc', 'include_adult': 'false',
                'include_video': 'false', 'page': page,
            }, ttl=REFRESH_SECONDS)
            rows = result.get('results', [])
            for row in rows:
                mid = row.get('id')
                if (not isinstance(mid, int) or mid <= 0 or mid in seen or row.get('adult')
                        or not row.get('title') or not _recent(row.get('release_date'), today)):
                    continue
                seen.add(mid)
                film = {'id': mid, 'title': row['title'], 'release_date': row['release_date']}
                if mid not in posters.cached_ids(folder, [mid]):
                    remote = row.get('poster_path')
                    if not remote or not posters.fetch_poster(dict(film, poster=remote), client, folder):
                        continue
                films.append(film)
                if len(films) == COUNT:
                    break
            if not rows or page >= min(result.get('total_pages', 1), 500):
                break
            page += 1
    except TMDBError:
        # A failed metadata request can still leave usable picks from earlier pages.
        pass

    # During a service outage, reuse recent films from the last successful lineup.
    fresh_count = len(films)
    selected = {m['id'] for m in films}
    films.extend(m for m in previous if m['id'] not in selected)
    films = films[:COUNT]
    ttl = REFRESH_SECONDS if fresh_count == COUNT else 300
    with db.connect(client.path, write=True) as con:
        con.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?)',
                    (CACHE_KEY, json.dumps(films), time() + ttl))
    return films


def lineup(client, today):
    """Return immediately with cached slides and whether the page should poll again."""
    path = client.path or db.DB_PATH
    folder = posters.FOLDER
    key = (path, folder)
    with _lock:
        films, expires = _read_saved(path, folder, today)
        job = _jobs.get(key)
        if job is not None and job.done():
            del _jobs[key]
            job.result()  # Surface unexpected storage errors instead of silently retrying.
            job = None
            films, expires = _read_saved(path, folder, today)
        if client.token and expires <= time() and job is None:
            job = _worker.submit(refresh, TMDB(client.token, path), folder, today, films)
            _jobs[key] = job
    return films, job is not None
