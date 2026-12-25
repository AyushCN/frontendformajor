# REL-09 R4CE-B — Explicit BuildKit identity verification

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Implementation and offline validation passed.** No live Docker Engine verification was performed. R4CV-E01 remains open.

## 1. Baseline

The physical directory and repository root matched /home/swordrookie/apps/api-sandbox-links-dnsexit-work. Branch intelligence and HEAD 81b1fc25eafa01ef5960d4d15ea378d55371aa3b matched the requested baseline. The index and tracked tree were clean. The sole pre-existing untracked file was docs/audit/REL-09_R4CE_A_PREPARATION_REPORT.md. The R4, R4V, R4C, R4CV and R4CE-A reports matched their prior SHA-256 values.

## 2. CLI contract

Example for a future authorized runner with independently established variables:

```bash
python3 -B scripts/inspect_buildkit.py dev "$project" --dry-run --expected-id "$full_id"
```

The optional argument works in default inspection mode and with explicit --dry-run. It takes exactly one 64-character lowercase hexadecimal Docker ID. Repeated options are rejected to prevent silent replacement. A missing value, invalid value or combination with --confirm exits 2 before Docker. Omitting the option preserves the original CLI, including refusal of confirmed cleanup.

## 3. Verification order

1. Validate arguments and reject Docker context overrides.
2. Render the selected Compose model and verify the project and unique BuildKit service. List all matching containers including stopped instances using project/service labels and untruncated IDs.
3. Require one canonical full ID. Inspect that discovered ID and verify returned ID, image, project, service, configuration path, one-off label and running state.
4. Compare the supplied ID exactly with the independently discovered ID. A mismatch exits 1 before printing target success or executing top. The expected ID never selects or replaces the target.
5. Invoke docker top FULL_ID -eo pid,comm using the discovered ID. Apply the existing process checks and unconditional confirmation refusal. Only successful inspection reaches the dry-run completion message.

## 4. Regression evidence

Six new tests in scripts/test_prune_disk.py use the actual CLI wrapper and a temporary recording fake. The harness compares full ordered argv lists and counts, including zero invocations for parser errors.

| Test suffix after test_expected_id_ | Result |
|---|---|
| matches | Passed in explicit and default dry-run modes through top |
| mismatch_stops_before_top | Passed with just the final hex digit changed, three calls only |
| invalid_or_repeated | Passed for empty, name, short, overlong, uppercase, non-hex, newline, missing and repeated input |
| conflicts_with_confirm | Passed with zero Docker calls |
| requires_independent_discovery | Passed for absent, truncated, malformed and multiple discovered IDs, wrong labels, changed inspect ID and stopped state |
| preserves_process_checks | Passed for blank process evidence and active-worker refusal |

Existing tests retain coverage for omitted expected ID, deployment selection, context rejection, image checks, confirmed refusal and process failures.

## 5. Validation results

Python 3.14.10. Each check below exited 0. The full suite includes the focused suite.

| Command or check | Outcome |
|---|---|
| python3 -B scripts/test_prune_disk.py -v | 26 passed in 87.372 s |
| PYTHONPATH=scripts python3 -B -m unittest -v scripts.test_backup_db scripts.test_restore_db scripts.test_retention_process scripts.test_prune_disk | 77 passed in 90.542 s |
| python3 -B scripts/inspect_buildkit.py --help | New option documented |
| Separate direct CLI probes using fake Docker | 20 combinations passed with exact exit codes and command prefixes |
| In-memory Python compile() on both scripts and AST comparison against HEAD | Passed |
| git diff --check and git diff --cached --exit-code | Passed |

Direct probes included default, explicit dry run, both expected-ID option orders, equals syntax, mismatches, matching and differing confirmation, mutually incompatible flags, missing, abbreviated and repeated arguments. Static Compose parsing used an absent temporary socket. QA emitted the existing obsolete version-key warning.

## 6. Safety invariants

The Docker subprocess wrapper and header-driven process parser are AST-identical to HEAD. The only Docker call sites remain Compose config, filtered ps, container inspect and top. No destructive action, new context override or alternate discovery path exists. No Docker daemon operation, live backup, restore, deployment, workflow run, staging, commit or push occurred.

## 7. Changed files and final Git status

```text
 M scripts/inspect_buildkit.py
 M scripts/test_prune_disk.py
?? docs/audit/REL-09_R4CE_A_PREPARATION_REPORT.md
?? docs/audit/REL-09_R4CE_B_IMPLEMENTATION_REPORT.md
```

The two tracked edits total 53 insertions and one deletion. The new B report is untracked and excluded from the diff statistics. The A report is preserved. No workflow changes or edits to prior reports were made.

## 8. Limitations

A match verifies identity at inspection time. It does not reserve the container or prevent later state changes. The helper still consumes process output internally. This phase supplies no hosted engine evidence, enables no pruning and makes no R4CE closure claim. R5 was not started.
