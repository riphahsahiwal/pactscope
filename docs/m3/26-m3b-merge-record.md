# M3-B Merge Record (M3-C start)

**Status:** Factual record only. No code changes, no branch
operations, no commits, no pushes.
**Branch:** `work/m3c` (repo `~/workspace/pactscope`).
**Date:** 2026-11-21.
**Verified:** every claim below was produced by a command run in
this session from `~/workspace/pactscope` on branch `work/m3c`
(working tree clean before these two documents were written).
Full hashes are recorded; short hashes are abbreviations of them.

## 1. `main` @ `0e97b68` — merge commit for PR #2

```
$ git show -s --format='H=%H P=%P s=%s' 0e97b68
H=0e97b68b0891f814f1c5ee9165244a06d137c3b4
P=0f235723a869703a0bd67d0a8a59877f14ce86de 3079246e9678c027e956ab90774f9fba92e82ba9
s=Merge pull request #2 from riphahsahiwal/work/m3b-r2
```

- `main` head: `0e97b68b0891f814f1c5ee9165244a06d137c3b4`.
- Parents: first parent `0f23572` (`docs: record M3-A commit hash
  + green CI run in MEMORY.md`, the pre-merge `main` head);
  second parent `3079246` (`M3-B-R2: record PASS in PLAN.md and
  docs/MEMORY.md`, the `work/m3b-r2` head).
