"""AI-assisted regression checks for uniform catalogue-title matching."""
from cinema import db
from cinema.title_search import language_name, search_catalog
from cinema.tmdb import TMDB


def test_catalogue_and_remote_search_use_the_displayed_title(database, monkeypatch):
    api = TMDB('fixture',database)
    candidates = [
        dict(id=68726,title='Pacific Rim'),
        dict(id=9001,title='Images of the Pacific Rim'),
    ]
    # Supply a fixed API response with two different titles. Local search and remote
    # search must agree on which title the query matches.
    monkeypatch.setattr(api,'get',lambda *args: {'results':candidates})
    assert api.search('Images of the Pacific') == [9001]
    assert api.search('ＰＡＣＩＦＩＣ RIM') == [68726,9001]
    saved = db.movies(database)
    assert [m['id'] for m in search_catalog(saved,'Images of the Pacific')] == [9001]
    assert [m['id'] for m in search_catalog(saved,'  pacific rim  ')] == [68726,9001]


def test_english_language_labels():
    # Use English names and distinguish Chinese script variants in the Explore
    # language menu.
    assert [language_name(t) for t in ('zh','zh-Hans','zh-Hant','ja','en','yue')] == [
        'Chinese','Simplified Chinese','Traditional Chinese','Japanese','English','Cantonese']
