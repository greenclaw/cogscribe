"""Service-less bge-m3 embedder: onnxruntime on the locally-cached ONNX export.

Decision #1: local ONNX bge-m3, no service, no torch. The ONNX graph already bakes in CLS pooling
(output `sentence_embedding`), so we only tokenize → run → L2-normalize. Model is resolved from the
HF cache without going online; only `cogscribe setup` (download() below) ever fetches it.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

# Both libraries report to their vendor unless told not to, and read these when they are imported: onnxruntime sends
# usage events to Microsoft and keeps a device id, huggingface_hub adds facts about this machine to a download. So every
# import of either goes through this module, or comes after it. A value the user set wins; an empty one is no choice.
for _var in ("ORT_DISABLE_TELEMETRY", "HF_HUB_DISABLE_TELEMETRY"):
    if not os.environ.get(_var, "").strip():
        os.environ[_var] = "1"


@dataclass(frozen=True)
class Model:
    """One known embedder. files: (name in the repo, bytes, sha256), the graph first and the tokenizer last."""

    name: str
    repo: str
    revision: str | None  # None: the repo's main
    files: tuple[tuple[str, int, str | None], ...]
    reject_floor: float  # rejections.surface: fitted on this model's cosines
    batch: int  # texts per run; 1 where a vector depends on what else is in the batch

    @property
    def key(self) -> str:
        """The model's identity in a vector's reuse key. onnx/model.onnx adds nothing to the repo, so stores indexed
        before the file was part of the key keep their vectors."""
        graph = self.files[0][0]
        return self.repo if graph == "onnx/model.onnx" else f"{self.repo}/{graph}"

    @property
    def size(self) -> str:
        return f"{sum(b for _, b, _ in self.files) / 1e9:.1f} GB"


# The embedders, named here only: setup, the store's reuse key and staleness check, the reject floor and ci.yml's cache
# key all come from this block. fp32 is used wherever it is already cached (existing stores keep their vectors); a new
# install gets int8: the same recall on the benches at a quarter of the download (EMB-1, 2026-12-20).
FP32 = Model("fp32", "BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181", (
    ("onnx/model.onnx", 724_923, "f84251230831afb359ab26d9fd37d5936d4d9bb5d1d5410e66442f630f24435b"),
    ("onnx/model.onnx_data", 2_266_820_608, "1eebfb28493f67bba03ce0ef64bfdc7fc5a3bd9d7493f818bb1d78cd798416b4"),
    ("tokenizer.json", 17_098_108, "21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08"),
), reject_floor=0.525, batch=32)  # batch: a few-hundred-note index must not build one giant padded batch (OOM)
INT8 = Model("int8", "Xenova/bge-m3", "4de13258303883538bd53b696b452bf8099f0858", (
    ("onnx/sentence_transformers_int8.onnx", 568_599_071,
     "e5b42096865cef734247dd8c7a44e35d305b70ba0c3736758065e1cad50f6453"),
    ("tokenizer.json", 17_082_821, "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790"),
), reject_floor=0.540, batch=1)
MODELS = (FP32, INT8)  # in order of preference; the last one is what setup downloads when none is cached

_MAX_LEN = 512  # description + body-head fit easily; keeps CPU inference fast


class ModelMissing(FileNotFoundError):
    """The embedder's files are not (all) in the local HF cache."""


def _cached(m: Model) -> list[str] | None:
    """The local paths of m's files, or None unless all are cached. Never online, whatever the opt-out
    above holds: with it off, hf_hub_download(local_files_only=True) fetches the hub's list of agent names once a day."""
    from huggingface_hub import try_to_load_from_cache

    # int8 only at its pinned revision; fp32 (and COGSCRIBE_EMBED_REPO) first at main, as installs cached it before the pin
    for rev in (m.revision,) if m.name == "int8" else (None, m.revision) if m.revision else (None,):
        paths = [try_to_load_from_cache(m.repo, f, revision=rev) for f, _, _ in m.files]
        if all(isinstance(p, str) for p in paths):  # else None, or the hub's "known not to exist" marker
            return paths
    return None


_chosen: dict[str, Model] = {}  # per COGSCRIBE_EMBED_REPO value: once found, one process never changes its model


def active() -> Model:
    """The model in use: COGSCRIBE_EMBED_REPO (a repo with fp32's file names) when set, else the first of MODELS that is
    complete in the local cache, else the one setup would download."""
    repo = os.environ.get("COGSCRIBE_EMBED_REPO", "")  # read at use, not frozen at import
    if repo and repo != FP32.repo:
        return replace(FP32, name=repo, repo=repo, revision=None, files=tuple((f, b, None) for f, b, _ in FP32.files))
    if repo:
        return FP32
    if repo not in _chosen:
        found = next((m for m in MODELS if _cached(m)), None)
        if found is None:
            return MODELS[-1]
        _chosen[repo] = found
    return _chosen[repo]


def model_key() -> str:
    return active().key


def _resolve() -> tuple[str, str]:
    """Return (onnx_path, tokenizer_path) of the active model from the local HF cache, or raise ModelMissing."""
    m = active()
    paths = _cached(m)
    if paths is None:
        raise ModelMissing(f"the embedding model {m.repo} is not in the local Hugging Face cache - run: cogscribe setup")
    return paths[0], paths[-1]


def download(m: Model | None = None) -> None:
    """Fetch the missing files of m (default: the active model) into the HF cache. `cogscribe setup` is the only command
    that calls this: nothing else downloads.

    huggingface_hub 2.x deletes an unfinished file and starts it over (2026-12-20: 704 MB thrown away), so each blob is
    fetched here into <etag>.cogscribe-part, which the next run continues; hf_hub_download then finds the blob in place and
    only links it into the snapshot."""
    from huggingface_hub import (
        constants,
        get_hf_file_metadata,
        hf_hub_download,
        hf_hub_url,
    )
    from huggingface_hub.file_download import repo_folder_name

    m = m or active()
    blobs = Path(constants.HF_HUB_CACHE) / repo_folder_name(repo_id=m.repo, repo_type="model") / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    for f, _, sha in m.files:
        url = hf_hub_url(m.repo, f, revision=m.revision)
        meta = get_hf_file_metadata(url)
        if sha and meta.etag != sha:
            raise RuntimeError(f"{m.repo} serves another {f} than the one Cogscribe was tested with")
        if not (blobs / meta.etag).exists():
            _fetch(url, blobs / meta.etag, meta.size, f)
        hf_hub_download(m.repo, f, revision=m.revision)


def _fetch(url: str, blob: Path, size: int, name: str) -> None:
    import fcntl

    from huggingface_hub.file_download import http_get
    from huggingface_hub.utils import build_hf_headers

    part = blob.with_name(blob.name + ".cogscribe-part")
    with open(part, "a+b") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"another cogscribe setup is downloading {name}; wait for it to finish") from None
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
        self._batch = active().batch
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
        for i in range(0, len(texts), self._batch):
            encs = self._enc.encode_batch(texts[i:i + self._batch])
            ids = np.array([e.ids for e in encs], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
            rows.append(self._sess.run(["sentence_embedding"], {"input_ids": ids, "attention_mask": mask})[0])
        out = np.concatenate(rows, axis=0)
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return (out / np.clip(norms, 1e-12, None)).astype(np.float32)
