# REL-09 R4 BuildKit maintenance implementation

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


## 1. Executive summary

**PASS WITH CONDITIONS for discovery and safe refusal.** The maintenance entry point now inspects one explicitly selected local Compose deployment. No cleanup is enabled. No existing mechanism can exclude new builds during pruning, so R4-03 requires refusal. Disk usage can continue growing. Independent verification is pending.

## 2. Original discrepancy

At the baseline, scripts/prune_disk.sh lines 9–30 ran daemon-wide stopped-container, unused-image and builder pruning, then searched running names for literal buildkit, ran a 72-hour cache prune inside that name if present, and removed matching host scratch trees. Errors were suppressed before unconditional success. The name missed all three configured containers and could match an unrelated daemon.

## 3. Verified Compose service definitions

| Compose file and lines | Service | Explicit container | State volume | Host port |
|---|---|---|---|---|
| docker-compose.dev.yml 80–93 | buildkit | sandbox-platform-buildkit | buildkit_data | 1234 |
| docker-compose.qa.yml 103–117 | qa_buildkit | api-sandbox-qa-buildkit | qa_buildkit_data | 1235 |
| docker-compose.prod.yml 80–92 | buildkit | sandbox-platform-buildkit | buildkit_data | 1234 |

All three specify moby/buildkit:v0.19.0-rootless and mount persistent state at /home/user/.local/share/buildkit. QA explicitly names its volume api_sandbox_qa_buildkitdata. The other two use Compose project scoping for the volume. Explicit container names bypass project-based name generation. Dev and production can collide on the same host. Production defines BUILDKITD_FLAGS and lacks the explicit TCP command used in dev and QA. Port publication alone does not establish listener availability.

## 4. Discovery

The wrapper runs isolated Python. discover() renders a fixed repository file using the requested project and selects exactly one tagged moby/buildkit service. It lists exact project and service label matches including stopped instances and requires one full lowercase ID. It checks that ID, image reference, running status and Compose project, service, configuration path and oneoff=False labels. Neither container name nor a partial name is an identity fallback. No matching target, multiple matches, unexpected labels, stopped instances, timeouts or malformed replies fail closed.

## 5. Pruning policy

Retain all BuildKit caches regardless of age, all Docker builder cache, stopped and running containers, images, volumes, networks and scratch files. There is no cleanup schedule or automatic reclamation in this command. The old age filters never proved exclusive use. The separate cleanup_orphan_networks.sh uses network rm and backend teardown handles individual images. Neither implements BuildKit pruning. Neither was changed or executed. No other pruning script was found.

## 6. Active-build coordination

backend/internal/orchestrator/deploy.go lines 43–45, 100–105, 278 and 368 show an in-process build semaphore, database status and Railpack dispatch. builder_railpack.go lines 69–90 and 188–199 pass the BuildKit endpoint to a child. runtime_cache.go lines 94–127 count leases on individual in-memory artifacts. These cannot exclude other clients or atomically serialize a shell command with new builds. Docker top worker names provide a possible activity signal only. Cached solves, queued or newly arriving work may escape detection. Even correct full-ID confirmation fails before any mutation. No pre-check authorizes cleanup.

## 7. Safety guarantees

Implemented and fake-tested command allowlist, explicit selection, refusal and redacted Docker diagnostics. Exit 0 indicates completed inspection only. Invalid CLI usage returns 2 and operational refusals return 1. The tool assumes trusted local executables, Compose files, daemon and labels. It does not authenticate a malicious daemon. Observations may go stale. No real active-build detector or exclusive maintenance window is claimed.

## 8. Test inventory and results

All commands below exited 0.

