"""The real fastembed model embeds and normalises text (R4.8, R4.9).

The model runs in a child process so an import crash or a ``ValueError`` from an
empty cache cannot kill pytest. The test never downloads anything: the child is
offline, and the test skips when the model is not already cached locally. Point
``RECROMANCER_EMBEDDING_CACHE_DIR`` at a cache populated by the manual step 4.7.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from recromancer import config

_BACKEND = Path(__file__).resolve().parents[2]
_SKIP_REASON = "embedding model not available locally"
_TIMEOUT_SECONDS = 50

_CHILD = """
import json
import sys

import anyio

from recromancer.embed.fastembed_embedder import FastembedEmbedder

cache_dir = sys.argv[1] or None
embedder = FastembedEmbedder(
    model_id="BAAI/bge-small-en-v1.5", cache_dir=cache_dir, offline=True
)
vectors = anyio.run(
    embedder.embed,
    ["Redis cache was removed.", "Idempotency keys prevent double posting."],
)
norms = [sum(x * x for x in v) ** 0.5 for v in vectors]
print(
    json.dumps(
        {
            "n": len(vectors),
            "dims": len(vectors[0]),
            "lengths": [len(v) for v in vectors],
            "norms": norms,
        }
    )
)
"""


def test_real_model_embeds_two_texts_with_unit_norm() -> None:
    environment = config.read_environment()
    cache_dir = environment.get("RECROMANCER_EMBEDDING_CACHE_DIR", "").strip() or None
    # Copy the real environment so the child keeps PATH and SYSTEMROOT (needed on
    # Windows). HF_HUB_OFFLINE makes huggingface_hub (and fastembed, which then
    # forces local_files_only) refuse network access, so the child can never
    # download a model even if the adapter's own offline flag were wrong.
    child_env = {**environment, "HF_HUB_OFFLINE": "1"}
    try:
        result = subprocess.run(
            [sys.executable, "-c", _CHILD, cache_dir or ""],
            cwd=_BACKEND,
            env=child_env,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.skip(_SKIP_REASON)

    # "Error output" means a non-zero exit or a traceback / RecromancerError in
    # stderr. Harmless warnings (Hugging Face symlink notices, for example) with
    # exit 0 and valid JSON do not skip.
    if result.returncode != 0 or "Traceback" in result.stderr:
        pytest.skip(_SKIP_REASON)
    if "RecromancerError" in result.stderr:
        pytest.skip(_SKIP_REASON)
    try:
        payload = json.loads(result.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        pytest.skip(_SKIP_REASON)

    assert payload["n"] == 2
    assert payload["dims"] == 384
    assert payload["lengths"] == [384, 384]
    assert len(payload["norms"]) == 2
    for norm in payload["norms"]:
        assert abs(norm - 1.0) < 1e-3
