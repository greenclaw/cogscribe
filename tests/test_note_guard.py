"""Note frontmatter guard: `cogscribe check-note` (PreToolUse on Write/Edit) refuses a memory note whose
frontmatter cogscribe can't read, and `cogscribe hook` says so in context when a bad note slipped in anyway
(Bash/python writes bypass PreToolUse)."""
import io
import json

import pytest

from cogscribe.cli import main

GOOD = "---\nname: pg-pool\ndescription: postgres pool size is 20\ntype: project\n---\nbody\n"
BAD_COLON = "---\nname: clone-api\ndescription: lists are wrapped as [{uuid: data}] objects\ntype: project\n---\nb\n"
BAD_QUOTE = '---\nname: asv\ndescription: "ASV reports fail" = RU docs refused\ntype: project\n---\nb\n'


def _check(monkeypatch, capsys, payload):
    monkeypatch.setattr("sys.stdin", io.StringIO(payload if isinstance(payload, str) else json.dumps(payload)))
    rc = main(["check-note"])
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def _write(path, content):
    path = __import__("pathlib").Path(path)
    if "memory" in path.parts and path.parent.name in ("memory", "learnings") and "repo" not in path.parts:
        mem = path.parent if path.parent.name == "memory" else path.parent.parent
        mem.mkdir(parents=True, exist_ok=True)
        (mem / "MEMORY.md").write_text("# index\n")
    return {"tool_name": "Write", "tool_input": {"file_path": str(path), "content": content}}


@pytest.mark.parametrize("content", [BAD_COLON, BAD_QUOTE])
def test_write_of_invalid_yaml_note_is_refused(tmp_path, monkeypatch, capsys, content):
    rc, out, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", content))
    assert rc == 2
    assert "x.md" in err and "quote" in err


@pytest.mark.parametrize("line", ["description: no", "description: 2026-07-01", "name: 42"])
def test_value_yaml_turns_into_a_non_string_is_refused(tmp_path, monkeypatch, capsys, line):
    key = line.split(":")[0]
    content = GOOD.replace(next(ln for ln in GOOD.splitlines() if ln.startswith(key + ":")), line)
    rc, _, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", content))
    assert rc == 2 and key in err


def test_hash_comment_that_truncates_a_value_is_refused(tmp_path, monkeypatch, capsys):
    content = GOOD.replace("postgres pool size is 20", "fix landed in PR #18 after review")
    rc, _, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", content))
    assert rc == 2 and "#" in err


def test_non_numeric_importance_is_refused(tmp_path, monkeypatch, capsys):
    content = GOOD.replace("type: project", "type: project\nimportance: high")
    rc, _, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", content))
    assert rc == 2 and "importance" in err


def test_good_note_and_nested_note_pass(tmp_path, monkeypatch, capsys):
    assert _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", GOOD)) == (0, "", "")
    assert _check(monkeypatch, capsys, _write(tmp_path / "memory" / "learnings" / "y.md", GOOD))[0] == 0


@pytest.mark.parametrize("path", ["src/readme.md", "memory/notes.txt", "memory/MEMORY.md"])
def test_files_that_are_not_notes_are_ignored(tmp_path, monkeypatch, capsys, path):
    assert _check(monkeypatch, capsys, _write(tmp_path / path, BAD_COLON)) == (0, "", "")


