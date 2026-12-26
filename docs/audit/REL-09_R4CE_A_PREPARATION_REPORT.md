# REL-09 R4CE-A preparation report

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Blocked by the dry-run CLI contract.** R4CV-E01 remains open. No workflow step was added. No hosted run was requested.

## Baseline

The physical working directory and Git root were /home/swordrookie/apps/api-sandbox-links-dnsexit-work. The branch was intelligence at 81b1fc25eafa01ef5960d4d15ea378d55371aa3b. The initial working tree and index were clean. The R4 implementation, R4C implementation and R4CV review reports and both Python files matched the reviewed baseline.

## Workflow and target identity

The existing E2E job starts the dev buildkit service at .github/workflows/ci.yml line 124 without an explicit project. It checks readiness, runs the conditional Railpack smoke step at line 175 and begins maintenance validation at line 186. The intended insertion point is between those two steps. Teardown uses always(). Existing triggers, jobs and teardown are unchanged.

No project or ID was guessed. A hosted step would need to enumerate the dev Compose service including stopped instances, require exactly one result and read its full ID and Compose project from container metadata. It would need to check the service, configuration path and running state against that deployment. No hosted metadata was available during preparation.

## Contract evidence

scripts/inspect_buildkit.py lines 40–67 already resolve the configured service, list all matching instances including stopped containers, require one full lowercase 64-hex ID and check its image, labels, file and running status. Lines 102–124 accept deployment and project with mutually exclusive dry-run and confirmation options. The helper prints the discovered target before process inspection. The successful dry-run interface is:

```bash
python3 -B scripts/inspect_buildkit.py dev "$project" --dry-run
```

It takes no expected-ID argument. The internal inspect_processes(cid) function receives the discovered ID. Calling that function separately would not bind the CLI dry run to an independently supplied ID. Lines 20–37 and 70–99 capture and validate the output of the following command internally.

```bash
docker --host unix:///var/run/docker.sock top "$full_id" -eo pid,comm
```

The dry run does not print the process sample. A separate listing would be a different observation. The only CLI option accepting a full ID requests pruning and always refuses, even with an exact match. There is no safe successful dry-run invocation satisfying the explicit ID input requirement.

## Offline verification

The help command exited 0. Two parser probes used a synthetic 64-character lowercase hexadecimal ID with Docker unavailable on PATH and a blocked Docker override. Both stopped in argument parsing before discovery.

| Arguments after the script name | Exit | Diagnostic |
|---|---|---|
| dev review --dry-run FULL_ID | 2 | unrecognized arguments |
| dev review --dry-run --confirm FULL_ID | 2 | --confirm not allowed with --dry-run |

Git whitespace validation passed. Workflow integration, Compose output checks and the 71-test suite were not run after the explicit stop condition. No Docker commands, live services, backups, containers, credentials or production data were accessed. No staging, commit, push or workflow dispatch occurred. This report is the only addition.

## Decision needed

For workflow-only preparation, allow the step to compare the helper's reported full ID with independent runtime discovery and require both exit zero and the dry-run completion message. That comparison detects a mismatch after inspection. It cannot enforce an expected ID before inspection. If pre-inspection binding is mandatory, separately authorize a read-only expected-ID option that rejects mismatches before top, with regression tests. Keep confirmation refusal unchanged. R5 has not started.
