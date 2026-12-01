"""AI-generated: local configuration, with secrets read only on the server."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Resolve paths from this file so the project can be launched from different folders.
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
# FRAME_DATA_DIR can point to a temporary folder during tests. Normal runs use the
# project's data folder.
DATA = Path(os.getenv('FRAME_DATA_DIR', str(ROOT / 'data')))
DATA.mkdir(parents=True,exist_ok=True)
DB_PATH = DATA / 'cinema.sqlite3'
# The model name and revision together identify which text vectors can be compared.
MODEL_NAME = os.getenv('EMBEDDING_MODEL', 'sentence-transformers/all-MiniLM-L6-v2')
MODEL_REVISION = os.getenv('EMBEDDING_REVISION','1110a243fdf4706b3f48f1d95db1a4f5529b4d41')
MODEL_KEY = MODEL_NAME + '@' + MODEL_REVISION
# The server reads the token for TMDB requests. The region and time zone are defaults
# for different features.
TOKEN = os.getenv('TMDB_READ_ACCESS_TOKEN', '')
REGION = os.getenv('WATCH_REGION', 'US')
TIMEZONE = os.getenv('APP_TIMEZONE', 'Asia/Shanghai')
