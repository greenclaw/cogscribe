"""curate sweep: dated-lines + retired-subject candidates, invalidated filtering, acks.

Model-free parts run always; the neighbour pairing (opt-in `--subject`) needs bge-m3 and skips without it.
"""
import json
from datetime import date

import pytest

from cogscribe.cli import main
from cogscribe.core import parse_note
from cogscribe.embed import model_available
from cogscribe.sweep import dated_lines, retirement

needs_model = pytest.mark.skipif(not model_available(), reason="bge-m3 not in local HF cache")


def _write(d, name, desc, body="", extra=""):
    p = d / f"{name}.md"
    p.write_text(f"---\nname: {name}\ndescription: {desc}\ntype: project\n{extra}---\n{body}\n", encoding="utf-8")
    return p


def _sweep(mem, capsys, *flags):
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(mem), "--json", *flags]) == 0
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def mem(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "api-access", "API access for the probe account",
           "2026-12-09: no API access yet, ask the owner before any probe\n2026-12-10: read-only API access granted")
    return d


def test_dated_lines_detection(mem):
    got = dated_lines(parse_note(mem / "api-access.md"))
    assert got["dates"] == ["2026-12-09", "2026-12-10"] and len(got["lines"]) == 2
    one_line = _write(mem, "x", "d", "2026-01-01 and 2026-02-02 on one line")
    same_date = _write(mem, "y", "seen 2026-01-01", "again 2026-01-01")
    not_iso = _write(mem, "z", "d", "12/09/2026 first\n10.12.2026 second")
    assert dated_lines(parse_note(one_line)) is None
    assert dated_lines(parse_note(same_date)) is None
    assert dated_lines(parse_note(not_iso)) is None
    desc_and_body = _write(mem, "w", "since 2026-03-01", "until 2026-02-01")  # description counts as a line
    assert dated_lines(parse_note(desc_and_body))["dates"] == ["2026-02-01", "2026-03-01"]


@pytest.mark.parametrize("text", [
    "The staging server was switched off on 2026-12-10", "Decommissioned last week", "the runner is RETIRED",
    "token deprecated", "this host no longer exists", "Сборочная машина выключена 2026-12-11",
    "сервис отключили", "стенд выведен из эксплуатации", "ключ списаны",
])
def test_retirement_marker_hits(tmp_path, text):
    assert retirement(parse_note(_write(tmp_path, "n", "d", text)))


@pytest.mark.parametrize("text", ["the file was removed", "flag disabled by default", "unsettled",
                                  "preretired"])
def test_retirement_marker_misses(tmp_path, text):
    assert retirement(parse_note(_write(tmp_path, "n", "d", text))) is None


def test_model_free_sweep_ack_and_invalidated(mem, capsys):
    _write(mem, "old-copy", "same", "2026-12-09: a\n2026-12-10: b", extra="invalidated_by: api-access\n")
    cands = _sweep(mem, capsys)
    assert [(c["kind"], c["name"]) for c in cands] == [("dated-lines", "api-access")]
    assert cands[0]["dates"] == ["2026-12-09", "2026-12-10"]
    assert not (mem / ".cogscribe" / "index.npy").exists()  # no retiring note → no embedder, no index
    key = cands[0]["key"]
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", key, "a" * 64]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"acked {key[:12]} dated-lines api-access",
        "acked aaaaaaaaaaaa (no current candidate; a retired-subject key needs no --subject here)",
        "acked 2 key(s); 2 stored"]
    assert _sweep(mem, capsys) == []
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(mem)]) == 0 and capsys.readouterr().out == ""
    p = mem / "api-access.md"
    p.write_text(p.read_text() + "2026-12-11: full access\n")
    assert [c["name"] for c in _sweep(mem, capsys)] == ["api-access"]


def test_corrupt_acks_read_empty_and_missing_store(mem, capsys, tmp_path):
    (mem / ".cogscribe").mkdir()
    (mem / ".cogscribe" / "sweep-acks.json").write_text("{not json")
    assert len(_sweep(mem, capsys)) == 1
    assert main(["curate", "sweep", "--dir", str(tmp_path / "nope"), "--json"]) == 2


def test_multiline_description_lines_count_separately(tmp_path):
    p = tmp_path / "n.md"
    p.write_text("---\nname: n\ndescription: |\n  2026-01-01 old rule\n  2026-02-01 new rule\ntype: project\n---\nno dates\n")
    assert dated_lines(parse_note(p))["dates"] == ["2026-01-01", "2026-02-01"]


def test_ack_over_corrupt_file_warns(mem, capsys):
    (mem / ".cogscribe").mkdir()
    (mem / ".cogscribe" / "sweep-acks.json").write_text("{not json")
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", "a" * 64]) == 0
    assert "sweep-acks.json" in capsys.readouterr().err
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", "b" * 64]) == 0
    assert capsys.readouterr().err == ""  # a valid file merges silently
    assert json.loads((mem / ".cogscribe" / "sweep-acks.json").read_text()) == ["a" * 64, "b" * 64]


