# Codex workflow

Current project state changes as live capabilities are validated; use
[the status handoff](../status.md) rather than this workflow as the capability
record. Use repository-only cloud workers for parallel development and the
verified local Windows host for physical integration. Retired lab workflows
remain archival references.

## OpenAI cloud development (November 27, 2026)

Use a hybrid workflow: OpenAI-managed repository-only coding workers, GitHub
as the shared handoff, and LEGION for physical Windows integration and any
separately authorized live acceptance. Cloud tasks must not connect to the
physical desktop or require installed game assets, private captures, or secrets.
The root AGENTS.md contains the narrow cloud-work exception.

### One-time environment setup

Open [Codex web](https://chatgpt.com/codex), connect only the RR2 repository
(`360madden/riftreader2`), and create/publish a reusable cloud environment.
Select the current development branch `codex/modular-foundation` for tasks;
do not assume `main` contains the latest implementation. Prefer Python 3.14
to match the local toolchain, with no extra packages needed for the initial
allowlisted navigation tests if the cloud environment supports their imports.
Run the checks below as the environment test, and record actual OS, interpreter
and failure/skip results. Linux compatibility is not assumed. If needed, fix
portable test fixtures in a separate branch, not production identity checks.

```sh
python -B scripts/validate_cloud_navigation.py --lane all --jobs 3
```

Use `--lane planning`, `--lane adoption`, or `--lane progress` for focused
worker acceptance. The runner isolates native-reader overrides and invokes
only explicitly selected repository tests. It is not the full Windows gate.
Use `--jobs 1` for serial diagnostics; concurrent lanes report in fixed order.
The progress lane includes deterministic unfinished-leg feedback diagnostics
and source-pinned retained-receipt replay.

### Replay a retained local leg

`scripts/waypoint_feedback_replay.py` diagnoses one historical continuous
`go` outcome from four explicitly hash-pinned sources. It requires an externally
pinned two-point route with measured constant height, its checkpoint at the
second point, the outer run receipt, and that receipt's exact single-record
native input file. Current `play`/`resume` receipts do not retain the required
external route-byte hash and are refused.

```powershell
python -B scripts/waypoint_feedback_replay.py `
  --route ROUTE_JSON --route-sha256 ROUTE_SHA256 `
  --checkpoint CHECKPOINT_JSON --checkpoint-sha256 CHECKPOINT_SHA256 `
  --run-receipt RUN_JSON --run-receipt-sha256 RUN_SHA256 `
  --native-receipt INPUT_JSONL --native-receipt-sha256 INPUT_SHA256
```

For a copied archive on another drive, machine or operating system, append
`--recorded-native-receipt-path 'C:\original\input.jsonl'`
(using the exact absolute
`inputReceiptPath` string from the pinned outer receipt). Supply the actual
local copy through `--native-receipt` and its independently known SHA-256
through `--native-receipt-sha256`. The default still requires the original path;
relocation never opens the recorded old location. JSON includes the original
reference, the match mode and the resolved local source path. The four source
hashes and all historical identity/geometry checks remain mandatory.

Only a complete, released, single W-hold window with matching historical
process/build/player identity is assessed. Turns, STOP, survival interruptions,
passed guides, control pauses, truncated paths and ambiguous input evidence
refuse. Output is JSON; a valid diagnosis exits 0 and a refusal exits 2.
Historical UTC differences do not prove monotonic timing or current freshness.
A replan suggestion is review-only: the command leaves the checkpoint intact
and does not plan, adopt, retry or send input.

### Review a stall and compare alternate approaches

In the replay report, `status` describes the interval when the forward key
was held. Check `nativeOutcome` and `terminalObservation` for the final result.
When available, the last position from a post-halt check appears with
`phase: post-halt-check`. Later movement or a final position near the goal
can withdraw a detour suggestion. See `replanSuppressedReason` for the cause.
These observations cannot confirm arrival or extend the held interval.
For motion without forward progress, `motionPatternCandidate` distinguishes
backtracking, reversal along the leg, lateral reversal, lateral drift and
unresolved motion.

`historicalStall` records the last supported stall position and intended goal
in native XYZ for review. A stall alone cannot establish an obstacle. Verify
the location in the source map before choosing an exclusion. The planner
never imports a stall automatically.

Use the local planner to compare up to four acceptable approach points for
one objective. This example uses illustrative source coordinates and requires
a compatible saved patch, navigation build and configured RiftWorld checkout.

```powershell
python -B scripts/waypoint_local_plan.py `
  --expected-host "$([Environment]::MachineName)" `
  --patch PATCH_JSON --build NAVIGATION_JSON `
  --from=0,1,2 --to=3,1,2 --to=2,1,5 `
  --avoid-zone=1.5,1,2,0.25,0.5 `
  --out-dir artifacts/NEW_LOCAL_PLAN
```

Each `--avoid-zone=X,Y,Z,RADIUS,HALF_HEIGHT` describes a cylinder in map
units. Y points up. The example covers heights 0.5 through 1.5. Include
clearance in the radius and half-height, both positive. Use the equals sign
for negative X. Supply up to eight zones. The same filter works with
`--obstacles LAYER_JSON --area AREA` in place of the saved patch and build.

RR2 screens each path segment, including the short projections at both ends.
Touching a boundary excludes that approach. Starting inside excludes every
approach. The planner ranks the remaining results by existing path cost.
By default, RR2 considers only the supplied approaches. If none qualify,
the command exits 2 and saves the reasons in `plan.json`.

An excluded row retains the peer's `plannerStatus`. Its `exclusionHit`
identifies the first contact by zone index, segment index, section, fraction
and XYZ. Both indices start at zero. Segment order follows the requested
start, projected start, returned path points, projected goal and requested
goal. No result changes the loaded route or authorizes movement.

### Try a detour to the same goal

Use `--try-detour` with either planner backend, an explicit `--from`, one
`--to` and at least one `--avoid-zone`. Omit `--session` and `--from-current`.

```powershell
python -B scripts/waypoint_local_plan.py `
  --expected-host "$([Environment]::MachineName)" `
  --patch PATCH_JSON --build NAVIGATION_JSON `
  --from=-4,1,0 --to=4,1,0 --avoid-zone=0,1,0,1,1 `
  --try-detour --out-dir artifacts/NEW_DETOUR
```

RR2 queries the direct path once. Only if a zone blocks that path does RR2
try one point on each side of the first blocking cylinder at the height of
first contact. Both legs must pass the same planner and all zone checks.
The first leg must end exactly where the second begins.
RR2 makes at most five queries and selects the lowest combined score.

`plan.json` always describes the direct attempt. Read `detour.json`
(`rr2.local-detour-review/1`) for the overall result. If no path qualifies,
`selected` is null. Otherwise `selected.legs` contains one hash-pinned
direct leg (`selected.viaXYZ` is null) or two hash-pinned legs meeting at
`selected.viaXYZ`. These paths are for review only. RR2 sends no input.

### Continuous integration

GitHub Actions runs the `RR2 CI` workflow on worker pull requests targeting
`codex/modular-foundation` and pushes to that integration branch. It runs
three independent hosted checks: fast Windows navigation lanes, Linux
progress/link/commit-whitespace checks, and the full Windows offline gate
(`scripts/validate.ps1`, pinned SDK, locked NuGet restore, build, .NET and Python
tests, formatting, synthetic native/Lua smoke and deterministic replay).
All jobs are read-only repository checkouts; no RIFT or physical host access.

Open worker PRs against the integration branch, not the historical `main`.
Run your focused lane before opening a PR. Review the stable `RR2 required gate`
check, which succeeds only when all three jobs succeed. Cancel superseded
runs rather than queueing stale results. Do not integrate failed, skipped,
cancelled or pending checks; a green hosted run is not live acceptance.

Enable branch protection requiring `RR2 required gate` after the initial
hosted run is green. Preserve the existing integration branch; do not force
push or change the default branch. Until enforcement is confirmed, the
coordinator must check CI manually before merging worker work.

### Initial independent worker assignments

| Worker | Outcome | Exclusive files and validation |
| --- | --- | --- |
| P1 — local planner | Improve bounded coordinate-route selection, input validation and deterministic ranking for standalone synthetic geometry. | `scripts/waypoint_local_plan.py`, `tests/test_waypoint_local_plan.py`; planning lane. |
| P2 — route evidence | Improve portable receipt and candidate-validation fixtures; preserve scoped adoption and rejection of unqualified routes. | `scripts/waypoint_navigation_candidate.py`, `tests/test_waypoint_navigation_candidate.py`; planning lane. |
| P3 — progress and simulation | Improve offline progress projection and synthetic route regression coverage, including loop/floor ambiguity. | `scripts/waypoint_progress.py`, `tests/test_waypoint_progress.py`, `tests/test_waypoint_marker_progress.py`; progress lane. |

Start with three independent tasks, each from the same verified base SHA in
a separate cloud workspace and branch; expand only when useful independent
work exists. Keep interface changes coordinated. Workers must not change the
same files or silently merge a sibling's unreviewed work.

Suggested task prompt: Read AGENTS.md, this workflow, and only the files
assigned to your lane. Work from the current development branch and report
the starting SHA. Implement one coherent outcome with tests, run its lane,
record any failures/skips and limitations, and return a diff or PR for
coordinator review. No native/game access, deployment, or automatic merge.

### Integration and cost

Use ChatGPT Work for coordination, review and cross-repository research;
Codex Cloud for independent implementations and tests. The coordinator reviews
each diff, resolves conflicts, runs the relevant lanes, and then uses the
verified physical host for Windows-specific tests. The full local gate stays
authoritative for physical acceptance. Publish or merge only reviewed work;
retain base SHA, final commit, test result, and changed files.

Start with the ChatGPT plan's available cloud capacity. Do not create API
keys, chargeable API agents, additional billed runners, recurring tasks, or
upload raw game installations automatically. A paid Agents API coordinator
is a later option if measured throughput justifies the additional cost.

Official sources (checked November 27, 2026):

- [Using Codex Cloud](https://help.openai.com/en/articles/20001545-using-codex-cloud)
- [ChatGPT Work and Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)
- [Agents API multi-agent orchestration](https://developers.openai.com/api/docs/guides/agents-api/multi-agent)

## Open and orient

Open your local RiftReader2 checkout as the project folder in Codex. Read root
`AGENTS.md`, current status, and only the topic relevant to the task. Use
[the architecture](../architecture.md) for module boundaries and
[the development workflow](development.md) for the authoritative validation
command.

Suggested resumption prompt:

> Work in this RiftReader2 checkout. Read AGENTS.md and docs/status.md, then the
> documents relevant to my request. Preserve the modular boundaries in
> docs/architecture.md and use scripts/validate.ps1 for the full gate. Treat V1
> as evidence and reference material, not an architecture to copy. State what
> the change proves and what remains unverified.

## Keep context useful

Use status for current progress, the brief for outcomes, and the decision
register for accepted choices. Read detailed research only when it affects the
task. Update durable documents when a material fact changes.

Give a coding agent one bounded outcome, relevant file paths, acceptance
criteria, and the exact validation command. Routine documentation,
unchanged-schema configuration, and narrow tests for specified behavior can use
a cheaper model. Identity, provenance, schema, I/O, concurrency, native access,
or module-boundary changes need stronger reasoning or review; this guidance does
not force a model setting change.

Use existing local tools for bounded searches and numerical work. For relevant
binary research, use the existing REA registration described in
[the REA guide](rea.md); confirm actual tool availability in the active session.

## Git and checks

Inspect current status and preserve unrelated edits. Read the actual branch with
`git branch --show-current`; do not infer it from an older handoff. Use
small coherent commits and explicit paths. Push verified milestones when authorized;
cloud branches are reviewed and integrated by the coordinator.

Run the full repository gate from PowerShell 7:

```powershell
pwsh -NoProfile -File .\scripts\validate.ps1
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
```

The gate performs dependency checks, locked restore, Release build, tests,
format verification, deterministic synthetic replay, relative-link checks, and
Git whitespace review. Inspect new untracked files separately because
`git diff --check` does not cover them.

## Official references

Reviewed on 2026-10-18:

- [OpenAI: Iterating Development Workflows with Codex](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex)
  documents AGENTS.md as repository guidance; other planning files are optional
  workflow conventions.
- [OpenAI: Rethinking skills and prompts for GPT-6 Astra](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra)
  recommends concise, task-relevant context.

These references informed the repository guidance. The selected application
foundation is recorded separately in
[ADR 0001](../decisions/0001-modular-offline-foundation.md).