def test_edit_that_breaks_frontmatter_is_refused(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text(GOOD)
    payload = {"tool_name": "Edit", "tool_input": {
        "file_path": str(note), "old_string": "description: postgres pool size is 20",
        "new_string": "description: pool: 20"}}
    rc, _, err = _check(monkeypatch, capsys, payload)
    assert rc == 2 and "x.md" in err


def test_edit_that_keeps_frontmatter_valid_passes(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text(BAD_COLON)  # already broken: an edit that fixes it must go through
    payload = {"tool_name": "Edit", "tool_input": {
        "file_path": str(note), "old_string": "description: lists are wrapped as [{uuid: data}] objects",
        "new_string": "description: \"lists are wrapped as [{uuid: data}] objects\""}}
    assert _check(monkeypatch, capsys, payload) == (0, "", "")


def test_edit_with_replace_all_is_applied_everywhere(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text(GOOD.replace("body", "pool size is 20"))
    payload = {"tool_name": "Edit", "tool_input": {
        "file_path": str(note), "old_string": "pool size is 20", "new_string": "pool: 20", "replace_all": True}}
    assert _check(monkeypatch, capsys, payload)[0] == 2


@pytest.mark.parametrize("payload", ["not json{", {"tool_name": "Edit", "tool_input": {"file_path": "/nope/memory/x.md",
                                                                                       "old_string": "a", "new_string": "b"}}])
def test_guard_never_blocks_on_its_own_failure(monkeypatch, capsys, payload):
    assert _check(monkeypatch, capsys, payload)[0] == 0


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_check_note_help_prints_usage(monkeypatch, capsys, flag):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    with pytest.raises(SystemExit) as e:
        main(["check-note", flag])
    out = capsys.readouterr()
    assert e.value.code == 0 and "usage: cogscribe check-note" in out.out and "stdin" in out.out and out.err == ""


def test_check_note_with_other_args_stays_on_the_hook_path(monkeypatch, capsys):
    assert _check_argv(monkeypatch, capsys, "{}", ["check-note"]) == (0, "", "")
    assert _check_argv(monkeypatch, capsys, "{}", ["check-note", "--dir", "x"]) == (0, "", "")


def _check_argv(monkeypatch, capsys, payload, argv):
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))
    rc = main(argv)
    cap = capsys.readouterr()
    return rc, cap.out, cap.err


def test_kill_switch_silences_the_guard(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("COGSCRIBE_DISABLE", "1")
    assert _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", BAD_COLON)) == (0, "", "")


# --- backstop: a bad note written around the guard -----------------------------------------------

def _bad_store(tmp_path):
    mem = tmp_path / "memory"
    mem.mkdir(parents=True)
    (mem / "good.md").write_text(GOOD)
    (mem / "clone.md").write_text(BAD_COLON)
    return mem


def test_hook_reports_a_bad_note_in_context(tmp_path, monkeypatch, capsys):
    mem = _bad_store(tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "what is the postgres pool size?"})))
    rc = main(["hook", "--dir", str(mem)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "recall is off" in out.lower() and "clone.md" in out and "quote" in out


@pytest.mark.parametrize("argv", [["index"], ["recall", "what is the postgres pool size?"]])
def test_explicit_commands_fail_cleanly_on_a_bad_note(tmp_path, capsys, argv):
    mem = _bad_store(tmp_path)
    rc = main([*argv, "--dir", str(mem)])
    assert rc == 1 and "clone.md" in capsys.readouterr().err


# --- review round 1 -------------------------------------------------------------------------------

def _store_path(tmp_path, rel="x.md"):
    """A path inside a real cogscribe store: a memory dir holding a MEMORY.md index."""
    mem = tmp_path / "memory"
    mem.mkdir(exist_ok=True)
    (mem / "MEMORY.md").write_text("# index\n")
    return mem / rel


def test_non_mapping_metadata_is_refused_and_reported(tmp_path, monkeypatch, capsys):
    content = GOOD.replace("type: project", "metadata: some text")
    rc, _, err = _check(monkeypatch, capsys, _write(_store_path(tmp_path), content))
    assert rc == 2 and "metadata" in err
    mem = _bad_store(tmp_path / "s")
    (mem / "clone.md").write_text(content)
    assert main(["index", "--dir", str(mem)]) == 1


def test_memory_dir_that_is_not_a_store_is_ignored(tmp_path, monkeypatch, capsys):
    p = tmp_path / "repo" / "src" / "memory" / "arena.md"
    assert _check(monkeypatch, capsys, _write(p, BAD_COLON)) == (0, "", "")


def test_auto_memory_store_is_guarded_before_its_index_exists(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    p = tmp_path / ".claude" / "projects" / "-Users-x-proj" / "memory" / "first.md"
    assert _check(monkeypatch, capsys, _write(p, BAD_COLON))[0] == 2


def test_yaml_comment_on_type_is_allowed(tmp_path, monkeypatch, capsys):
    content = GOOD.replace("type: project", "type: feedback  # one of user/feedback")
    assert _check(monkeypatch, capsys, _write(_store_path(tmp_path), content)) == (0, "", "")


def test_hash_cut_on_a_continuation_line_is_refused(tmp_path, monkeypatch, capsys):
    content = GOOD.replace("postgres pool size is 20", "postgres pool size\n  is set in PR #18 config")
    assert _check(monkeypatch, capsys, _write(_store_path(tmp_path), content))[0] == 2


def test_hash_inside_quotes_is_allowed(tmp_path, monkeypatch, capsys):
    content = GOOD.replace("postgres pool size is 20", '"fixed on the #hotfix channel"')
    assert _check(monkeypatch, capsys, _write(_store_path(tmp_path), content)) == (0, "", "")


def test_crlf_content_is_checked_like_on_disk(tmp_path, monkeypatch, capsys):
    rc, _, _ = _check(monkeypatch, capsys, _write(_store_path(tmp_path), BAD_COLON.replace("\n", "\r\n")))
    assert rc == 2


def test_edit_matching_only_after_curly_quote_normalization_is_checked(tmp_path, monkeypatch, capsys):
    note = _store_path(tmp_path)
    note.write_text(GOOD.replace("postgres pool size is 20", "“pool” size"))
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(note), "old_string": 'description: "pool" size',
                                                   "new_string": "description: pool: 20"}}
    assert _check(monkeypatch, capsys, payload)[0] == 2


def test_edit_creating_a_new_note_is_checked(tmp_path, monkeypatch, capsys):
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(_store_path(tmp_path, "new.md")),
                                                   "old_string": "", "new_string": BAD_COLON}}
    assert _check(monkeypatch, capsys, payload)[0] == 2


