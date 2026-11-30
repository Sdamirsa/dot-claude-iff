# STATUS

_Rewritten by `/project-memory`. Read this first, every session._

## Current focus

v0.3.1-beta.2 is cut from `dev` (2026-11-30): Linux support (Ubuntu 26.04) with Windows kept
green. One repo now moves between a Windows and a Linux machine: each record is named by its
own id, and the anchor and the daily rollups merge per record instead of overwriting.

## Active tasks

- `032-linux-support` (doing): every fix landed; its last item is this release, and the card
  closes once release.yml reports green.

## Next steps

1. Confirm the release run (`gh run list --workflow=release --limit 1`). release.yml publishes
   betas with `--latest=false`; marking beta.2 latest is the maintainer's call (PR-30).
2. First ritual on the Windows box: expect the old rollup files to be rewritten with real
   numbers, and `obsctl selftest` to report the Linux entries as sealed elsewhere, not FAIL.
3. Write the first real walk: `python3 .claude/skills/code-walk/walk.py note v0.3.1-beta.2
   --base v0.3.1-beta.1`, then `/code-walk v0.3.1-beta.2`.
4. Plan the stable round from the open proposals (`statectl.py proposal list`). PR-23 is partly
   done (the root-LICENSE test); PR-29's source text is scrubbed, the redaction step is not built.

## Blockers / open decisions

- None blocking. Untested: macOS, and Claude Code's Linux sandbox live (doctor's row guards it).
- `.claude-iff/README.md` still describes the anchor as one head, not a per-record chain; the
  gate denies every agent there, so it needs the maintainer's edit.

## Watch-outs

- Before any push that moves `main`, `distctl.py verify` must say DIST_OK (L-19).
- Before calling a push to a default branch safe, read its rules with `gh api` (L-22).
- Before a release commit, grep tracked files for private repo names, whole words (L-23).
