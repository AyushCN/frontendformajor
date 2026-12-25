# REL-09 R4CE-C — CI live BuildKit verification preparation

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Prepared and validated offline. R4CV-E01 remains open.** No hosted workflow or live Docker Engine verification occurred.

## Baseline

Physical directory and Git root matched /home/swordrookie/apps/api-sandbox-links-dnsexit-work. Branch intelligence and HEAD 81b1fc25eafa01ef5960d4d15ea378d55371aa3b matched the requested baseline. The index had no staged changes. The R4CE-B edits to scripts/inspect_buildkit.py and scripts/test_prune_disk.py and the untracked R4CE-A and B reports were present before this phase. Their hashes matched the previous implementation record. Inspection of the code and tests confirmed that --expected-id requires one complete lowercase hexadecimal ID, remains compatible with --dry-run and stops a mismatch before top.

## Workflow change

Added one Bash step, Verify live BuildKit process inspection (REL-09), after both smoke steps and the readiness check and immediately before maintenance validation. It runs when the E2E job reaches it successfully, including when the Railpack command is unavailable and its existing step exits successfully. There is no new condition, error suppression, dependency or trigger. Existing branch filters, independent tests, infrastructure lifecycle and unconditional teardown remain intact.

The step uses a two-minute limit, Bash strict mode and pipefail. It pins Docker commands to the runner's local Unix socket. It adds no privileged operation, container creation or cleanup.

## Runtime identity and invocation

1. Query docker-compose.dev.yml with compose ps --all --no-trunc --quiet buildkit. Require exactly one 64-character lowercase hexadecimal ID. Multiple lines, no result or truncation fail.
2. Resolve the expected name with the same Compose file and read the actual com.docker.compose.project label for that ID. Require a valid project and exact agreement. Verify the full ID again, the buildkit service label, running state and healthy status. No container name or project default is hardcoded.
3. Print the CLI and engine versions, server OS and architecture. Run the existing helper from the checkout root.

```bash
python3 -B scripts/inspect_buildkit.py dev "$PROJECT" --dry-run --expected-id "$FULL_ID"
```

The helper performs its own project, service, configuration, image and ID checks. A nonzero exit propagates, including worker refusal and invalid PID output. The step also requires the exact target and completion lines before reporting success.

4. The helper consumes the first process listing internally. For evidence the step explicitly labels a second read-only sample from the same ID using docker top "$FULL_ID" -eo pid,comm. It checks PID COMMAND order, presence of rows, positive in-range unique PIDs and command presence. Output contains the header, PIDs and simple command names. Multiword or unusual names are redacted. No full argument lists, environment dumps or complete container configurations are logged. The sample can differ from the helper's earlier observation. Neither observation authorizes pruning.

## Offline validation

- PyYAML parsed the workflow. A structural comparison with HEAD after removing the new step yielded identical documents. Step index 9 (zero-based), readiness and smoke ordering, maintenance adjacency and always() teardown were checked. Bash syntax validation on the extracted block passed.
- Executed the extracted workflow block with the actual R4CE-B helper, Docker CLI 29.10.0, Compose client and real dev file against a temporary synthetic API served on a private Unix socket. A temporary PATH adapter required the expected --host argument and replaced it with the isolated endpoint. No request reached the host Docker daemon. The first sandboxed attempt could not bind a temporary socket. The permitted isolated rerun succeeded.
- All 13 scenarios matched expectations. The valid case used a synthetic project, verified full ID and two process calls with the expected ps_args. The CLI produced PID and COMMAND columns. The helper parsed the first sample and the evidence filter redacted a multiword marker in the second. Missing, duplicate or short IDs, project or service mismatch, unhealthy state, configuration mismatch and replacement during discovery each failed before top. Active worker and invalid process output stopped after one top. An empty follow-up and an API error on the follow-up each failed the step. No scenario used a live container.
- The complete command below exited 0 with 77 tests passing in 87.034 seconds. Its static dev, QA and prod Compose checks used an absent socket. QA retained its existing obsolete version warning.

```bash
PYTHONPATH=scripts python3 -B -m unittest -v scripts.test_backup_db scripts.test_restore_db scripts.test_retention_process scripts.test_prune_disk
```

- git diff --check and git diff --cached --exit-code passed. ShellCheck and actionlint were unavailable. The workflow diff was reviewed directly.

## Final state and limitations

The only R4CE-C changes are 46 added workflow lines and this untracked report. The total tracked diff against HEAD includes R4CE-B and covers three files with 99 insertions and one deletion.

```text
 M .github/workflows/ci.yml
 M scripts/inspect_buildkit.py
 M scripts/test_prune_disk.py
?? docs/audit/REL-09_R4CE_A_PREPARATION_REPORT.md
?? docs/audit/REL-09_R4CE_B_IMPLEMENTATION_REPORT.md
?? docs/audit/REL-09_R4CE_C_IMPLEMENTATION_REPORT.md
```

The future hosted checkout must contain the R4CE-B helper as well as this workflow. HEAD alone lacks --expected-id. Real project identity, container ID, engine version, live process rows and hosted success remain unknown. The step relies on the hosted Linux runner's existing Docker Compose, Python 3, jq and awk tools. No changes were staged, committed or pushed. No hosted run was requested, no live engine was contacted and R5 was not started.
