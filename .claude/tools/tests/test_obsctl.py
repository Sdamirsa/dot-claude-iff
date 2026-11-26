#!/usr/bin/env python3
"""test_obsctl.py - tests for obsctl.py, the OBSERVE spine CLI.

Every test drives obsctl through its public `main(argv)` entry point (in-process, stdout
captured) against the FixtureCase scratch project + record root, exactly like a real
ritual invocation would - never by poking at private module state directly.
"""

from __future__ import annotations

import gzip
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

# This file's own directory must be on sys.path BEFORE `from _fixture import ...` - _fixture
# only adds .claude/tools (for _lib), not .claude/tools/tests itself. Matching the convention
# in test_hooks.py/test_statectl.py keeps this module importable standalone (e.g. `python3 -m
# unittest tests.test_obsctl` or `-p test_obsctl.py`), not only as a side effect of some other
# test module happening to run first in the same process during full-suite discovery.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _fixture import FixtureCase, TOOLS_DIR  # noqa: E402

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import _lib  # noqa: E402
import obsctl  # noqa: E402


def run(argv: list) -> tuple[int, str]:
    """Call obsctl.main in-process, capturing stdout. Returns (exit_code, stdout_text)."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = obsctl.main(argv)
    return rc, buf.getvalue()


def yesterday() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")


def two_days_ago() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")


class SealAllowlistTest(FixtureCase):
    """1. Seal must drop any key not in seal_allowlist - a secret-bearing field must never
    survive into the (committed-adjacent, widely-read) segment, only into raw."""

    def test_drops_non_allowlisted_keys_but_keeps_them_in_raw(self):
        date = yesterday()
        secret = "sk-live-totally-real-secret-abc123"
        self.spool_event(
            session="s1",
            _obs_ts=f"{date}T12:00:00Z",
            hook_event_name="PostToolUse",
            tool_name="Bash",
            tool_response={"secret": secret},
            prompt="do the thing with the secret " + secret,
        )
        rc, out = run(["seal"])
        self.assertEqual(rc, 0)
        self.assertIn("OBS_OK", out)

        seg_path = self.record / "segments" / f"{date}.jsonl"
        self.assertTrue(seg_path.exists())
        seg_text = seg_path.read_text(encoding="utf-8")
        self.assertNotIn("tool_response", seg_text)
        self.assertNotIn("prompt", seg_text)
        self.assertNotIn(secret, seg_text)
        events = _lib.read_jsonl(seg_path)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].get("tool_name"), "Bash")  # allowlisted key survives

        # raw (sealed-raw) is gzipped by default (compact_sealed_raw: true in the shipped
        # config) and MUST still carry the full original event, secret included.
        raw_path = self.record / "sealed-raw" / f"{date}.jsonl.gz"
        self.assertTrue(raw_path.exists())
        with gzip.open(raw_path, "rt", encoding="utf-8") as fh:
            raw_text = fh.read()
        self.assertIn(secret, raw_text)
        self.assertIn("tool_response", raw_text)


class SealIdempotentTest(FixtureCase):
    """2. Sealing the same event twice must not duplicate it in the segment."""

    def test_seal_twice_same_count(self):
        date = yesterday()
        ev = {"_obs_ts": f"{date}T08:00:00Z", "_obs_source": "hook",
              "hook_event_name": "SessionStart", "session_id": "dup-session"}
        self.spool_event(session="s1", **ev)
        rc, _ = run(["seal"])
        self.assertEqual(rc, 0)
        seg_path = self.record / "segments" / f"{date}.jsonl"
        first_count = len(_lib.read_jsonl(seg_path))
        self.assertEqual(first_count, 1)

        rc, _ = run(["seal"])  # nothing new in spool: must be a true no-op
        self.assertEqual(rc, 0)
        self.assertEqual(len(_lib.read_jsonl(seg_path)), first_count)

        # Re-append the SAME identity into spool for the same already-sealed date (as if a
        # duplicate capture occurred) and seal again - identity-based dedupe must still
        # catch it, exercising the actual dedupe logic rather than "nothing left to do".
        self.spool_event(session="s2", **ev)
        rc, _ = run(["seal"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(_lib.read_jsonl(seg_path)), first_count)

    def test_a_late_event_merges_into_a_sealed_read_only_segment(self):
        """Segments are sealed 0444. On Windows, replacing a read-only file is "Access is
        denied", so a late event for an already sealed day crashed the seal there."""
        import stat
        date = yesterday()
        self.spool_event(session="s1", _obs_ts=f"{date}T08:00:00Z",
                         hook_event_name="SessionStart", session_id="early")
        self.assertEqual(run(["seal"])[0], 0)
        seg_path = self.record / "segments" / f"{date}.jsonl"
        self.assertFalse(os.stat(seg_path).st_mode & stat.S_IWRITE, "sealed read-only")
        self.spool_event(session="s2", _obs_ts=f"{date}T23:00:00Z",
                         hook_event_name="Stop", session_id="late")
        self.assertEqual(run(["seal"])[0], 0)
        self.assertEqual(len(_lib.read_jsonl(seg_path)), 2)
        self.assertFalse(os.stat(seg_path).st_mode & stat.S_IWRITE, "read-only again")


