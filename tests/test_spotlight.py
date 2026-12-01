"""Check selection, local poster reuse, and the offline homepage."""
from datetime import date
import json
from unittest.mock import Mock

from PIL import Image
from streamlit.testing.v1 import AppTest

from cinema import db, posters, spotlight
from cinema.config import ROOT
from cinema.tmdb import TMDB, TMDBError

TODAY = date(2026, 11, 30)


def candidate(mid, day='2026-11-20'):
    return {'id': mid, 'title': f'Film {mid}', 'release_date': day, 'poster_path': f'/{mid}.jpg'}


def test_ranking_backfills_download_failures_across_pages(tmp_path, monkeypatch):
    path = tmp_path / 'films.sqlite3'
    db.init_db(path)
    api = TMDB('test', path)
    get = Mock(side_effect=[
        {'results': [candidate(1), candidate(2), candidate(2), candidate(3, '2026-10-31')], 'total_pages': 2},
        {'results': [candidate(4, '2026-12-01'), candidate(5), candidate(6), candidate(7)], 'total_pages': 2},
    ])
    monkeypatch.setattr(api, 'get', get)
    Image.new('RGB', (5, 8)).save(tmp_path / '2.jpg')
    (tmp_path / '1.jpg').write_bytes(b'broken')

    def download(movie, client, folder):
        if movie['id'] == 1:
            return False
        Image.new('RGB', (5, 8)).save(folder / f"{movie['id']}.jpg")
        return True

    fetch = Mock(side_effect=download)
    monkeypatch.setattr(posters, 'fetch_poster', fetch)
    monkeypatch.setattr(posters, 'FOLDER', tmp_path)
    films = spotlight.refresh(api, tmp_path, TODAY, [])
    assert [m['id'] for m in films] == [2, 5, 6]
    assert [c.args[0]['id'] for c in fetch.call_args_list] == [1, 5, 6]
    params = [c.args[1] for c in get.call_args_list]
    assert [p['page'] for p in params] == [1, 2]
    assert params[0]['sort_by'] == 'popularity.desc'
    assert params[0]['primary_release_date.gte'] == '2026-11-01'
    assert params[0]['primary_release_date.lte'] == '2026-11-30'
    assert spotlight.lineup(api, TODAY) == (films, False)
    assert spotlight.lineup(TMDB('', path), TODAY) == (films, False)

    # A missing cached slide drops out even when TMDB is offline.
    (tmp_path / '2.jpg').unlink()
    current, waiting = spotlight.lineup(TMDB('', path), TODAY)
    assert [m['id'] for m in current] == [5, 6] and not waiting
    assert spotlight.lineup(TMDB('', path), date(2027, 1, 1)) == ([], False)
    monkeypatch.setattr(api, 'get', Mock(side_effect=TMDBError('Offline')))
    assert spotlight.refresh(api, tmp_path, TODAY, current) == current


def test_welcome_precedes_three_local_posters(database, monkeypatch):
    films = [dict(id=mid, title=f'Film <{mid}>', release_date='2026-11-20') for mid in (129, 238, 862)]
    monkeypatch.setattr(spotlight, 'lineup', lambda *_: (films, False))
    at = AppTest.from_file(ROOT / 'app.py').run(timeout=20)
    assert not at.exception
    component = at.get('bidi_component')[0].proto
    html = json.loads(component.json)['slides']
    assert html.startswith('<div class="hero"')
    assert html.count('<article class="reel-film"') == 3
    assert html.count('<img src="data:image/jpeg;base64,') == 3
    assert 'Film &lt;129&gt;' in html
