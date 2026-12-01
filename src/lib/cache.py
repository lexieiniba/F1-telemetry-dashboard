import gzip
import json
import os

from src.lib.settings import BASE_DIR, CACHE_DIR, setup_cache

# data/ contains prebuilt race data committed to git.
# cache/ contains runtime-generated data.
DATA_DIR = BASE_DIR / "data"


def _candidates(folder, name: str):
    # Support compressed files and older uncompressed JSON files.
    return (
        folder / f"{name}.json.gz",
        folder / f"{name}.json"
    )


def load_json(name: str):
    # Check runtime cache first, then bundled data.
    for folder in (CACHE_DIR, DATA_DIR):
        for path in _candidates(folder, name):
            try:
                if path.suffix == ".gz":
                    with gzip.open(path, "rt", encoding="utf-8") as f:
                        return json.load(f)

                with open(path, encoding="utf-8") as f:
                    return json.load(f)

            except (
                FileNotFoundError,
                json.JSONDecodeError,
                EOFError,
                gzip.BadGzipFile
            ):
                continue

    return None


def save_json(name: str, data) -> None:
    setup_cache()

    path = CACHE_DIR / f"{name}.json.gz"
    tmp_path = path.with_name(path.name + ".tmp")

    with gzip.open(tmp_path, "wt", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))

    os.replace(tmp_path, path)