class RawPreservedRetentionTest(FixtureCase):
    """3. Raw is preserved verbatim in sealed-raw, and retention_days: 0 never deletes."""

    def test_raw_preserved_and_zero_retention_never_deletes(self):
        old_date = two_days_ago()
        marker = "raw-preserved-marker-xyz"
        self.spool_event(
            session="s1", _obs_ts=f"{old_date}T00:00:00Z",
            hook_event_name="SessionStart", session_id="keepme",
            some_unallowlisted_field=marker,
        )
        cfg = _lib.load_config("observe")
        self.assertEqual(cfg.get("retention_days", 0), 0)  # shipped default

        run(["seal"])
        raw_path = self.record / "sealed-raw" / f"{old_date}.jsonl.gz"
        self.assertTrue(raw_path.exists())
        with gzip.open(raw_path, "rt", encoding="utf-8") as fh:
            self.assertIn(marker, fh.read())

        # seal again (retention runs every seal) - the old raw must still be there
        run(["seal"])
        self.assertTrue(raw_path.exists())
        with gzip.open(raw_path, "rt", encoding="utf-8") as fh:
            self.assertIn(marker, fh.read())


class CostTest(FixtureCase):
    """4. Cost formula: unknown model -> known:false/usd null; a model priced for only ONE
    of its two used classes -> that class prices, the other lands in unpriced_classes, and
    nothing is silently zeroed into a false-looking total."""

    def _seal_one_model_event(self, date: str, model: str, input_tokens: int, output_tokens: int):
        self.spool_event(
            session="s1", _obs_ts=f"{date}T00:00:00Z",
            hook_event_name="llm.usage", session_id="cost-session",
            **{
                "gen_ai.request.model": model,
                "gen_ai.usage.input_tokens": input_tokens,
                "gen_ai.usage.output_tokens": output_tokens,
            },
        )

    def test_unknown_model_reports_unknown(self):
        date = yesterday()
        self._seal_one_model_event(date, "mystery-model", 1000, 500)
        prices = _lib.load_config("model-prices")
        self.assertEqual(prices.get("per_million_tokens"), {})  # shipped empty

        run(["seal"])
        rc, _ = run(["rollup", "--date", date])
        self.assertEqual(rc, 0)
        rollup = _lib.read_json(self.root / ".claude-iff" / "obs" / "rollups" / f"{date}.json")
        cost = rollup["cost"]
        self.assertFalse(cost["known"])
        self.assertIsNone(cost["usd"])
        self.assertIn("mystery-model", cost["unknown_models"])

    def test_partially_priced_model_prices_one_class_and_flags_the_other(self):
        date = yesterday()
        self._seal_one_model_event(date, "priced-model", 1_000_000, 1_000_000)
        # price ONLY the input class for this model - output is deliberately left unpriced
        self.write_config("model-prices", {
            "version": 1, "currency": "USD",
            "per_million_tokens": {"priced-model": {"input": 3.0}},
        })

        run(["seal"])
        rc, _ = run(["rollup", "--date", date])
        self.assertEqual(rc, 0)
        rollup = _lib.read_json(self.root / ".claude-iff" / "obs" / "rollups" / f"{date}.json")
        cost = rollup["cost"]
        self.assertTrue(cost["known"])  # the model itself IS in the price table
        self.assertEqual(cost["unknown_models"], [])
        self.assertIn("priced-model:output", cost["unpriced_classes"])
        self.assertNotIn("priced-model:input", cost["unpriced_classes"])
        # 1,000,000 input tokens * $3.0 / 1e6 == $3.00 exactly; output contributes nothing
        # (not zero-guessed silently - it's recorded above in unpriced_classes)
        self.assertEqual(cost["usd"], 3.0)


