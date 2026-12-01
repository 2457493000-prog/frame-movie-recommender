"""AI-assisted regression checks for catalogue visibility and discovery depth."""
from cinema import db, recommender
from cinema.config import ROOT
from streamlit.testing.v1 import AppTest

def test_search_includes_films_without_synopsis(database):
    # Insert a film with incomplete metadata and search for it with the default
    # filters, then enable the synopsis filter.
    with db.connect(database,write=True) as con:
        db.upsert_movie({'id':900001,'title':'Catalogue only film','year':None,'genres':'Drama'},con)
    at = AppTest.from_file(ROOT/'app.py')
    at.session_state['page']='Explore'
    at.run(timeout=30)
    assert not at.exception
    assert not at.checkbox(key='with_synopsis').value
    at.text_input[0].set_value('Catalogue only film').run()
    assert not at.exception
    assert any('Catalogue only film' in m.value for m in at.markdown)
    at.checkbox(key='with_synopsis').check().run()
    assert not at.exception
    assert not any(b.label=='Explore film ↗' for b in at.button)

def test_refresh_reaches_beyond_first_fifty(database):
    catalog = [dict(id=i,title=str(i),genres='Drama',ml_count=100,ml_average=4.0) for i in range(1,121)]
    initial = recommender.recommend(catalog,limit=10,path=database)
    # Simulate six refreshes through batches of ten to check that discovery can reach
    # past the original first fifty films.
    later = recommender.recommend(catalog,limit=10,refresh=6,path=database)
    assert max(m['id'] for m in initial)<=50
    assert min(m['id'] for m in later)>50
