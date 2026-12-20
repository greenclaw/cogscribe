"""Service-less bge-m3 embedder: onnxruntime on the locally-cached ONNX export.

Decision #1: local ONNX bge-m3, no service, no torch. The ONNX graph already bakes in CLS pooling
(output `sentence_embedding`), so we only tokenize → run → L2-normalize. Model is resolved from the
HF cache with `local_files_only`; only `engram setup` (download() below) ever fetches it.
"""
from __future__ import annotations

import os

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


def _files(local_files_only: bool) -> tuple[str, str]:
    from huggingface_hub import hf_hub_download

    paths = [hf_hub_download(model_repo(), f, local_files_only=local_files_only) for f in MODEL_FILES]
    return paths[0], paths[-1]


def _resolve() -> tuple[str, str]:
    """Return (onnx_path, tokenizer_path) from the local HF cache, or raise ModelMissing."""
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        return _files(local_files_only=True)
    except LocalEntryNotFoundError as e:
        raise ModelMissing(f"the embedding model {model_repo()} is not in the local Hugging Face cache - "
                           "run: engram setup") from e


def download() -> None:
    """Fetch the missing model files into the HF cache. `engram setup` is the only caller: nothing else downloads."""
    from huggingface_hub import constants

    # Plain HTTP: it keeps <etag>.incomplete and resumes from it. The default xet transfer keeps nothing of an
    # interrupted file (2026-12-20: 704 MB thrown away, the 2.3 GB file started over).
    constants.HF_HUB_DISABLE_XET = True
    _files(local_files_only=False)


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