class IngestTest(FixtureCase):
    """5. Transcript ingest: rglob (not top-level glob) finds nested subagent transcripts,
    the cursor is incremental across runs, and a shrunk file resets the cursor."""

    def setUp(self):
        super().setUp()
        self.projects_root = Path(self._tmp.name) / "fake-claude-projects"
        self.slug = obsctl._project_slug(self.root)
        self.proj_dir = self.projects_root / self.slug
        self.proj_dir.mkdir(parents=True, exist_ok=True)
        self.write_config("observe", {
            **_lib.load_config("observe"),
            "ingest": {
                "roots": [str(self.projects_root)],
                "copy_verbatim": True,
                "max_files_per_run": 0,
            },
        })

    @staticmethod
    def _usage_line(message_id: str, input_tokens: int, output_tokens: int, session: str = "sess-1") -> str:
        rec = {
            "type": "assistant",
            "sessionId": session,
            "timestamp": "2026-08-20T00:00:00Z",
            "isSidechain": False,
            "message": {
                "id": message_id,
                "model": "claude-x",
                "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
            },
        }
        return json.dumps(rec)

    def test_nested_subagent_transcript_is_counted(self):
        session_dir = self.proj_dir / "session-1"
        session_dir.mkdir(parents=True, exist_ok=True)
        (session_dir / "main.jsonl").write_text(self._usage_line("msg-main-1", 100, 10) + "\n")

        subagent_dir = session_dir / "subagents"
        subagent_dir.mkdir(parents=True, exist_ok=True)
        (subagent_dir / "agent-x.jsonl").write_text(
            self._usage_line("msg-sub-1", 200, 20, session="sess-1") + "\n")

        rc, out = run(["ingest"])
        self.assertEqual(rc, 0)
        self.assertIn("OBS_OK", out)
        self.assertIn("files_scanned=2", out)
        self.assertIn("new_events=2", out)
        self.assertIn("tokens_input=300", out)   # 100 + 200: nested file WAS counted
        self.assertIn("tokens_output=30", out)   # 10 + 20

        spool_events = _lib.read_jsonl(self.record / "spool" / "ingest.jsonl")
        message_ids = {e.get("message_id") for e in spool_events}
        self.assertEqual(message_ids, {"msg-main-1", "msg-sub-1"})

        mirrored_sub = self.record / "raw" / "transcripts" / self.slug / "session-1" / "subagents" / "agent-x.jsonl"
        self.assertTrue(mirrored_sub.exists())

    def test_subagent_meta_names_the_agent_type(self):
        """Claude Code writes agent-<id>.meta.json (agentType) beside a sub-agent transcript;
        ingest carries the type, the agent id and is_subagent onto each usage event, and seal
        keeps them, which is what `report --by agent` groups on."""
        session_dir = self.proj_dir / "session-9"
        sub = session_dir / "subagents"
        sub.mkdir(parents=True, exist_ok=True)
        (session_dir.parent / "session-9.jsonl").write_text(self._usage_line("m-main", 10, 1) + "\n")
        rec = json.loads(self._usage_line("m-sub", 20, 2))
        rec.update({"isSidechain": True, "agentId": "abc123"})
        (sub / "agent-abc123.jsonl").write_text(json.dumps(rec) + "\n")
        (sub / "agent-abc123.meta.json").write_text(json.dumps({"agentType": "builder",
                                                                "model": "opus"}))
        rc, _ = run(["ingest"])
        self.assertEqual(rc, 0)
        events = {e["message_id"]: e for e in _lib.read_jsonl(self.record / "spool" / "ingest.jsonl")}
        self.assertEqual((events["m-sub"]["agent_type"], events["m-sub"]["agent_id"],
                          events["m-sub"]["is_subagent"]), ("builder", "abc123", True))
        self.assertNotIn("agent_type", events["m-main"])
        self.assertIs(events["m-main"]["is_subagent"], False)

        run(["seal", "--date", "2026-08-20"])
        sealed = _lib.read_jsonl(self.record / "segments" / "2026-08-20.jsonl")
        by_id = {e.get("agent_id"): e for e in sealed}
        self.assertEqual(by_id["abc123"]["agent_type"], "builder")
        self.assertIs(by_id[None]["is_subagent"], False, "the allowlist keeps the lead marker")

    def test_second_run_adds_nothing(self):
        session_dir = self.proj_dir / "session-2"
        session_dir.mkdir(parents=True, exist_ok=True)
        (session_dir / "main.jsonl").write_text(self._usage_line("msg-a", 5, 5) + "\n")

        rc, out1 = run(["ingest"])
        self.assertEqual(rc, 0)
        self.assertIn("new_events=1", out1)

        rc, out2 = run(["ingest"])
        self.assertEqual(rc, 0)
        self.assertIn("new_events=0", out2)
        self.assertIn("files_scanned=1", out2)  # the file is still scanned, just yields nothing new

    def test_shrunk_file_resets_cursor(self):
        session_dir = self.proj_dir / "session-3"
        session_dir.mkdir(parents=True, exist_ok=True)
        f = session_dir / "main.jsonl"
        f.write_text(
            self._usage_line("msg-1", 1, 1) + "\n" +
            self._usage_line("msg-2", 2, 2) + "\n" +
            self._usage_line("msg-3", 3, 3) + "\n"
        )
        rc, out = run(["ingest"])
        self.assertIn("new_events=3", out)

        # simulate rotation: the file is replaced by a smaller one with fresh content
        f.write_text(self._usage_line("msg-rotated", 9, 9) + "\n")
        rc, out = run(["ingest"])
        self.assertEqual(rc, 0)
        self.assertIn("new_events=1", out)  # cursor reset to 0, re-read from the start
        spool_events = _lib.read_jsonl(self.record / "spool" / "ingest.jsonl")
        message_ids = [e.get("message_id") for e in spool_events]
        self.assertIn("msg-rotated", message_ids)


