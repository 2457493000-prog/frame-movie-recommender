"""AI-generated tests use isolated SQLite databases; never modify user data."""
import pytest
from cinema import db

# A test that takes a parameter named database receives this temporary database from
# pytest.
@pytest.fixture
def database(tmp_path,monkeypatch):
    # Widget tests use shipped posters. Network retrieval has separate isolated tests.
    monkeypatch.setattr('cinema.posters.queue_missing', lambda *args: set())
    monkeypatch.setattr('cinema.spotlight.lineup', lambda *args: ([], False))
    path = tmp_path/'test.sqlite3'
    monkeypatch.setattr(db,'DB_PATH',path)
    db.init_db(path)
    # Two users let tests check account isolation. Two alternating genres let them
    # exercise diversity and filtering.
    with db.connect(path,write=True) as con:
        for uid in (1,2):
            con.execute('INSERT INTO users(id,username,password) VALUES (?,?,?)',(uid,f'user{uid}','test-only'))
        for mid in range(1,21):
            db.upsert_movie({'id':mid,'title':f'Film {mid}','year':2000,'genres':'Drama' if mid%2 else 'Comedy',
                'overview':f'An original story about family and friendship in city {mid}.','ml_average':4.0,'ml_count':100},con)
    return path