@pytest.mark.parametrize("bad", [["unknown-key"], ["a" * 12], ["A" * 64], ["a" * 65], ["a" * 64, "abc123"]])
def test_ack_refuses_malformed_keys_and_stores_nothing(mem, capsys, bad):
    acks = mem / ".cogscribe" / "sweep-acks.json"
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", *bad]) == 2
    res = capsys.readouterr()
    wrong = [k for k in bad if k != "a" * 64]
    assert res.err.splitlines() == [
        f"cogscribe curate sweep: not a candidate key (64 lowercase hex chars expected): {k}" for k in wrong]
    assert res.out == "" and not acks.exists()


def test_re_ack_of_a_current_key_names_it_again(mem, capsys):
    key = _sweep(mem, capsys)[0]["key"]
    for _ in range(2):
        assert main(["curate", "sweep", "--dir", str(mem), "--ack", key]) == 0
        assert capsys.readouterr().out.splitlines() == [f"acked {key[:12]} dated-lines api-access",
                                                       "acked 1 key(s); 1 stored"]


def test_ack_stores_keys_when_the_naming_sweep_fails(mem, capsys, monkeypatch):
    import cogscribe.sweep as sw

    def boom(*a, **k):
        raise ValueError("bad\nnote")

    monkeypatch.setattr(sw, "sweep", boom)
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", "a" * 64]) == 0
    res = capsys.readouterr()
    assert res.out == "acked 1 key(s); 1 stored\n"
    assert res.err == "cogscribe curate sweep: acked without naming candidates - ValueError: bad note\n"
    assert json.loads((mem / ".cogscribe" / "sweep-acks.json").read_text()) == ["a" * 64]


@needs_model
def test_neighbours_capped_and_ordered_by_raw_cosine(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "runner-off", "The build runner was switched off", "The build runner was switched off on 2026-12-10.")
    # Closest by raw cosine, but low importance + old date: recall's blended score ranks it down.
    (d / "runner-status.md").write_text(
        "---\nname: runner-status\ndescription: The build runner was switched off\ntype: reference\n"
        "updated: 2020-01-01\n---\nThe build runner was switched off.\n", encoding="utf-8")
    for i in range(8):  # weaker matches, top importance, dated today
        (d / f"runner-{i}.md").write_text(
            f"---\nname: runner-{i}\ndescription: Build runner how-to {i}\ntype: feedback\n"
            f"updated: {date.today().isoformat()}\n---\nRun job {i} on the build runner host.\n", encoding="utf-8")
    _write(d, "coffee", "The office coffee machine is on the third floor.")
    cands = [c for c in _sweep(d, capsys, "--subject") if c["name"] == "runner-off"]
    cos = [c["neighbour"]["cosine"] for c in cands]
    assert len(cands) == 5 and cos == sorted(cos, reverse=True)
    assert cands[0]["neighbour"]["name"] == "runner-status"


@pytest.mark.parametrize("flag", ["--json", "--subject"])
def test_ack_excludes_json_and_subject(mem, flag):
    with pytest.raises(SystemExit):
        main(["curate", "sweep", "--dir", str(mem), flag, "--ack", "k"])


@needs_model
def test_two_retiring_neighbours_pair_once(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "runner-off", "The build runner was switched off", "The build runner was switched off on 2026-12-10.")
    _write(d, "runner-gone", "The build runner was decommissioned", "The build runner was decommissioned in December.")
    pairs = [frozenset((c["name"], c["neighbour"]["name"])) for c in _sweep(d, capsys, "--subject")]
    assert pairs.count(frozenset(("runner-off", "runner-gone"))) == 1


def test_bad_note_fails_loud(mem, capsys):
    (mem / "bad.md").write_text("---\nname: bad\ndescription: [unclosed\n---\nx\n")
    assert main(["curate", "sweep", "--dir", str(mem), "--json"]) == 1
    assert "bad.md" in capsys.readouterr().err


@needs_model
def test_retired_subject_pairs_and_acks(mem, capsys):
    _write(mem, "staging-off", "Staging server status", "The staging server was switched off on 2026-12-10.")
    _write(mem, "staging-deploy", "How to deploy to the staging server",
           "Run the deploy script against the staging server host, then check its health page.")
    _write(mem, "staging-deploy-old", "How to deploy to the staging server",
           "Run the deploy script against the staging server host.", extra="invalidated_by: staging-off\n")
    _write(mem, "build-box-off", "Сборочная машина", "Сборочная машина выключена 2026-12-11.")
    _write(mem, "build-box-usage", "Как запускать сборки на сборочной машине",
           "Зайти по ssh на сборочную машину и запустить сборку скриптом build.sh.")
    _write(mem, "coffee", "The office coffee machine is on the third floor.")
    cands = _sweep(mem, capsys, "--subject")
    dated = [c["name"] for c in cands if c["kind"] == "dated-lines"]
    pairs = {(c["name"], c["neighbour"]["name"]) for c in cands if c["kind"] == "retired-subject"}
    assert "api-access" in dated
    assert ("staging-off", "staging-deploy") in pairs and ("build-box-off", "build-box-usage") in pairs
    assert all("staging-deploy-old" not in (a, b) for a, b in pairs)
    assert main(["curate", "sweep", "--dir", str(mem), "--ack", *[c["key"] for c in cands]]) == 0
    assert _sweep(mem, capsys, "--subject") == []
    p = mem / "staging-deploy.md"
    p.write_text(p.read_text() + "Ask in the channel first.\n")
    back = _sweep(mem, capsys, "--subject")
    assert ("staging-off", "staging-deploy") in {(c["name"], c["neighbour"]["name"]) for c in back}