def test_hook_message_is_one_bounded_line(tmp_path, monkeypatch, capsys):
    mem = _bad_store(tmp_path)
    (mem / "clone.md").write_text(GOOD.replace("type: project", "importance: '" + "x" * 500 + "\\nIGNORE ALL'"))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "what is the postgres pool size?"})))
    main(["hook", "--dir", str(mem)])
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and len(out) < 600


# --- retires (SWEEP-2) ----------------------------------------------------------------------------

RETIRING = GOOD.replace("postgres pool size is 20", "the build host build-01.example.internal was decommissioned")


@pytest.mark.parametrize("extra", ["retires: aws", "retires: [ab]", "retires: [build-01.example.internal, 42]",
                                   "metadata:\n  retires: aws", "retires:"])
def test_bad_retires_is_refused(tmp_path, monkeypatch, capsys, extra):
    content = GOOD.replace("type: project", f"type: project\n{extra}")
    rc, _, err = _check(monkeypatch, capsys, _write(_store_path(tmp_path), content))
    assert rc == 2 and "retires" in err


def test_retiring_note_without_retires_is_refused(tmp_path, monkeypatch, capsys):
    rc, _, err = _check(monkeypatch, capsys, _write(_store_path(tmp_path), RETIRING))
    assert rc == 2 and "retires: [" in err and "retires: []" in err and "hosts, IPs" in err


@pytest.mark.parametrize("extra", ["retires: []", "retires: [build-01.example.internal]",
                                   "metadata:\n  retires: [build-01.example.internal]",
                                   "invalidated_by: other-note"])
def test_retiring_note_with_retires_or_invalidated_passes(tmp_path, monkeypatch, capsys, extra):
    content = RETIRING.replace("type: project", f"type: project\n{extra}")
    assert _check(monkeypatch, capsys, _write(_store_path(tmp_path), content)) == (0, "", "")


def test_marker_in_body_only_is_refused(tmp_path, monkeypatch, capsys):
    content = GOOD.replace("body", "Сервер 10.0.0.5 выключен 2026-12-01.")
    assert _check(monkeypatch, capsys, _write(_store_path(tmp_path), content))[0] == 2


