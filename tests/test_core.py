"""AI-generated regression tests for state correctness and date semantics."""
import copy
import json
import sqlite3
from datetime import date
import numpy as np
import pytest
from cinema import db, auth, recommender as rec, embeddings
from cinema.tmdb import on_this_day, TMDB, TMDBError, safe_tmdb_url

def test_authentication(database):
    uid = auth.register('alice','secure-password',database)
    # Try a differently capitalized username and an incorrect password, then inspect
    # how the successful account's password was stored.
    assert auth.login('ALICE','secure-password',database)['id']==uid
    assert auth.login('alice','wrong-password',database) is None
    with db.connect(database) as con:
        encoded = con.execute('SELECT password FROM users WHERE id=?',(uid,)).fetchone()[0]
    assert 'secure-password' not in encoded
    assert encoded != auth.password_hash('secure-password')
    with pytest.raises(ValueError):
        auth.register('Alice','another-password',database)

def test_sgd_uses_old_vectors():
    model = rec.empty_model()
    rec.ensure(model,1,1)
    # Keep the starting vectors to calculate the expected update independently of
    # learn().
    p = np.array(model['users']['1']['v'])
    q = np.array(model['items']['1']['v'])
    error = 5-rec.predict(model,1,1,clipped=False)
    rec.learn(model,1,1,5)
    np.testing.assert_allclose(model['users']['1']['v'],p+rec.LR*(error*q-rec.REG*p))
    np.testing.assert_allclose(model['items']['1']['v'],q+rec.LR*(error*p-rec.REG*q))

def test_rating_idempotency_edit_delete_and_persistence(database):
    assert rec.rate(1,1,5,database)
    with db.connect(database) as con:
        original = db.get_state(con,'live')
    assert not rec.rate(1,1,5,database)
    with db.connect(database) as con:
        assert db.get_state(con,'live')==original
    # Replace an earlier rating, then compare the saved model with a fresh replay using
    # only the current scores.
    rec.rate(2,1,2,database)
    rec.rate(1,1,1,database)
    with db.connect(database) as con:
        actual = db.get_state(con,'live')
        expected = rec.replay(con)
        assert actual['items']==expected['items']
        assert actual['users']==expected['users']
    rec.rate(1,1,None,database)
    assert rec.profile(1,database)['ratings']=={}
    assert rec.profile(2,database)['ratings']=={1:2}
    with db.connect(database) as con:
        actual = db.get_state(con,'live')
        assert actual['items']==rec.replay(con)['items']

def test_invalid_user_rolls_back(database):
    # A rating for a missing user breaks a foreign key. The surrounding transaction
    # should leave the model untouched.
    with pytest.raises(sqlite3.IntegrityError):
        rec.rate(999,1,4,database)
    with db.connect(database) as con:
        assert db.get_state(con,'live') is None

def test_lists_do_not_train_and_user_isolation(database):
    rec.set_list(1,1,'watchlist',True,database)
    rec.set_list(1,2,'watched',True,database)
    rec.set_list(1,3,'hidden',True,database)
    rec.rate(1,4,4,database)
    assert not rec.profile(2,database)['watchlist']
    assert rec.profile(1,database)['ratings']=={4:4}
    # Watched, hidden and rated films leave the discovery feed. A watchlist film can
    # still be recommended.
    results = rec.recommend(db.movies(database),1,10,path=database)
    assert not {2,3,4} & {m['id'] for m in results}
    assert 1 in {m['id'] for m in results}
    assert {m['id'] for m in results} != {m['id'] for m in rec.recommend(db.movies(database),1,10,1,database)}

def film(mid,release,score=8,votes=500):
    return {'id':mid,'release_date':release,'source':'tmdb','vote_average':score,'vote_count':votes}