# --- retired-identifier (SWEEP-2) -----------------------------------------------------------------

R_IDS = ["build-01.example.internal", "10.20.30.40", "old-cluster.kubeconfig"]


@pytest.fixture
def retired_store(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "build-host-off", "old build host decommissioned",
           "The old build host was decommissioned on 2026-12-01.",
           extra="retires: [build-01.example.internal, 10.20.30.40, old-cluster.kubeconfig]\n")
    # line 6 = first body line (5 frontmatter lines + opening/closing ---)
    _write(d, "ci-deploy", "How CI deploys", "Deploys run on build-01.example.internal via ssh.")
    _write(d, "cluster-access", "Cluster access",
           "Use the current kubeconfig.\n\nOld notes: KUBECONFIG=~/old-cluster.kubeconfig.")
    _write(d, "build-host-general", "Where the build host lives", "The build host runs the nightly jobs.")
    _write(d, "near-1", "near miss ip", "the scanner hit 10.20.30.401 again")
    _write(d, "near-2", "near miss host", "backup at build-01.example.internal.old and rebuild-01.example.internal")
    _write(d, "stale-copy", "stale", "ssh build-01.example.internal", extra="invalidated_by: build-host-off\n")
    _write(d, "infra", "infrastructure", "the gateway lives here")  # MEMORY.md's target (else index-invalid)
    (d / "MEMORY.md").write_text("# index\n\n- [Infra](infra.md) — gateway is 10.20.30.40.\n", encoding="utf-8")
    return d


def test_retired_identifier_sweep_lists_exact_hits_and_acks(retired_store, capsys):
    d = retired_store
    cands = _sweep(d, capsys)
    assert {c["kind"] for c in cands} == {"retired-identifier"}  # no retired-subject for a note with retires
    got = {c["name"]: c for c in cands}
    assert set(got) == {"ci-deploy", "cluster-access", "MEMORY.md"}
    assert all(c["retired_by"] == {"name": "build-host-off", "path": str(d / "build-host-off.md")} for c in cands)
    ci = got["ci-deploy"]
    assert ci["path"] == str(d / "ci-deploy.md") and "note" not in ci
    assert ci["identifiers"] == ["build-01.example.internal"]
    assert ci["lines"] == [{"line": 6, "text": "Deploys run on build-01.example.internal via ssh.",
                            "identifiers": ["build-01.example.internal"]}]
    assert [ln["line"] for ln in got["cluster-access"]["lines"]] == [8]  # below a blank line: file line number
    assert got["MEMORY.md"]["path"] == str(d / "MEMORY.md")
    assert [(ln["line"], ln["identifiers"]) for ln in got["MEMORY.md"]["lines"]] == [(3, ["10.20.30.40"])]
    assert not (d / ".cogscribe" / "index.npy").exists()  # model-free
    assert main(["curate", "sweep", "--dir", str(d), "--ack", *[c["key"] for c in cands]]) == 0
    assert _sweep(d, capsys) == []
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(d)]) == 0 and capsys.readouterr().out == ""


def test_retired_identifier_key_survives_extending_the_list(retired_store, capsys):
    d = retired_store
    keys = {c["key"] for c in _sweep(d, capsys)}
    r = d / "build-host-off.md"
    r.write_text(r.read_text().replace("old-cluster.kubeconfig]", "old-cluster.kubeconfig, never-used-host.internal]"))
    assert {c["key"] for c in _sweep(d, capsys)} == keys
    p = d / "ci-deploy.md"
    p.write_text(p.read_text() + "Also: ping 10.20.30.40.\n")  # hit note edited → candidate comes back re-keyed
    again = {c["name"]: c for c in _sweep(d, capsys)}
    assert again["ci-deploy"]["key"] not in keys
    assert again["ci-deploy"]["identifiers"] == ["10.20.30.40", "build-01.example.internal"]


def test_plain_render_of_retired_identifier(retired_store, capsys):
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(retired_store)]) == 0
    out = capsys.readouterr().out
    assert f"[retired-identifier] ci-deploy ({retired_store / 'ci-deploy.md'})" in out
    assert f"  retired by: build-host-off ({retired_store / 'build-host-off.md'})" in out and "6: Deploys run on" in out