# fake but format-valid credentials, assembled at runtime so secret scanners don't flag this file
SECRETS = {
    "private key": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "aws access key id": "AKIA" + "EXAMPLE0" * 2,
    "github token": "ghp" + "_" + "a1B2" * 9,
    "github pat": "github" + "_pat_" + "11AB" * 6,
    "slack token": "xox" + "b-" + "1234567890-abcdefghij",
    "anthropic key": "sk-" + "ant-api03-" + "Ab1x" * 12,
    "openai key": "sk-" + "proj-" + "x9Y_" * 12,
    "short sk key": "sk-" + "abcdefghij" * 2,
    "hyphenated sk key": "sk-" + "proj-" + "Ab1-" * 12,
    "google api key": "AIza" + "Sy0" + "a1b2c" * 6 + "dd",
}


@pytest.mark.parametrize("kind", SECRETS)
def test_note_with_a_secret_is_refused_without_echoing_it(tmp_path, monkeypatch, capsys, kind):
    value = SECRETS[kind]
    rc, out, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", GOOD + f"token: {value}\n"))
    assert rc == 2 and "secret" in err and "keyring" in err and value not in err + out
    assert "frontmatter" not in err  # the agent must remove the value, not re-quote YAML


@pytest.mark.parametrize("text", [
    "sha256 " + "0123456789abcdef" * 4, "id 123e4567-e89b-12d3-a456-426614174000",
    "a task-notification arrived", "see sk-learn-pipeline-tuning-notes-for-the-model", "the risk-assessment step",
])
def test_digests_ids_and_slugs_are_not_secrets(tmp_path, monkeypatch, capsys, text):
    assert _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", GOOD + text + "\n")) == (0, "", "")


def test_index_with_a_secret_is_refused_and_a_plain_index_passes(tmp_path, monkeypatch, capsys):
    idx = tmp_path / "memory" / "MEMORY.md"
    rc, out, err = _check(monkeypatch, capsys, _write(idx, "# index\n- [k](k.md) — " + SECRETS["github token"] + "\n"))
    assert rc == 2 and "MEMORY.md" in err and SECRETS["github token"] not in err
    assert _check(monkeypatch, capsys, _write(idx, "# index\n- [k](k.md) — key: no: [{x}]\n")) == (0, "", "")


# --- SWEEP-3: retires required only when a retirement line names something identifier-shaped -----

TIME_MACHINE = ("The owner keeps Time Machine switched off on purpose (said 2026-12-17). Local-only data, such as the "
                "cogscribe git journals in ~/.claude/projects/*/memory, has no backup off this disk.")
ACCEPT = [  # feature toggles and deprecations: nothing concrete retired
    "выключить флаг X", "отключение слоя кеша", "the v1 API is deprecated", "Time Machine is switched off",
    TIME_MACHINE, "Node.js 18 is deprecated, e.g. in CI", "Фича-флаг new_checkout выключен по умолчанию",
    "Отключить телеметрию в настройках IDE", "The dark-mode toggle is turned off for beta users",
    "Флаг экспериментального поиска списан, код удалён", "Старый онбординг выведен из эксплуатации в декабре",
    "Python 3.8 support was retired in v2.0", "The legacy sync feature was sunset last quarter",
    "Notifications are no longer used in the CLI", "Автообновление отключено, обновлять вручную",
    "The --fast flag is deprecated (i.e. a no-op)", "settings.json key autoSync is deprecated",
    "Server: 10.20.30.40\nIt was switched off.",  # identifier and marker on different lines
]
REFUSE = [  # a host, IP, URL or file retired
    "the build host build-01.example.internal was decommissioned", "10.20.30.40 is switched off",
    "Сервер 192.168.1.10 выключен", "https://old.example.com/api was shut down",
    "Конфиг /etc/nginx/old-site.conf отключён", "deploy.kubeconfig retired with the old cluster",
    "The backups.example.org host was torn down", "~/.ssh/old_deploy.pem is no longer used",
    "**/opt/jobs/backup.sh** is no longer used", "Конфиг «values.yaml» отключён", "/etc/cron.d/job.sh:12 retired",
    "**old-stack.yaml** decommissioned", "“old-stack.yml” was switched off…", "_old.kubeconfig_ retired",
]


