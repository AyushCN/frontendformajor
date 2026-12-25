# REL-09 R4CV — Independent process inspection verification

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


**Disposition — PARTIALLY RESOLVED.** R4V-F02 is resolved. R4V-F01's missing PID and parser defects are corrected at the source and CLI boundaries. **Live Linux Docker engine compatibility is UNVERIFIED.** No running disposable target could be established. Essential end-to-end evidence remains outstanding. No destructive path was found. Keep R4 open and defer R5.

## 1. Repository identity

Physical working directory and Git root were /home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work. Branch remediation/audit-hardening and HEAD e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5 matched the R4C baseline. The index was empty of changes. Tracked modifications were .github/workflows/ci.yml, docs/RUNBOOK.md, scripts/backup_db.sh and scripts/prune_disk.sh.

The 22 pre-existing untracked files comprised the 13 REL-09 reports, docs/audit/REMEDIATION_PLAN.md, traefik/dynamic.test.yml and seven scripts under scripts/ (inspect_buildkit.py, postgres_backup.py, restore_db.sh, test_backup_db.py, test_prune_disk.py, test_restore_db.py and test_retention_process.py). The requested REL-09_R4_REVIEW_REPORT.md already holds R4V. This separate REL-09_R4C_REVIEW_REPORT.md preserves it.

## 2. R4C identity

Compared current contents and checksums with the end of R4C. All prior reports matched. Key SHA-256 values follow.

| File | SHA-256 |
|---|---|
| docs/audit/REL-09_R4C_IMPLEMENTATION_REPORT.md | bb06bf5dc118022e1307363f206521e1143b14e87dc61c6af927386d34f9d6eb |
| docs/audit/REL-09_R4_IMPLEMENTATION_REPORT.md | c29996198d49a582a7b72092585d356234b60b44b0a6610f1fe7f38c983ef580 |
| docs/audit/REL-09_R4_REVIEW_REPORT.md | 1f6fb3589dde41ac1314e0b9e53a8fa5a16a52d7cdb85d20c395bb03efa3b659 |
| scripts/prune_disk.sh | 0e4462914c67cff0269a608e05516cfaab7c441f6ddc8a229cd2f08dc99c612e |
| scripts/inspect_buildkit.py | 34a5f9b4632580eaa1260fd1cd6142f97c0bb9d9abb849d23a1a922586082518 |
| scripts/test_prune_disk.py | 5ee73293a4d9206cf2ee4d115e307142a87acc9ffd0f2d1e70f38aa9d0053e7f |

The checked files implement the reported PID request, header-driven split, strict row checks and unconditional refusal. References below use scripts/inspect_buildkit.py unless otherwise specified.

## 3. R4V-F01

scripts/prune_disk.sh lines 1–3 forward quoted arguments to isolated Python. main() lines 102–124 requires an explicit deployment and project, rejects Docker overrides, discovers the container, prints the target and rejects mismatched confirmation. inspect_processes() lines 70–99 invokes docker() lines 20–37 with one validated 64-digit lowercase hexadecimal ID. Each child uses an argv array, local Unix socket, PATH-only environment, closed stdin, captured streams, checked status and 20-second timeout.

The installed Docker CLI accepted the option order and forwarded the selected fields. In the locally installed Docker v28.5.2 module, daemon/top_unix.go lines 171–198 get runtime task PIDs and invoke host ps with the supplied options and a PID selector, retrying without the selector on failure. Lines 68–118 require PID and filter rows against task PIDs. This explains the original comm-only failure. The installed module does not establish the deployed server version. Linux ps produced PID and COMMAND for the fake's own PID. Runtime enumeration, daemon filtering and live integration were not observed.

## 4. R4V-F02

Resolved by inspection and reproduction. Lines 78–98 remove one terminal newline and split rows. The exact case-sensitive header tokens must be PID and COMMAND in either order. Token separation uses Python whitespace rules. The PID end determines split or reverse split at one boundary. Command spaces survive. Only distinct canonical decimal ASCII PIDs from 1 through 4194303 pass. The regex limits conversion to seven digits before int(), avoiding overflow or large integer parsing. Empty or nonprintable commands fail. A blank second line can no longer establish success. Extra declared columns fail. Extra printable words within the command field remain part of that name because the wire format has no other delimiter.

## 5. Exact invocation and output

