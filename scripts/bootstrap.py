"""AI-generated: download MovieLens, train a baseline, cache posters and embeddings.

Run from project root: python -m scripts.bootstrap [--skip-embeddings]
MovieLens is used for educational, noncommercial purposes under its README terms.
"""
import argparse
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime
import numpy as np
import pandas as pd
import requests
from cinema.config import DATA, ROOT
from cinema.db import init_db, connect, movies, get_state, put_state, upsert_movie
from cinema.seed import seed, SAMPLE
from cinema.recommender import DIM, LR, REG, replay

def download():
    # Reuse the local MovieLens files when ratings.csv is already present. A first run
    # downloads the archive.
    dest = DATA/'ml-latest-small'
    if (dest/'ratings.csv').exists():
        return dest
    response = requests.get('https://files.grouplens.org/datasets/movielens/ml-latest-small.zip',timeout=60)
    response.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        # Extract only expected files; no arbitrary archive paths.
        dest.mkdir(exist_ok=True)
        for name in ('ratings.csv','movies.csv','links.csv','tags.csv','README.txt'):
            (dest/name).write_bytes(archive.read('ml-latest-small/'+name))
    return dest

def fit(frame, epochs=10, include_users=False):
    """Offline MF trainer. MovieLens user IDs never enter the app's user table."""
    # MovieLens IDs can have gaps. Map each ID to a consecutive row number so NumPy can
    # index the training arrays.
    uids = sorted(frame.userId.unique())
    mids = sorted(frame.tmdbId.unique())
    ui, mi = {v:i for i,v in enumerate(uids)}, {v:i for i,v in enumerate(mids)}
    u = frame.userId.map(ui).to_numpy()
    m = frame.tmdbId.map(mi).to_numpy()
    r = frame.rating.to_numpy()
    # The seed fixes the initial numbers and the shuffle order. Each row of p
    # represents a user; each row of q represents a film.
    rng = np.random.default_rng(42)
    p, q = rng.normal(0,.12,(len(uids),DIM)), rng.normal(0,.12,(len(mids),DIM))
    bu, bi = np.zeros(len(uids)),np.zeros(len(mids))
    mu = float(r.mean())
    # An epoch is one pass over all training ratings. Shuffle them each time and update
    # the two rows involved in each rating.
    for epoch in range(epochs):
        for ix in rng.permutation(len(r)):
            a,b = u[ix],m[ix]
            pv,qv = p[a].copy(),q[b].copy()
            err = r[ix]-(mu+bu[a]+bi[b]+np.dot(pv,qv))
            bu[a] += LR*(err-REG*bu[a])
            bi[b] += LR*(err-REG*bi[b])
            p[a] += LR*(err*qv-REG*pv)
            q[b] += LR*(err*pv-REG*qv)
        print(f'Baseline epoch {epoch+1}/{epochs}',flush=True)
    # Keep historical user vectors for the classroom evaluation. The app baseline uses
    # the movie parameters and starts with fresh app users.
    historical = {str(int(uid)):{'b':float(bu[i]),'v':p[i].tolist()} for i,uid in enumerate(uids)} if include_users else {}
    return {'mu':mu,'users':historical,'items':{str(int(mid)):{'b':float(bi[i]),'v':q[i].tolist()} for i,mid in enumerate(mids)},
            'revision':0,'trained':True,'dataset':'ml-latest-small','epochs':epochs}