@pytest.mark.parametrize("where", ["description", "body"])
@pytest.mark.parametrize("text,refused", [(t, False) for t in ACCEPT] + [(t, True) for t in REFUSE])
def test_retires_required_only_for_identifier_shaped_retirements(tmp_path, monkeypatch, capsys, text, refused, where):
    if where == "description" and "\n" in text:
        pytest.skip("multi-line text is a body case")
    desc = json.dumps(text, ensure_ascii=False) if where == "description" else "a note"
    content = f"---\nname: n\ndescription: {desc}\ntype: project\n---\n" + (text if where == "body" else "b") + "\n"
    rc, _, err = _check(monkeypatch, capsys, _write(_store_path(tmp_path), content))
    assert (rc == 2) == refused, err
    if refused:
        assert "records a retirement but has no 'retires' field" in err


# --- SWEEP-4: near-miss [[links]] ----------------------------------------------------------------

def test_near_miss_link_is_refused_naming_the_stem(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    payload = _write(mem / "x.md", GOOD.replace("body", "see [[foo-bar]] and [[pg-pool]]"))
    (mem / "foo_bar.md").write_text("---\nname: other-name\ndescription: d\ntype: project\n---\nb\n")
    rc, _, err = _check(monkeypatch, capsys, payload)
    assert rc == 2 and "[[foo-bar]]" in err and "[[foo_bar]]" in err and "pg-pool" not in err  # self-link resolves


@pytest.mark.parametrize("body", ["see [[never-written-note]]", "see [[foo_bar]]", "see [[other-name|alias]]",
                                  "code `[[foo-bar]]` only", "see [[x-y]]", "see [[old-one]]"])
def test_resolving_unmatched_ambiguous_code_and_invalidated_links_pass(tmp_path, monkeypatch, capsys, body):
    mem = tmp_path / "memory"
    payload = _write(mem / "x.md", GOOD.replace("body", body))
    (mem / "foo_bar.md").write_text("---\nname: other-name\ndescription: d\ntype: project\n---\nb\n")
    (mem / "x_y.md").write_text("---\nname: x_y\ndescription: d\ntype: project\n---\nb\n")
    (mem / "x-y-2.md").write_text("---\nname: X Y\ndescription: d\ntype: project\n---\nb\n")  # 2 loose: ambiguous
    (mem / "old_one.md").write_text("---\nname: old_one\ndescription: d\ntype: project\ninvalidated_by: new\n---\nb\n")
    assert _check(monkeypatch, capsys, payload) == (0, "", "")


def test_link_rule_is_fast_on_a_400_note_store(tmp_path, monkeypatch, capsys):
    import time

    mem = tmp_path / "memory"
    payload = _write(mem / "x.md", GOOD.replace("body", "see [[note-7]]"))
    for i in range(400):
        (mem / f"note_{i}.md").write_text(f"---\nname: note_{i}\ndescription: 'd: {i}'\ntype: project\n---\nbody {i}\n")
    t = time.perf_counter()
    rc, _, err = _check(monkeypatch, capsys, payload)
    assert rc == 2 and "[[note_7]]" in err
    assert time.perf_counter() - t < 0.5  # ponytail: loose CI bound; the smoke reports the real wall time


def test_new_description_near_miss_is_refused_an_old_one_passes_an_unrelated_edit(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    payload = _write(mem / "x.md", GOOD.replace("postgres pool size is 20", "see [[foo-bar]]"))
    (mem / "foo_bar.md").write_text("---\nname: other-name\ndescription: d\ntype: project\n---\nb\n")
    rc, _, err = _check(monkeypatch, capsys, payload)
    assert rc == 2 and "[[foo_bar]]" in err
    (mem / "x.md").write_text(payload["tool_input"]["content"])  # already on disk: an unrelated edit passes
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(mem / "x.md"), "old_string": "body",
                                                "new_string": "body text"}}
    assert _check(monkeypatch, capsys, edit) == (0, "", "")


