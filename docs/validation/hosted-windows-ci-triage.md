# Hosted Windows CI triage

Use this runbook for repository-only validation. A green hosted run does not establish live client compatibility.

## Start with the revision, not the badge

1. Open the failed job and expand **Checkout tested revision**. Record the run and job IDs, the checked-out SHA, and the integration base shown in the log. A pull request run may check out a synthetic merge commit.
2. Confirm the base is the current integration revision. Rerunning a GitHub Actions job reuses the original workflow revision; it does not incorporate a newer base. When the base has moved, update the PR branch and use the run for its new head instead.
3. Record the first failing test or setup step and the final result of all three validation lanes plus **RR2 required gate**. Do not infer a pass from the absence of an artifact.

## Isolate the Windows failure

| Finding | First check |
| --- | --- |
| Navigation: GUI session did not publish | Check whether the test child exited before publication. Distinguish session publication from pose readiness; keep the latter check in place. |
| Full offline: HTTP response timed out in the synthetic reconnect test | Check whether the test client expired before the service response deadline. Record the failing request phase and elapsed time. Do not add automatic retries to the test POST or change production timeouts to conceal a fixture failure. |
| SDK or dependency setup failed | Start at the first failing Actions step. Do not classify setup errors as test regressions. |

From an existing Windows development checkout with the pinned prerequisites installed:

```powershell
# Reproduce the hosted navigation entry point.
python -B scripts/validate_cloud_navigation.py --lane all --jobs 3

# Run the authoritative offline gate from the repository root.
./scripts/validate.ps1 -LuaPython (Get-Command python).Source -DotNet (Get-Command dotnet).Source
```

The commands above are the hosted job entry points. Do not launch the game to run them.

## Evidence to keep

- In the failing reference run [46998788388](https://github.com/360madden/riftreader2/actions/runs/46998788388), the job logs remained available but no downloadable artifacts were attached. The full validator writes some output under `artifacts/validation/<run-id>` during execution; the current workflow does not upload that directory.
- For a handoff, keep the exact run and job links, checkout revision and base, failing test identifier, traceback or first failing command, and test totals. Use elapsed time and child exit status when already available. Do not share credentials, environment dumps, user captures, or the entire validation directory.
- If adding hosted artifacts later, preserve a narrowly scoped diagnostic summary on failures only. Exclude binaries and captures, keep retention short, and keep the required gate dependent on the same three lanes. Validate that an intentionally failing synthetic job actually produces the summary without changing its failure status.