- PR #2: base `main`, head `work/m3b-r2`, state `MERGED`,
  merged 2026-11-20T20:40:28Z, merge commit `0e97b68…`
  (`gh pr view 2` / GitHub API; title as merged: "M3-B-R2:
  upstream classifier reliability and risk false-positive
  remediation (DO NOT MERGE — FOUNDER APPROVAL REQUIRED)").

## 2. CI on that head — run 44813484946, success

```
$ gh run view 44813484946
✓ main CI · 44813484946
Triggered via push about 9 minutes ago
JOBS
✓ Backend (lint, typecheck, tests, migrations) in 2m46s (ID 136555739374)
✓ Frontend (lint, typecheck, tests, build) in 1m16s (ID 136555739527)

$ gh api repos/riphahsahiwal/pactscope/actions/runs/44813484946 \
    --jq '{head_sha, head_branch, event, conclusion, status}'
{"conclusion":"success","event":"push",
 "head_sha":"0e97b68b0891f814f1c5ee9165244a06d137c3b4",
 "head_branch":"main","status":"completed"}

$ gh run list --branch main --limit 3
completed  success  Merge pull request #2 from riphahsahiwal/work/m3b-r2  CI  main  push  44813484946  2m52s  2026-11-20T20:40:31Z
```

CI run 44813484946 is on head `0e97b68`, branch `main`,
conclusion **success**, both jobs green. (The run carries two
non-blocking annotations: Node.js 20 deprecation warnings on the
checkout/setup actions. They are warnings, not failures.)

## 3. PR #1 superseded via ancestry — NOT merged separately

```
$ git merge-base --is-ancestor f335f59 0e97b68; echo exit=$?
exit=0        # f335f59 IS an ancestor of 0e97b68

$ git show -s --format='H=%H s=%s' f335f59
H=f335f59c8dfc85fb9b9764d1e7591495c7ca9368
s=M3-B-R1: record NOT COMPLETE verdict in PLAN.md + MEMORY.md
```

PR #1 (base `main`, head `work/m3b-r1` @ `f335f59`) was never
merged by its own merge commit: there is no `Merge pull request
#1` commit anywhere in the graph:

```
$ git log --all --oneline --grep="pull request #1"
(empty — no output)
```

What GitHub reports, and what it means:

```
$ gh api repos/riphahsahiwal/pactscope/pulls/1 \
    --jq '{merged, merged_at, merge_commit_sha, closed_at}'
{"merged":true,"merged_at":"2026-11-20T20:40:30Z",
 "merge_commit_sha":"f335f59c8dfc85fb9b9764d1e7591495c7ca9368",
 "closed_at":"2026-11-20T20:40:30Z"}
```

GitHub marks PR #1 `merged: true` because its head commit
`f335f59` became reachable from `main` when PR #2 merged at
20:40:28Z (PR #1 auto-closed 2 seconds later, 20:40:30Z), and
it records `merge_commit_sha` as `f335f59` itself — the PR's
own head commit, not a merge commit. That is GitHub's
ancestry-closure behaviour, not a separate merge. The R2 branch
was built on top of `f335f59` (`work/m3b-r2` history:
`6241191` → `afe1658` → `3079246`, all descendants of
`f335f59`), so the R1 work reached `main` through PR #2's merge
only.

## 4. The `62b34fb` vs `6b38658` reconciliation (verbatim from the established record, re-verified)

Recorded in `docs/m3/18` §0 (R2 workstream A, 2026-11-20) and
re-verified in this session:

- `62b34fb` is the M3-B implementation commit:
  "M3-B: deterministic risk candidates (IMPLEMENTED, NOT
  COMPLETE — TEST gate bars not met)".
- `6b38658` is a docs-only follow-up:
  "docs: final Playwright numbers for the M3-B failed gate",
  on top of `62b34fb` on the same branch `work/m3b-incomplete`,
  whose tip is `6b38658`.

```
$ git show -s --format='H=%H s=%s' 62b34fb 6b38658
H=62b34fb960f50e7f8179ac41a5856f0dc5cf0f4e
s=M3-B: deterministic risk candidates (IMPLEMENTED, NOT COMPLETE — TEST gate bars not met)
H=6b38658dc8e9017d9326ccd043900d698d22a127
s=docs: final Playwright numbers for the M3-B failed gate

$ git log --oneline work/m3b-incomplete | head -5
6b38658 docs: final Playwright numbers for the M3-B failed gate
62b34fb M3-B: deterministic risk candidates (IMPLEMENTED, NOT COMPLETE — TEST gate bars not met)
0f23572 docs: record M3-A commit hash + green CI run in MEMORY.md
4e5d7e4 M3-A: evidence integrity and risk intelligence foundations
4131c57 docs: record M2-C commit hash + green CI run in MEMORY.md

$ git merge-base --is-ancestor 62b34fb work/m3b-incomplete; echo exit=$?
exit=0        # 62b34fb IS an ancestor of work/m3b-incomplete
```

Nothing was reset, force-pushed, or rewritten: both commits
stand exactly as recorded, in the same order, on the same branch.

## 5. Branch heads at M3-C start

```
$ for b in main work/m3b-incomplete work/m3b-r1 work/m3b-r2 work/m3c; \
    do printf '%s %s\n' "$b" "$(git rev-parse --short $b)"; done
main 0e97b68
work/m3b-incomplete 6b38658
work/m3b-r1 f335f59
work/m3b-r2 3079246
work/m3c 0e97b68

$ git merge-base --is-ancestor 0e97b68 work/m3c; echo exit=$?
exit=0        # 0e97b68 IS an ancestor of work/m3c
```

| Branch | Head | Full hash |
|---|---|---|
| `main` | `0e97b68` | `0e97b68b0891f814f1c5ee9165244a06d137c3b4` |
| `work/m3b-incomplete` | `6b38658` | `6b38658dc8e9017d9326ccd043900d698d22a127` |
| `work/m3b-r1` | `f335f59` | `f335f59c8dfc85fb9b9764d1e7591495c7ca9368` |
| `work/m3b-r2` | `3079246` | `3079246e9678c027e956ab90774f9fba92e82ba9` |
| `work/m3c` | `0e97b68` | `0e97b68b0891f814f1c5ee9165244a06d137c3b4` |

`work/m3c` was branched from `0e97b68` (same tip as `main`,
ancestor check exit 0, no commits of its own at the time of
this record). Remote check: `git ls-remote origin` confirms
`origin/main` @ `0e97b68` and `origin/work/m3b-r2` @ `3079246`.
