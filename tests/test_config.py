import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from secrag.config import BASE_CONFIG_PATH, config_hash, deep_merge, load_config

CONFIGS = BASE_CONFIG_PATH.parent


def _write_override(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "override.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_base_loads_and_hash_is_sha256():
    cfg = load_config()
    assert cfg.name == "base"
    assert re.fullmatch(r"[0-9a-f]{64}", config_hash(cfg))


def test_hash_is_stable_across_loads():
    assert config_hash(load_config()) == config_hash(load_config())


def test_override_changes_only_its_key(tmp_path):
    # b_hybrid turns BM25 on; k1 and b must survive the deep merge.
    cfg = load_config(CONFIGS / "b_hybrid.yaml")
    assert cfg.retrieval.bm25.enabled is True
    assert cfg.retrieval.bm25.k1 == 1.2
    assert cfg.retrieval.bm25.b == 0.75
    assert config_hash(cfg) != config_hash(load_config())


def test_deep_merge_keeps_sibling_keys():
    base = {"a": {"x": 1, "y": 2}, "b": 3}
    assert deep_merge(base, {"a": {"y": 9}}) == {"a": {"x": 1, "y": 9}, "b": 3}
    assert base == {"a": {"x": 1, "y": 2}, "b": 3}  # input not mutated


def test_misspelt_key_fails(tmp_path):
    # "overlap_token" instead of "overlap_tokens"
    override = _write_override(tmp_path, {"chunking": {"overlap_token": 64}})
    with pytest.raises(ValidationError, match="overlap_token"):
        load_config(override)


def test_string_where_int_expected_fails(tmp_path):
    override = _write_override(tmp_path, {"chunking": {"size_tokens": "384"}})
    with pytest.raises(ValidationError):
        load_config(override)


def test_768_token_chunk_fails(tmp_path):
    override = _write_override(tmp_path, {"chunking": {"size_tokens": 768}})
    with pytest.raises(ValueError, match="embedder input needs"):
        load_config(override)


def test_reranker_limit_is_checked(tmp_path):
    # 384 chunk fits the embedder but 500 + 384 + 24 + 3 does not fit the reranker.
    override = _write_override(tmp_path, {"retrieval": {"query_token_budget": 500}})
    with pytest.raises(ValueError, match="reranker input needs"):
        load_config(override)


def test_top_k_above_candidates_fails(tmp_path):
    override = _write_override(tmp_path, {"retrieval": {"top_k": 51}})
    with pytest.raises(ValueError, match="top_k"):
        load_config(override)


def test_k_value_above_candidates_fails(tmp_path):
    override = _write_override(tmp_path, {"eval": {"k_values": [1, 3, 60]}})
    with pytest.raises(ValueError, match="k_values"):
        load_config(override)