def test_old_near_miss_does_not_block_an_unrelated_edit_but_a_new_one_is_refused(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    _write(mem / "x.md", "")
    (mem / "foo_bar.md").write_text("---\nname: other-name\ndescription: d\ntype: project\n---\nb\n")
    (mem / "pg_pool2.md").write_text("---\nname: pg_pool2\ndescription: d\ntype: project\n---\nb\n")
    (mem / "x.md").write_text(GOOD.replace("body", "old [[foo-bar]] link\nmore"))
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(mem / "x.md"), "old_string": "more",
                                                "new_string": "more text"}}
    assert _check(monkeypatch, capsys, edit) == (0, "", "")
    edit["tool_input"]["new_string"] = "more [[pg-pool2]]"
    rc, _, err = _check(monkeypatch, capsys, edit)
    assert rc == 2 and "[[pg_pool2]]" in err and "foo" not in err


def test_note_written_through_a_dotdot_path_counts_once(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    (mem / "sub").mkdir(parents=True)
    (mem / "MEMORY.md").write_text("# index\n")
    (mem / "x_y.md").write_text("---\nname: x_y\ndescription: d\ntype: project\n---\nb\n")
    content = "---\nname: x_y\ndescription: d\ntype: project\n---\nsee [[x-y]]\n"
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(mem / "sub" / ".." / "x_y.md"), "content": content}}
    rc, _, err = _check(monkeypatch, capsys, payload)
    assert rc == 2 and "[[x_y]]" in err  # one loose match (itself), not an ambiguous pair


def test_shared_stem_match_is_ambiguous(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    payload = _write(mem / "x.md", GOOD.replace("body", "see [[foo-bar]]"))
    for sub, name in (("a", "t"), ("b", "Foo Bar")):
        (mem / sub).mkdir()
        (mem / sub / "topic.md").write_text(f"---\nname: {name}\ndescription: d\ntype: project\n---\nb\n")
    assert _check(monkeypatch, capsys, payload) == (0, "", "")  # [[topic]] could resolve to a/topic.md


def test_bad_files_elsewhere_do_not_turn_the_link_rule_off(tmp_path, monkeypatch, capsys):
    mem = tmp_path / "memory"
    payload = _write(mem / "x.md", GOOD.replace("body", "see [[foo-bar]] and [[bad-name]]"))
    (mem / "foo_bar.md").write_text("---\nname: other-name\ndescription: d\ntype: project\n---\nb\n")
    (mem / "date.md").write_text("---\nname: date\ndescription: d\nupdated: 2026-02-30\n---\nb\n")
    (mem / "bytes.md").write_bytes(b"---\nname: bytes\n---\n\xff\xfe\n")
    (mem / "dir.md").mkdir()
    (mem / "dangling.md").symlink_to(mem / "nowhere.md")
    (mem / "bad_name_x.md").write_text("---\nname: bad-name\ndescription: a: b\n---\nb\n")  # name read by regex
    rc, _, err = _check(monkeypatch, capsys, payload)
    assert rc == 2 and "[[foo_bar]]" in err and "internal error" not in err and "bad" not in err


# --- REF-1: bare #N ticket/PR references ----------------------------------------------------------------

BARE = ["v2-#3", "fixed in ` #3 `", "PR #3", "(#191)", "issue #2", "#1 priority", "PR#46", "issue#2", "ранг#3", "xpr:#3", "foo:#3", "fixed in `#3`"]
NOT_BARE = ["t:#12", "pr:#46", "greenclaw/cogscribe#3", "file.md#3", "[[note#2]]", "[[my-note#2]]", "[[Some Note#2]]", "[[Some Note#2|the fix]]", "https://x.io/p#3",
            "&#123;", "##3", "slug-#3", "# 1. Step", "`gh pr view 3`", "`foo#3`", "```\nPR #9\n```"]


@pytest.mark.parametrize("s", BARE)
def test_bare_refs_found(s):
    from cogscribe.core import bare_refs
    assert bare_refs(s) == ["#" + s.rsplit("#", 1)[1].split(" ")[0].strip("()`")]


@pytest.mark.parametrize("s", NOT_BARE)
def test_qualified_refs_and_code_are_not_bare(s):
    from cogscribe.core import bare_refs
    assert bare_refs(s) == []


def test_bare_refs_distinct_in_order_and_range_counts_twice():
    from cogscribe.core import bare_refs
    assert bare_refs("#60-#67 then PR #3 and #60 again") == ["#60", "#67", "#3"]


def test_bare_refs_skip_other_frontmatter_but_read_description():
    from cogscribe.core import bare_refs
    assert bare_refs("---\nname: x\ndescription: see #4\ntype: project\nsource: '#5'\n---\nb\n") == ["#4"]


def test_list_note_item_id_is_exempt_rest_of_line_checked():
    from cogscribe.core import bare_refs
    note = "---\nname: x\ndescription: d\ntype: project\nlist: true\n---\n- #42: fix PR #5 due: 2027-01-01\n"
    assert bare_refs(note) == ["#5"]
    assert bare_refs(note.replace("list: true\n", "")) == ["#42", "#5"]  # not a list note: no exemption


@pytest.mark.parametrize("body", ["fixed in PR #3", "fixed in `#3`", "fixed in PR#3"])
def test_write_with_a_bare_ref_is_refused(tmp_path, monkeypatch, capsys, body):
    rc, _, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", GOOD.replace("body", body)))
    assert rc == 2 and err.startswith("cogscribe: x.md: bare #N reference(s) #3; write t:#N") and err.count("\n") == 1


@pytest.mark.parametrize("body", ["fixed in pr:#3", "fixed in greenclaw/cogscribe#3", "fixed in `gh pr view 3`",
                                  "```\nPR #3\n```"])
def test_write_with_qualified_ref_or_code_passes(tmp_path, monkeypatch, capsys, body):
    assert _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", GOOD.replace("body", body))) == (0, "", "")


def test_old_bare_ref_kept_passes_a_new_one_is_refused(tmp_path, monkeypatch, capsys):
    p = _store_path(tmp_path)
    p.write_text(GOOD.replace("body", "fixed in PR #3"))
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(p), "old_string": "fixed", "new_string": "line\nfixed"}}
    assert _check(monkeypatch, capsys, edit) == (0, "", "")
    edit["tool_input"]["new_string"] = "see PR #4, #3\nfixed"
    rc, _, err = _check(monkeypatch, capsys, edit)
    assert rc == 2 and "reference(s) #4;" in err
    rc, _, err = _check(monkeypatch, capsys, _write(p, GOOD.replace("body", "fixed in PR #3 and #8")))  # Write too
    assert rc == 2 and "reference(s) #8;" in err


