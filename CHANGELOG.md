# Changelog

One pinned section per released version, newest first. Curated from `.claude/Project-log.jsonl`
at release time - written for readers of the release, not a commit dump. The `changelog_parity`
check fails the ritual if a version tag (or the stamped `system_version`) ever lacks its
section here.

This file lives at the repo root on purpose: the distribution zips package only the tracked
`.claude/` tree plus files they author, and the adopt skill copies only `.claude/` paths - so
this project's own release history structurally never reaches an adopting repo.

## Unreleased

## v0.3.1-beta.2 - 2026-11-30

Beta cut from `dev`: Linux support, tested on Ubuntu 26.04 (Python 3.14, bash 5.3), with
Windows kept as it was (CI runs both). The suite already passed on Linux, so these are the
bugs that only Claude Code's real runtime on Linux, and one repo moving between two machines,
could show.

- Hooks committed without their exec bit are caught on every OS. Claude Code runs a hook by
  its path, and a hook that cannot start lets the tool call through, so a hook added from
  Windows (git records it as 100644) left a Linux or macOS clone with its policy gate off.
  `checkctl doctor`'s `hook_scripts` row now also reads git's index and HEAD modes, on
  Windows too, and names the lasting fix (`git update-index --chmod=+x`, then commit). The adopt skill sets the bit on
  disk and in git, and its hooks-fire probe runs the hook by path, as Claude Code does.
- One repo, two machines. The record stays per machine, and the committed surfaces now merge.
  Each anchor chain entry names the record that sealed it (a random id kept in
  `RECORD_ROOT/record-id`, so a renamed or DHCP-named host changes nothing). The anchor writer
  keeps the other record's entries instead of replacing the whole chain, and `obsctl selftest`
  checks only this record's entries; on the second machine it failed before. A chain written
  before this release stays strict on the machine that wrote it, so a deleted segment there
  still fails, and an entry that cannot be attributed to either machine is a WARN. A lost
  `record-id` is recovered from the anchor's matching entries rather than replaced, so a
  machine's days are never counted twice. A day's rollup keeps one part per record and sums them, so the second
  machine's ritual no longer overwrites the first one's day. `statectl device` remembers every
  machine it named, so switching between two named machines no longer asks for a name.
- The ritual's rollups count again. `seal` seals only days before today, but the ritual's
  `rollup` rolled up today alone, so every rollup since late August held zero events and the
  console's token and cost totals stayed empty. `obsctl rollup` now rolls up every day this
  record has sealed, and rewrites a file only when its numbers change.
