"""cogscribe index-line: the curator's way to change MEMORY.md (Edit under ~/.claude is refused headless)."""
from pathlib import Path

import pytest

from cogscribe.cli import main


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
    e = capsys.readouterr().err
    assert "lines 2, 3" in e and "Run --drop for a.md, then --line" in e
    assert idx(store) == text.encode()


@pytest.mark.parametrize("line", ["- [B](b.md) - wrong note", "- plain text, no link", "* [A](a.md) - no dash",
                                  "- [A](a.md) - two\n- lines"])
def test_bad_line_refused(store, capsys, line):
    assert run(store, "a.md", "--line", line) == 2
    assert capsys.readouterr().err.startswith("cogscribe index-line: ")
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
    from cogscribe import indexline, journal

    monkeypatch.setattr(indexline, "STORE_LOCK_WAIT_S", 0)
    with journal.store_lock(Path(store), 0) as held:
        assert held
        assert run(store, "a.md", "--line", "- [A](a.md) - a") == 1
    assert not (store / "MEMORY.md").exists()


def test_only_an_entry_whose_first_link_is_the_note_matches(store):
    (store / "MEMORY.md").write_text("# t\nSee [A](a.md) for the overview.\n- [B](b.md) - like [A](a.md)\n- [A](a.md) - old\n")
    assert run(store, "a.md", "--line", "- [A](a.md) - new") == 0
    assert idx(store) == b"# t\nSee [A](a.md) for the overview.\n- [B](b.md) - like [A](a.md)\n- [A](a.md) - new\n"
    assert run(store, "a.md", "--line", "- [B](b.md) - then [A](a.md)") == 2  # the note's link must come first


def test_drop_of_an_unterminated_last_line_keeps_the_missing_final_newline(store):
    (store / "MEMORY.md").write_bytes(b"# t\r\n- [A](a.md) - a\r\n- [B](b.md) - b")
    assert run(store, "b.md", "--drop") == 0
    assert idx(store) == b"# t\r\n- [A](a.md) - a"


def test_symlinked_index_is_written_through_and_no_temp_file_is_left(store, tmp_path):
    real = tmp_path / "real-index.md"
    real.write_text("- [A](a.md) - old\n")
    (store / "MEMORY.md").symlink_to(real)
    assert run(store, "a.md", "--line", "- [A](a.md) - new") == 0
    assert (store / "MEMORY.md").is_symlink() and real.read_text() == "- [A](a.md) - new\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["memory", "real-index.md"]


def test_failed_write_removes_its_temp_file(store, monkeypatch):
    import os

    from cogscribe import indexline

    (store / "MEMORY.md").write_text("- [A](a.md) - old\n")

    def boom(*a):
        raise OSError("disk full")

    monkeypatch.setattr(indexline.os, "replace", boom)
    assert run(store, "a.md", "--line", "- [A](a.md) - new") == 1
    assert sorted(os.listdir(store)) == [".cogscribe", "MEMORY.md", "a.md", "b.md", "c.md"]  # .cogscribe: the store lock
    assert idx(store) == b"- [A](a.md) - old\n"


def test_symlinked_dir_spelling_matches_by_resolved_path(store):
    (store / "sub").mkdir()
    (store / "alias").symlink_to(store / "sub")
    (store / "sub" / "n.md").write_text("---\nname: n\ndescription: n\ntype: project\n---\n")
    (store / "MEMORY.md").write_text("- [N](alias/n.md) - old\n- [G](alias/gone.md) - gone\n")
    assert run(store, "sub/n.md", "--line", "- [N](sub/n.md) - new") == 0  # replaced, not appended
    assert run(store, "sub/gone.md", "--drop") == 0  # a deleted note's line, other spelling of the same dir
    assert idx(store) == b"- [N](sub/n.md) - new\n"


def test_apostrophe_and_backticks_survive_argv(store):
    assert run(store, "a.md", "--line", "- [A](a.md) - the user's `cogscribe` note") == 0
    assert idx(store) == b"- [A](a.md) - the user's `cogscribe` note\n"


def test_append_to_crlf_file_without_final_newline_uses_crlf(store):
    (store / "MEMORY.md").write_bytes(b"# t\r\n- [A](a.md) - a")
    assert run(store, "b.md", "--line", "- [B](b.md) - b") == 0
    assert idx(store) == b"# t\r\n- [A](a.md) - a\r\n- [B](b.md) - b\r\n"


def test_non_utf8_index_is_a_one_line_refusal(store, capsys):
    (store / "MEMORY.md").write_bytes(b"- [A](a.md) - caf\xe9\n")
    assert run(store, "a.md", "--line", "- [A](a.md) - new") == 2
    err = capsys.readouterr().err
    assert err.startswith("cogscribe index-line: MEMORY.md is not valid UTF-8") and "Traceback" not in err
    assert idx(store) == b"- [A](a.md) - caf\xe9\n"


def test_nul_link_target_is_no_entry_not_a_crash(store):
    (store / "MEMORY.md").write_text("- [x](a%00b.md) - odd\n- [A](a.md) - old\n")
    assert run(store, "a.md", "--line", "- [A](a.md) - new") == 0
    assert idx(store) == b"- [x](a%00b.md) - odd\n- [A](a.md) - new\n"


def test_created_index_gets_the_umask_mode(store):
    import os

    old = os.umask(0o022)
    try:
        assert run(store, "a.md", "--line", "- [A](a.md) - a") == 0
    finally:
        os.umask(old)
    assert (store / "MEMORY.md").stat().st_mode & 0o777 == 0o644


def test_other_bullet_styles_are_not_entries(store):
    (store / "MEMORY.md").write_text("* [A](a.md) - star\n  - [A](a.md) - indented\n")
    assert run(store, "a.md", "--drop") == 0  # documented: only column-0 "- " lines are entries
    assert idx(store) == b"* [A](a.md) - star\n  - [A](a.md) - indented\n"


def test_new_line_with_bare_ref_refused(store, capsys):
    assert run(store, "a.md", "--line", "- [A](a.md) - fixed in PR #3") == 2
    err = capsys.readouterr().err
    assert "bare #N reference(s) #3" in err and "pr:#N" in err
    assert not (store / "MEMORY.md").exists()


def test_replacing_a_line_that_already_held_the_ref_passes(store):
    (store / "MEMORY.md").write_text("- [A](a.md) - see #3\n")
    assert run(store, "a.md", "--line", "- [A](a.md) - still #3, reworded") == 0
    assert run(store, "a.md", "--line", "- [A](a.md) - now #4 too, and #3") == 2  # #4 is new
    assert idx(store) == b"- [A](a.md) - still #3, reworded\n"


def test_qualified_ref_passes(store):
    assert run(store, "a.md", "--line", "- [A](a.md) - landed as pr:#3, ticket t:#9") == 0