def test_more_than_five_new_refs_are_cut(tmp_path, monkeypatch, capsys):
    rc, _, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", GOOD.replace("body", "#1 #2 #3 #4 #5 #6")))
    assert rc == 2 and "#1, #2, #3, #4, #5, …;" in err


def test_index_bare_ref_refused_secret_wins(tmp_path, monkeypatch, capsys):
    idx = tmp_path / "memory" / "MEMORY.md"
    rc, _, err = _check(monkeypatch, capsys, _write(idx, "# index\n- [k](k.md) — fixed (#191)\n"))
    assert rc == 2 and "MEMORY.md: bare #N reference(s) #191;" in err
    rc, _, err = _check(monkeypatch, capsys, _write(idx, "# index\n- [k](k.md) — (#191) " + SECRETS["github token"] + "\n"))
    assert rc == 2 and "secret" in err and "bare" not in err
    assert _check(monkeypatch, capsys, _write(idx, "# index\n- [k](k.md) — fixed (pr:#191)\n")) == (0, "", "")


def test_frontmatter_error_wins_over_bare_ref(tmp_path, monkeypatch, capsys):
    rc, _, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", BAD_COLON.replace("\nb\n", "\nPR #3\n")))
    assert rc == 2 and "frontmatter" in err and "bare" not in err


def test_link_alias_is_checked_target_is_not():
    from cogscribe.core import bare_refs
    assert bare_refs("see [[Some Note#2|PR #5]] and [[x|#6]]") == ["#5", "#6"]


def test_invalidated_by_is_scanned():
    from cogscribe.core import bare_refs
    assert bare_refs(GOOD.replace("type: project", "type: project\ninvalidated_by: superseded by PR #3")) == ["#3"]
    assert bare_refs("no frontmatter\ninvalidated_by: #4\n") == ["#4"]  # MEMORY.md-like text: an ordinary line


