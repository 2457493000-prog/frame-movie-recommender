# Local validation

## macOS — 2026-11-30

- Apple Silicon, macOS 27.2.1, Python 3.12.14. The test suite passed all 19 tests. The project launcher ran from outside the project directory, requested the default browser at `http://127.0.0.1:8501`, returned HTTP 200 and passed the Streamlit health check.
- Offline CPU inference produced 384-dimensional MiniLM embeddings. The catalogue snapshot held 9,917 titles and 1,165 embeddings matching the active model and current film text.
- Live TMDB requests succeeded for film details, providers and reviews. The chronological experiment reproduced the metrics below.

## Windows compatibility — 2026-11-30

- The Windows launcher uses the project environment and changes to the directory containing the batch file. Windows paths use quoted arguments for spaces and non-ASCII directory names.
- The dependency resolver found binary distributions for the complete project dependency set on Windows x64 for CPython 3.11 and 3.12. The Windows GUI and batch launcher were not executed on a Windows host during this check.

## Catalogue expansion — 2026-11-25

- Expanded catalogue from 1,504 to 9,733 films using the already downloaded MovieLens files; 9,715 rated movie factors prepared. Replayed existing app ratings into the expanded model.
- SQLite backup saved in `data/backups/` before migration. Compared all rows of users, ratings and lists against that backup: unchanged.
- Homepage now shows 20 recommendations from the full catalogue; refresh can reach beyond the former top-50 pool. Explore defaults to all films, including unknown release years when the year range is unrestricted.
- 17 regression tests pass, including no-synopsis/unknown-year discovery and deeper refresh coverage. Live Streamlit agent API returned ready for home and Explore, each displaying 20 film buttons and a 9,733-film catalogue. The synopsis-only filter defaults to false.
- Metadata and semantic matching coverage remain limited: 32 synopses/embeddings and 30 posters. Full metadata requires subsequent TMDB enrichment. Historical validation below describes the original build.

## Original validation — 2026-11-16

AI-generated verification record. No production user accounts were created by tests.

- Original test environment used Windows and Python 3.11.
- `python -m pytest -q`: **15 passed**. Includes registration dialog, authenticated rating/save/watchlist/logout flow, isolated SQLite storage, SGD math, rating replay/idempotence, foreign-key rollback, refresh/exclusion, cosine cache invalidation, anniversary/leap-day logic, TMDB retry/timeout/authentication failures, cache reuse and viewing-link validation.
- `python -m pip check`: no broken requirements.
- Local HTTP root returned 200; Streamlit successfully rendered the homepage and film detail page in the browser.
- Catalogue: **1,504 films**. Current pinned text-model revision: **32 cached embeddings** from the original sample synopses. **30 locally cached posters**; remaining entries use original graphic placeholders.
- Actual nearest neighbors for Inception: Interstellar, The Matrix, Arrival, Memento, The Prestige. Source movie excluded. This is a qualitative inspection, not a labeled similarity benchmark.
- Browser visual inspection at default desktop viewport and 390×844 mobile viewport. Mobile film cards form two columns. A calendar digit-wrapping issue was corrected during inspection.
- The historical-date section was verified in its honest no-token state; exact matching, quality thresholds, past-year exclusion and leap days were tested with isolated fixtures. Real authenticated TMDB search/provider/review requests remain unverified until the owner supplies a token.

## Independent classroom experiment

`python -m scripts.evaluate` completed on MovieLens latest-small. Global chronological split: 80,658 training ratings and 20,165 test ratings; ties remain together. Ten baseline epochs, seed 42. Test predictions precede online updates.

- Frozen model: MAE **0.788542**, RMSE **1.020618**.
- Online model: MAE **0.613454**, RMSE **0.815946**.

Full protocol, dataset SHA-256 and values are in `data/evaluation.json`. These are results for one dataset/time split, not a guarantee for real users or new films. The experiment is not displayed as a feature inside the app.
