"""AI-generated: SQLite persistence. Caller-owned transactions protect model updates."""
import json
import sqlite3
from contextlib import contextmanager
from .config import DB_PATH

# The users and movies tables identify people and films. Ratings and lists link their
# IDs; model_state, cache and embeddings hold reusable results.
SCHEMA = '''
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS movies(
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, year INTEGER,
 genres TEXT DEFAULT '', overview TEXT DEFAULT '', language TEXT DEFAULT '',
 release_date TEXT DEFAULT '', poster TEXT DEFAULT '', backdrop TEXT DEFAULT '',
 vote_average REAL, vote_count INTEGER DEFAULT 0, ml_average REAL,
 ml_count INTEGER DEFAULT 0, source TEXT DEFAULT 'sample', updated_at TEXT);
CREATE TABLE IF NOT EXISTS ratings(
 user_id INTEGER REFERENCES users(id), movie_id INTEGER REFERENCES movies(id),
 rating REAL NOT NULL CHECK(rating BETWEEN 1 AND 5),
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP, sequence INTEGER NOT NULL,
 PRIMARY KEY(user_id,movie_id));
CREATE TABLE IF NOT EXISTS lists(
 user_id INTEGER REFERENCES users(id), movie_id INTEGER REFERENCES movies(id),
 kind TEXT CHECK(kind IN ('watchlist','watched','hidden')), created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(user_id,movie_id,kind));
CREATE TABLE IF NOT EXISTS model_state(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY,value TEXT NOT NULL,expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS embeddings(movie_id INTEGER,model TEXT,text_hash TEXT,vector BLOB,
 PRIMARY KEY(movie_id,model));
'''

@contextmanager
def connect(path=None, write=False):
    """Commit all related changes together, rolling back on any failure."""
    con = sqlite3.connect(path or DB_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=30000')
    try:
        # Reserve the write transaction before reading model state so two ratings
        # cannot both update the same old snapshot.
        if write:
            con.execute('BEGIN IMMEDIATE')
        # yield hands this connection to the caller's with block. A successful block
        # commits; an exception rolls it back.
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

def init_db(path=None):
    """Create the local schema without overwriting existing data."""
    with connect(path) as con:
        # Write-ahead logging lets readers keep reading while a writer records changes.
        con.execute('PRAGMA journal_mode=WAL')
        con.executescript(SCHEMA)

def movies(path=None):
    with connect(path) as con:
        # Convert each SQL row into the movie dictionary used by the page and
        # recommendation code.
        return [dict(row) for row in con.execute('SELECT * FROM movies ORDER BY ml_count DESC,title')]

def upsert_movie(movie: dict, con):
    """Update only supplied fields; preserve MovieLens stats on TMDB refresh."""
    allowed = {'id','title','year','genres','overview','language','release_date','poster','backdrop',
               'vote_average','vote_count','ml_average','ml_count','source','updated_at'}
    values = {k:v for k,v in movie.items() if k in allowed}
    # The column list comes from allowed field names. Question marks carry the actual
    # values separately.
    cols = list(values)
    updates = ','.join(f'{k}=excluded.{k}' for k in cols if k != 'id')
    con.execute(f"INSERT INTO movies ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)}) "
                f'ON CONFLICT(id) DO UPDATE SET {updates}', list(values.values()))

# The model contains nested dictionaries and vectors. These helpers convert between
# Python objects and JSON text in SQLite.
def get_state(con, key, default=None):
    row = con.execute('SELECT value FROM model_state WHERE key=?', (key,)).fetchone()
    return json.loads(row[0]) if row else default

def put_state(con, key, value):
    con.execute('INSERT OR REPLACE INTO model_state VALUES (?,?)', (key,json.dumps(value)))