def test_today_exact_dates_quality_future_hidden_and_leap_day():
    films = [film(1,'2000-11-15'),film(2,'2001-11-14'),film(3,'2026-11-15'),film(4,'2030-11-15'),
             film(5,'2000-11-15',6.9),film(6,'2000-11-15',9,10),film(7,'bad'),film(8,'2001-11-15',9)]
    # Several films almost meet the anniversary rules. Only the qualifying, visible
    # film should survive all of them.
    matches = on_this_day(films,date(2026,11,15),hidden={8})
    assert [m['id'] for m in matches]==[1]
    assert matches[0]['anniversary']==26
    assert len(on_this_day([film(9,'2000-02-29')],date(2028,2,29)))==1
    assert not on_this_day([film(9,'2000-02-29')],date(2027,2,28))
    assert not on_this_day([dict(film(1,'2000-11-15'),source='sample')],date(2026,11,15))

def test_real_cosine_cache_invalidation_and_reference_exclusion(database):
    catalog = db.movies(database)[:3]
    # These hand-picked two-dimensional vectors make the expected cosine score easy to
    # verify without loading a text model.
    with db.connect(database,write=True) as con:
        for m,v in zip(catalog,[[1,0],[.8,.6],[0,1]]):
            con.execute('INSERT INTO embeddings VALUES (?,?,?,?)',
                (m['id'],embeddings.MODEL_KEY,embeddings.text_hash(m),np.array(v,dtype=np.float32).tobytes()))
    matches = embeddings.similar(catalog[0]['id'],catalog,path=database)
    assert matches[0]['id']==catalog[1]['id']
    assert matches[0]['similarity']==pytest.approx(.8)
    assert catalog[0]['id'] not in {m['id'] for m in matches}
    catalog[1]['overview']='A completely different story needs a new vector.'
    assert catalog[1]['id'] not in {m['id'] for m in embeddings.similar(catalog[0]['id'],catalog,path=database)}

def test_tmdb_missing_token_and_link_validation(database):
    # Exercise the missing-token path and check which links the film page can display.
    with pytest.raises(TMDBError):
        TMDB('',database).get('movie/1')
    assert safe_tmdb_url('https://www.themoviedb.org/movie/1/watch')
    assert not safe_tmdb_url('https://www.themoviedb.org.evil.example/watch')
    assert not safe_tmdb_url('javascript:alert(1)')

def test_tmdb_persistent_cache_and_retries(database,monkeypatch):
    class Response:
        status_code=200
        def json(self): return {'results':[]}
        def raise_for_status(self): pass
    class Session:
        calls=0
        def get(self,*args,**kwargs):
            self.calls+=1
            return Response()
    session=Session()
    # Two clients share one temporary database. A single network call proves the second
    # read used the saved response.
    client=TMDB('test-token',database,session)
    assert client.get('search/movie',{'query':'test'})=={'results':[]}
    assert TMDB('test-token',database,session).get('search/movie',{'query':'test'})=={'results':[]}
    assert session.calls==1

def test_anniversary_discovery_exact_days(database,monkeypatch):
    calls=[]
    api=TMDB('test',database)
    # Capture the outgoing date filters so the leap-day query can be checked without
    # calling TMDB.
    def fake(endpoint,params,ttl):
        calls.append(params)
        return {'results':[], 'total_pages':1}
    monkeypatch.setattr(api,'get',fake)
    api.anniversary(date(2028,2,29),start_year=2020)
    assert [c['primary_release_date.gte'] for c in calls]==['2020-02-29','2024-02-29']
    assert all(c['primary_release_date.gte']==c['primary_release_date.lte'] for c in calls)

def test_app_home_and_navigation(database):
    from streamlit.testing.v1 import AppTest
    from cinema.config import ROOT
    at = AppTest.from_file(ROOT/'app.py').run(timeout=30)
    assert not at.exception
    assert any('FRAME' in str(x.value) for x in at.markdown)
    # Follow the actual Explore button, type a title, then click through to confirm the
    # detail page shows the same film.
    next(b for b in at.button if b.label=='⌕   Explore').click().run()
    assert not at.exception
    at.text_input[0].set_value('Inception').run()
    assert not at.exception
    next(b for b in at.button if b.label=='Explore film ↗').click().run()
    assert not at.exception
    assert any('Inception' in str(x.value) for x in at.markdown)
