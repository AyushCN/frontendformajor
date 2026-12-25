# REL-09 R4V independent BuildKit maintenance review

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


## 1. Executive verdict

**PARTIALLY RESOLVED.** The old fixed-name lookup and host-wide cleanup are gone. Discovery identified the expected deployment in controlled tests. The process inspection command omits the PID column required by the examined Linux Docker engine. That breaks the documented successful dry run even for an otherwise valid deployment. A second parser defect can report success for an empty process sample. Neither enables pruning. Keep R4 open for a focused correction.

## 2. Repository safety verification

Reviewed /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work on remediation/audit-hardening at e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5. Physical path and Git root matched. Initially modified tracked files were .github/workflows/ci.yml, docs/RUNBOOK.md, scripts/backup_db.sh and scripts/prune_disk.sh. The 20 intentional untracked files included 11 previous REL-09 reports, the plan, Traefik fixture and seven scripts. Checked prior reports including R3V and R4 against the preceding baseline. R4 report SHA-256 was c29996198d49a582a7b72092585d356234b60b44b0a6610f1fe7f38c983ef580.

Protected SHA-256 values matched.

- docs/audit/REMEDIATION_PLAN.md — cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b
- traefik/dynamic.test.yml — 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba

Before and after tests, sorted local Unix socket inventories matched byte for byte, including all 16 exited rel09_ fixtures. Inventory hashes follow in container ID/state/name, volume name, network ID and image ID order.

```text
03a53d89847ed59fa5d421d412ece317bcde1196601fab2d1e4f62f276d8be7b
795fa39f0ac951a44321d242386f05b9c0748db9da269aadc0eca9cf965c2cb3
0c09211c5c4ba14f63fd15314a393d64296f7bc0970af793cfa8c7a563273b77
93c3f505153d7fabf9fc19b8c43773ce219b1fa1d36cf16516d1b243d297e3e4
```

No live maintenance, service inspection, production access, key or existing backup operations, staging, commits, pushes or protected original access. External data preservation follows from the isolated operations performed. No sensitive material was read to produce a backup inventory. Only this report was added to the checkout.

## 3. Compose identity verification

Independent YAML inspection and Docker Compose v5.7.1 config rendering with an absent temporary socket, explicit project review, /dev/null environment file, no interpolation and no env resolution agreed.

| File and lines | Service | Explicit container | Volume key |
|---|---|---|---|
| docker-compose.dev.yml 80–93 | buildkit | sandbox-platform-buildkit | buildkit_data |
| docker-compose.qa.yml 103–117 | qa_buildkit | api-sandbox-qa-buildkit | qa_buildkit_data |
| docker-compose.prod.yml 80–92 | buildkit | sandbox-platform-buildkit | buildkit_data |

All reference moby/buildkit:v0.19.0-rootless. Dev and production share names and could conflict on one host. The absolute configuration label distinguishes them even under the same project. QA emitted the existing obsolete version warning. No production daemon or listener was queried.

## 4. Discovery implementation assessment

scripts/inspect_buildkit.py discover() lines 40–67 resolves a fixed file under the helper's checkout, rejects missing or symlinked files, checks the rendered project and requires a single tagged moby/buildkit service. Docker ps includes stopped instances and filters by exact project and service labels. One full lowercase hexadecimal ID is required. Inspect compares ID, image reference, running status, project, service, original file and oneoff=False. Container name is never the selector.

An independent fake used service and image data extracted from all three actual models. Wrong project with unchanged service/name, wrong service, wrong file including prod substituted for dev, one-off, wrong image, changed ID and stopped state failed after three calls. Missing or duplicate services failed after one. Missing, short or duplicate IDs failed after two. This verifies consistency under trusted labels. An image tag is mutable and a file path is not a configuration digest. A replacement after inspect can stale the sample. Top uses the selected ID without rediscovery or name fallback.

## 5. Docker command safety assessment

scripts/prune_disk.sh lines 1–3 enables strict shell handling and forwards quoted arguments to isolated Python with bytecode disabled. inspect_buildkit.py lines 20–37 use an argv list, fixed local socket, trusted PATH only, closed stdin, captured output, exit checking and a 20-second per-call timeout. No shell command string is evaluated. The independent fake recorded each complete argv and checked the exact expected prefix of the following sequence after docker --host unix:///var/run/docker.sock.

