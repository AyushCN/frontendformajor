# REL-09 retention key lifecycle implementation

> Historical review. Findings and test results describe the revision examined. For current operation and subsequent reviews, consult the [project guide](../PROJECT_GUIDE.md) and [documentation index](../README.md).


Phase 1B.1-R1C · 22 December 2026

**R1C PASS for the offline scope. R1 PASS WITH CONDITIONS. Overall REL-09 PARTIALLY RESOLVED.**

## Findings and decisions

The R1V review found that losing the authentication key could silently split generations on the next publication (Medium), operator guidance omitted custody and recovery (Medium), and review probes lacked persistent coverage (Low). Previously a publisher tested path existence and generated a new key on absence. A correctly sized replacement could also sign new publications. A sweep alone never generated a key. Existing mode, ownership, link and size checks already rejected malformed files. No rotation protocol existed.

## Contract and changes

- `scripts/postgres_backup.py` — read_state, install_state, history, authentic_history and publication_key implement one local generation per trusted root. The key and new .retention-v1.key-id are separate 32-byte private single-link regular files owned by the effective UID with mode 0600. The ID is HMAC-SHA256 over a fixed domain label under the key. It detects accidental substitution while the trusted ID survives. Neither file belongs in the bundle.
- Missing key plus ID or historical evidence blocks publication with a recovery diagnostic. A second key read allows a concurrent winner. Bootstrap considers canonical names including duplicates and immediate non-staging directories containing metadata. Ambiguous history can block publication even for older unsigned bundles. Only publishers can initialize absent state. Bare SQL gzip files alone do not prevent initialization.
- An existing key without an ID can finish enrollment. Where history exists, a prior manifest must authenticate under that key and directory identity. One witness establishes continuity with that generation only. Every expiry candidate still needs full independent validation twice. A pre-ID sweep uses the original per-manifest verification without writing state. Invalid, unreadable or mismatched state fails closed. A failed publication exits nonzero before expiry, including when retention is disabled.
- Each file is written exclusively in private staging, flushed, file-synced and installed using Linux renameat2 with no replacement. Contenders reread the installed winner. A failed write cannot install a partial file. An interruption between installs leaves a complete key for the next publisher. These two renames are individually atomic. Directory crash durability is unverified.
- `scripts/test_backup_db.py` — added ten focused cases, strengthened CLI and collision checks, created the valid control before ambiguous history in the fabrication fixture and updated optional integration inventory for the ID.
- `docs/RUNBOOK.md` — corrected expiry prerequisites and added custody, loss, recovery and rotation guidance.
- `docs/audit/REL-09_KEY_LIFECYCLE_IMPLEMENTATION_REPORT.md` — this report is the sole new repository path.

## Validation

All commands below exited 0 in the authorized checkout.

- `python3 -B -m unittest discover -s scripts -p test_backup_db.py -k test_key_` — 10 passed.
- `python3 -B scripts/test_backup_db.py --retention` — 19 passed including the existing collision and malformed-bundle regressions.
- `python3 -B scripts/test_backup_db.py` — 19 passed plus offline target, dump failure, redaction and cleanup checks.
- `python3 -B -c 'from pathlib import Path; [compile(p.read_bytes(),str(p),"exec") for p in map(Path,["scripts/postgres_backup.py","scripts/test_backup_db.py"])]'` — both helpers compiled in memory.
- `bash -n scripts/backup_db.sh && bash -n scripts/restore_db.sh` — both wrappers parsed.
- `git diff --check` — tracked whitespace check passed.

Synthetic temporary fixtures covered missing historical state with and without ID, renamed history, ID alone, wrong keys before and after enrollment, valid upgrade, bad ID, symlink, hard link, 0644 mode, zero/31/33 bytes and injected permission denial. Six threads met at the key rename and agreed on the installed winner. Injected file sync and ID rename interruptions tested absence of partial installed state and reuse of a complete key. Collision tests exercised occupied and empty targets. Simulated ENOSYS, EOPNOTSUPP and EXDEV rejected publication. Different second eligibility tokens prevented removal. Fixture snapshots checked preservation and a recorder replaced expiry deletion. CLI fixtures used synthetic inputs and disabled expiry for successful publication. This is local offline evidence, without process-kill, power-loss, distributed filesystem, live PostgreSQL or Docker validation.

## Recovery and limitations

Pause jobs, verify the intended mount and ownership, preserve suspect state and securely recover the exact original generation from independent escrow. Verify historical authentication before resuming expiry. If unavailable, retain the old root under manual review and provision a separately approved new root. Never substitute a new key in place. The restore code remains unchanged and does not require this key. Independently verify archive trust. Key loss can indefinitely prevent automatic expiry.

One generation per root avoids a keyring and overlapping rotation policy. A missing mount or loss of all state and recognizable history cannot be distinguished locally from a fresh root. A valid unpinned key without history has no independent provenance. Local HMAC cannot protect against control of both root and key. Copied or remounted directories may fail inode or device checks. Operators must secure ancestors and avoid concurrent mutation. Reader coordination, validation-to-deletion races, restore metadata validation and the BuildKit maintenance service discrepancy remain separate work.

## Git and acceptance

Repository `/home/swordrookie/projects/api_sandbox_links/api-sandbox-links-dnsexit-work`, branch `remediation/audit-hardening`, HEAD `e4bf9e5198c2a78addb1b7767f9aa8fae7fe81b5`. No staged changes, branch changes, commits or pushes. The runbook and backup wrapper were already tracked modifications. The wrapper was left untouched. Both Python files were already untracked and edited in place. All other existing untracked paths were preserved. Compared the edited files with the starting snapshots separately from Git's tracked diff.

Protected SHA-256 values at baseline and verification

- `docs/audit/REMEDIATION_PLAN.md` — cb78487675d7b7ceac62e01993a714aafcb73a40a11cec4801b3d255141e484b
- `traefik/dynamic.test.yml` — 1dab268026e6f47bff2021f639d6c8561e8aa16175a448369303abe5f824ffba

The requested key-loss preservation, invalid-state rejection, first-use race, interruption, persistent probes and runbook requirements passed within the stated assumptions. No actual backup root, production key, protected original checkout or Docker resource was operated on. No restore changes or later-phase work were performed.
