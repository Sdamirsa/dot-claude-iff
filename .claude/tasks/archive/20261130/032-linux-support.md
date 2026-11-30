# Task: Linux support (Ubuntu 26) without breaking Windows

_Created 2026-11-26 · Status: done (2026-11-30)_

Milestone: M-0.3.1-beta.2

## Goal

The system runs on Linux (Ubuntu 26.04, Python 3.14, bash 5.3, Rust coreutils) as it does on
Windows, and one repo can move between a Windows and a Linux machine without the record, the
anchor or the device banner fighting each other. Released as v0.3.1-beta.2.

**Definition of done:** every finding below is fixed with a test (or consciously parked as a
proposal), the suite passes on this Linux box, CI passes on ubuntu and windows, and the
changelog's Unreleased section names each fix.

**Test:** `python3 .claude/tools/tests/run_tests.py -q`

## Context

- Baseline on 2026-11-26, Ubuntu 26.04.1: the suite passed as-is (938 passed, 3 skipped) and
  doctor was 16 ok. CI already runs ubuntu-latest. So the Linux bugs were never in what the
  suite covers; they are in Claude Code's real runtime on Linux and in two machines sharing
  one repo.
- Hooks run under `sh -c` on Linux and macOS, under Git Bash on Windows (Claude Code hooks
  docs). A hook that cannot start is a NON-blocking error: the tool call goes ahead.
- Rejected: rewiring hooks as `bash "<script>"`, which makes the exec bit irrelevant. Without a
  login profile, Git Bash can resolve a bare `bash` to System32's WSL launcher (CI hit exactly
  that), and Windows cannot be tested from here.

## Findings (round 1) and the fix chosen

1. **Hooks without their exec bit never start on Linux, and the policy gate fails OPEN.** A
   hook added on Windows lands in git as 100644; a clone on Linux cannot run it. Seen on this
   machine: every hook of one of the maintainer's own adopted projects is 100644. Doctor flagged only the
   working tree and its fix (`chmod +x`) never reached git. Fix: doctor's hook_scripts row also
   reads git's index modes on every OS (so the Windows side catches it before the push), and
   the remedy names `git update-index --chmod=+x`; the adopt skill sets the bit (chmod +
   `git add --chmod=+x`), and its hooks-fire probe runs the hook by path, as Claude Code does.
2. **The committed anchor holds one machine's chain.** On Linux, `obsctl selftest` already says
   `real_anchor_verify=FAIL` (the chain names segments sealed on Windows), and the next
   ritual's `obs_anchor` would replace the 20-entry Windows chain with a 1-entry Linux one.
   Fix: each chain entry names its `machine` (fingerprint); the writer replaces only this
   machine's entries and keeps the others; the verifier checks only what this machine sealed
   and reports the rest as sealed elsewhere.
3. **Same-day rollups overwrite each other across machines.** Fix: `rollups/<date>.json` keeps
   a per-machine breakdown (`machines`); its top-level totals are the sum, so no reader
   changes. A legacy file (no `machines`) is taken as this machine's, as today.
