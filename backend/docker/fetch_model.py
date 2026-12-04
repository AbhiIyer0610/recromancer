"""Build-time step: download the embedding model, then prove it loads offline."""

import asyncio
import sys

from recromancer.bootstrap import build_embedder
from recromancer.config import Settings

CACHE_KEY = "RECROMANCER_EMBEDDING_CACHE_DIR"
OFFLINE_KEY = "RECROMANCER_EMBEDDING_OFFLINE"


def main(cache_dir: str) -> int:
    for offline in ("false", "true"):
        settings = Settings.from_env({CACHE_KEY: cache_dir, OFFLINE_KEY: offline})
        vectors = asyncio.run(build_embedder(settings).embed(["warm up"]))
        if len(vectors) != 1:
            return 1
    print("embedding model ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
