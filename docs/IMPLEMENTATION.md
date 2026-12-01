# Implementation notes

AI-generated documentation. Implementation is intentionally a local course-scale app.

## Online model

MovieLens `links.csv` maps movie IDs to TMDB IDs, which are the app catalogue keys. The offline trainer retains movie vectors, movie biases and the global mean. Historical user factors are discarded before persisting the app baseline. New account IDs have their own deterministically initialized vectors.

Each explicit new rating performs one regularized SGD step, using copies of both vectors before updating. Ratings and JSON model state commit in the same SQLite `BEGIN IMMEDIATE` transaction, serializing competing writers. Exact resubmissions are no-ops. On rating edits/deletion, rebuild from baseline and the latest remaining ratings ordered by monotonically increasing event sequence. Removing a rating does not silently remove an independently chosen Watched flag.

The baseline remains immutable during online learning. If bootstrap detects newly imported rated movies without factors, it retrains the baseline and atomically replays all current app ratings into the new live model. All local users share movie factors; their profiles and lists remain separate. The recommendation score mixes the online prediction with a small quality prior. Cold-start ranking uses vote-count-adjusted averages. MovieLens and TMDB scores use different scales and are labeled. Homepage and search include the full catalogue, even when a synopsis is unavailable. Text similarity still requires a synopsis.

Refresh rotates the entire ranked catalogue and then takes a bounded candidate window and caps primary-genre concentration when sufficient alternatives exist. This is a simple diversity heuristic, not a formal ranking guarantee or franchise-aware system. Franchise identification is not yet implemented because offline sample metadata lacks collection IDs.

## Semantic matching

The model is `sentence-transformers/all-MiniLM-L6-v2`, run on CPU. Movie text combines title, genre and an English synopsis. A SHA-256 digest includes the English language marker. Normalized float32 embeddings are stored in SQLite under `(movie_id, model_name)` plus the text digest. A changed synopsis is excluded from similarity results until re-encoded. No TF-IDF results are labeled as embeddings. Dataset coverage is explicitly limited to films with summaries.

The initial online factor model is trained locally. The transformer is a downloaded pretrained model; it is used for inference, not trained from scratch. The downloaded Hugging Face revision is pinned in configuration and included in the embedding cache key. If changing models, update both EMBEDDING_MODEL and EMBEDDING_REVISION.

## History feature

Local date: `APP_TIMEZONE`, default Asia/Shanghai. The predicate requires an earlier year and equal month/day. Primary release dates are used consistently, independently of the region selected for watching. Quality threshold: TMDB vote average ≥7 and vote count ≥200. February 29 only matches real leap-day releases. Missing/invalid dates, sample-only dates, future dates, low scores and low vote counts are excluded. Hidden films are excluded; already watched films may appear as anniversaries worth revisiting.

The live discovery command makes exact date-bound queries per year, from 1950 to last year, with a maximum of three pages/year. It requests adult filtering and caches each response for 30 days. Partial completed years remain persisted after a network failure. The app describes its search scope and any truncation. No token means a transparent empty state, not an invented anniversary.

## API and security boundaries

TMDB requests use a server-side Bearer token, connect/read timeouts, up to three attempts and capped retry delays. Error messages never contain token/headers. Cache TTL is one day by default, 12 hours for providers, 30 days for anniversary queries. Provider links require HTTPS and an exact `www.themoviedb.org` hostname. Reviews are displayed as short plain-text excerpts rather than raw HTML. All film metadata inserted in custom HTML is escaped.

Passwords use PBKDF2-SHA256, 600,000 iterations, random 16-byte salts and constant-time digest comparison. Login applies a database-backed failure cooldown. No public deployment is configured; production deployment would require HTTPS, hardened authentication/session management, secrets management and a separately reviewed access model.

## Validation boundaries

Unit tests cover SGD math, idempotence, replay, transaction rollback, account separation, exclusion/refresh, cosine matching and invalidation, exact date/year/leap-day rules, API caching and URL validation. Streamlit AppTest exercises navigation against a temporary database. Live TMDB integration cannot be end-to-end verified until the owner supplies a token. Mock response tests validate the implemented request/parse behavior and failure handling.

Course metrics are generated outside the UI with a timestamp-separated dataset and prediction-before-update ordering. They are descriptive results from one split, not proof that online learning always improves recommendation quality.