class ReportByAgentTest(FixtureCase):
    """`report --by agent`: tokens grouped by agent type, the main session as `lead`, a type
    joined through agent_id when only the SubagentStart/Stop event names it, and rows with no
    identity under `unknown` - counted, never dropped."""

    def _usage(self, date: str, output: int, **identity) -> None:
        self._n = getattr(self, "_n", 0) + 1  # a distinct identity per event, as capture stamps
        self.spool_event(session="s1", _obs_ts=f"{date}T09:00:00Z", _obs_source="transcript",
                         hook_event_name="llm.usage", _obs_uid=f"{self._n}-test",
                         **{"gen_ai.request.model": "claude-x", "gen_ai.usage.input_tokens": 1,
                            "gen_ai.usage.output_tokens": output}, **identity)

    def rows(self, out: str) -> dict:
        table = {}
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) == 5 and parts[1].isdigit():
                table[parts[0]] = {"events": int(parts[1]), "output": int(parts[3])}
        return table

    def test_tokens_group_by_agent_type(self):
        date = yesterday()
        self._usage(date, 100, is_subagent=False)
        self._usage(date, 40, is_subagent=False)
        self._usage(date, 500, is_subagent=True, agent_type="builder", agent_id="b1")
        self._usage(date, 30, is_subagent=True, agent_id="s1")  # type only on the hook event
        self.spool_event(session="s1", _obs_ts=f"{date}T09:30:00Z", _obs_source="hook",
                         hook_event_name="SubagentStop", agent_type="scout", agent_id="s1")
        self._usage(date, 7)  # sealed before identity was kept: no marker at all
        self.spool_event(session="s1", _obs_ts=f"{date}T08:00:00Z", _obs_source="hook",
                         hook_event_name="SessionStart")
        run(["seal"])
        rc, out = run(["report", "--by", "agent"])
        self.assertEqual(rc, 0)
        self.assertIn("OBS_OK", out)
        table = self.rows(out)
        self.assertEqual(table["lead"], {"events": 3, "output": 140})
        self.assertEqual(table["builder"], {"events": 1, "output": 500})
        self.assertEqual(table["scout"], {"events": 2, "output": 30})
        self.assertEqual(table["unknown"], {"events": 1, "output": 7})
        self.assertIn("counted, not dropped", out)

    def test_the_other_groupings_still_work(self):
        date = yesterday()
        self._usage(date, 9, is_subagent=False)
        run(["seal"])
        for by in ("model", "day", "session"):
            with self.subTest(by=by):
                rc, out = run(["report", "--by", by])
                self.assertEqual(rc, 0)
                self.assertNotIn("unknown:", out)


class StoryContractTest(FixtureCase):
    """6. story output validates against STORY_CONTRACT; t_tokens_cum is monotonically
    non-decreasing across points."""

    def test_story_matches_contract_and_clock_is_monotonic(self):
        d1 = two_days_ago()
        d2 = yesterday()
        for date, out_tokens in ((d1, 100), (d2, 250)):
            self.spool_event(
                session="s1", _obs_ts=f"{date}T00:00:00Z",
                hook_event_name="llm.usage", session_id="story-session",
                **{"gen_ai.request.model": "claude-x", "gen_ai.usage.output_tokens": out_tokens},
            )
        run(["seal"])
        for date in (d1, d2):
            rc, _ = run(["rollup", "--date", date])
            self.assertEqual(rc, 0)

        self.journal("milestone", id="m1", title="shipped obsctl")

        rc, out = run(["story"])
        self.assertEqual(rc, 0)
        self.assertIn("OBS_OK", out)

        feed = _lib.read_json(self.root / ".claude" / "state" / "story-feed.json")
        self.assertTrue(obsctl.validate_story_contract(feed))
        self.assertTrue(obsctl.validate_story_contract(feed, obsctl.STORY_CONTRACT))

        cum = [p["t_tokens_cum"] for p in feed["points"]]
        self.assertEqual(cum, sorted(cum))  # monotonically non-decreasing
        self.assertEqual(len(feed["points"]), 2)
        self.assertEqual(feed["points"][0]["t_tokens_cum"], 100)
        self.assertEqual(feed["points"][1]["t_tokens_cum"], 350)
        self.assertEqual(feed["clock"]["tokens_max"], 350)
        self.assertTrue(any(m["kind"] == "milestone" for m in feed["markers"]))

    def test_contract_rejects_a_broken_feed(self):
        broken = {"v": 1, "generated_at": "x", "clock": {"wall_min": "", "wall_max": ""},
                  "points": [], "markers": []}  # clock.tokens_max missing
        self.assertFalse(obsctl.validate_story_contract(broken))