@pytest.mark.parametrize("line,hit", [
    ("ssh build-01.example.internal.", True), ("at 10.20.30.40.\tthen", True), ("(10.20.30.40)", True),
    ("BUILD-01.EXAMPLE.INTERNAL works", True), ("10.20.30.40:8080", True),
    ("(on build-01.example.internal.)", True), ("`10.20.30.40.`", True), ("10.20.30.40., then", True),
    ("10.20.30.40.5", False), ("build-01.example.internal.-x", False),
    ("10.20.30.401", False), ("110.20.30.40", False), ("build-01.example.internal.old", False),
    ("rebuild-01.example.internal", False), ("build-01.example.internal_x", False), ("x.10.20.30.40", False),
])
def test_identifier_boundaries(line, hit):
    from cogscribe.sweep import matched_ids

    assert bool(matched_ids(line, ["build-01.example.internal", "10.20.30.40"])) == hit
    assert matched_ids("10.20.30.40", ["10.20.30.4"]) == []


def test_retires_parse_precedence_and_nested(tmp_path):
    top = _write(tmp_path, "a", "d", extra="retires: []\nmetadata:\n  retires: [old-host.internal]\n")
    nested = _write(tmp_path, "b", "d", extra="metadata:\n  retires: [old-host.internal]\n")
    none = _write(tmp_path, "c", "d")
    assert parse_note(top).retires == []
    assert parse_note(nested).retires == ["old-host.internal"]
    assert parse_note(none).retires is None
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "r", "host retired", "the host was retired", extra="metadata:\n  retires: [old-host.internal]\n")
    _write(d, "u", "uses it", "connect to old-host.internal")
    assert [c["name"] for c in sweep_mod(d)] == ["u"]


def sweep_mod(d):
    from cogscribe.sweep import sweep

    return sweep(d)


def test_scan_lines_line_numbers_and_frontmatter_keys(tmp_path):
    from cogscribe.sweep import scan_lines

    text = ("---\nname: n\ndescription: |\n  first host-a.internal\n  - dash line host-b.internal\n"
            "retires:\n- host-c.internal\n- host-d.internal\ntype: project\n---\nbody host-e.internal\n")
    got = [(i, ln.strip()) for i, ln in scan_lines(text) if ".internal" in ln]
    assert got == [(4, "first host-a.internal"), (5, "- dash line host-b.internal"), (11, "body host-e.internal")]
    flow = "---\ndescription: on host-a.internal\nretires: [host-c.internal]\n---\n"
    assert [i for i, ln in scan_lines(flow) if ".internal" in ln] == [2]
    assert [i for i, ln in scan_lines("no front host-a.internal\n\nx host-b.internal") if ".internal" in ln] == [1, 3]


@pytest.mark.parametrize("extra", ["retires: old-host.internal\n", "retires: [old-host.internal, 123456789012]\n",
                                   "metadata:\n  retires: [ab]\n", "retires:\n",
                                   "retires: # build-01.example.internal\n", "metadata:\n  retires: ~\n"])
def test_bad_retires_fails_the_sweep_loud(tmp_path, capsys, extra):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "r", "host gone", "gone", extra=extra)
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(d), "--json"]) == 1
    err = capsys.readouterr().err
    assert "r.md" in err and "retires" in err


def test_leading_rule_block_is_body_not_frontmatter(retired_store, capsys):
    from cogscribe.sweep import scan_lines

    assert scan_lines("---\nSee build-01.example.internal\n---\nx")[:2] == [(1, "---"), (2, "See build-01.example.internal")]
    (retired_store / "MEMORY.md").write_text("---\n- gateway 10.20.30.40\n---\n", encoding="utf-8")
    mem = [c for c in _sweep(retired_store, capsys) if c["name"] == "MEMORY.md"]
    assert [ln["line"] for ln in mem[0]["lines"]] == [2]


@pytest.fixture
def links_store(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "a-note", "links of every kind",
           "see [[infra-hosting]] for hosts\n"        # line 6: dangling, hint infra_hosting (separator drift)
           "and [[ghost-note]] too\n"                 # line 7: dangling, no hint
           "alias [[b-note|the b one]] resolves\n"    # line 8: alias to a live note
           "old [[old-note]] and [[custom-name]]\n"   # line 9: link-invalid + resolves by frontmatter name
           "again [[ghost-note]]")                     # line 10: same target, one candidate
    _write(d, "b-note", "the replacement")
    _write(d, "infra_hosting", "hosting")
    (d / "c-note.md").write_text("---\nname: custom-name\ndescription: named\ntype: project\n---\nbody\n")
    _write(d, "old-note", "the old fact", "points at [[nowhere]]", extra="invalidated_by: b-note\n")
    (d / "MEMORY.md").write_text("# index\n- [A](a-note.md) - ok\n- [Gone](gone.md) - missing\n"
                                 "- [Old](old-note.md) - invalidated\n")
    return d


