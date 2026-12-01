# FRAME: A Multi-User Online Movie Recommender

## Project Description

FRAME is a movie recommendation app built with Streamlit, SQLite, and machine learning. Users can create an account, search for films, and rate what they have watched.

The homepage learns from user ratings to suggest films that match each viewer's taste. On a film's details page, viewers can also discover similar films based on their descriptions.

## Features

- Create an account, sign in, and sign out.
- Search for films and filter them by genre and release year.
- Rate films and keep separate lists for films you want to watch, have watched, or are not interested in.
- Get personalized recommendations based on your ratings.
- Find similar films using text embeddings.
- View posters, synopses, and information about where to watch a film.
- Discover films released on this date in previous years with *On This Day*.
- Keep each user's ratings and lists in a separate profile.

## Setup

Run the following commands from the project directory.

### 1. Create and activate the Conda environment

```bash
conda env create -f environment.yml
conda activate p4ml
```

### 2. Initialize the data

```bash
python -m scripts.bootstrap
```

### 3. Start the app

```bash
python -m streamlit run app.py
```

Open `http://127.0.0.1:8501` in your browser.

### 4. Run the tests

```bash
python -m pytest -q
```

## Project Team Information

- Team members: Qingyi and Yuxiang
- Course: Programming for Machine Learning
- Project number: 1
- Project name: Movie Recommender
- Repository URL: https://github.com/2457493000-prog/frame-movie-recommender

## File Overview and Team Responsibilities

### Qingyi — Personalized Recommendations

Qingyi handled account registration, sign-in, and user profiles. This work also covered submitting and editing ratings, generating personalized homepage recommendations, and managing the Want to Watch, Watched, and Not Interested lists.

- `cinema/auth.py` handles account registration and sign-in.
- `cinema/recommender.py` processes ratings and generates recommendations.
- `cinema/db.py` contains the database operations for users, ratings, and film lists.
- `app.py` contains the corresponding account workflows and recommendation views.
- Related tests cover the recommendation algorithm.

### Yuxiang — Film Discovery

Yuxiang handled film search and filtering, the details page, and similar-film recommendations. This work also covered TMDB metadata, viewing providers, posters, and the *On This Day* feature.

- `cinema/embeddings.py` supports similar-film recommendations.
- `cinema/tmdb.py` retrieves film metadata and viewing providers from TMDB.
- `cinema/title_search.py` handles title matching.
- `cinema/spotlight.py` selects films for the homepage carousel.
- `app.py` contains the corresponding search, details, and discovery views.
- Related tests cover search, embeddings, and the API integration.

### Shared Responsibilities

Both members worked on debugging and testing the app, writing the README, and configuring the project environment. They also reviewed the code, checked the sections they were responsible for, and prepared to explain their work during the final demonstration.

## AI Acknowledgement

OpenAI Codex generated or helped write portions of the code. Both team members read, debugged, tested, and adapted the relevant code to meet the project's requirements.

- Qingyi used Codex to understand user authentication, rating updates, and personalized recommendations.
- Yuxiang used Codex to understand film search, the TMDB API, text embeddings, and similar-film recommendations.

## AI-Generated and AI-Assisted Code

Codex generated or helped revise functions and code sections in the following files and directories.

- `app.py` — page layout, user interactions, homepage recommendations, and film details.
- `cinema/auth.py` — password hashing, registration, and sign-in.
- `cinema/db.py` — database schema and database operations.
- `cinema/recommender.py` — rating predictions, model updates after a rating, and replaying ratings to rebuild the model.
- `cinema/embeddings.py` — generating and caching text embeddings and computing similarity.
- `cinema/tmdb.py` — TMDB requests, saving film metadata, and looking up releases by date.
- `cinema/title_search.py` — searching and filtering by film title.
- `scripts/` — data initialization, synchronization, and model evaluation.
- `tests/` — portions of the functional tests.

The team reviewed the AI-generated code and takes responsibility for running, modifying, and explaining the final implementation.