class AnchorAndSelftestTest(FixtureCase):
    def test_anchor_hashes_match_segments(self):
        date = yesterday()
        self.spool_event(session="s1", _obs_ts=f"{date}T00:00:00Z",
                          hook_event_name="SessionStart", session_id="anchor-session")
        run(["seal"])
        rc, out = run(["anchor"])
        self.assertEqual(rc, 0)
        self.assertIn("OBS_OK", out)
        anchor = _lib.read_json(self.root / ".claude-iff" / "obs" / "anchor.json")
        seg_path = self.record / "segments" / f"{date}.jsonl"
        entry = next(c for c in anchor["chain"] if c["date"] == date)
        self.assertEqual(entry["sha256"], _lib.sha256_file(seg_path))
        self.assertEqual(anchor["last_sealed_date"], date)

    def test_selftest_does_not_touch_live_record(self):
        marker_dir = self.record / "spool"
        marker_dir.mkdir(parents=True, exist_ok=True)
        sentinel = marker_dir / "sentinel.jsonl"
        _lib.append_jsonl(sentinel, {"_obs_ts": "2020-01-01T00:00:00Z", "keep": True})

        rc, out = run(["selftest"])
        self.assertIn(rc, (0, 1))
        self.assertIn("OBS_", out)
        # the live record's spool sentinel must be untouched by an isolated selftest
        self.assertTrue(sentinel.exists())
        self.assertEqual(len(_lib.read_jsonl(sentinel)), 1)
        # env must be restored to the live fixture values after selftest returns
        import os
        self.assertEqual(os.environ.get("CLAUDE_PROJECT_DIR"), str(self.root))
        self.assertEqual(os.environ.get("CLAUDE_IFF_RECORD_ROOT"), str(self.record))


class ProjectSlugTest(FixtureCase):
    """Claude Code names ~/.claude/projects/<slug> by turning every non-alphanumeric into '-':
    a Linux project at .../my_repo sits as ...-my-repo. The old rule
    converted only '/ . : \\' and so read nothing for any path with an underscore or a space."""

    def test_every_non_alphanumeric_becomes_a_dash(self):
        root = Path(self._tmp.name) / "my_repo v2"
        root.mkdir()
        slug = obsctl._project_slug(root)
        self.assertTrue(slug.endswith("-my-repo-v2"), slug)
        self.assertRegex(slug, r"\A[A-Za-z0-9-]+\Z")

    def _ingest_from(self, dirname: str) -> str:
        projects = Path(self._tmp.name) / "projects"
        session = projects / dirname / "s1"
        session.mkdir(parents=True)
        (session / "t.jsonl").write_text(IngestTest._usage_line("m-1", 5, 7) + "\n")
        self.write_config("observe", {**_lib.load_config("observe"), "ingest": {
            "roots": [str(projects)], "copy_verbatim": False, "max_files_per_run": 0}})
        rc, out = run(["ingest"])
        self.assertEqual(rc, 0)
        return out

    def test_ingest_reads_the_alphanumeric_slug_dir(self):
        out = self._ingest_from(obsctl._project_slug(self.root))
        self.assertIn("files_scanned=1", out)
        self.assertIn("tokens_output=7", out)

    def test_ingest_still_reads_a_legacy_slug_dir(self):
        out = self._ingest_from(obsctl._legacy_project_slug(self.root))
        self.assertIn("files_scanned=1", out)


