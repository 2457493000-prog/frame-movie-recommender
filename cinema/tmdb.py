"""AI-generated: bounded TMDB requests, persistent TTL cache and explicit failures."""
import calendar
import json
import time
from datetime import date, datetime
from urllib.parse import urlparse
import requests
from .config import TOKEN
from .db import connect, upsert_movie
from .title_search import search_catalog

# Search results often contain numeric genre IDs; film details can already contain
# genre names.
GENRES = {28:'Action',12:'Adventure',16:'Animation',35:'Comedy',80:'Crime',99:'Documentary',
          18:'Drama',10751:'Family',14:'Fantasy',36:'History',27:'Horror',10402:'Music',9648:'Mystery',
          10749:'Romance',878:'Science Fiction',10770:'TV Movie',53:'Thriller',10752:'War',37:'Western'}

class TMDBError(RuntimeError):
    """Display-safe network failure; deliberately excludes request headers/token."""

class TMDB:
    def __init__(self, token=TOKEN, path=None, session=None):
        self.token, self.path = token, path
        # Reuse a network session for requests. Tests can pass their own session to
        # supply predictable responses.
        self.session = session or requests.Session()

    def get(self, endpoint: str, params=None, ttl=86400) -> dict:
        if not self.token:
            raise TMDBError('Connect TMDB in the local .env file to load live movie information.')
        params = {'language':'en-US',**(params or {})}
        # Include the endpoint and all parameters in the cache key so different titles
        # or dates have separate entries.
        key = endpoint+json.dumps(params,sort_keys=True)
        with connect(self.path) as con:
            row = con.execute('SELECT * FROM cache WHERE key=?',(key,)).fetchone()
        if row and row['expires'] > time.time():
            return json.loads(row['value'])
        result = None
        for attempt in range(3):
            try:
                response = self.session.get('https://api.themoviedb.org/3/'+endpoint.lstrip('/'),
                    params=params,headers={'Authorization':'Bearer '+self.token},timeout=(5,15))
                # A 429 means too many requests. Give temporary server errors and rate
                # limits a short pause before retrying.
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < 2:
                        try:
                            delay = min(3,max(0,float(response.headers.get('Retry-After','1'))))
                        except ValueError:
                            delay = 1
                        time.sleep(delay)
                        continue
                if response.status_code in (401,403):
                    raise TMDBError('TMDB could not authenticate. Check the read access token in .env.')
                response.raise_for_status()
                result = response.json()
                if not isinstance(result,dict):
                    raise ValueError('Invalid response')
                break
            except (requests.RequestException,ValueError) as exc:
                if attempt == 2:
                    raise TMDBError('TMDB is temporarily unavailable. Your saved catalogue is still available.') from exc
        if result is None:
            raise TMDBError('TMDB is busy. Please try again later.')
        # Cache the decoded response until its expiry time. A later request can reuse
        # it across page reloads.
        with connect(self.path,write=True) as con:
            con.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?)',(key,json.dumps(result),time.time()+ttl))
        return result

    def store(self, results: list) -> list:
        ids = []
        with connect(self.path,write=True) as con:
            for m in results:
                if m.get('adult') or not m.get('id') or not m.get('title'):
                    continue
                # Convert TMDB's result into the field names used by the local
                # catalogue, using the TMDB ID as the movie key.
                release = m.get('release_date') or ''
                genre_names = [g['name'] for g in m.get('genres',[])] or [GENRES[g] for g in m.get('genre_ids',[]) if g in GENRES]
                upsert_movie({'id':m['id'],'title':m['title'],'year':int(release[:4]) if release else None,
                    'genres':'|'.join(genre_names),'overview':m.get('overview') or '',
                    'language':m.get('original_language') or '', 'release_date':release,
                    'poster':m.get('poster_path') or '', 'backdrop':m.get('backdrop_path') or '',
                    'vote_average':m.get('vote_average'),'vote_count':m.get('vote_count',0),
                    'source':'tmdb','updated_at':datetime.now().isoformat()},con)
                ids.append(m['id'])
        return ids

    def search(self, query: str) -> list:
        result = self.get('search/movie',{'query':query,'include_adult':'false'})
        candidates = [movie for movie in result.get('results',[]) if movie.get('title')]
        # Apply the same displayed-title matching rule as Explore before storing remote
        # search results.
        return self.store(search_catalog(candidates,query))

    def detail(self, mid: int) -> dict:
        # The detail endpoint returns a single film; wrap it in a list for the shared
        # store() method.
        result = self.get(f'movie/{mid}')
        self.store([result])
        return result

    def anniversary(self, today: date, start_year=1950) -> dict:
        """Discover exact primary-release dates, never substitute a nearby day.

        Each year is independently cached for 30 days. Cap pages per year at 3
        and report truncation; API failures propagate instead of pretending empty.
        """
        ids, truncated = [], False
        for year in range(start_year,today.year):
            # February 29 exists only in leap years. Skip the other years before trying
            # to construct a date.
            if today.month == 2 and today.day == 29 and not calendar.isleap(year):
                continue
            day = date(year,today.month,today.day).isoformat()
            params = {'primary_release_date.gte':day,'primary_release_date.lte':day,
                      'vote_average.gte':7,'vote_count.gte':200,'sort_by':'vote_average.desc','include_adult':'false'}
            data = self.get('discover/movie',params,ttl=30*86400)
            ids += self.store(data.get('results',[]))
            pages = data.get('total_pages',1)
            truncated |= pages > 3
            for page in range(2,min(pages,3)+1):
                data = self.get('discover/movie',{**params,'page':page},ttl=30*86400)
                ids += self.store(data.get('results',[]))
        return {'ids':ids,'truncated':truncated,'start_year':start_year}

# The film page uses this check before rendering an external TMDB link.
def safe_tmdb_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == 'https' and parsed.hostname == 'www.themoviedb.org'

def on_this_day(catalog: list, today: date, hidden=None, min_score=7, min_votes=200) -> list:
    """Quality-checked past releases on the exact month/day, sorted by score/votes."""
    results = []
    for movie in catalog:
        try:
            release = date.fromisoformat(movie.get('release_date') or '')
        except ValueError:
            continue
        # Test the release month and day, earlier year, metadata source, vote
        # thresholds and the viewer's hidden list together.
        if (release.year < today.year and (release.month,release.day) == (today.month,today.day)
            and movie.get('source') == 'tmdb' and (movie.get('vote_average') or 0) >= min_score
            and (movie.get('vote_count') or 0) >= min_votes and movie['id'] not in (hidden or set())):
            results.append(dict(movie,anniversary=today.year-release.year))
    return sorted(results,key=lambda m:(-m['vote_average'],-m['vote_count'],m['id']))