```text
compose -p PROJECT -f FILE --env-file /dev/null config --no-interpolate --no-env-resolution --format json
ps --all --no-trunc --filter label=com.docker.compose.project=PROJECT --filter label=com.docker.compose.service=SERVICE --format {{.ID}}
container inspect --format '{{json .Id}} {{json .Config.Image}} {{json .State.Status}} {{json .Config.Labels}}' ID
top ID -eo comm
```

## 6. Destructive command reachability

Source and AST checks found four Docker call sites and one subprocess invocation. No CLI route to exec, buildctl, system/container/image/volume/network/builder/buildx prune, removal, stop, teardown or scratch cleanup. Confirmation only changes rejection paths. The generic internal docker(*args) helper itself has no verb allowlist. The guarantee covers the reviewed call graph with trusted code, executables, plugins and local daemon. It does not constrain arbitrary Python callers or future changes. No extra call appeared in any independent transcript.

## 7. Active-build protection

backend/internal/orchestrator/deploy.go lines 43–45, 100–105, 278 and 368 use a process-local semaphore, status update and Railpack dispatch. runtime_cache.go lines 93–127 count local artifact leases. Neither excludes other clients. No shared admission mechanism was found. Lines 88–96 of main() treat worker names as positive hints only. In each environment matching confirmation, worker evidence and a synthetic arrival marker after sample output all ended at refusal. The marker models timing without initiating work. Protection derives from absence of a destructive operation. Process visibility cannot establish idleness.

## 8. Dry run and operator controls

Lines 70–87 require dev, qa or prod and a restricted project name. Default and explicit dry runs printed the verified target and exited 0 with the original synthetic COMMAND fixture. Missing arguments, invalid deployment, malformed project, shell punctuation, conflicting modes, unknown flags and missing confirmation value exited 2 before Docker. Wrong confirmation exited 1 after inspect. Three explicit Docker overrides were refused. Ambient Compose project/file settings were excluded. The wrapper was exercised via a temporary path containing spaces and a dollar sign. The real checkout path stayed unchanged. Target output precedes top and does not indicate successful inspection.

## 9. Failure behavior

The independent executable was the only docker on its temporary PATH. Missing executable, configuration failure, unavailable daemon, permission denial, top failure, invalid JSON, truncated inspect, header alone and malformed IDs all returned 1. A 35-second synthetic delay was cut off at approximately 20 seconds with exit 1. A private stderr marker was suppressed. Two process-output limitations are detailed in section 13. The generic top error hides the PID-specific cause from operators.

## 10. CI workflow assessment

PyYAML parsed .github/workflows/ci.yml. The sole R4 workflow change replaces the old invocation at line 169 with python3 -B scripts/test_prune_disk.py from repository root. The step is conditional on earlier success in e2e-smoke-test, including lint dependency and line 168. Branch filters at lines 4–7 omit direct pushes to remediation/audit-hardening. Existing references are actions/checkout@v4, actions/setup-go@v5 and actions/setup-node@v4. No new action, privileged command, credential, secret expression or production dependency was introduced. Hosted execution and remote tag resolution were not tested.

The surrounding job already uses sudo, runs cleanup_orphan_networks.sh (lines 9–24 of that script can remove empty matching networks) and performs Compose down -v at workflow line 174. Those commands were not run. The broader job is not read-only. No workflow or job permissions block pins minimum token rights. Effective defaults depend on repository policy. These are pre-existing CI constraints outside the R4 code change.

## 11. Regression results

All listed persistent suites exited 0.

| Command | Evidence |
|---|---|
| python3 -B scripts/test_prune_disk.py -v | 11 passed |
| python3 -B scripts/test_retention_process.py -v | 17 passed |
| python3 -B scripts/test_backup_db.py --retention | 19 passed |
| python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_ | 10 passed, subset |
| python3 -B scripts/test_restore_db.py | 15 passed |
| python3 -B scripts/test_backup_db.py | 19 repeated plus offline target, failed/invalid dump, redaction and cleanup checks |

