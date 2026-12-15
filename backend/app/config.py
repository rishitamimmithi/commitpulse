"""Settings read from environment variables (see backend/.env.example)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Project root = the folder that holds backend/, frontend/, ml/, data/
ROOT_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = Path(os.getenv("COMMITPULSE_DATA_DIR", ROOT_DIR / "data"))
REPO_CACHE_DIR = DATA_DIR / "repos"      # bare git clones
RESULT_CACHE_DIR = DATA_DIR / "cache"    # analysis results as JSON
MODEL_DIR = Path(os.getenv("COMMITPULSE_MODEL_DIR", ROOT_DIR / "ml" / "models"))

DEFAULT_MAX_COMMITS = int(os.getenv("DEFAULT_MAX_COMMITS", "500"))
HARD_MAX_COMMITS = int(os.getenv("HARD_MAX_COMMITS", "3000"))
CLONE_TIMEOUT_S = int(os.getenv("CLONE_TIMEOUT_S", "240"))

# Comma-separated list, e.g. "http://localhost:3000,https://commitpulse.vercel.app"
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or None
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

for d in (REPO_CACHE_DIR, RESULT_CACHE_DIR):
    d.mkdir(parents=True, exist_ok=True)