- Token ingest finds projects whose path holds an underscore or a space. Claude Code names
  its transcript folder by turning every non-alphanumeric character into `-`; the old rule
  converted only `/ . : \`, so such a project's token tracking was empty. Ingest also stops
  reading a sibling project whose folder name starts with this one's (`app-v2` beside `app`):
  only this project's own folder and its worktrees count.
- The generator ledger (`state/generators.json`) hashes the same in every checkout: by
  repo-relative path, with CRLF read as LF and byte-code caches left out. Before, a stamp
  written on one machine read stale on every other one.
- `checkctl doctor` has a `sandbox` row: with Claude Code's sandbox on (Linux and macOS), a
  sandboxed command cannot write the record root beside the repo, and the row prints the
  `sandbox.filesystem.allowWrite` line that fixes it.
- Files the system writes are LF on every OS. Python's text mode wrote CRLF on Windows, so
  every regenerated file read as modified on the next Linux checkout of the same repo.
- Windows: `obsctl seal` no longer crashes when a late event joins a day already sealed.
  Segments are sealed read-only, and Windows refuses to replace a read-only file (POSIX
  allows it); found by this round's tests on CI's windows-latest.
- Smaller: `tilde()` no longer turns `/home/ann2/x` into `~2/x` when the home is `/home/ann`; the console's startup line
  reaches `console.log`; cloud-sync detection knows Nextcloud, ownCloud, pCloud, MEGAsync,
  Insync and GNOME's Google Drive mount.
- The suite passes in an adopting project that has its own LICENSE at the root. `test_dist`
  took a root LICENSE as the sign of the home repo and then looked for NOTICE and CREDITS.md
  there; it now asks the same question every home-repo-only test asks
  (`distribution.enabled`), and a test holds that.
- `/code-walk` no longer carries an `UPSTREAM.md`: the skill is the maintainer's own work and
  names no source project.

## v0.3.1-beta.1 - 2026-11-20

Beta cut from `dev`: beta.2's system plus one new skill. Marked the latest release by the
maintainer after the run.

- `/code-walk`, a user-invoked skill: the code walk of a version as one offline HTML page.
  One chapter per change; a chapter opens with a diagram, then a few short steps that light
  part of it and mark their lines in the real code. On a phone the picture comes first and
  the code sits under it. A walk is fed by a short walk note (base commit, new commit,
  the `git diff -M` command, about three lines on what the version is, a row per changed
  file) whose skeleton `walk.py note <version>` writes, starting from the commit the last
  walk was built on. One command, `walk.py changes|note|build`, is typed the same by the
  user and the agent. The build fails when a step points at lines that moved or a box its
  diagram lacks.
- The skill is self-contained in `.claude/skills/code-walk/` (standard library only) and
  costs the agent's context nothing until typed: its description is not loaded and
  `CLAUDE.md` does not mention it. The maintainer's own work.

## v0.3.0-beta.2 - 2026-11-10

Second beta, cut from `dev` one day after beta.1 with the same system plus the anatomy map;
tagged so the newest kits and the release page line up with the docs site. Marked the latest
release by the maintainer after the run, as beta.1 was.

- Interactive anatomy map on the docs site (`docs/anatomy.html`, embedded on the landing
  page): every layer of the system as a tile with its components, one click opens a
  component with what it reads, writes and invokes, a second opens its file on GitHub.
  Rendered by `mapctl.py anatomy` from the system map, registered as the home-only
  generator `anatomy_build` so the published map is rebuilt by every ritual and can never
  lag the cards.
- v0.3.0-beta.1 was marked the latest release on GitHub by the maintainer (2026-11-10);
  the README's release and citation line moved to its end.

## v0.3.0-beta.1 - 2026-11-09

Beta for testing, cut from `dev`. Published as a pre-release, then marked the latest release
on 2026-11-10 by the maintainer so the front page points at it; `main` carries it too. The alpha checklist
(`docs/alpha-test-checklist.md`) has now been run live end to end: every item is evidenced by a
session or by this repo's own history, and the fixes that run produced are in this cut.

- License and citation: the project is under Apache-2.0 (`LICENSE`, `NOTICE` at the root; both
  ship inside `.claude/` of every kit so they travel with the system, never as the adopter's
  root license). `CITATION.cff` added for GitHub's "Cite this repository" and Zenodo;
  `changelog_parity` also checks its `version` against `system_version`. `CREDITS.md` names the
  lineage and ships with the kits.
- Code graph and architecture: `graphctl.py` builds `code-graph.json` from graphify's output
  (a human-terminal extraction step) or a stdlib walker; `mapctl.py architecture` renders the
  system-map cards as a Mermaid spec; the console's MAP tab shows it with a scope switcher.
  A fold whose cards are all planned stays planned (WARN, not a blocked spec).
- `checkctl doctor` gained a `smart_app_control` row (Windows 11): when Smart App Control is
  enforcing and `python3` resolves to a uv-managed Python build, or to a venv built on one,
  Windows blocks it as unsigned (astral-sh/uv#22869, open upstream) and every hook, tool and
  the console die before printing a line; the row says so and names the remedy (a python.org
  interpreter behind `python3`, uv pinned to system interpreters, venv rebuilt). Session
  start now prints one line when the console could not be launched instead of staying silent.
- Liveness probe: `pid_alive` treats a zombie (a child that exited but was never waited on)
  as gone on Linux, and the stop command reaps a child of its own while it waits. The first
  cut of this tag failed its release run on ubuntu on exactly that case; it was re-cut.
- `consolectl.py stop` ends the console server a session start launched (the pidfile in the
  record root) and removes the pidfile, so a repo folder can be deleted or moved; on Windows a
  running console holds the folder and `Remove-Item` fails until it is stopped. It refuses a
  live pid whose console port answers nothing (a reused pid is not this console).
- Windows: the session-start console autostart asks the kernel whether the pidfile's process
  is alive instead of `os.kill(pid, 0)`, which on Windows is not a liveness probe; every second
  session used to print a false "port in use" line and no URL. Both kits ship a
  `.gitattributes` pinning hooks and shell scripts to LF (Git for Windows' `core.autocrlf`
  rewrote them on `git add`), and `checkctl doctor` gained a `gitattributes` row. Repo-relative
  paths in the code graph survive an aliased root (the 8.3 short names GitHub's Windows runner
  uses).
- Cview readiness: `.cview/` joins the managed `.gitignore` block; `statectl dispatch` and
  `accept` refuse when `.cview/` exists at the repo root (Cview owns worktrees there); the
  worker section of `CLAUDE.md` and the adopt template tells a worker never to open the ritual
  or commit state from a worktree. A fresh adoption passes Cview's eight Essential requirements
  with no edits.
- Ritual and gates: `settings.json` carries a `permissions.deny` layer for the universal denies
  under the policy gate; generator freshness also sees hand-edited outputs; the build exit check
  runs each distinct Test once (a full-suite run covers its subsets); `statectl accept` removes
  the task's dispatch stub after a merge, and stubs are never tracked; record text goes to a
  remote analysis endpoint only after an explicit consent line and redaction.
- Docs: `CLAUDE.md` trimmed to a map (dials in one bullet, role sections short); the alpha
  checklist names where each step runs, what is already evidenced, how to author an item, and
  its known limits (the `/adopt --upgrade` path on a customised install is documented for the
  stable tag, not this one).
- Tests: `test_worktree.py`, `test_graph.py`, `test_architecture.py`, `test_dist.py` and
  `test_hooks.py` pin the above, including a liveness test against a process the test did not
  spawn and a kit self-test that lints the shipped guide against the kit manifest.

## v0.3.0-alpha.2 - 2026-10-29

Pre-release for testing, cut from `dev`; "latest" does not move. Work through item 10 of
`docs/alpha-test-checklist.md` (a session in a worktree) before relying on it.

- Cview-ready backbone: a session started inside a linked git worktree
  (`.claude/worktrees/<task>/`, where [Cview](https://github.com/Sdamirsa/Cview) runs one
  worker per task) is detected by `_lib.worktree_info` and treated as a worker. SessionStart
  prints a WORKTREE SESSION block and exits 0 (no ticket or gate before a first turn); the
  record root anchors at the main checkout (one record per project); `statectl` and
  `checkctl run` refuse to write main's state from a worktree in one line; the policy gate
  rings a worktree copy's `.claude/state/` (handshakes/ excepted) for every identity and
  refuses `dispatch`/`accept` to a worker; the Stop hook adds one advisory line while
  `TASK.md` is open without `DONE.md` or `BLOCKED.md`. `CLAUDE.md` and the adopt template gain
  two short role sections (worker, reviewer under Cview). Nothing depends on Cview.
- The managed `.gitignore` block now ignores the journal's projections (`session.json`,
  `HANDOFF.md`, `needs-human.json`): a checkout that only ran a session ends clean, and a
  worktree's stale copy never merges back. The journal stays tracked. Existing adoptions:
  rerun `distctl.py gitignore --apply`, then `git rm --cached` the three files once.
- Tests: `test_worktree.py` pins the eight points against a real `git worktree add`, and the
  no-git-from-hooks rule as an ast probe over the tools.

## v0.3.0-alpha.1 - 2026-10-05

Pre-release for testing. The suite passes on Windows and Ubuntu, but none of the new hooks
has run in a live session yet: work through `docs/alpha-test-checklist.md` before relying on
it. "Latest" stays on v0.2.2 until the stable release (planned as v0.3.1).

- Modes: `statectl mode freestyle | guided-solo | fableous-orchestrated`. Freestyle (the
  default) is the record, the gates and the ritual with nothing enforced. Guided Solo adds
  phases. Fableous Orchestrated adds a lead that plans and stays accountable while builders
  and scouts do the work (issues #11, #13).
- Phases: `statectl phase plan | build | review | deploy`. Each prints a short contract at
  session start; leaving one runs an exit check (`checkctl phase-exit`): plan needs task files
  with a named test under a milestone, build reruns those tests, review needs a human
  sign-off, deploy needs a clean `checkctl doctor` (#13).
- Proposal box: `statectl proposal add | list | resolve`. Ideas that are out of scope right
  now, including everything raised during deploy, land here and feed the next plan.
- The ritual is the user's: `/project-memory` only opens when the user types it. A prompt hook
  mints a short-lived ticket and `checkctl run` refuses without one. `checkctl ticket --grant`
  is the human's fallback from their own terminal. One command to remember: it now ends with a
  ROUTE step (next phase, next mode, maturation pass), which replaces `--hard` (#9).
- Fableous orchestration: `protocols/orchestration.md`, `builder` and `scout` agents with
  model and effort pins that are compared against the registry, one validated JSON handoff
  envelope (`checkctl handoff`), `statectl dispatch` (worktree, stub, filled brief) and
  `statectl accept` (validate, merge, clean up), a delegation nudge, and
  `obsctl report --by agent` (#11).
- Long-run progress: `statectl progress`, a Progress panel on the console's NOW tab, a
  heartbeat that refreshes during long turns, and a periodic progress block for the chat.
- Secrets: a `secrets_placement` check in the ritual, `checkctl doctor` (a read-only health
  table), and `reference/secrets.md` on where keys belong (#7).
- Visibility and publishing: a `visibility` setting (`tracked` or `ignored`) that writes one
  managed `.gitignore` block on every install path, `distctl export` to copy a clean,
  allowlisted tree into a public checkout, and `reference/public-private.md` (#10).
- Folder context: nested `CLAUDE.md` files and `.claude/rules/` are discovered and linted
  (`context_health`), `mapctl context <path>` shows what loads for a file, and
  `mapctl context --suggest` proposes a folder guide only where the lessons justify one (#14).
- Communication: a short Communication block in the guide, and the `/adhd` brainstorm skill
  (adapted from UditAkhourii/adhd, MIT) with its frames, branch count and models in
  `config/brainstorm.json` (#8).
- Security: the policy gate now protects the protected tree on the Bash and PowerShell lanes,
  not only Write/Edit; the ritual ticket and its hook are closed to every identity; builders
  hold no grant in the protected tree. The gate is a tripwire for honest mistakes, not a
  sandbox: the README lists what it does not stop.
- Release engineering: pre-release tags publish as GitHub pre-releases; CI runs the suite on
  every push and pull request on both OS; the zips are LF-normalised and byte-identical
  across OS, and must equal a rebuild on `main`, on tags and on pull requests into `main`;
  a kit self-test runs the fresh zip's own suite inside an empty folder; work happens on
  `dev`, `main` is the last stable release (`reference/release-flow.md`).
- Fixes, Windows: hooks and tests find Git Bash explicitly (a bare `bash` can be the WSL
  launcher); hooks force UTF-8 for their Python children; hook files are pinned to LF; the
  gitignore-shadowing check no longer misses file-level patterns.
- Removed: `--hard`, the vault snapshot knobs, the empty `evolve` phase list, the journal
  `config` action and other settings nothing read. `heartbeat.json` is no longer tracked.
- Not in this release: a model-based yes/no gate (Jev-style, #12). It is in the proposal box
  with the bar for building it.

## v0.2.2 - 2026-08-26

Windows security hardening, and the console learns three things: its own port, its machine,
and its machine's vital signs.

- Brand: logo embedded in the README footer, the tour topbars and favicons, and the published
  demo console (demo-only, behind `DATA.demo`; the local console stays unbranded).
- Fix: `consolectl.py build` write gate now compares the full rendered page (masking only
  wall-clock fields), so template edits propagate instead of silently lagging.
- Fix: the console server binds exclusively on Windows (`SO_EXCLUSIVEADDRUSE`); previously
  `SO_REUSEADDR` let a second console silently steal a port that was in use.
- Release flow: this changelog, plus the `changelog_parity` check and the release steps in the
  project-memory skill (home-repo-only, gated by `distribution.enabled`).
- Distribution: the shipped `console.json` is normalized to the default port; a home repo's
  decided-once port is per-machine and never rides into the kits.
- Security fix, Windows: the policy gate's protected-tree ring compared backslash paths
  against posix prefixes and failed OPEN for sub-agents; the record ring missed drive-letter
  path mentions; the post-write validator never ran; and the PowerShell tool bypassed the
  gate entirely (unmatched in `settings.json`). All four are fixed, with case-insensitive
  matching where the filesystem is, and the full test suite now passes on Windows (212/212).
- Fix, Windows: `obsctl ingest` derived a transcript-directory slug that matched nothing
  (`:` and `\` were not converted), so token tracking was silently empty on Windows.
- Fix, Windows: `_lib.rel()` and `_lib.tilde()` now emit posix-form display paths on every
  platform, keeping committed surfaces (cards, messages) machine-form-free.
- Console ports: the shipped default is now `"auto"` - each project derives a stable port
  from its folder name (7100-7899), ending both the per-project port decision and the
  everyone-collides-on-7717 default; an explicit integer stays a decided-once override, and
  the console answers on `http://<folder>.localhost:<port>/` for a named tab.
