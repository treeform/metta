from __future__ import annotations

import json

import numpy as np
from pr_similarity.server import API_KEY_ENV, CACHE_ENV, build_context

from metta.tools.pr_similarity import resolve_cache_paths


def test_build_context_allows_empty_cache_to_preserve_mcp_startup(monkeypatch, tmp_path) -> None:
    cache_path = tmp_path / "pr_embeddings"
    meta_path, vectors_path = resolve_cache_paths(cache_path)
    meta_path.write_text(
        json.dumps(
            {
                "model": "gemini-embedding-001",
                "task_type": "semantic_similarity",
                "entries": [],
            },
        ),
        encoding="utf-8",
    )
    np.savez(
        vectors_path,
        pr_numbers=np.array([], dtype=np.int64),
        vectors=np.empty((0, 0), dtype=np.float32),
    )
    monkeypatch.setenv(CACHE_ENV, str(cache_path))
    monkeypatch.delenv(API_KEY_ENV, raising=False)

    context = build_context()

    assert context.cache_path == cache_path.resolve()
    assert context.api_key is None