def test_integrity_kinds_exact_hits_and_ack(links_store, capsys):
    cands = _sweep(links_store, capsys)
    got = sorted((c["kind"], c["name"], json.dumps(c.get("target")), json.dumps(c["lines"]), json.dumps(c.get("hint")))
                 for c in cands)
    a, idx = str(links_store / "a-note.md"), str(links_store / "MEMORY.md")
    old = {"name": "old-note", "path": str(links_store / "old-note.md"), "invalidated_by": "b-note"}
    want = sorted([
        ("dangling-link", "a-note", '"infra-hosting"', json.dumps([{"line": 6, "text": "see [[infra-hosting]] for hosts"}]),
         json.dumps({"link": "infra_hosting", "name": "infra_hosting", "path": str(links_store / "infra_hosting.md"),
                    "invalidated_by": None})),
        ("dangling-link", "a-note", '"ghost-note"', json.dumps([{"line": 7, "text": "and [[ghost-note]] too"},
                                                                {"line": 10, "text": "again [[ghost-note]]"}]), "null"),
        ("link-invalid", "a-note", json.dumps(old), json.dumps([{"line": 9, "text": "old [[old-note]] and [[custom-name]]"}]),
         "null"),
        ("index-invalid", "MEMORY.md", json.dumps({"file": "gone.md", "name": None, "path": None, "invalidated_by": None}),
         json.dumps([{"line": 3, "text": "- [Gone](gone.md) - missing"}]), "null"),
        ("index-invalid", "MEMORY.md", json.dumps({"file": "old-note.md", **old}),
         json.dumps([{"line": 4, "text": "- [Old](old-note.md) - invalidated"}]), "null"),
    ])
    assert got == want
    assert {c["path"] for c in cands} == {a, idx}
    assert main(["curate", "sweep", "--dir", str(links_store), "--ack", *[c["key"] for c in cands]]) == 0
    assert _sweep(links_store, capsys) == []
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(links_store)]) == 0 and capsys.readouterr().out == ""
    # an unrelated index line keeps index acks; editing the linking note brings its candidates back
    idx_p = links_store / "MEMORY.md"
    idx_p.write_text(idx_p.read_text() + "- [B](b-note.md) - new\n")
    assert _sweep(links_store, capsys) == []
    p = links_store / "a-note.md"
    p.write_text(p.read_text() + "more\n")
    assert sorted(c["kind"] for c in _sweep(links_store, capsys)) == ["dangling-link", "dangling-link", "link-invalid"]


def test_plain_render_of_integrity_kinds(links_store, capsys):
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(links_store)]) == 0
    out = capsys.readouterr().out
    assert "[dangling-link] a-note" in out and "hint: [[infra_hosting]]" in out and "| 7: and [[ghost-note]] too" in out
    assert "[link-invalid] a-note" in out and "old-note (invalidated by b-note)" in out
    assert "[index-invalid] MEMORY.md" in out and "gone.md (missing)" in out


def test_retired_subject_failure_keeps_other_kinds(links_store, capsys, monkeypatch):
    import cogscribe.sweep as sw

    _write(links_store, "runner", "the build runner was switched off")

    def boom(*a, **k):
        raise RuntimeError("no model")

    monkeypatch.setattr(sw, "recall", boom)
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(links_store), "--json", "--subject"]) == 0
    res = capsys.readouterr()
    cands = json.loads(res.out)
    assert len(cands) == 5 and "retired-subject" not in {c["kind"] for c in cands}
    assert res.err.strip() == "cogscribe curate sweep: retired-subject skipped - RuntimeError: no model"


@pytest.mark.parametrize("body,dangling", [
    ("see `[[ghost]]` syntax", []), ("```\n[[ghost]]\n```\nafter [[ghost2]]", ["ghost2"]),
    ("[[b-note#section]] and [[b-note.md]] and [[b-note.md#x|alias]]", []), ("[[ghost#sec]]", ["ghost"]),
])
def test_links_in_code_and_section_or_md_suffix(tmp_path, capsys, body, dangling):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "b-note", "b")
    _write(d, "a", "a", body)
    assert [c["target"] for c in _sweep(d, capsys)] == dangling


def test_live_stem_beats_invalidated_name(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    (d / "aaa.md").write_text("---\nname: target\ndescription: old\ntype: project\ninvalidated_by: target\n---\nx\n")
    _write(d, "target", "the live one")
    _write(d, "zz", "linker", "see [[target]]")
    assert _sweep(d, capsys) == []
    _write(d, "zz", "linker", "see [[aaa]]")
    assert [c["kind"] for c in _sweep(d, capsys)] == ["link-invalid"]


@pytest.mark.parametrize("line,dead", [
    ('- [A](gone.md "title")', True), ("- [A](<my gone.md>)", True), ("- [A](my%20gone.md)", True),
    ("- [A](<my note.md>)", False), ("- [A](my%20note.md#x)", False), ('- [A](b.md "t")', False),
])
def test_index_link_forms(tmp_path, capsys, line, dead):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "b", "b")
    (d / "my note.md").write_text("---\nname: my-note\ndescription: m\ntype: project\n---\nx\n")
    (d / "MEMORY.md").write_text(line + "\n")
    assert [c["kind"] for c in _sweep(d, capsys)] == (["index-invalid"] if dead else [])