Python compile() over scripts/*.py, bash -n individually on prune_disk.sh, backup_db.sh and restore_db.sh, workflow parsing, AST command checks and git diff --check exited 0. ShellCheck, Pyflakes, Ruff, Bandit, actionlint and yamllint were unavailable.

The independent temporary harness exercised 52 CLI cases and three additional engine-model cases. Its expectations explicitly included observed defects. These are diagnostic probes, not 55 passing acceptance tests. The persistent suite checks exact argv and outcomes (scripts/test_prune_disk.py 42–81), static Compose identities (83–96) and refusal cases (98–146). Its simulated process response bypasses Docker's PID requirement. No live build or destructive test ran.

## 12. Documentation assessment

docs/RUNBOOK.md 307–350 clearly describes explicit local selection, dry run, original file identity, refusal, capacity escalation and the absence of reclamation. Examples identify sample projects. Successful inspection is unreliable on the examined engine. Add the supported process format and diagnosis when correcting the parser. The documented build admission prerequisite should remain.

## 13. Remaining findings

### R4V-F01 — Linux Docker requires a PID column

**Severity** Medium. Confirmed compatibility defect, blocking inspection acceptance.

**Affected** scripts/inspect_buildkit.py main() 89–93 and scripts/test_prune_disk.py check_script() 46–59, test_active_worker() 128–130.

**Evidence** The command requests only comm and accepts only COMMAND. backend/go.mod line 6 references Docker v28.5.2. The installed module's daemon/top_unix.go ContainerTop lines 180–199 runs ps and calls parsePSOutput. Lines 68–83 require a PID title for container filtering. The module version is evidence for that engine implementation, not proof of any deployment's server version.

**Verification** Local ps -eo comm with -q restricted to the probe process returned COMMAND alone. pid,comm returned PID COMMAND. A separate fake applied the examined PID requirement to real ps output for its own PID. All three valid deployment transcripts reached top then exited 1. Injecting PID COMMAND and a valid row also exited 1 with unexpected process listing. No live daemon top invocation was used.

**Impact** An otherwise valid dry run cannot complete on this engine. The existing fake supplies a success shape the examined daemon rejects. Cleanup remains disabled.

**Recommended action** Request pid,comm, parse the PID and command separately and retain unconditional pruning refusal. Require a realistic header, valid idle and worker rows and a missing-PID failure in the recording tests.

### R4V-F02 — Empty process sample accepted

**Severity** Low. Confirmed diagnostic defect under malformed output.

**Affected** scripts/inspect_buildkit.py main() 89–96 and scripts/test_prune_disk.py check_script().

**Evidence and verification** The parser checks header and list length but never validates each row. The independent fake returned COMMAND followed by a whitespace-only line with exit 0. The script reported completed dry run with exit 0. Header alone returned 1.

**Impact** Partial output can be mistaken for successful inspection. No cleanup follows and activity is still described as unknown.

**Recommended action** With F01 validate every row, require at least one positive numeric PID and nonempty command, and reject empty, partial or malformed output with nonzero status. Add negative fixtures checking the final Docker call.

## 14. R4 acceptance decision

| Capability | Decision |
|---|---|
| Deployment discovery | PASS WITH CONDITIONS under trusted single-file Compose identity |
| Non-destructive command safety | PASS for reviewed CLI paths |
| Functional inspection | FAIL for the examined Linux process contract |
| Safe cache pruning | Disabled. Required refusal verified. No successful prune capability established |
| Disk reclamation | None implemented or tested |

**R4 — PARTIALLY RESOLVED.** No architecture, dependency, backup format, restore approval, key lifecycle or retention change was needed. Unchanged checksums and offline regression outcomes support compatibility without re-certifying live systems.

## 15. Overall REL-09 disposition

**PARTIALLY RESOLVED.** Prior backup results stand. BuildKit selection is corrected but inspection remains incomplete. No overall closure assessment was started.

## 16. Recommended next action

Limit correction to the process command, parser, matching regression fixtures and applicable diagnostics. Preserve unconditional refusal. Verify the corrected process contract independently before closing R4. Defer R5.
