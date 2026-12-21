"""UserPromptSubmit hook: semantic recall over the prompt, never blocking it."""
import io
import json

import pytest

from cogscribe import embed
from cogscribe.cli import main
from cogscribe.embed import model_available
from cogscribe.state import state_dir
from cogscribe.store import build_index


def _run(monkeypatch, capsys, payload, mem_dir, k=3):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload) if isinstance(payload, dict) else payload))
    rc = main(["hook", "--dir", str(mem_dir), "-k", str(k)])
    return rc, capsys.readouterr().out


def test_short_prompt_is_skipped(tmp_path, monkeypatch, capsys):
    rc, out = _run(monkeypatch, capsys, {"prompt": "hi"}, tmp_path / "m")
    assert rc == 0 and out == ""


def test_slash_command_is_skipped(tmp_path, monkeypatch, capsys):
    rc, out = _run(monkeypatch, capsys, {"prompt": "/retro please summarize the session"}, tmp_path / "m")
    assert rc == 0 and out == ""


def test_invalid_stdin_never_blocks(tmp_path, monkeypatch, capsys):
    rc, out = _run(monkeypatch, capsys, "not json{", tmp_path / "m")
    assert rc == 0 and out.startswith("cogscribe: semantic recall is OFF - JSONDecodeError: ") and out.count("\n") == 1


def test_missing_store_never_blocks(tmp_path, monkeypatch, capsys):
    rc, out = _run(monkeypatch, capsys, {"prompt": "where do we deploy the application to?"}, tmp_path / "nope")
    assert rc == 0 and out == ""


@pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")
def test_relevant_prompt_surfaces_note(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "m"
    mem.mkdir()
    (mem / "hosting.md").write_text(
        "---\nname: hosting\ndescription: Production runs on Coolify on Hetzner, not Vercel.\ntype: project\n---\nb\n"
    )
    build_index(mem)
    rc, out = _run(monkeypatch, capsys, {"prompt": "how is the app deployed to production?"}, mem)
    assert rc == 0
    assert "hosting" in out and "Coolify" in out


@pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")
def test_irrelevant_prompt_stays_silent(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "m"
    mem.mkdir()
    (mem / "hosting.md").write_text(
        "---\nname: hosting\ndescription: Production runs on Coolify on Hetzner.\ntype: project\n---\nb\n"
    )
    build_index(mem)
    rc, out = _run(monkeypatch, capsys, {"prompt": "what is the capital city of France called?"}, mem)
    assert rc == 0 and out == ""  # abstention floor keeps noise out of context


def _note_store(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    (mem / "hosting.md").write_text(
        "---\nname: hosting\ndescription: Production runs on Coolify on Hetzner, not Vercel.\ntype: project\n---\nb\n"
    )
    return mem


def test_tokenizer_load_failure_is_one_visible_line(tmp_path, monkeypatch, capsys):
    import tokenizers

    def boom(path):
        raise AttributeError("'Tokenizer' object has no attribute 'enable_truncation'")

    monkeypatch.setattr(embed.Embedder, "_instance", None)  # force a fresh load in this process
    monkeypatch.setattr(embed, "_resolve", lambda: ("model.onnx", "tokenizer.json"))  # no model needed
    monkeypatch.setattr(tokenizers.Tokenizer, "from_file", boom)
    rc, out = _run(monkeypatch, capsys, {"prompt": "how is the app deployed to production?"}, _note_store(tmp_path))
    assert rc == 0
    assert out == "cogscribe: semantic recall is OFF - AttributeError: 'Tokenizer' object has no attribute 'enable_truncation'\n"


@pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")
def test_rejections_failure_keeps_hits_and_adds_one_line(tmp_path, monkeypatch, capsys):
    from cogscribe import rejections

    def boom(found):
        raise RuntimeError("injected\nsecond line")

    mem = _note_store(tmp_path)
    build_index(mem)
    monkeypatch.setattr(rejections, "surface", boom)
    rc, out = _run(monkeypatch, capsys, {"prompt": "how is the app deployed to production?"}, mem)
    lines = out.splitlines()
    assert rc == 0 and "hosting" in out and "Coolify" in out
    assert [ln for ln in lines if "is OFF" in ln] == ["cogscribe: rejection recall is OFF - RuntimeError: injected second line"]
    assert lines[-1].startswith("cogscribe: rejection recall is OFF")


def test_rejections_failure_without_hits_prints_only_the_off_line(tmp_path, monkeypatch, capsys):
    from cogscribe import rejections, store

    def boom(found):
        raise RuntimeError("injected")

    mem = tmp_path / "m"
    mem.mkdir()
    monkeypatch.setattr(store, "recall", lambda *a, **k: [])  # an off-topic prompt: no hits
    monkeypatch.setattr(rejections, "surface", boom)
    rc, out = _run(monkeypatch, capsys, {"prompt": "what is the capital city of France called?"}, mem)
    assert rc == 0 and out == "cogscribe: rejection recall is OFF - RuntimeError: injected\n"


def test_rust_panic_is_one_visible_line(tmp_path, monkeypatch, capsys):
    import tokenizers

    class PanicException(BaseException):  # pyo3_runtime.PanicException derives from BaseException
        pass

    def boom(path):
        raise PanicException("tokenizer panicked")

    monkeypatch.setattr(embed.Embedder, "_instance", None)
    monkeypatch.setattr(embed, "_resolve", lambda: ("model.onnx", "tokenizer.json"))
    monkeypatch.setattr(tokenizers.Tokenizer, "from_file", boom)
    rc, out = _run(monkeypatch, capsys, {"prompt": "how is the app deployed to production?"}, _note_store(tmp_path))
    assert rc == 0 and out == "cogscribe: semantic recall is OFF - PanicException: tokenizer panicked\n"

@pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")
def test_hit_naming_a_retired_identifier_gets_a_suffix(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "m"
    mem.mkdir()
    (mem / "host-off.md").write_text(
        "---\nname: host-off\ndescription: old build host decommissioned\ntype: project\n"
        "retires: [build-01.example.internal, 10.20.30.40]\n---\nThe old build host is gone.\n")
    (mem / "gateway.md").write_text(
        "---\nname: gateway\ndescription: The office network gateway address\ntype: project\n---\n"
        "The gateway answers at 10.20.30.40.\n")
    (mem / "dns.md").write_text(
        "---\nname: dns\ndescription: The office network DNS resolver address\ntype: project\n---\n"
        "The resolver answers at 10.20.30.53.\n")
    rc, out = _run(monkeypatch, capsys, {"prompt": "what is the office network gateway address?"}, mem, k=5)
    assert rc == 0
    gw = next(ln for ln in out.splitlines() if "] gateway" in ln)
    assert gw.endswith(" — mentions retired: 10.20.30.40")
    assert all("mentions retired" not in ln for ln in out.splitlines() if "] gateway" not in ln)



def test_auto_and_journal_off_lines_both_print(tmp_path, monkeypatch, capsys):
    from cogscribe import auto, journal

    (tmp_path / ".cogscribe").mkdir()
    (state_dir(tmp_path) / journal.ERROR_FILE).write_text("RuntimeError: git add failed\n")
    (state_dir(tmp_path) / auto.ERROR_FILE).write_text("2026-12-17T10:00:00Z exit 1:\n  boom\n")
    rc, out = _run(monkeypatch, capsys, {"prompt": "/retro"}, tmp_path)  # a skipped prompt shows them too
    assert rc == 0 and out == ("cogscribe: journal is OFF - RuntimeError: git add failed\n"
                               "cogscribe: auto-curation is OFF - 2026-12-17T10:00:00Z exit 1: boom\n")


def test_retired_suffix_failure_shows_on_stderr(tmp_path, monkeypatch, capsys):
    from cogscribe.store import Hit, Hits

    p = tmp_path / "n.md"
    p.write_text("---\nname: n\ndescription: d\ntype: project\n---\nb\n")
    hits = Hits([Hit(name="n", description="d", type="project", path=str(p), score=1.0, relevance=1.0)], None,
                [{"path": "other", "retires": ["old-host.internal"]}])
    monkeypatch.setattr("cogscribe.store.recall", lambda *a, **k: hits)
    monkeypatch.setattr("cogscribe.sweep.scan_lines", lambda t: 1 / 0)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "a long enough prompt to recall"})))
    assert main(["hook", "--dir", str(tmp_path)]) == 0
    cap = capsys.readouterr()
    assert "- [project] n — d" in cap.out and "mentions retired" not in cap.out
    assert "cogscribe hook: retired:" in cap.err