def test_bad_note_during_retired_subject_stays_loud(links_store, capsys, monkeypatch):
    import cogscribe.sweep as sw
    from cogscribe.core import MemoryNoteError

    _write(links_store, "runner", "the build runner was switched off")

    def boom(*a, **k):
        raise MemoryNoteError("x.md: invalid YAML")

    monkeypatch.setattr(sw, "recall", boom)
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(links_store), "--json", "--subject"]) == 1
    assert "x.md: invalid YAML" in capsys.readouterr().err


@pytest.mark.parametrize("body,dangling", [
    ("```systemctl restart x``` fixes it\nthen [[ghost]]", ["ghost"]),      # one-line span opens no fence
    ("```\n~~~\n[[in-code]]\n```\nafter [[ghost]]", ["ghost"]),      # ~~~ inside ``` does not close it
    ("````\n```\n[[in-code]]\n````\n[[ghost]]", ["ghost"]),      # a shorter run does not close
    ("see [[#How to apply]] and [[ghost]]", ["ghost"]),                  # same-note heading link
    ("- ```bash\n  cmd [[in-code]]\n  ```\nsee [[ghost]]", ["ghost"]),  # fence opened on a list item
    ("1. ```sh\n   [[in-code]]\n   ```\nsee [[ghost]]", ["ghost"]),
    ("```\n- ```\n```\nsee [[ghost]]", ["ghost"]),                        # a list-marker line inside a block is code
    ("- ```bash\n  [[in-code]]\nsee [[ghost]]", ["ghost"]),              # unclosed list-item fence ends with the item
    ("```\n[[in-code]]\n\nstill code [[in-code2]]", []),                  # unclosed top-level fence runs to the end
])
def test_fences_and_heading_links(tmp_path, capsys, body, dangling):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "a", "a", body)
    assert [c["target"] for c in _sweep(d, capsys)] == dangling


def test_dangling_ack_returns_when_a_hint_appears_and_hint_flags_invalidated(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "a", "a", "later: [[infra-hosting]]")
    [c] = _sweep(d, capsys)
    assert c["hint"] is None
    assert main(["curate", "sweep", "--dir", str(d), "--ack", c["key"]]) == 0
    assert _sweep(d, capsys) == []
    _write(d, "infra_hosting", "hosting", extra="invalidated_by: hosting-v2\n")
    [c] = _sweep(d, capsys)
    assert c["hint"]["link"] == "infra_hosting" and c["hint"]["invalidated_by"] == "hosting-v2"
    # a live near match wins over the invalidated one, though its stem sorts after it in discovery order
    (d / "zz.md").write_text("---\nname: infra hosting\ndescription: live\ntype: project\n---\nx\n")
    assert _sweep(d, capsys)[0]["hint"] == {"link": "infra hosting", "name": "infra hosting",
                                             "path": str(d / "zz.md"), "invalidated_by": None}


def test_retired_subject_skip_is_one_line_and_catches_panics(links_store, capsys, monkeypatch):
    import cogscribe.sweep as sw

    _write(links_store, "runner", "the build runner was switched off")

    class PanicException(BaseException):
        pass

    def boom(*a, **k):
        raise PanicException("tokenizer\n  panicked at\n  src/lib.rs")

    monkeypatch.setattr(sw, "recall", boom)
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(links_store), "--json", "--subject"]) == 0
    res = capsys.readouterr()
    assert len(json.loads(res.out)) == 5
    assert res.err == "cogscribe curate sweep: retired-subject skipped - PanicException: tokenizer panicked at src/lib.rs\n"


def test_index_single_quoted_title_and_case_insensitive_fs(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "old-note", "old", extra="invalidated_by: b\n")
    (d / "MEMORY.md").write_text("- [G](gone.md 'title')\n- [O](Old-Note.md)\n")
    case_insensitive = (d / "OLD-NOTE.md").exists()
    got = [(c["lines"][0]["line"], c["target"]["name"]) for c in _sweep(d, capsys)]
    # line 2: the invalidated note on a case-insensitive fs (APFS default), a missing file otherwise
    assert got == [(1, None), (2, "old-note" if case_insensitive else None)]


# --- SWEEP-3: the recording note's own lines; retired-subject opt-in -------------------------------

REPLAY_STALE = {  # (note, stale line) the default sweep must list, 8 outside the recording note
    ("ci", "Deploys run on old-host.example.internal via ssh."), ("ci", "Fallback: ssh 10.20.30.40."),
    ("kube", "KUBECONFIG=~/.kube/old-cluster.kubeconfig kubectl get pods"),
    ("metrics", "Metrics scrape 10.20.30.40:9100."), ("disk", "The old-host.example.internal disk fills up weekly."),
    ("ru", "Сборки идут на old-host.example.internal."), ("laptops", "Copy old-cluster.kubeconfig to new laptops."),
    ("MEMORY.md", "- [Infra](infra.md) — gateway is 10.20.30.40."),
}