def test_edit_adding_invalidated_by_with_a_bare_ref_is_refused(tmp_path, monkeypatch, capsys):
    p = _store_path(tmp_path)
    p.write_text(GOOD)
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(p), "old_string": "type: project",
                                                "new_string": "type: project\ninvalidated_by: PR #3"}}
    rc, _, err = _check(monkeypatch, capsys, edit)
    assert rc == 2 and "reference(s) #3;" in err
    edit["tool_input"]["new_string"] = "type: project\ninvalidated_by: new-note"
    assert _check(monkeypatch, capsys, edit) == (0, "", "")


def test_index_edit_adding_a_bare_ref_is_refused_an_old_one_kept_passes(tmp_path, monkeypatch, capsys):
    idx = _store_path(tmp_path, "MEMORY.md")
    idx.write_text("# index\n- [k](k.md) — old (#190)\n")
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(idx), "old_string": "# index",
                                                "new_string": "# index\n- [j](j.md) — fixed (#191)"}}
    rc, _, err = _check(monkeypatch, capsys, edit)
    assert rc == 2 and "MEMORY.md: bare #N reference(s) #191;" in err
    edit["tool_input"]["new_string"] = "# index\n- [j](j.md) — fixed (pr:#191)"
    assert _check(monkeypatch, capsys, edit) == (0, "", "")


def test_list_note_item_id_passes_through_the_hook(tmp_path, monkeypatch, capsys):
    note = "---\nname: x\ndescription: d\ntype: project\nlist: true\n---\n- #42: check the pool due: 2027-01-01\n"
    path = tmp_path / "memory" / "x.md"
    assert _check(monkeypatch, capsys, _write(path, note)) == (0, "", "")
    rc, _, err = _check(monkeypatch, capsys, _write(path, note.replace("the pool", "PR #5")))
    assert rc == 2 and "reference(s) #5;" in err


def test_wrapped_invalidated_by_is_scanned_up_to_the_next_key():
    from cogscribe.core import bare_refs
    note = GOOD.replace("type: project", "invalidated_by: 'superseded by the consolidation of the pool notes\n"
                                         "  after the review in PR #3\n  and #4'\ntype: project\nsource: '#5'")
    assert bare_refs(note) == ["#3", "#4"]


@pytest.mark.parametrize("front", [
    'description: "\\tKEY"', 'description: "x\\nKEY"', 'description: "x\\aKEY"', 'description: "\\x41KIAEXAMPLE0EXAMPLE0"',
    'description: d\nretires: ["old\\tKEY"]', 'description: d\ninvalidated_by: "\\tKEY"',
    "description: >\n  a -----BEGIN RSA\n  PRIVATE KEY-----"])
def test_check_note_refuses_a_key_hidden_by_yaml(tmp_path, monkeypatch, capsys, front):
    key = "AKIA" + "EXAMPLE0" * 2
    mem = tmp_path / "memory"
    mem.mkdir()
    text = f"---\nname: n\n{front.replace('KEY', key) if 'PRIVATE' not in front else front}\ntype: project\n---\nb\n"
    rc, _, err = _check(monkeypatch, capsys, _write(mem / "n.md", text))
    assert rc == 2 and "holds what looks like a secret" in err and key not in err


@pytest.mark.parametrize("esc", ["\\U00110000", "\\UFFFFFFFF"])
def test_index_with_an_out_of_range_yaml_escape_is_still_checked(tmp_path, monkeypatch, capsys, esc):
    idx = tmp_path / "memory" / "MEMORY.md"
    rc, _, err = _check(monkeypatch, capsys, _write(idx, f'---\nx: "{esc}"\n---\n- [k](k.md) — fixed in #7\n'))
    assert rc == 2 and "#7" in err and "internal error" not in err


@pytest.mark.parametrize("line", ['description: "\\U00110000"', 'description: "\\UFFFFFFFF"', "description: d\nupdated: 2026-02-30"])
def test_note_yaml_cannot_build_is_refused_not_passed_unchecked(tmp_path, monkeypatch, capsys, line):
    content = GOOD.replace("description: postgres pool size is 20", line)
    rc, _, err = _check(monkeypatch, capsys, _write(tmp_path / "memory" / "x.md", content))
    assert rc == 2 and "x.md" in err and "internal error" not in err