4. **Token ingest misses projects whose path has `_`, a space or another non-alphanumeric.**
   Claude Code names `~/.claude/projects/<slug>` by turning every non-alphanumeric into `-`
   (an adopted project at `.../my_repo` sits as `...-my-repo`); obsctl converted only `/ . : \`.
   Fix: the alphanumeric rule, with the old slug as a fallback.
5. **machine.json remembers one device.** Two machines alternating would print DEVICE CHANGE
   and ask for a rename on every switch, and churn the committed file. Fix: a `known` map of
   named fingerprints; a named machine is quiet.
6. ~~`pid_alive` calls a zombie alive~~ - FALSE POSITIVE: `_lib.pid_alive` already reads
   the state letter from `/proc/<pid>/stat` (added for the beta.1 release run); the first
   read of the function stopped above that block. No change.
7. **Claude Code's Linux sandbox** (bubblewrap) lets Bash write only the project, temp and
   allowlisted folders; RECORD_ROOT is a sibling folder, so the ritual's ingest and seal fail
   under `/sandbox`. Fix: a doctor `sandbox` row (WARN with the settings line); docs.
8. Small: `tilde()` turned `/home/ann2/x` (home `/home/ann`) into `~2/x`; console.log stayed empty (stdout
   block-buffered into a file); cloud-sync markers knew no Linux client.
9. Docs: README requirements and the adopt skill are Windows-centric; add Linux notes.

## Rounds 2 and 3 (independent reviews of each round's diff, /code-review high)

Round 2 (review of round 1), each finding reproduced as a test first:
- a user|host fingerprint drifts (DHCP or container hostnames) and collides: anchor entries
  and rollup parts now name the RECORD, a random id in RECORD_ROOT/record-id
- an untagged (pre-upgrade) chain is ONE record's whole chain: claimed only by a matching
  segment hash, never by date alone; a legacy rollup from the other machine is kept as a part
- pre-existing: the ritual's rollup rolled up today, which seal never seals, so every rollup
  since 2026-08-26 held zero events; rollup now covers every sealed day, writing only changes
- pre-existing: ingest read sibling projects by bare prefix (tokens and verbatim copies)
- found while the review ran: the generator ledger hashed absolute paths, raw CRLF bytes and
  __pycache__, so a stamp from one checkout read stale in every other
- doctor reads HEAD too; sandbox counts Edit/Write rules; cloud markers are folder segments

Round 3 (review of round 2):
- an untagged entry that differs from a segment here is a WARN, never a silent pass
- a lost or BOM'd record-id is recovered from the anchor by hash, an unreadable one refused,
  creation is link-based (racing writers end on one id); `obsctl` reports a refusal cleanly
- a kept "legacy" rollup part is dropped once its own record rolls the day up
- ingest also reads sessions launched from a real subfolder of the project
- moot: the round-1 `machine` field never left this machine (local commit, never pushed)

Round 4 (CI on windows-latest, run 45862105840 on 2cde8a3): 2 errors plus the kit self-test.
Pre-existing Windows bug: re-sealing a day replaced a 0444 segment, which Windows refuses
("Access is denied"); POSIX needs only the directory writable. Fixed in `_seal_date` (Windows
only) with a named test; a test also cleared the flag before deleting a sealed segment.

Simulated the next ritual's PUBLISH on copies of the real anchor and record on this box: the
16 Windows-sealed chain entries stay intact (before: the chain would have been rewritten empty).

## Plan

- [x] Fix 1 to 8 with tests, done when: the suite passes and each fix has a named test
      (ProjectSlugTest, TwoMachinesTest, TestDeviceIdentity x2, TestHookModesInGit,
      TestSandboxRow, test_tilde_display_form, test_cloud_sync_markers)
- [x] Docs and CHANGELOG Unreleased, done when: README, adopt skill and CHANGELOG name them
- [x] Round 2: independent review of the diff, then live re-check on this box (doctor,
      selftest, console stop/start, gate probe), done when: findings fixed or parked
- [x] Round 3: review of round 2's diff, findings fixed with tests (969 passed)
- [x] Round 4: CI green on ubuntu and windows for dev (62e7030), done when: `gh run` says success
      (run 45863492170: both jobs success, 970 passed each)
- [x] Name this device (the user picks the alias), done when: `statectl device` ran
      (amir-ubuntu26; known map holds sdami-win11 too)
- [x] Release v0.3.1-beta.2 through `/project-memory` (the user types it), done when: the
      release run is green (CI 46437405296 on 9eb14ac, then release run 46438384760: both
      OS and the publish job success; published as a pre-release with both zips)

## Checkpoint

- **Last completed:** v0.3.1-beta.2 published (tag on 9eb14ac, release run 46438384760)
- **Next action:** none; closed
- **State files:** this card; dev at e8fbb77, equal to origin/dev; no stash
- **Updated:** 2026-11-30

## NEEDS-HUMAN

| Id | Date | Question | Options | Recommendation | Blocks |
|----|------|----------|---------|-----------------|--------|
| - | 2026-11-26 | Alias for this Linux machine | free text | answered: amir-ubuntu26 | device step |

## Outcome

Shipped as v0.3.1-beta.2 (pre-release from `dev`, 2026-11-30): every finding of rounds 1-4
fixed with a test, plus the LF pin from a parallel session and the private-name cleanup.
Recorded in `.claude/Project-log.jsonl` (the 2026-11-26 Linux deliverable and the 2026-11-30
milestone). Not tested on a real machine: macOS, and Claude Code's Linux sandbox switched on.