- System monitor (opt-in): `sysmon.py` (stdlib probes: CPU, RAM, NVIDIA GPU/VRAM) behind
  `/live/system.json` and a System strip on the NOW tab between needs-human and the
  journal. Live-only by design - samples never enter the built payload, the record, or the
  published demo; kits ship `monitor.enabled: false`.
- Device identity: `state/machine.json` holds a 12-hex user|host fingerprint and a
  human-chosen alias (no username, no hostname committed); the session-start hook compares
  read-only and prints a loud DEVICE CHANGE line when the repo wakes on a different
  machine, until `statectl device "<alias>"` names it.

## v0.2.1 - 2026-08-26

Hardening from three adoption field reports.

- Adopt skill surgery: conflict reporting, sibling mode, and merge-rule clarifications from
  the field-report issues.
- The home-repo-only generators (`demo_build`, `dist_build`) are gated off outside the source
  repo: `distribution.enabled` fails closed, kits ship it false, so an adopting project can
  never package its own private `.claude/` or render its session state into `docs/`.
- Gitignore-shadow lint: a generic ignore pattern silently untracking shipped files now fails
  the ritual.
- Console port collisions fail loudly, naming the one-line fix (`console.json` port).

## v0.2.0 - 2026-08-25

- Theme-token-parity gate: light and dark palettes must define the same tokens.
- Lessons rotation (active window kept small) and new lessons from the retro.
- Tour: one-row top navigation - previous left, dots center, next right.

## v0.1.1 - 2026-08-25

The showcase release.

- Multi-page guided tour with progress tracking: understand (with the privacy risk map), set
  up, six hands-on exercises.
- Live demo console on the docs site: the real payload and template, marked as a serverless
  snapshot.
- Decision-led README (hero, button row, keyword strip), the Partner Guide, and the soft
  brand palette across the docs.
- Console MAP tab: disjoint edge palette with a connection legend; analysis card at the end
  of the STORY feed.

## v0.1.0 - 2026-08-25

First release: one place to interact, one place to control, one command to evolve.

- The `.claude/` operating system: five hooks, seven stdlib-only tools, four protocols, three
  agents.
- The single-page console (NOW / MAP / STORY / WORK) with live polling, the needs-human queue
  and its copy-context bridge.
- The `/project-memory` ritual - check, polish, publish, evolve - with every generator
  registered and a publish transaction that refuses half-built surfaces.
- Distribution: deterministic fresh-start and adopt-kit zips, self-seeding after adoption.
