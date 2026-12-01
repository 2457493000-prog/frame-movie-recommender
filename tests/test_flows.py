"""AI-generated full local account flows and live-API error-contract tests."""
import requests
import pytest
from streamlit.testing.v1 import AppTest
from cinema.config import ROOT
from cinema import auth, recommender, db
from cinema.tmdb import TMDB, TMDBError

def test_signed_in_rating_watchlist_and_signout(database):
    uid = auth.register('flow_user','test-flow-password',database)
    at = AppTest.from_file(ROOT/'app.py')
    # Start with a signed-in session on the Inception detail page. The test uses the
    # same rating and shelf buttons as a viewer.
    at.session_state['user'] = {'id':uid,'username':'flow_user'}
    at.session_state['page'] = 'Film'
    at.session_state['movie_id'] = 27205
    at.run(timeout=30)
    assert not at.exception
    at.select_slider[0].set_value(5.0)
    next(b for b in at.button if b.label=='Save rating').click().run()
    assert not at.exception
    assert recommender.profile(uid,database)['ratings']=={27205:5}
    next(b for b in at.button if b.label=='+ Want to watch').click().run()
    assert not at.exception
    assert recommender.profile(uid,database)['watchlist']=={27205}
    next(b for b in at.button if b.label=='▤   My collection').click().run()
    assert not at.exception
    assert any('Inception' in x.value for x in at.markdown)
    # Signing out clears the browser session. The saved watchlist should still be
    # present in SQLite.
    next(b for b in at.button if b.label=='Sign out').click().run()
    assert not at.exception
    assert at.session_state['user'] is None
    assert recommender.profile(uid,database)['watchlist']=={27205}

def test_login_dialog_and_new_account(database):
    at = AppTest.from_file(ROOT/'app.py').run(timeout=30)
    next(b for b in at.button if b.label=='Sign in / Join FRAME').click().run()
    assert not at.exception
    # Fill in the registration form and verify that a successful submission opens the
    # one-time rating dialog.
    next(t for t in at.text_input if t.label=='Choose a username').set_value('new_viewer')
    next(t for t in at.text_input if t.label=='Choose a password').set_value('viewer-password')
    next(t for t in at.text_input if t.label=='Confirm password').set_value('viewer-password')
    next(b for b in at.button if b.label=='Create my account').click().run()
    assert not at.exception
    assert at.session_state['user']['username']=='new_viewer'
    assert at.session_state['page']=='For you'
    assert at.get('dialog')[0].proto.dialog.title == 'Tune your taste'
    uid = at.session_state['user']['id']
    at.button(key='taste_0_4').click().run()
    assert not at.exception
    assert recommender.profile(uid,database)['ratings'] == {27205: 4}
    at.button(key='taste_pass_1').click().run()
    assert at.session_state['taste_step'] == 2
    at.button(key='taste_exit').click().run()
    assert 'taste_step' not in at.session_state
    assert not at.get('dialog')
    assert not any('Tune your taste' in b.label for b in at.button)
    assert recommender.profile(uid,database)['ratings'] == {27205: 4}
    next(b for b in at.button if b.label=='Sign out').click().run()
    next(b for b in at.button if b.label=='Sign in / Join FRAME').click().run()
    at.text_input(key='login_name').set_value('new_viewer')
    at.text_input(key='login_pwd').set_value('viewer-password')
    next(b for b in at.button if b.label=='Sign in').click().run()
    assert not at.exception and not at.get('dialog')
    assert 'taste_step' not in at.session_state


def test_finish_survey_inside_dialog(database):
    uid = auth.register('finish_viewer','test-password',database)
    at = AppTest.from_file(ROOT/'app.py')
    at.session_state['user'] = {'id':uid, 'username':'finish_viewer'}
    at.session_state['taste_step'] = 0
    at.run()
    for step in range(5):
        at.button(key=f'taste_{step}_3').click().run()
    assert not at.exception and not at.get('dialog')
    assert at.session_state['page'] == 'For you'
    assert len(recommender.profile(uid,database)['ratings']) == 5

def test_api_rate_limit_retry_and_timeout(database,monkeypatch):
    monkeypatch.setattr('cinema.tmdb.time.sleep',lambda value:None)
    class Response:
        def __init__(self,status):
            self.status_code=status
            self.headers={'Retry-After':'120'}
        def json(self): return {'results':[]}
        def raise_for_status(self):
            if self.status_code>=400: raise requests.HTTPError()
    class Sequence:
        calls=0
        def get(self,*args,**kwargs):
            self.calls+=1
            # The fake service returns 429 once and succeeds on the second attempt.
            # Another fake below times out on every request.
            return Response(429 if self.calls==1 else 200)
    session=Sequence()
    assert TMDB('secret',database,session).get('retry')['results']==[]
    assert session.calls==2
    class Timeout:
        calls=0
        def get(self,*args,**kwargs):
            self.calls+=1
            raise requests.Timeout('Do not leak secret')
    session=Timeout()
    with pytest.raises(TMDBError) as error:
        TMDB('secret',database,session).get('timeout')
    assert 'secret' not in str(error.value)
    assert session.calls==3

def test_api_auth_failure_is_not_cached(database):
    class BadAuth:
        status_code=401
    class Session:
        # A rejected token should raise an error and leave no successful response in
        # the cache.
        def get(self,*args,**kwargs): return BadAuth()
    with pytest.raises(TMDBError):
        TMDB('secret',database,Session()).get('auth')
    with db.connect(database) as con:
        assert con.execute("SELECT COUNT(*) FROM cache WHERE key LIKE 'auth%'").fetchone()[0]==0
