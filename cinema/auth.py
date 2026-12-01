"""AI-generated: salted PBKDF2 authentication, never store plaintext passwords."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from .db import connect

ITERATIONS = 600_000

def password_hash(password: str) -> str:
    # Each account gets a random salt. Two accounts that choose the same password can
    # therefore store different hashes.
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f'{ITERATIONS}${salt}${digest}'

def verify(password: str, encoded: str) -> bool:
    # The stored string contains the iteration count, salt and digest. Reuse the first
    # two to check the submitted password.
    count, salt, digest = encoded.split('$')
    actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(count)).hex()
    return hmac.compare_digest(actual, digest)

def register(username: str, password: str, path=None) -> int:
    # Validate the spelling and length before opening a write transaction. SQLite also
    # checks that the name is unique.
    username = username.strip()
    if not re.fullmatch(r'[\w-]{3,30}', username):
        raise ValueError('Use 3–30 letters, numbers, underscores or hyphens.')
    if not 8 <= len(password) <= 128:
        raise ValueError('Use a password with 8–128 characters.')
    encoded = password_hash(password)
    try:
        with connect(path, write=True) as con:
            return con.execute('INSERT INTO users(username,password) VALUES (?,?)', (username,encoded)).lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValueError('That username is already in use.') from exc

def login(username: str, password: str, path=None):
    """Apply a short database-backed cooldown after repeated failures."""
    # Lowercase-equivalent usernames share the same login attempt counter, even if the
    # visitor changes capitalization.
    key = 'login:' + hashlib.sha256(username.strip().casefold().encode()).hexdigest()
    with connect(path, write=True) as con:
        attempt = con.execute('SELECT value,expires FROM cache WHERE key=?', (key,)).fetchone()
        count = int(attempt['value']) if attempt and attempt['expires'] > time.time() else 0
        if count >= 8:
            raise ValueError('Too many attempts. Please wait a minute.')
        row = con.execute('SELECT * FROM users WHERE username=? COLLATE NOCASE', (username.strip(),)).fetchone()
        valid = verify(password, row['password']) if row else verify(password, password_hash('dummy-password'))
        # On success the app returns only the account ID and name; these are the fields
        # kept in Streamlit session state.
        if row and valid:
            con.execute('DELETE FROM cache WHERE key=?', (key,))
            return {'id':row['id'], 'username':row['username']}
        con.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?)', (key,str(count+1),time.time()+60))
    return None