@pytest.fixture
def replay_store(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "old-infra-off", "old-host.example.internal and 10.20.30.40 decommissioned",
           "The old build host old-host.example.internal was decommissioned on 2026-12-01.\n"
           "10.20.30.40 is switched off too.\nRecipe: use ~/.kube/old-cluster.kubeconfig for the cluster.",
           extra="retires: [old-host.example.internal, 10.20.30.40, old-cluster.kubeconfig]\n")
    for name, line in sorted(REPLAY_STALE):
        if name != "MEMORY.md":  # ci gets two lines
            p = d / f"{name}.md"
            _write(d, name, f"{name} how-to", (p.read_text().split("---\n", 2)[2] if p.exists() else "") + line)
    _write(d, "near", "near misses", "scanner hit 10.20.30.401\nbackup at old-host.example.internal.bak\n"
           "rebuild-old-host.example.internal is new")
    _write(d, "stale-copy", "stale", "ssh old-host.example.internal", extra="invalidated_by: old-infra-off\n")
    _write(d, "infra", "infrastructure", "the gateway lives here")
    _write(d, "flag-off", "the beta flag is switched off", "выключить флаг new_checkout")  # marker, no retires
    (d / "MEMORY.md").write_text("# index\n\n- [Infra](infra.md) — gateway is 10.20.30.40.\n", encoding="utf-8")
    return d


def test_replay_shape_lists_9_of_9_with_own_recipe_line(replay_store, capsys, monkeypatch):
    import sys

    import cogscribe.sweep as sw

    calls = []
    monkeypatch.setattr(sw, "recall", lambda *a, **k: calls.append(a) or 1 / 0)
    monkeypatch.setitem(sys.modules, "onnxruntime", None)  # any model load would raise ImportError
    capsys.readouterr()
    assert main(["curate", "sweep", "--dir", str(replay_store), "--json"]) == 0
    res = capsys.readouterr()
    cands = json.loads(res.out)
    assert {c["kind"] for c in cands} == {"retired-identifier"} and calls == [] and res.err == ""
    got = {(c["name"], ln["text"]) for c in cands for ln in c["lines"]}
    own = ("old-infra-off", "Recipe: use ~/.kube/old-cluster.kubeconfig for the cluster.")
    assert got == REPLAY_STALE | {own}  # 9 of 9; R's description and its marker lines stay out
    mine = next(c for c in cands if c["name"] == "old-infra-off")
    assert mine["path"] == mine["retired_by"]["path"] and [ln["line"] for ln in mine["lines"]] == [9]
    assert main(["curate", "sweep", "--dir", str(replay_store), "--ack", mine["key"]]) == 0
    assert own not in {(c["name"], ln["text"]) for c in _sweep(replay_store, capsys) for ln in c["lines"]}


def test_subject_flag_runs_the_pairing(replay_store, capsys, monkeypatch):
    import cogscribe.sweep as sw

    monkeypatch.setattr(sw, "recall", lambda *a, **k: [])
    assert {c["kind"] for c in _sweep(replay_store, capsys, "--subject")} == {"retired-identifier"}

    def boom(*a, **k):
        raise RuntimeError("no model")

    monkeypatch.setattr(sw, "recall", boom)
    assert main(["curate", "sweep", "--dir", str(replay_store), "--json", "--subject"]) == 0
    assert "retired-subject skipped - RuntimeError: no model" in capsys.readouterr().err


def test_recording_note_description_is_not_scanned(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "host-swap", "old-host.example.internal replaced by new-host", "Use new-host for builds.",
           extra="retires: [old-host.example.internal]\n")
    assert _sweep(d, capsys) == []


# --- SWEEP-4: hit file first, line-scoped keys, own-note statement lines -----------------------------

@pytest.fixture
def ab_store(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "a", "bot and host retirement",
           "The bot user bot-x is disabled.\nhost old-host.example.internal STOPPED since 2026-12-01.\n"
           "use ssh old-host.example.internal for logs",
           extra="retires: [bot-x, old-host.example.internal]\n")
    _write(d, "b_note", "where logs live", "intro line\nLogs sit on old-host.example.internal.")
    (d / "MEMORY.md").write_text("# index\n\n- [A](a.md) — bot-x account\n", encoding="utf-8")
    return d


def test_hit_file_is_top_level_and_recording_note_is_retired_by(ab_store, capsys):
    d = ab_store
    got = {c["name"]: c for c in _sweep(d, capsys)}
    assert set(got) == {"a", "b_note", "MEMORY.md"}
    b = got["b_note"]
    assert b["path"] == str(d / "b_note.md") and b["retired_by"] == {"name": "a", "path": str(d / "a.md")}
    assert [(ln["line"], ln["text"]) for ln in b["lines"]] == [(7, "Logs sit on old-host.example.internal.")]
    # own note: the two statement lines are skipped (disabled / STOPPED since <date>), the recipe line stays
    assert [ln["text"] for ln in got["a"]["lines"]] == ["use ssh old-host.example.internal for logs"]
    assert got["a"]["path"] == got["a"]["retired_by"]["path"] == str(d / "a.md")