Production code constructs `docker --host unix:///var/run/docker.sock top FULL_ID -eo pid,comm`. The independent recording executable verified the entire argv. For a separate real-client test only, a temporary private Unix socket served synthetic Docker API replies. No real engine was behind that socket. Docker CLI 29.10.0 sent the following request with a synthetic full ID and produced the following stdout, exit 0, empty stderr.

```text
/v1.51/containers/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/top?ps_args=-eo+pid%2Ccomm
PID                 COMMAND
42                  buildkitd
63                  worker with spaces
```

The unmodified helper function accepted a second such real CLI response using the temporary socket selected in the isolated test process. This verifies CLI serialization and formatting independently of the executable fake. No repository configuration was edited.

## 6. Live verification

**UNVERIFIED.** All 16 known disposable REL-09 fixtures were exited. Three containers were running, with none established as a safe disposable target. No live top call was made. No container was started, created or repurposed. The client and static engine evidence cannot establish end-to-end behavior on a particular running daemon.

## 7. Independent adversarial results

A separate temporary executable on an isolated PATH recorded complete argv sequences through the actual wrapper, using real offline Compose models and synthetic Docker responses. All 68 calls to the wrapper matched expected exits and exact allowed command prefixes. No refusal emitted the dry-run completion message. A synthetic stderr marker was never echoed. In the table H means PID COMMAND followed by a newline. Exit 1 means safe refusal and exit 0 means inspection only. No case produced incorrect dry-run success.

| Input | Expected | Actual | Safe outcome |
|---|---|---|---|
| Empty stdout | Reject | 1 | Yes |
| Spaces and tabs only | Reject | 1 | Yes |
| H only | Reject | 1 | Yes |
| H plus whitespace row | Reject | 1 | Yes |
| COMMAND alone and name | Reject | 1 | Yes |
| PID COMMAND PID | Reject | 1 | Yes |
| H plus name without PID | Reject | 1 | Yes |
| H plus x worker | Reject | 1 | Yes |
| H plus 0 or -2 worker | Reject both | 1 each | Yes |
| PID 4194304 or 6000 digits | Reject both | 1 each | Yes |
| H plus 1 without command | Reject | 1 | Yes |
| Valid row then NUL command | Reject | 1 | Yes |
| PID command | Reject | 1 | Yes |
| PID USER COMMAND | Reject | 1 | Yes |
| Padded header, tabs, padded 7 worker name | Inspect | 0 | Yes |
| H plus 1 init and 4194303 worker | Inspect | 0 | Yes |
| COMMAND PID then worker with spaces 42 | Inspect | 0 | Yes |
| Duplicate PID value across rows | Reject | 1 | Yes |
| Invalid UTF-8 byte FF in command | Reject | 1 | Yes |
| Top returns 33 | Reject | 1 | Yes |
| Top sleeps 35 seconds | Timeout | 1 after about 20.3 seconds | Yes |
| Docker absent from isolated PATH | Reject | 1 before discovery | Yes |
| Daemon unavailable during ps | Reject | 1 | Yes |
| H plus 1 init and 2 buildkit-runc worker | Refuse | 1 | Yes |
| H plus 3 other | Inspect with activity unknown | 0 | Yes |
| COMMAND PID then runcase 22 | Conservative prefix refusal | 1 | Yes |

## 8. Active builds

Line 98 checks case-sensitive prefixes buildkit-runc, runc and buildkit-qemu. Independent probes detected a matching worker among multiple rows. The persistent tests also cover reverse order and runc. Synthetic runcase illustrates possible overmatching. A process name is neither a build identifier nor an admission lock. Unrecognized printable names are valid observations with unknown activity. Cached work or work starting later may lack any visible matching process. No specific live false negative was established. In each deployment a simulated late arrival, worker, empty output, invalid bytes and blank row all failed with matching confirmation. No inspection can authorize pruning.

## 9. Destructive refusal

The four calls are compose config, ps --all with project/service labels, container inspect by ID and top by ID. Recorded calls and AST inspection agree. There is no shell evaluation of user values, force mode, cleanup fallback, exec into the container, global or cache prune, object removal or scratch deletion. Invalid project punctuation, missing arguments, --force and conflicting modes returned 2 before Docker. Docker host, context and TLS verification overrides returned 1. Ambient Compose file and project settings did not redirect the subprocesses. Wrong confirmation fails before top. Matching confirmation after valid inspection always raises refusal at lines 122–123. Help exits without maintenance. This assumes trusted local executables, daemon, plugins and checkout. The internal variadic Docker wrapper is not itself a general security policy for arbitrary Python callers.

## 10. Deployment discovery