| Command | Result |
|---|---|
| python3 -B scripts/test_prune_disk.py -v | 11 tests passed |
| python3 -B scripts/test_retention_process.py -v | 17 passed |
| python3 -B scripts/test_backup_db.py --retention | 19 passed |
| python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_ | 10 passed, included in retention |
| python3 -B scripts/test_restore_db.py | 15 passed |
| python3 -B scripts/test_backup_db.py | 19 passed again plus offline target, dump failure, redaction and cleanup checks |
| bash -n on scripts/prune_disk.sh, scripts/backup_db.sh and scripts/restore_db.sh individually | syntax valid |
| python3 -B with compile() on scripts/*.py | syntax valid |
| python3 -B with PyYAML safe_load and AST checks | workflow parsed, four Docker subcommands, one subprocess.run site, no shell keyword |
| git diff --check and git diff --cached --exit-code | clean whitespace and index |

The recording fake compares every argument and the entire call sequence, including negative paths. Cases cover three environments, different projects, absent or duplicate services and containers, unrelated image, wrong labels/ID, stopped state, invalid selection, Docker overrides, active worker, late arrival marker after output, confirmation mismatch, correct confirmation, operation failures, daemon outage and permission denial. Extra image, volume or sandbox removal commands would fail the transcript. The marker models a race without starting a build. Real Compose v5.7.1 parsed each file against an absent temporary socket. QA emitted the existing obsolete version warning. No previous standalone pruning tests existed. ShellCheck, Pyflakes, Ruff, Bandit, actionlint and yamllint were unavailable. Hosted CI was not run.

## 9. Exact permitted Docker commands

Each line uses the prefix `docker --host unix:///var/run/docker.sock`. Placeholders are single argv values. Config uses the absolute selected file. Each call has a 20-second timeout.

```text
compose -p PROJECT -f FILE --env-file /dev/null config --no-interpolate --no-env-resolution --format json
ps --all --no-trunc --filter label=com.docker.compose.project=PROJECT --filter label=com.docker.compose.service=SERVICE --format '{{.ID}}'
container inspect --format '{{json .Id}} {{json .Config.Image}} {{json .State.Status}} {{json .Config.Labels}}' FULL_ID
top FULL_ID -eo comm
```

## 10. Prohibited actions

No Docker exec, buildctl prune, system, builder, image, network, volume or container pruning, removal, stop, restart, Compose teardown or filesystem cleanup in this entry point. No force override.

## 11. Files changed

- scripts/prune_disk.sh retains its executable entry point.
- scripts/inspect_buildkit.py adds discovery and refusal.
- scripts/test_prune_disk.py adds recording tests and offline config parsing.
- .github/workflows/ci.yml replaces only the obsolete no-argument maintenance test with the offline suite.
- docs/RUNBOOK.md replaces global prune guidance with deployment inspection and escalation.
- docs/audit/REL-09_R4_IMPLEMENTATION_REPORT.md records this phase.

## 12. Compatibility impact

No-argument cron invocations now fail. Supply deployment and project as documented. Only single-file deployments on the standard local Unix socket are supported. Compose must support the specified config flags. No changes to deployment definitions, application, backup format, keys, retention, restore or approval contracts.

## 13. Remaining limitations

Live labels, Docker top formatting, daemon readiness and detection sensitivity remain unverified on actual deployments. A process hint can produce false positives. No destructive action is available even on an apparently idle host. Enabling one would need separate authorization and admission control covering every relevant client.

## 14. Safety verification

Working root /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work on remediation/audit-hardening at e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5. Existing runbook changes were preserved outside the pruning section. The pre-existing scripts/backup_db.sh diff, ten previous reports, backup helpers, tests and Compose checksums were preserved. Protected SHA-256 values remained unchanged.

- docs/audit/REMEDIATION_PLAN.md `cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b`
- traefik/dynamic.test.yml `1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba`

Before and after sorted local inventory SHA-256 matched, including 16 exited rel09_ fixtures.

| Inventory | SHA-256 |
|---|---|
| Container ID/state/name | 03a53d89847ed59fa5d421d412ece317bcde1196601fab2d1e4f62f276d8be7b |
| Volume names | 795fa39f0ac951a44321d242386f05b9c0748db9da269aadc0eca9cf965c2cb3 |
| Network IDs | 0c09211c5c4ba14f63fd15314a393d64296f7bc0970af793cfa8c7a563273b77 |
| Image IDs | 93c3f505153d7fabf9fc19b8c43773ce219b1fa1d36cf16516d1b243d297e3e4 |

Real Docker access was limited to local inventory and offline config parsing. No maintenance against a live daemon, production service access, backup or authentication file operations outside synthetic fixtures, staging, commit, push, branch change or protected original access. Safety for external backups and keys follows from operation scope, without reading sensitive data.

## 15. Recommended independent verification

Review R4 only. Challenge label and file mismatches, multiple projects, stale ID and late worker cases with a separate recording fake. Check command allowlisting, CI compatibility and fail-closed behavior. Do not execute real pruning.