class TwoMachinesTest(FixtureCase):
    """One repo worked from two machines: each seals into its own record, and the committed
    anchor and rollups keep both records' parts instead of the last writer's alone. A record
    is named by RECORD_ROOT/record-id, not by user|host, so a renamed host changes nothing."""

    def setUp(self):
        super().setUp()
        self.record_a = self.record
        self.record_b = Path(self._tmp.name) / "other_machine_record"
        self.anchor_path = self.root / ".claude-iff" / "obs" / "anchor.json"
        self.rollups = self.root / ".claude-iff" / "obs" / "rollups"

    def use(self, record: Path):
        import os
        os.environ["CLAUDE_IFF_RECORD_ROOT"] = str(record)
        self.record = record

    def seal_one(self, date: str, session: str):
        self.spool_event(session=session, _obs_ts=f"{date}T01:00:00Z",
                         hook_event_name="SessionStart", session_id=session)
        self.assertEqual(run(["seal"])[0], 0)

    def legacy_anchor_from(self, record: Path):
        """The anchor as the pre-upgrade writer left it: record's whole chain, untagged."""
        chain = [{"date": seg.stem, "sha256": _lib.sha256_file(seg),
                  "events": len(_lib.read_jsonl(seg))}
                 for seg in sorted((record / "segments").glob("*.jsonl"))]
        self.anchor_path.parent.mkdir(parents=True, exist_ok=True)
        _lib.atomic_write_json(self.anchor_path, {"chain": chain})

    def test_record_id_is_written_once_and_read_only_callers_never_create_it(self):
        self.assertIsNone(_lib.record_id())
        self.assertFalse((self.record / "record-id").exists())
        rid = _lib.record_id(create=True)
        self.assertRegex(rid, r"\A[0-9a-f]{12}\Z")
        self.assertEqual(_lib.record_id(create=True), rid)
        self.use(self.record_b)
        self.assertNotEqual(_lib.record_id(create=True), rid, "one id per record")

    def test_anchor_keeps_the_other_records_chain_and_each_verifies_its_own(self):
        d1, d2 = two_days_ago(), yesterday()
        self.seal_one(d1, "win-1")
        self.assertEqual(run(["anchor"])[0], 0)
        rid_a = _lib.record_id()
        self.use(self.record_b)
        self.seal_one(d2, "linux-1")
        rc, out = run(["anchor"])
        self.assertEqual(rc, 0)
        self.assertIn("sealed_elsewhere=1", out)
        anchor = _lib.read_json(self.anchor_path)
        rid_b = _lib.record_id()
        self.assertEqual({(e["date"], e["record"]) for e in anchor["chain"]},
                         {(d1, rid_a), (d2, rid_b)})
        self.assertEqual((anchor["last_sealed_date"], anchor["record"]), (d2, rid_b))
        self.assertEqual(obsctl._verify_real_anchor_counts()[:3], (True, False, 1))
        self.use(self.record_a)
        self.assertEqual(obsctl._verify_real_anchor_counts()[:3], (True, False, 1))
        seg = self.record_a / "segments" / f"{d1}.jsonl"
        seg.chmod(0o644)
        seg.write_text(seg.read_text() + "{}\n")
        self.assertFalse(obsctl._verify_real_anchor_counts()[0], "A's own edit is caught on A")

    def test_a_renamed_host_is_still_the_same_record(self):
        from unittest import mock
        day = yesterday()
        self.seal_one(day, "s-1")
        self.assertEqual(run(["rollup"])[0], 0)
        self.assertEqual(run(["anchor"])[0], 0)
        with mock.patch.object(_lib, "machine_fingerprint", return_value="0123456789ab"):
            self.assertEqual(run(["rollup"])[0], 0)
            self.assertEqual(run(["anchor"])[0], 0)
        r = _lib.read_json(self.rollups / f"{day}.json")
        self.assertEqual((r["events"]["total"], len(r["records"])), (1, 1), "no double count")
        self.assertEqual(len(_lib.read_json(self.anchor_path)["chain"]), 1)

    def test_the_untagged_chain_stays_strict_on_the_record_that_wrote_it(self):
        d1, d2 = two_days_ago(), yesterday()
        self.seal_one(d1, "win-1")
        self.seal_one(d2, "win-2")
        self.legacy_anchor_from(self.record_a)
        self.assertEqual(obsctl._verify_real_anchor_counts()[:3], (True, False, 0))
        gone = self.record_a / "segments" / f"{d1}.jsonl"
        gone.chmod(0o644)  # sealed 0444; Windows refuses to delete a read-only file
        gone.unlink()
        self.assertFalse(obsctl._verify_real_anchor_counts()[0],
                         "a segment deleted from the record that wrote the chain still FAILS")

    def test_the_untagged_chain_is_claimed_by_its_record_and_tagged(self):
        d1 = two_days_ago()
        self.seal_one(d1, "win-1")
        self.legacy_anchor_from(self.record_a)
        self.assertEqual(run(["anchor"])[0], 0)
        chain = _lib.read_json(self.anchor_path)["chain"]
        self.assertEqual([(e["date"], e["record"]) for e in chain], [(d1, _lib.record_id())])

    def test_another_records_untagged_chain_is_kept_even_on_a_shared_date(self):
        day = yesterday()
        self.seal_one(day, "win-1")
        self.legacy_anchor_from(self.record_a)
        legacy = _lib.read_json(self.anchor_path)["chain"][0]
        self.use(self.record_b)
        self.seal_one(day, "linux-1")  # both machines worked that day
        ok, warn, elsewhere, notes = obsctl._verify_real_anchor_counts()
        self.assertEqual((ok, warn, elsewhere), (True, True, 0),
                         "unattributable (another machine's day, or this record's edited one): "
                         "a WARN, neither a FAIL nor a silent pass")
        self.assertIn("another machine sealed it", notes[0])
        self.assertEqual(run(["anchor"])[0], 0)
        chain = _lib.read_json(self.anchor_path)["chain"]
        self.assertIn(legacy, chain, "A's untagged entry for the shared date is not claimed by B")
        self.assertEqual(len([e for e in chain if e.get("record") == _lib.record_id()]), 1)

    def test_same_day_rollups_sum_both_records_parts(self):
        day = yesterday()
        self.seal_one(day, "win-1")
        self.assertEqual(run(["rollup", "--date", day])[0], 0)
        self.use(self.record_b)
        self.seal_one(day, "linux-1")
        self.seal_one(day, "linux-2")
        rc, out = run(["rollup", "--date", day])
        self.assertEqual(rc, 0)
        self.assertIn("records=2", out)
        r = _lib.read_json(self.rollups / f"{day}.json")
        self.assertEqual((r["events"]["total"], r["sessions"]), (3, 3))
        self.assertEqual(r["events"]["by_event"], {"SessionStart": 3})
        self.assertEqual(len(r["records"]), 2)
        self.assertEqual(run(["rollup", "--date", day])[0], 0)
        self.assertEqual(_lib.read_json(self.rollups / f"{day}.json")["events"]["total"], 3)
        self.assertEqual(run(["story"])[0], 0)
        feed = _lib.read_json(self.root / ".claude" / "state" / "story-feed.json")
        self.assertEqual([p["date"] for p in feed["points"]].count(day), 1)

    def test_the_default_rolls_up_every_sealed_day_and_a_rerun_writes_nothing(self):
        d1, d2 = two_days_ago(), yesterday()
        self.seal_one(d1, "s-1")
        self.seal_one(d2, "s-2")
        rc, out = run(["rollup"])
        self.assertEqual(rc, 0)
        self.assertIn("dates_rolled=2 written=2", out)
        self.assertEqual(_lib.read_json(self.rollups / f"{d1}.json")["events"]["total"], 1)
        before = (self.rollups / f"{d2}.json").read_bytes()
        rc, out = run(["rollup"])
        self.assertIn("written=0 unchanged=2", out)
        self.assertEqual((self.rollups / f"{d2}.json").read_bytes(), before, "no churn")
        self.assertFalse((self.rollups / f"{_lib.today()}.json").exists(),
                         "today has no sealed segment, so no zero rollup is written for it")

    def test_a_legacy_rollup_from_the_other_machine_is_kept_as_a_part(self):
        day = yesterday()
        self.rollups.mkdir(parents=True, exist_ok=True)
        _lib.atomic_write_json(self.rollups / f"{day}.json", {
            "date": day, "events": {"total": 5, "by_event": {"Stop": 5}, "errors": 0},
            "sessions": 2, "tokens": {"output": 40}})
        self.seal_one(day, "linux-1")
        self.assertEqual(run(["rollup"])[0], 0)
        r = _lib.read_json(self.rollups / f"{day}.json")
        self.assertEqual((r["events"]["total"], r["sessions"], r["tokens"]["output"]), (6, 3, 40))
        self.assertIn("legacy", r["records"])

    def test_a_legacy_rollup_this_record_wrote_is_replaced_and_a_zero_one_is_dropped(self):
        d1, d2 = two_days_ago(), yesterday()
        self.seal_one(d1, "s-1")
        self.seal_one(d2, "s-2")
        self.legacy_anchor_from(self.record_a)  # the untagged chain is this record's
        self.rollups.mkdir(parents=True, exist_ok=True)
        _lib.atomic_write_json(self.rollups / f"{d1}.json", {
            "date": d1, "events": {"total": 1}, "sessions": 1})
        _lib.atomic_write_json(self.rollups / f"{d2}.json", {
            "date": d2, "events": {"total": 0}, "sessions": 0})
        self.assertEqual(run(["rollup"])[0], 0)
        for day in (d1, d2):
            r = _lib.read_json(self.rollups / f"{day}.json")
            self.assertEqual((r["events"]["total"], list(r["records"])),
                             (1, [_lib.record_id()]), day)

    def test_an_untagged_entry_that_differs_from_a_segment_here_warns_never_passes_silently(self):
        """A one-entry legacy chain whose only segment was edited matches nothing, so the
        chain cannot be called this record's - and must not be called another machine's."""
        day = yesterday()
        self.seal_one(day, "s-1")
        self.legacy_anchor_from(self.record_a)
        seg = self.record_a / "segments" / f"{day}.jsonl"
        seg.chmod(0o644)
        seg.write_text(seg.read_text() + "{}\n")
        ok, warn, elsewhere, notes = obsctl._verify_real_anchor_counts()
        self.assertEqual((ok, warn, elsewhere), (True, True, 0))
        self.assertIn(day, notes[0])
        rc, out = run(["selftest"])
        self.assertIn("OBS_WARN", out)

    def test_a_lost_record_id_is_recovered_from_the_anchor_not_replaced(self):
        d1, d2 = two_days_ago(), yesterday()
        self.seal_one(d1, "s-1")
        self.assertEqual(run(["anchor"])[0], 0)
        rid = _lib.record_id()
        (self.record / "record-id").unlink()
        self.assertEqual(obsctl._verify_real_anchor_counts()[:3], (True, False, 0),
                         "read-only verify finds its entries by hash without the file")
        self.assertFalse((self.record / "record-id").exists(), "verify never writes")
        self.seal_one(d2, "s-2")
        self.assertEqual(run(["rollup"])[0], 0)
        self.assertEqual(_lib.record_id(), rid, "the writer restored the same id")
        self.assertEqual(run(["anchor"])[0], 0)
        chain = _lib.read_json(self.anchor_path)["chain"]
        self.assertEqual({e["record"] for e in chain}, {rid})
        self.assertEqual(len(chain), 2, "no duplicate entries under a second id")

    def test_a_bom_is_read_and_an_unreadable_id_is_refused_not_replaced(self):
        (self.record).mkdir(parents=True, exist_ok=True)
        (self.record / "record-id").write_bytes(b"\xef\xbb\xbf" + b"0123456789ab\r\n")
        self.assertEqual(_lib.record_id(create=True), "0123456789ab")
        (self.record / "record-id").write_text("not an id\n")
        self.assertIsNone(_lib.record_id())
        with self.assertRaises(_lib.LibError):
            _lib.record_id(create=True)
        self.assertEqual((self.record / "record-id").read_text(), "not an id\n")

    def test_racing_writers_end_on_one_id(self):
        import threading
        got, start = [], threading.Barrier(8)

        def make():
            start.wait()
            got.append(_lib.record_id(create=True))
        threads = [threading.Thread(target=make) for _ in range(8)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(len(set(got)), 1, got)
        self.assertEqual(list(self.record.glob(".record-id.*.tmp")), [], "no temp file left")

    def test_a_kept_legacy_part_is_dropped_when_its_own_record_rolls_the_day_up(self):
        day = yesterday()
        self.seal_one(day, "win-1")           # record A wrote the pre-upgrade chain and day
        self.legacy_anchor_from(self.record_a)
        self.rollups.mkdir(parents=True, exist_ok=True)
        _lib.atomic_write_json(self.rollups / f"{day}.json", {
            "date": day, "events": {"total": 1, "by_event": {"SessionStart": 1}, "errors": 0},
            "sessions": 1})
        self.use(self.record_b)               # B upgrades first: A's day is kept as "legacy"
        self.seal_one(day, "linux-1")
        self.assertEqual(run(["rollup"])[0], 0)
        self.assertIn("legacy", _lib.read_json(self.rollups / f"{day}.json")["records"])
        self.use(self.record_a)               # then A upgrades and rolls the day up itself
        self.assertEqual(run(["rollup"])[0], 0)
        r = _lib.read_json(self.rollups / f"{day}.json")
        self.assertNotIn("legacy", r["records"])
        self.assertEqual((r["events"]["total"], r["sessions"], len(r["records"])), (2, 2, 2))

    def test_ingest_reads_a_session_launched_from_a_subfolder(self):
        (self.root / "back_end" / "api").mkdir(parents=True)
        projects = Path(self._tmp.name) / "projects"
        slug = obsctl._project_slug(self.root)
        for name, mid in ((slug + "-back-end-api", "m-sub"), (slug + "-back-end-gone", "m-no")):
            session = projects / name / "s1"
            session.mkdir(parents=True)
            (session / "t.jsonl").write_text(IngestTest._usage_line(mid, 1, 2) + "\n")
        self.write_config("observe", {**_lib.load_config("observe"), "ingest": {
            "roots": [str(projects)], "copy_verbatim": False, "max_files_per_run": 0}})
        self.assertEqual(run(["ingest"])[0], 0)
        ids = {e.get("message_id") for e in _lib.read_jsonl(self.record / "spool" / "ingest.jsonl")}
        self.assertEqual(ids, {"m-sub"}, "a real subfolder counts; a name with no folder does not")

    def test_ingest_reads_its_worktrees_but_never_a_sibling_project(self):
        projects = Path(self._tmp.name) / "projects"
        slug = obsctl._project_slug(self.root)
        for name, mid in ((slug + "--claude-worktrees-task1", "m-wt"), (slug + "-v2", "m-sibling")):
            session = projects / name / "s1"
            session.mkdir(parents=True)
            (session / "t.jsonl").write_text(IngestTest._usage_line(mid, 1, 2) + "\n")
        self.write_config("observe", {**_lib.load_config("observe"), "ingest": {
            "roots": [str(projects)], "copy_verbatim": False, "max_files_per_run": 0}})
        rc, out = run(["ingest"])
        self.assertEqual(rc, 0)
        self.assertIn("files_scanned=1", out)
        ids = {e.get("message_id") for e in _lib.read_jsonl(self.record / "spool" / "ingest.jsonl")}
        self.assertEqual(ids, {"m-wt"})


class AnalyzeNoopTest(FixtureCase):
    def test_default_provider_none_is_a_clean_noop(self):
        cfg = _lib.load_config("observe")
        self.assertEqual(cfg["analyze"]["provider"], "none")  # the shipped default
        rc, out = run(["analyze"])
        self.assertEqual(rc, 0)
        self.assertIn("OBS_OK", out)
        # pin the ACTUAL reason for the no-op (unconfigured provider), not just "no-op"
        # somewhere in the message - that phrase also appears on the "no events" branch,
        # which would let this test pass for the wrong reason.
        self.assertIn("not configured", out)
        self.assertIn("ANALYZE_API_KEY", out, "the no-op must guide the user to the key setup")
        self.assertFalse((self.record / "analysis").exists() and
                          any((self.record / "analysis").iterdir()))

    def test_dry_run_withholds_raw_content(self):
        secret = "super-secret-payload-should-not-print"
        self.spool_event(session="s1", tool_response={"x": secret})
        rc, out = run(["analyze", "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertIn("DRY-RUN", out)
        self.assertNotIn(secret, out)

    def test_missing_api_key_degrades_to_noop(self):
        self.write_config("observe", {
            **_lib.load_config("observe"),
            "analyze": {**_lib.load_config("observe")["analyze"], "provider": "openrouter"},
        })
        import os
        os.environ.pop("OPENROUTER_API_KEY", None)
        rc, out = run(["analyze"])
        self.assertEqual(rc, 0)
        self.assertIn("not configured", out, "a remote endpoint with no key is unconfigured, and says so with guidance")


class SizeReportTest(FixtureCase):
    def test_size_never_deletes_and_reports_bytes(self):
        self.spool_event(session="s1", hook_event_name="SessionStart")
        before = _lib.read_jsonl(self.record / "spool" / "s1.jsonl")
        rc, out = run(["size"])
        self.assertEqual(rc, 0)
        self.assertIn("OBS_", out)
        after = _lib.read_jsonl(self.record / "spool" / "s1.jsonl")
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