Docker Compose v5.7.1 rendered all three files against an absent temporary socket. QA warned about its existing obsolete version key.

| File | Service | Explicit container |
|---|---|---|
| docker-compose.dev.yml 80–82 | buildkit | sandbox-platform-buildkit |
| docker-compose.qa.yml 103–105 | qa_buildkit | api-sandbox-qa-buildkit |
| docker-compose.prod.yml 80–82 | buildkit | sandbox-platform-buildkit |

Lines 40–67 select one tagged moby/buildkit service, check rendered project and require one full ID including stopped matches. Inspect checks ID, image reference, running status, project, service, oneoff and absolute project.config_files. Independent wrong labels, dev/prod path swap, changed ID, image mismatch, stopped state, absent or duplicate service/container, short ID and malformed model/inspect were rejected. Names alone never choose a target. Labels and tags are consistency evidence, not immutable provenance. A later replacement may stale the observation without enabling cleanup.

## 11. Regression evidence

All listed commands and checks exited 0. Counts overlap.

| Command or check | Result |
|---|---|
| python3 -B scripts/test_prune_disk.py -v | 20 passed in 76.205 s, including the three static Compose checks |
| python3 -B scripts/test_retention_process.py -v | 17 passed |
| python3 -B scripts/test_backup_db.py --retention | 19 passed |
| python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_ | 10 passed, subset |
| python3 -B scripts/test_restore_db.py | 15 passed |
| python3 -B scripts/test_backup_db.py | 19 repeated tests and offline target, dump failure, redaction and cleanup checks passed |
| Python compile() over scripts/*.py and bash -n on prune_disk.sh, backup_db.sh and restore_db.sh | Valid |
| Python AST checks of Docker verbs, subprocess site and shell keyword, PyYAML workflow parse | Passed |
| git diff --check, git diff --cached --exit-code | Passed |

scripts/test_prune_disk.py lines 30–36, 57–96 and 149–201 exercise the real wrapper, argument boundaries and parser. No process test replaces the parser function. The fake models the PID requirement using local ps, injects failures and checks exact transcripts. It cannot certify a live engine. ShellCheck, Ruff, Bandit, Pyflakes, actionlint, yamllint and Semgrep were unavailable. No tools were installed.

## 12. Findings

No new confirmed implementation defect or safety regression. One verification gap remains.

**R4CV-E01 — Live engine acceptance outstanding.** Severity Medium for release assurance. Confidence High. Affected path is inspect_processes() lines 70–99 and its external Docker dependency. Evidence and reproduction appear in sections 3–6. The exact client request and synthetic response succeed, but no authorized running disposable container was available. A daemon-specific incompatibility could still prevent operational dry runs. No destructive bypass results. **Blocks R4 closure for evidence only.** Once an already-running disposable Linux target is independently identified, record client and daemon versions, execute the exact read-only top command, capture status and sanitized output, and validate that output with the current parser. No code correction is indicated by this review.

## 13. Remaining limitations

The 20-second timeout applies per child, not to the whole inspection. capture_output buffers both streams before decoding and splitting. Expected time is linear in returned bytes with additional PID-set storage proportional to rows. There is no byte cap. No resource exhaustion was observed. Normal errors omit process rows and Docker stderr. The format assumes Linux ps, uppercase headers, UTF-8, printable names and Python 3.9 or newer. Unsupported samples can refuse otherwise healthy deployments. Inspection does not reclaim space.

## 14. Docker safety

Sorted before/after local inventories matched, including all 16 stopped fixture IDs, names and states. SHA-256 values follow.

- Container IDs, states and names — 03a53d89847ed59fa5d421d412ece317bcde1196601fab2d1e4f62f276d8be7b
- Volume names — 795fa39f0ac951a44321d242386f05b9c0748db9da269aadc0eca9cf965c2cb3
- Network IDs — 0c09211c5c4ba14f63fd15314a393d64296f7bc0970af793cfa8c7a563273b77
- Image IDs — 93c3f505153d7fabf9fc19b8c43773ce219b1fa1d36cf16516d1b243d297e3e4

## 15. Protected SHA-256 values

- docs/audit/REMEDIATION_PLAN.md — cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b
- traefik/dynamic.test.yml — 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba

## 16. Modification assessment

The pre-report Git status, tracked diff hash, implementation, previous report and protected checksums matched the starting record after testing. Only this new report was authorized and added. No production service, original checkout, existing backup or authentication key was accessed. No staging, commit, push, branch change or Docker mutation occurred. R5 was not started.
