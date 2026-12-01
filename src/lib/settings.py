import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]

# Vercel's application filesystem is read-only.
# Use /tmp for runtime cache files when deployed.
if os.getenv("VERCEL"):
    CACHE_DIR = Path("/tmp/cache")
else:
    CACHE_DIR = BASE_DIR / "cache"


def setup_cache():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)