def test_ack_of_index_hit_survives_unrelated_index_edit_and_returns_on_matched_line_edit(ab_store, capsys):
    d = ab_store
    key = next(c["key"] for c in _sweep(d, capsys) if c["name"] == "MEMORY.md")
    assert main(["curate", "sweep", "--dir", str(d), "--ack", key]) == 0
    idx = d / "MEMORY.md"
    idx.write_text(idx.read_text() + "- [B](b_note.md) — where logs live\n", encoding="utf-8")
    other = d / "b_note.md"
    other.write_text(other.read_text().replace("intro line", "intro line, reworded"), encoding="utf-8")
    assert "MEMORY.md" not in {c["name"] for c in _sweep(d, capsys)}  # unrelated lines changed: still acked
    idx.write_text(idx.read_text().replace("bot-x account", "bot-x user"), encoding="utf-8")
    assert "MEMORY.md" in {c["name"] for c in _sweep(d, capsys)}  # the matched line changed: back


def test_own_note_statement_lines_skipped_only_in_the_recording_note(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "r", "host retirement", "old-host.example.internal moved to new-host\n"
           "old-host.example.internal остановлен\nconnect to old-host.example.internal",
           extra="retires: [old-host.example.internal]\n")
    _write(d, "o", "other", "old-host.example.internal was removed")  # another note: a stale line, listed
    got = {(c["name"], ln["text"]) for c in _sweep(d, capsys) for ln in c["lines"]}
    assert got == {("r", "connect to old-host.example.internal"), ("o", "old-host.example.internal was removed")}


def test_same_name_same_line_in_two_files_get_distinct_keys(tmp_path, capsys):
    d = tmp_path / "memory"
    (d / "sub").mkdir(parents=True)
    _write(d, "r", "host retirement", "gone", extra="retires: [old-host.example.internal]\n")
    for p in (d / "twin.md", d / "sub" / "twin.md"):
        p.write_text("---\nname: twin\ndescription: d\ntype: project\n---\nssh old-host.example.internal\n")
    keys = [c["key"] for c in _sweep(d, capsys)]
    assert len(keys) == 2 and len(set(keys)) == 2


def test_remote_is_not_a_deletion_statement(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "r", "host retirement", "Удалённый доступ: ssh old-host.example.internal\n"
           "old-host.example.internal удалён\nудаленный old-host.example.internal",
           extra="retires: [old-host.example.internal]\n")
    got = [ln["text"] for c in _sweep(d, capsys) for ln in c["lines"]]
    assert got == ["Удалённый доступ: ssh old-host.example.internal", "удаленный old-host.example.internal"]


# --- SWEEP-5: the recording note's own index line ---------------------------------------------------

def test_recording_notes_index_statement_line_is_skipped(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "retiring", "host retirement", "gone", extra="retires: [old-host.example.internal]\n")
    _write(d, "other", "ci", "builds")
    (d / "MEMORY.md").write_text(
        "# index\n- [X](retiring.md) — old-host.example.internal disabled\n"   # own statement: skipped
        "- [Y](other.md) — runs on old-host.example.internal\n"                # another note's line: hit
        "- [X](<retiring.md>) — old-host.example.internal notes\n"             # own line, no statement word: hit
        "- [Z](other.md) — old-host.example.internal disabled\n"               # statement, other target: hit
        "- [G](gone.md) — old-host.example.internal disabled\n"                # missing target: hit
        "- [X](retiring.md), [Y](other.md) — old-host.example.internal disabled\n"  # also another note: hit
        "- [X](retiring.md#a), [X](./retiring.md) — old-host.example.internal moved\n", encoding="utf-8")  # skipped
    mem = [c for c in _sweep(d, capsys) if c["name"] == "MEMORY.md" and c["kind"] == "retired-identifier"]
    assert [ln["line"] for ln in mem[0]["lines"]] == [3, 4, 5, 6, 7]


def test_statement_word_in_the_link_target_is_not_a_statement(tmp_path, capsys):
    d = tmp_path / "memory"
    d.mkdir()
    _write(d, "old-host-decommissioned", "host retirement", "gone", extra="retires: [old-host.example.internal]\n")
    (d / "MEMORY.md").write_text(
        "# index\n- [Old host](old-host-decommissioned.md) — ssh old-host.example.internal for logs\n"  # recipe: hit
        "- [Old host](old-host-decommissioned.md) — old-host.example.internal stopped\n", encoding="utf-8")  # skipped
    mem = [c for c in _sweep(d, capsys) if c["name"] == "MEMORY.md"]
    assert [ln["line"] for ln in mem[0]["lines"]] == [2]


def test_links_to_treats_a_nul_target_as_unresolvable(tmp_path):
    from cogscribe import sweep

    note = tmp_path / "a.md"
    note.write_text("x")
    assert sweep._links_to(tmp_path, "- [x](a%00b.md) - odd", note) is False
    assert sweep._links_to(tmp_path, "- [A](a.md) - ok", note) is True
