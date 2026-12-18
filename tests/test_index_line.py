"""engram index-line: the curator's way to change MEMORY.md (Edit under ~/.claude is refused headless)."""
from pathlib import Path

import pytest

from engram.cli import main


@pytest.fixture
def store(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    for n in ("a", "b", "c"):
        (d / f"{n}.md").write_text(f"---\nname: {n}\ndescription: {n}\ntype: project\n---\nbody\n")
    return d


def run(store, *args):
    return main(["index-line", "--dir", str(store), *args])


def idx(store):
    return (store / "MEMORY.md").read_bytes()


def test_replace_in_place_keeps_other_lines_and_crlf_byte_for_byte(store, capsys):
    (store / "MEMORY.md").write_bytes(b"# t\r\n\r\n- [A](a.md) - old\r\n- [B](b.md) - bee\r\nno newline at end")
    assert run(store, "b.md", "--line", "- [B](b.md) - new bee") == 0
    assert idx(store) == b"# t\r\n\r\n- [A](a.md) - old\r\n- [B](b.md) - new bee\r\nno newline at end"
    assert capsys.readouterr().out.strip() == "index-line: replaced 1 line(s) for b.md"


def test_append_when_no_line_and_fix_missing_final_newline(store, capsys):
    (store / "MEMORY.md").write_bytes(b"# t\n- [A](a.md) - a")
    assert run(store, "c.md", "--line", "- [C](<c.md> \"t\") - see") == 0
    assert idx(store) == b'# t\n- [A](a.md) - a\n- [C](<c.md> "t") - see\n'
    assert "added 1 line(s) for c.md" in capsys.readouterr().out


def test_create_index_when_absent(store):
    assert run(store, "a.md", "--line", "- [A](a.md) - a") == 0
    assert idx(store) == b"- [A](a.md) - a\n"


def test_drop_every_matching_line_even_for_a_deleted_note(store, capsys):
    (store / "MEMORY.md").write_text("# t\n- [X](gone.md) - x\n- [A](a.md) - a\n- [X2](./gone.md) - again\n")
    assert run(store, "gone.md", "--drop") == 0
    assert idx(store) == b"# t\n- [A](a.md) - a\n"
    assert "dropped 2 line(s) for gone.md" in capsys.readouterr().out


def test_drop_none_is_ok_and_writes_nothing(store, capsys):
    (store / "MEMORY.md").write_text("- [A](a.md) - a\n")
    before = (store / "MEMORY.md").stat().st_mtime_ns
    assert run(store, "b.md", "--drop") == 0
    assert "no index line for b.md" in capsys.readouterr().out
    assert (store / "MEMORY.md").stat().st_mtime_ns == before


def test_two_matching_lines_refused_naming_line_numbers(store, capsys):
    text = "# t\n- [A](a.md) - one\n- [A again](a.md) - two\n"
    (store / "MEMORY.md").write_text(text)
    assert run(store, "a.md", "--line", "- [A](a.md) - three") == 2
    assert "lines 2, 3" in capsys.readouterr().err
    assert idx(store) == text.encode()


@pytest.mark.parametrize("line", ["- [B](b.md) - wrong note", "- plain text, no link", "* [A](a.md) - no dash",
                                  "- [A](a.md) - two\n- lines"])
def test_bad_line_refused(store, capsys, line):
    assert run(store, "a.md", "--line", line) == 2
    assert capsys.readouterr().err.startswith("engram index-line: ")
    assert not (store / "MEMORY.md").exists()


def test_line_for_missing_note_refused(store):
    assert run(store, "nope.md", "--line", "- [N](nope.md) - n") == 2


def test_secret_refused_without_echoing_it(store, capsys):
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    assert run(store, "a.md", "--line", f"- [A](a.md) - key {key}") == 2
    err = capsys.readouterr().err
    assert "aws access key id" in err and key not in err
    assert not (store / "MEMORY.md").exists()


@pytest.mark.parametrize("note", ["../outside.md", "MEMORY.md", "a.txt"])
def test_path_outside_store_index_or_non_md_refused(store, note, capsys):
    (store.parent / "outside.md").write_text("x")
    assert run(store, note, "--line", f"- [X]({note}) - x") == 2
    assert run(store, note, "--drop") == 2
    assert not (store / "MEMORY.md").exists()


def test_subdir_note(store):
    (store / "sub").mkdir()
    (store / "sub" / "n.md").write_text("---\nname: n\ndescription: n\ntype: project\n---\n")
    (store / "MEMORY.md").write_text("- [N](sub/n.md) - old\n")
    assert run(store, "sub/n.md", "--line", "- [N](sub/n.md) - new") == 0
    assert idx(store) == b"- [N](sub/n.md) - new\n"


def test_busy_store_lock_exits_1_and_writes_nothing(store, monkeypatch):
    from engram import indexline, journal

    monkeypatch.setattr(indexline, "STORE_LOCK_WAIT_S", 0)
    with journal.store_lock(Path(store), 0) as held:
        assert held
        assert run(store, "a.md", "--line", "- [A](a.md) - a") == 1
    assert not (store / "MEMORY.md").exists()
