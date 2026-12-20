"""Service-less bge-m3 embedder: onnxruntime on the locally-cached ONNX export.

Decision #1: local ONNX bge-m3, no service, no torch. The ONNX graph already bakes in CLS pooling
(output `sentence_embedding`), so we only tokenize → run → L2-normalize. Model is resolved from the
HF cache without going online; only `engram setup` (download() below) ever fetches it.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np

# The embedder, named here only: setup downloads MODEL_FILES, the store's reuse key and staleness check use model_key(),
# ci.yml keys its cache on this file.
MODEL_REPO = "BAAI/bge-m3"
MODEL_FILES = ("onnx/model.onnx", "onnx/model.onnx_data", "tokenizer.json")  # graph first, tokenizer last
MODEL_SIZE = "2.3 GB"

_MAX_LEN = 512  # description + body-head fit easily; keeps CPU inference fast
_BATCH = 32  # chunk encode() so a few-hundred-note index doesn't build one giant padded batch (OOM)


class ModelMissing(FileNotFoundError):
    """The embedder's files are not (all) in the local HF cache."""


def model_repo() -> str:
    return os.environ.get("ENGRAM_EMBED_REPO", MODEL_REPO)  # read at use, not frozen at import


def model_key() -> str:
    """The model's identity in a vector's reuse key: the repo plus the model file. onnx/model.onnx adds nothing, so
    stores indexed before the file was part of the key keep their vectors."""
    return model_repo() if MODEL_FILES[0] == "onnx/model.onnx" else f"{model_repo()}/{MODEL_FILES[0]}"


def _resolve() -> tuple[str, str]:
    """Return (onnx_path, tokenizer_path) from the local HF cache, or raise ModelMissing. Never online: unlike this
    lookup, hf_hub_download(local_files_only=True) still fetches the hub's list of agent names once a day."""
    from huggingface_hub import try_to_load_from_cache

    paths = [try_to_load_from_cache(model_repo(), f) for f in MODEL_FILES]
    if not all(isinstance(p, str) for p in paths):  # None, or the hub's "known not to exist" marker
        raise ModelMissing(f"the embedding model {model_repo()} is not in the local Hugging Face cache - "
                           "run: engram setup")
    return paths[0], paths[-1]


def download() -> None:
    """Fetch the missing model files into the HF cache. `engram setup` is the only caller: nothing else downloads.

    huggingface_hub 2.x deletes an unfinished file and starts it over (2026-12-20: 704 MB thrown away), so each blob is
    fetched here into <etag>.engram-part, which the next run continues; hf_hub_download then finds the blob in place and
    only links it into the snapshot."""
    from huggingface_hub import (
        constants,
        get_hf_file_metadata,
        hf_hub_download,
        hf_hub_url,
    )
    from huggingface_hub.file_download import repo_folder_name

    repo = model_repo()
    blobs = Path(constants.HF_HUB_CACHE) / repo_folder_name(repo_id=repo, repo_type="model") / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    for f in MODEL_FILES:
        url = hf_hub_url(repo, f)
        meta = get_hf_file_metadata(url)
        if not (blobs / meta.etag).exists():
            _fetch(url, blobs / meta.etag, meta.size, f)
        hf_hub_download(repo, f)


def _fetch(url: str, blob: Path, size: int, name: str) -> None:
    import fcntl

    from huggingface_hub.file_download import http_get
    from huggingface_hub.utils import build_hf_headers

    part = blob.with_name(blob.name + ".engram-part")
    with open(part, "a+b") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"another engram setup is downloading {name}; wait for it to finish") from None
        have = fh.seek(0, os.SEEK_END)
        if have > size:
            fh.truncate(have := 0)
        http_get(url, fh, resume_size=have, headers=build_hf_headers(), expected_size=size, displayed_filename=name)
        fh.seek(0)
        # an LFS file's etag is its sha256 (64 hex chars); a plain git blob's is not: only its size is checked
        if len(blob.name) == 64 and hashlib.file_digest(fh, "sha256").hexdigest() != blob.name:
            part.unlink()
            raise RuntimeError(f"{name} arrived damaged (its sha256 does not match) and was removed")
        os.replace(part, blob)


def model_available() -> bool:
    try:
        _resolve()
        return True
    except Exception:
        return False


class Embedder:
    """Loaded once per process (heavy). `Embedder()` returns the shared instance."""

    _instance: Embedder | None = None

    def __new__(cls) -> Embedder:
        if cls._instance is None:
            inst = super().__new__(cls)
            inst._load()
            cls._instance = inst
        return cls._instance

    def _load(self) -> None:
        import onnxruntime as ort
        from tokenizers import Padding, Tokenizer, Truncation

        onnx_path, tok_path = _resolve()
        tok = Tokenizer.from_file(tok_path)
        # tokenizers 1.x: settings live on the editable Tokenizer, encoding on the compiled one.
        # Padding() defaults (right, pad_id 0, mask 0) = 0.x enable_padding(); vectors pinned by test_embed_golden.
        tok.truncation = Truncation(max_length=_MAX_LEN)
        tok.padding = Padding()
        self._enc = tok.compile()
        self._sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])

    def encode(self, texts) -> np.ndarray:
        texts = list(texts)
        if not texts:
            return np.zeros((0, 1024), dtype=np.float32)
        rows = []
        for i in range(0, len(texts), _BATCH):  # chunk: cap padded-batch activations, not one huge matmul
            encs = self._enc.encode_batch(texts[i:i + _BATCH])
            ids = np.array([e.ids for e in encs], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
            rows.append(self._sess.run(["sentence_embedding"], {"input_ids": ids, "attention_mask": mask})[0])
        out = np.concatenate(rows, axis=0)
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return (out / np.clip(norms, 1e-12, None)).astype(np.float32)
