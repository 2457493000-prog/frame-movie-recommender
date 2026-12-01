"""AI-assisted regressions for fixed homepage slots and verified posters."""
from datetime import date
from io import BytesIO

from PIL import Image
from streamlit.testing.v1 import AppTest

from cinema import db, posters
from cinema.config import ROOT
from cinema.tmdb import TMDB


def jpeg():
    buf = BytesIO()
    Image.new('RGB', (6, 9), 'navy').save(buf, 'JPEG')
    return buf.getvalue()


def test_missing_poster_fetched_and_reused(tmp_path, monkeypatch):
    calls = []
    def metadata(self, endpoint):
        calls.append(endpoint)
        return {'poster_path': '/art.jpg'}
    class Response:
        status_code = 200
        content = jpeg()
        def raise_for_status(self):
            pass
    def download(url, timeout):
        calls.append(url)
        return Response()
    monkeypatch.setattr(TMDB, 'get', metadata)
    monkeypatch.setattr(posters.requests, 'get', download)
    monkeypatch.setattr(posters, 'FOLDER', tmp_path)
    films = [dict(id=800123, poster='')]
    assert posters.queue_missing(films, set(), TMDB('fixture')) == {800123}
    assert posters._jobs[800123].result(timeout=5)
    ready = posters.cached_ids(tmp_path, [800123])
    assert ready == {800123}
    assert posters.queue_missing(films, ready, TMDB('fixture')) == set()
    assert calls == ['movie/800123', 'https://image.tmdb.org/t/p/w342/art.jpg']


def test_failed_download_leaves_the_selected_poster_unavailable(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(posters, 'FOLDER', tmp_path)
    class Response:
        status_code = 200
        content = b'invalid'
        def raise_for_status(self):
            pass
    def download(url, timeout):
        calls.append(url)
        return Response()
    monkeypatch.setattr(posters.requests, 'get', download)
    films = [dict(id=800124, poster='/broken.jpg')]
    assert posters.queue_missing(films, set(), TMDB('')) == {800124}
    assert not posters._jobs[800124].result(timeout=2)
    assert posters.cached_ids(tmp_path, [800124]) == set()
    assert posters.queue_missing(films, set(), TMDB('')) == set()
    assert calls == ['https://image.tmdb.org/t/p/w342/broken.jpg']
    assert not list(tmp_path.glob('*.part'))


def test_home_renders_only_local_images_for_both_sections(database, tmp_path, monkeypatch):
    # Simulate a disconnected machine with one valid file and one corrupted cache entry.
    monkeypatch.setattr(posters, 'FOLDER', tmp_path)
    (tmp_path/'900002.jpg').write_bytes(jpeg())
    (tmp_path/'900001.jpg').write_bytes(b'broken')
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from cinema.config import TIMEZONE
    now = datetime.now(ZoneInfo(TIMEZONE))
    anniversary = date(2000,now.month,now.day).isoformat()
    with db.connect(database,write=True) as con:
        for mid in [900001,900002]:
            db.upsert_movie(dict(id=mid,title=f'Movie {mid}',release_date=anniversary,
                                 source='tmdb',vote_average=8,vote_count=1000), con)
    at = AppTest.from_file(ROOT/'app.py').run(timeout=20)
    assert not at.exception
    keys = {b.key for b in at.button if b.label=='Explore film ↗'}
    assert keys == {'home-900002', 'anniversary-900002'}
    html = [m.value for m in at.markdown if '<div class="film-card">' in m.value]
    assert len(html)==2 and all('src="data:image/jpeg;base64,' in m for m in html)

def test_home_keeps_slot_until_its_own_poster_arrives(database, tmp_path, monkeypatch):
    from cinema import recommender
    monkeypatch.setattr(posters, 'FOLDER', tmp_path)
    # A lower-ranked movie already has a poster. It must never replace slot zero.
    films = [dict(id=980000+i, title=f'Slot movie {i}', year=2000, genres='Drama',
                  ml_count=10, ml_average=4.0) for i in range(21)]
    for movie in films[2:]:
        (tmp_path / f"{movie['id']}.jpg").write_bytes(jpeg())
    monkeypatch.setattr(recommender, 'recommend', lambda catalog, uid, limit, refresh: films[:limit])
    first, second = films[0]['id'], films[1]['id']
    def pending(selected, ready, client):
        assert [m['id'] for m in selected] == [m['id'] for m in films[:20]]
        return {first, second} - ready
    monkeypatch.setattr(posters, 'queue_missing', pending)
    at = AppTest.from_file(ROOT/'app.py').run()
    assert not at.exception
    slots = [m.value for m in at.markdown if '<div class="film-card' in m.value]
    assert len(slots) == 20 and 'Loading poster' in slots[0]
    assert 'Loading poster' in slots[1]
    assert all(f'Slot movie {i}<' in slots[i] for i in range(2,20))
    assert not any(b.key == f'home-{first}' for b in at.button)
    # The second download finishes first. It can reveal its own card immediately.
    (tmp_path / f'{second}.jpg').write_bytes(jpeg())
    at.run()
    assert not at.exception
    slots = [m.value for m in at.markdown if '<div class="film-card' in m.value]
    assert 'Loading poster' in slots[0] and 'Slot movie 1<' in slots[1]
    assert not any('Slot movie 20<' in slot for slot in slots)
    (tmp_path / f'{first}.jpg').write_bytes(jpeg())
    at.run()
    assert not at.exception
    slots = [m.value for m in at.markdown if '<div class="film-card' in m.value]
    assert len(slots)==20 and all(f'Slot movie {i}<' in slot for i,slot in enumerate(slots))
    assert at.button(key=f'home-{first}').label == 'Explore film ↗'
