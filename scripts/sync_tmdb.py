"""AI-generated: opt-in, bounded TMDB catalogue enrichment, outside app page loads."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
from cinema.config import TIMEZONE, TOKEN
from cinema.db import init_db, movies
from cinema.tmdb import TMDB, TMDBError

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit',type=int,default=100)
    parser.add_argument('--today',action='store_true')
    parser.add_argument('--embeddings',action='store_true')
    args = parser.parse_args()
    # This command fetches live metadata, so it checks for the API token before
    # starting the job.
    if not TOKEN:
        raise SystemExit('Set TMDB_READ_ACCESS_TOKEN in .env first. No token is required for local mode.')
    init_db()
    api = TMDB()
    try:
        # The date mode searches for anniversaries. Otherwise, fetch details for the
        # first films in the local catalogue up to the requested limit.
        if args.today:
            print(api.anniversary(datetime.now(ZoneInfo(TIMEZONE)).date()))
        else:
            for i,m in enumerate(movies()[:max(0,args.limit)],1):
                api.detail(m['id'])
                print(f'{i}: {m["title"]}',flush=True)
        # When a description changes, its old vector no longer represents the current
        # text. Recompute the affected vectors if requested.
        if args.embeddings:
            from cinema.embeddings import prepare
            print('Updated vectors:',prepare(movies()))
    except TMDBError as exc:
        raise SystemExit(str(exc))

if __name__ == '__main__':
    main()