def prepare_movielens():
    path = download()
    ratings = pd.read_csv(path/'ratings.csv')
    # links.csv connects a MovieLens movieId to the TMDB ID used by the web app.
    # Grouping ratings by that ID gives a mean and a vote count.
    links = pd.read_csv(path/'links.csv').dropna(subset=['tmdbId'])
    links['tmdbId'] = links.tmdbId.astype(int)
    frame = ratings.merge(links[['movieId','tmdbId']],on='movieId')
    stats = frame.groupby('tmdbId').rating.agg(['mean','count'])
    metadata = pd.read_csv(path/'movies.csv').merge(links,on='movieId')
    selected = set(metadata.tmdbId.astype(int)) | {m[0] for m in SAMPLE}
    with connect(write=True) as con:
        for m in metadata.itertuples():
            mid = int(m.tmdbId)
            stat = stats.loc[mid] if mid in stats.index else {'mean':None,'count':0}
            average = float(stat['mean']) if stat['mean'] is not None else None
            existing = con.execute('SELECT 1 FROM movies WHERE id=?',(mid,)).fetchone()
            # Existing films keep their enriched descriptions. New MovieLens rows get
            # their title and year from strings such as "Toy Story (1995)".
            if existing:
                con.execute('UPDATE movies SET ml_average=?,ml_count=? WHERE id=?',(average,int(stat['count']),mid))
            else:
                match = re.search(r'\((\d{4})\)\s*$',m.title)
                title = re.sub(r'\s*\(\d{4}\)\s*$','',m.title)
                genres = m.genres.replace('Sci-Fi','Science Fiction').replace('(no genres listed)','Uncategorized')
                upsert_movie({'id':mid,'title':title,'year':int(match[1]) if match else None,'genres':genres,
                    'source':'movielens','ml_average':average,'ml_count':int(stat['count'])},con)
        exists = get_state(con,'baseline')
    # If training has not covered all rated films, rebuild the baseline and replay
    # current app ratings on top of it.
    required_items = {str(int(mid)) for mid in stats.index if mid in selected}
    if not exists or not exists.get('trained') or not required_items.issubset(exists.get('items',{})):
        baseline = fit(frame[frame.tmdbId.isin(selected)])
        with connect(write=True) as con:
            put_state(con,'baseline',baseline)
            live = replay(con,baseline)
            live['revision'] = get_state(con,'live',{}).get('revision',0)+1
            put_state(con,'live',live)
    # Record a fingerprint of the input ratings file so the evaluation can be traced
    # back to the same data.
    (DATA/'dataset_manifest.json').write_text(json.dumps({'source':'https://grouplens.org/datasets/movielens/latest/',
        'ratings_sha256':hashlib.sha256((path/'ratings.csv').read_bytes()).hexdigest(),
        'retrieved_at':datetime.now().isoformat(),'ratings':len(frame),'selected_movies':len(selected)},indent=2),encoding='utf-8')

def posters():
    folder = ROOT/'assets'/'posters'
    folder.mkdir(parents=True,exist_ok=True)
    hints = {157336:'/gEU2QniE6E77NI6lCU6MxlNBvIx2.jpg',424:'/sF1U4EUQS8YHUYjNl3pMGNIQyr0.jpg',
             194:'/oTKduWL2tpIKEmkAqF4mFEAWAsv.jpg',105:'/fNOH9f1aA7XRTzl1sAOx9iF553Q.jpg',
             329:'/oU7Oq2kFAAlGqbU4VoAE36g4hoI.jpg',807:'/6yoghtyTpznpBik8EngEmJskVUO.jpg',
             77:'/fKTPH2WvH8nHTXeBYBVhawtRqtR.jpg',1124:'/bdN3gXuIZYaJP7ftKK2sU0nPtEA.jpg',
             244786:'/7fn624j5lj3xTme2SgiLCeuedmO.jpg',313369:'/uDO8zWDhfWwoFdKS4fzkUJt0Rf0.jpg',
             391713:'/iySFtKLrWvVzXzlFj7x1zalxi5G.jpg',37165:'/vuza0WqY239yBXOadKlGwJsZJFE.jpg',
             372058:'/q719jXXEzOoYaps6babgKnONONX.jpg',12477:'/k9tv1rXZbOhH7eiCk378x61kNQ1.jpg',
             14160:'/vpbaStTMt8qqXaEgnOR2EE4DNsK.jpg',10193:'/AbbXspMOwdvwWZgVN0nabZq03Ec.jpg',
             152601:'/eCOtqtfvn7mxGl6nfmq4b1exJRc.jpg',329865:'/x2FJsf1ElAgr63Y3PNPtJrcmpoe.jpg'}
    # A poster filename is the film's TMDB ID. Skip existing files so repeated setup
    # runs reuse earlier downloads.
    for m in movies():
        poster = m['poster'] or hints.get(m['id'],'')
        if not poster or (folder/f"{m['id']}.jpg").exists():
            continue
        try:
            r = requests.get('https://image.tmdb.org/t/p/w342'+poster,timeout=12)
            r.raise_for_status()
            if r.headers.get('Content-Type','').startswith('image/'):
                (folder/f"{m['id']}.jpg").write_bytes(r.content)
        except requests.RequestException:
            print('Poster unavailable:',m['title'])

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-embeddings',action='store_true')
    parser.add_argument('--skip-posters',action='store_true')
    args = parser.parse_args()
    # Create the tables and sample films before importing ratings. Command-line flags
    # can skip the two optional asset steps.
    init_db()
    seed()
    prepare_movielens()
    if not args.skip_posters:
        posters()
    if not args.skip_embeddings:
        from cinema.embeddings import prepare
        print('Embeddings prepared:',prepare(movies()),flush=True)
    print('Ready. Start with python -m streamlit run app.py',flush=True)

if __name__ == '__main__':
    main()
