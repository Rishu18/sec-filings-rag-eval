"""Typed, validated config: base YAML plus optional override files.

Usage:
    uv run python -m secrag.config                      # base only
    uv run python -m secrag.config configs/b_hybrid.yaml  # base + override
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASE_CONFIG_PATH = PROJECT_ROOT / "configs" / "base.yaml"


class _Strict(BaseModel):
    # extra="forbid": an unknown key is an error, so a typo cannot fall back silently.
    # strict=True: "384" (a string) is rejected where an int is expected.
    model_config = ConfigDict(extra="forbid", strict=True)


class Data(_Strict):
    github_repo: str
    github_commit: str
    raw_dir: str
    parsed_dir: str


class Ingest(_Strict):
    parser: Literal["pdfium", "docling"]
    page_index_base: int


class Chunking(_Strict):
    tokenizer: str
    size_tokens: int
    overlap_tokens: int
    page_bounded: bool
    header: bool
    header_token_budget: int


class Embedding(_Strict):
    model: str
    revision: str | None
    max_tokens: int
    query_instruction: str


class Bm25(_Strict):
    enabled: bool
    k1: float
    b: float


class Fusion(_Strict):
    method: Literal["rrf"]
    rrf_k: int


class Reranker(_Strict):
    enabled: bool
    model: str
    revision: str | None
    max_tokens: int


class Retrieval(_Strict):
    scope: Literal["shared", "per_doc"]
    query_token_budget: int
    candidates: int
    top_k: int
    embedding: Embedding
    bm25: Bm25
    fusion: Fusion
    reranker: Reranker


class Generation(_Strict):
    enabled: bool
    context: Literal["retrieved", "oracle"]
    backend: Literal["claude_code", "ollama"]
    model: str
    prompt_file: str


class Judge(_Strict):
    backend: Literal["claude_code", "ollama"]
    model: str
    prompt_files: list[str]
    prompt_sha256: str | None


class Eval(_Strict):
    k_values: list[int]
    bootstrap_resamples: int
    ci_level: float
    cluster_by: str


class Budget(_Strict):
    extra_spend_usd: float


class Config(_Strict):
    name: str
    seed: int
    data: Data
    ingest: Ingest
    chunking: Chunking
    retrieval: Retrieval
    generation: Generation
    judge: Judge
    eval: Eval
    budget: Budget

    @model_validator(mode="after")
    def check_token_and_k_limits(self) -> Config:
        ch = self.chunking
        ret = self.retrieval
        header = ch.header_token_budget if ch.header else 0

        # Embedder: chunk + header + 2 special tokens must fit its limit.
        embed_needed = ch.size_tokens + header + 2
        if embed_needed > ret.embedding.max_tokens:
            raise ValueError(
                f"embedder input needs {embed_needed} tokens "
                f"(chunk {ch.size_tokens} + header {header} + 2), "
                f"limit is {ret.embedding.max_tokens}"
            )

        # Reranker: query + chunk + header + 3 special tokens for a pair.
        rerank_needed = ret.query_token_budget + ch.size_tokens + header + 3
        if rerank_needed > ret.reranker.max_tokens:
            raise ValueError(
                f"reranker input needs {rerank_needed} tokens "
                f"(query {ret.query_token_budget} + chunk {ch.size_tokens} "
                f"+ header {header} + 3), limit is {ret.reranker.max_tokens}"
            )

        # k cannot exceed the candidate pool.
        if ret.top_k > ret.candidates:
            raise ValueError(f"top_k {ret.top_k} exceeds candidates {ret.candidates}")
        too_big = [k for k in self.eval.k_values if k > ret.candidates]
        if too_big:
            raise ValueError(f"k_values {too_big} exceed candidates {ret.candidates}")
        return self


def deep_merge(base: dict, override: dict) -> dict:
    """Merge override into base. Nested dicts merge key by key; other values replace."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(*override_paths: str | Path, base_path: Path = BASE_CONFIG_PATH) -> Config:
    raw = yaml.safe_load(base_path.read_text(encoding="utf-8"))
    for path in override_paths:
        override = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        raw = deep_merge(raw, override)
    return Config.model_validate(raw)


def config_hash(cfg: Config) -> str:
    """SHA-256 of the resolved config, serialised with sorted keys so it is stable."""
    canonical = json.dumps(cfg.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    cfg = load_config(*args)
    print(f"{cfg.name} {config_hash(cfg)}")


if __name__ == "__main__":
    main()
