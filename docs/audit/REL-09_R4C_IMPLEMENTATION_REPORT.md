# REL-09 R4C — BuildKit process inspection correction

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Implementation and offline validation passed. R4 remains open pending R4CV.** Pruning remains unconditionally disabled. Disk-space reclamation is not implemented.

## 1. Baseline

The physical working directory and Git root matched /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work. Branch remediation/audit-hardening and HEAD e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5 remained unchanged. The initial index was clean. Existing tracked edits were .github/workflows/ci.yml, docs/RUNBOOK.md, scripts/backup_db.sh and scripts/prune_disk.sh. The 21 pre-existing untracked files included the 12 prior REL-09 reports, remediation plan, Traefik fixture and seven scripts. R4 implementation and review reports were present. All previous report checksums matched the baseline.

## 2. R4V-F01 root cause

The quoted shell wrapper delegates to Python main(). After discovery and any confirmation-ID check, the old command requested only comm and the parser required COMMAND alone. Docker's Linux daemon needs PID to filter host processes by container. In the locally installed github.com/docker/docker v28.5.2+incompatible module, daemon/top_unix.go lines 180–199 invoke ps and parsePSOutput, whose lines 68–83 require PID. The old fake returned an incompatible success response. A PID-bearing listing also failed the former header comparison.

## 3. R4V-F02 root cause

Counting lines without validating row content let a whitespace-only second line satisfy the minimum count. It matched no worker prefix and reached dry-run success.

## 4. Exact changes

- scripts/inspect_buildkit.py adds inspect_processes() and replaces the previous inline sample check.
- scripts/test_prune_disk.py updates the expected command and fixtures, strengthens failure assertions and adds nine tests.
- docs/RUNBOOK.md adds only the R4 operator guidance on process format, refusal and diagnostics.
- docs/audit/REL-09_R4C_IMPLEMENTATION_REPORT.md is this new report.

Both Python files already existed untracked. Their scoped edits were made in place after checking their starting digests. No shell, workflow, Compose or application changes were needed.

## 5. Implementation details

The only changed Docker invocation is `docker --host unix:///var/run/docker.sock top FULL_ID -eo pid,comm`. The full ID comes from unchanged deployment discovery. The argv array uses no shell expansion. pid supplies the required filter field and comm requests a process name without collecting full arguments. No alternate format is tried. The existing 20-second timeout, checked return status, local socket and environment restrictions remain. Invalid UTF-8 produces a fixed diagnostic. Raw rows and Docker stderr are never echoed by the process check.

## 6. Process output contract

Require exactly PID and COMMAND, case sensitive, in either order. Determine the PID end from the header and split once from that end. Spaces within the command remain part of one field. Accept at least one row, each with a distinct canonical positive ASCII decimal Linux PID below 4194304 and a nonempty printable command. Allow the normal final newline. Reject missing or extra headers, duplicate columns, blank rows, missing fields, invalid or repeated PIDs, malformed samples and command errors. A reported worker prefix still triggers immediate refusal. A completed inspection cannot establish absence of active or newly arriving builds.

## 7. Persistent regression coverage

The recording fake checks every Docker argument and call count. test_top_linux_ps passes the actual requested ps arguments to Linux ps with -q restricted to the fake's own PID, requires PID and returns that real output through the wrapper. test_top_header_order_and_spaces exercises both column orders, multiple rows, command spaces, and active workers. test_top_invalid_header, test_top_empty_and_partial and test_top_invalid_pid cover missing, duplicated and unsupported columns, whitespace-only samples and rows, partial data, control characters and noncanonical or out-of-range PIDs. test_top_encoding, test_top_timeout, test_top_command_failure and test_top_missing_executable exercise failed execution and decoding. Negative process cases run in dry-run and matching-confirmation modes with nonzero status, expected diagnostics, no success text and no additional commands. The missing-executable case isolates PATH before discovery. Timeout tests run the actual timeout twice.

## 8. Validation

All listed commands or checks exited 0. Counts overlap.

| Command or check | Result |
|---|---|
| python3 -B scripts/test_prune_disk.py -v | 20 passed in 77.224 seconds, including 11 existing and 9 new tests |
| test_actual_compose_files_without_daemon in that suite | dev, qa and prod config rendered and checked using an absent socket |
| python3 -B scripts/test_retention_process.py -v | 17 passed |
| python3 -B scripts/test_backup_db.py --retention | 19 passed |
| python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_ | 10 passed, subset |
| python3 -B scripts/test_restore_db.py | 15 passed |
| python3 -B scripts/test_backup_db.py | 19 repeated tests plus offline target, dump failure, redaction and cleanup checks passed |
| python3 -B with compile() over scripts/*.py | syntax valid |
| bash -n on scripts/prune_disk.sh, scripts/backup_db.sh and scripts/restore_db.sh individually | syntax valid |
| Python AST command-path assertions and PyYAML workflow parsing | passed |
| git diff --check and git diff --cached --exit-code | no whitespace errors or staged changes |

Reviewed the changes against the pre-edit file contents, including separate byte and trailing-whitespace checks for both untracked Python files. ShellCheck, Ruff, Bandit, Pyflakes, actionlint, yamllint and Semgrep were unavailable. No tools were installed.

## 9. Safety invariants

Static checks found only compose, ps, container and top at the four CLI Docker call sites and one subprocess.run site without a shell. Tests required the exact config, listing, inspection and top argv sequence or the appropriate prefix. No force path, cleanup, removal, BuildKit cache operation or scratch deletion was added. Confirmation continues to fail even after valid inspection. No production operation, existing backup or key access, protected original access, Git staging, commit, push or branch operation occurred.

## 10. Docker inventory comparison

Before and after sorted inventory hashes matched on the local Unix socket. All 16 exited rel09_ fixtures remained present with the same IDs, names and states. No existing Docker resources were changed.

| Inventory | Matching SHA-256 |
|---|---|
| Container ID, state and name | 03a53d89847ed59fa5d421d412ece317bcde1196601fab2d1e4f62f276d8be7b |
| Volume names | 795fa39f0ac951a44321d242386f05b9c0748db9da269aadc0eca9cf965c2cb3 |
| Network IDs | 0c09211c5c4ba14f63fd15314a393d64296f7bc0970af793cfa8c7a563273b77 |
| Image IDs | 93c3f505153d7fabf9fc19b8c43773ce219b1fa1d36cf16516d1b243d297e3e4 |

## 11. Protected checksums

Unchanged SHA-256 values before and after testing.

- docs/audit/REMEDIATION_PLAN.md — cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b
- traefik/dynamic.test.yml — 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba

## 12. Limitations

Compatibility evidence covers Linux ps, the examined Docker daemon source and the fake CLI boundary. Live Docker top was not exercised. No running disposable target was designated and stopped fixtures were left untouched. Unsupported process formats fail closed. The parser uses Python 3.9 or newer for str.removesuffix. Process names are only hints and cannot prevent concurrent build admission.

## 13. Disposition

Both findings have implementation changes and direct regression coverage. **Pruning remains disabled and disk-space reclamation is not implemented.** R4CV should independently verify process compatibility, refusal and error handling before R4 closure or R5. Neither subsequent phase was started.
