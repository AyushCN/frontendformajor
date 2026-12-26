"""PostgreSQL backup and fresh-database restore for API Sandbox Links."""
from contextlib import contextmanager
import ctypes
import fcntl
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qsl, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SERVICES = {"dev": "postgres", "prod": "postgres", "qa": "qa_postgres"}
DUMP = "database.dump"
META = "metadata.json"


def require(condition, message):
    if not condition:
        raise SystemExit("ERROR: " + message)


def run(command, error, *, env=None, output=subprocess.PIPE, source=None):
    # Never forward child diagnostics. libpq and Compose may echo connection data.
    result = subprocess.run(command, env=env, stdin=source or subprocess.DEVNULL,
                            stdout=output, stderr=subprocess.PIPE)
    if result.returncode and b'unrecognized configuration parameter "transaction_timeout"' in result.stderr:
        require(False, "Incompatible PostgreSQL client and server (transaction_timeout)")
    require(result.returncode == 0, error)
    return result.stdout


def connection(url):
    """Accept a single explicit TCP endpoint without libpq routing overrides."""
    try:
        uri = urlsplit(url)
        host = uri.hostname or ""
        port = 5432 if uri.port is None else uri.port
        db = unquote(uri.path[1:], errors="strict")
        user = unquote(uri.username or "", errors="strict")
        opts = parse_qsl(uri.query, strict_parsing=True)
        require(uri.scheme in ("postgres", "postgresql") and not uri.fragment
                and re.fullmatch(r"[a-zA-Z0-9_.:-]+", host) and 0 < port <= 65535
                and uri.path.startswith("/") and db and user
                and not re.search(r"[\x00-\x20]", url)
                and (not opts or (len(opts) == 1 and opts[0][0] == "sslmode"
                                  and opts[0][1] in ("disable", "allow", "prefer", "require",
                                                    "verify-ca", "verify-full"))),
                "Expected a single PostgreSQL URL with user, host and database (optional sslmode)")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PG")}
        env.update(PGHOST=host, PGPORT=str(port), PGUSER=user, PGCONNECT_TIMEOUT="10")
        if uri.password is not None:
            env["PGPASSWORD"] = unquote(uri.password, errors="strict")
        if opts:
            env["PGSSLMODE"] = opts[0][1]
        return db, env
    except (ValueError, UnicodeError):
        require(False, "Invalid PostgreSQL URL")


def match_client(tool, db, env):
    # A newer client can generate SQL that the source server cannot replay.
    version = run(["psql", "-XAtw", "-d", db, "-c", "SHOW server_version_num"],
                  "Cannot connect to PostgreSQL to verify server version", env=env)
    major = re.search(r"\(PostgreSQL\) (\d+)\.", tool)
    require(major and int(major[1]) == int(version) // 10000,
            "Use PostgreSQL client tools matching the server major version")


def compose_target(environment, project):
    require(environment in SERVICES and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project),
            "Compose requires BACKUP_ENV=dev|qa|prod and BACKUP_PROJECT")
    service = SERVICES[environment]
    path = ROOT / f"docker-compose.{environment}.yml"
    compose = ["docker", "compose", "-p", project, "-f", str(path)]
    config = json.loads(run(compose + ["config", "--format", "json"],
                            "Invalid Compose configuration"))
    require(service in config["services"], "PostgreSQL service missing from Compose configuration")
    settings = config["services"][service]["environment"]
    db, user = settings.get("POSTGRES_DB"), settings.get("POSTGRES_USER")
    require(db and user, "Missing Compose database or role")
    ids = run(compose + ["ps", "--status", "running", "-q", service],
              "Cannot discover running Compose service").decode().split()
    require(len(ids) == 1 and re.fullmatch("[0-9a-f]{12,64}", ids[0]),
            "Expected exactly one running PostgreSQL service")
    labels = json.loads(run(["docker", "inspect", "--format", "{{json .Config.Labels}}", ids[0]],
                            "Cannot verify Compose identity"))
    for key, value in (("project", project), ("service", service),
                       ("project.config_files", str(path))):
        require(labels.get("com.docker.compose." + key) == value,
                "Running service does not match expected Compose project, file or service")
    # Pin all operations to this container, even if Compose recreates the service.
    prefix = ["docker", "exec", "-i", ids[0]]
    run(prefix + ["sh", "-c", 'test "$POSTGRES_DB" = "$1" && test "$POSTGRES_USER" = "$2"',
                  "check", db, user], "Running PostgreSQL settings differ from Compose")
    return db, user, prefix


def digest(path):
    h = hashlib.sha256()
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        check(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "expected regular archive")
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path, prefix):
    # Consume all data blocks, not just the custom archive's table of contents.
    with path.open("rb") as stream:
        run(prefix + ["pg_restore", "--exit-on-error", "--file=/dev/null"],
            "Archive verification failed", source=stream, output=subprocess.DEVNULL)


# metadata.json retains the original restore fields. Retention additionally needs
# proof of publication from this backup root, not just a self-reported checksum.
KEY = ".retention-v1.key"
KEY_ID = ".retention-v1.key-id"
FORMAT = "pg_dump custom gzip-6"
STAMP = "%Y%m%dT%H%M%SZ"
NAME = re.compile(r"db_backup_([0-9]{8}T[0-9]{6}Z)_([0-9a-f]{32})")
FIELDS = {"version", "id", "source", "utc", "postgres_major", "format", "archive",
          "size", "sha256", "tool", "revision", "signature"}


class InvalidBundle(ValueError):
    pass


def check(ok, reason):
    if not ok:
        raise InvalidBundle(reason)


def private_file(path):
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
          info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600,
          "expected a private regular file")
    return info


DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
QUARANTINE = ".quarantine-"
LOCK_SECONDS = 2.0


@contextmanager
def directory(path):
    fd = os.open(path, DIR_FLAGS)
    try:
        yield fd
    finally:
        os.close(fd)


def sync_directory(path):
    with directory(path) as fd:
        os.fsync(fd)


def ensure_root(root):
    # Persist each newly created directory entry, including missing ancestors.
    if not root.exists():
        ensure_root(root.parent)
        root.mkdir(mode=0o700, exist_ok=True)
        sync_directory(root.parent)
    sync_directory(root)


def same_entry(fd, path):
    info = os.fstat(fd)
    check(os.path.samestat(info, path.lstat()), "directory identity changed")
    return info


@contextmanager
def locked(path, mode, wait=LOCK_SECONDS):
    """One open description per acquisition. Closing the last fd releases flock."""
    with directory(path) as fd:
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(fd, mode | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                check(remaining > 0, "directory lock busy, retry later")
                time.sleep(min(0.025, remaining))
        info = same_entry(fd, path)
        check(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
              "expected private directory")
        yield fd


def inspect_pending(root):
    """Read-only and deliberately conservative, including live stages."""
    pending = 0
    for path in root.iterdir():
        if path.name.startswith((".partial-", QUARANTINE)):
            pending += 1
            kind = "quarantine" if path.name.startswith(QUARANTINE) else "partial"
            print(f"WARNING: {kind} entry preserved, inspect backup root", file=sys.stderr)
    return pending


def rename_new(stage, final, parent=-100):
    # Linux renameat2(RENAME_NOREPLACE) also refuses an existing empty directory.
    # No check-then-rename fallback on filesystems lacking this primitive.
    no_replace = 1
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(parent, os.fsencode(stage), parent, os.fsencode(final), no_replace) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def read_state(path):
    try:
        info = private_file(path)
    except FileNotFoundError:
        return None
    except InvalidBundle:
        raise InvalidBundle("unsafe retention key or key ID") from None
    check(info.st_size == 32, "invalid retention key or key ID length")
    data = private_bytes(path, 32)
    check(len(data) == 32, "invalid retention key or key ID length")
    return data


def install_state(stage, path, data):
    # Only fully written files compete. A losing publisher reads the winner.
    new = stage / path.name
    with new.open("xb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        check(stream.write(data) == len(data), "short retention state write")
        stream.flush()
        os.fsync(stream.fileno())
    try:
        rename_new(new, path)
    except FileExistsError:
        new.unlink()
    sync_directory(stage)
    sync_directory(path.parent)
    winner = read_state(path)
    check(winner is not None, "retention state disappeared")
    return winner


def history(root):
    # Include duplicate IDs and ambiguous or renamed bundles during bootstrap.
    for path in root.iterdir():
        if NAME.fullmatch(path.name):
            yield path
        elif not path.name.startswith(".partial-") and stat.S_ISDIR(path.lstat().st_mode):
            try:
                (path / META).lstat()
            except FileNotFoundError:
                continue
            yield path


def authentic_history(path, key):
    # Pre-ID roots need a witness for the key, never authority to delete here.
    if path.name.startswith(QUARANTINE):
        return False
    try:
        if not stat.S_ISDIR(path.lstat().st_mode) or private_file(path / META).st_size > 16384:
            return False
        data = json.loads((path / META).read_bytes().decode(), object_pairs_hook=unique_fields)
        return (type(data) is dict and data.keys() == FIELDS and
                hmac.compare_digest(signature(key, path, data), data["signature"]))
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        return False


def publication_key(root, stage=None):
    """Only publishers initialize state. A sweep never repairs missing files."""
    try:
        key = read_state(root / KEY)
        key_id = read_state(root / KEY_ID)
        if key is None:
            check(stage is not None, "missing retention key")
            if key_id is not None or any(history(root)):
                # Another first publisher may have installed both since our read.
                key = read_state(root / KEY)
                check(key is not None, "missing historical retention key, recover original")
            else:
                key = install_state(stage, root / KEY, secrets.token_bytes(32))
        expected = hmac.digest(key, b"retention-v1/key-id", "sha256")
        if key_id is None and stage is not None:
            # Upgrade an R1 root, or resume between the two atomic installs.
            previous = list(history(root))
            check(not previous or any(authentic_history(p, key) for p in previous),
                  "cannot authenticate retention history, verify original key")
            key_id = install_state(stage, root / KEY_ID, expected)
        if key_id is not None:
            check(hmac.compare_digest(key_id, expected), "retention key ID mismatch")
        return key
    except OSError:
        raise InvalidBundle("retention key state inaccessible or initialization failed") from None


def signature(key, path, manifest, info=None):
    # Same-parent rename preserves the directory inode. A copied directory is
    # deliberately ineligible even if its original name and bytes are preserved.
    info = info or path.lstat()
    fields = {k: v for k, v in manifest.items() if k != "signature"}
    payload = json.dumps([info.st_dev, info.st_ino, fields], sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode()
    return hmac.digest(key, payload, "sha256").hex()


def unique_fields(pairs):
    fields = dict(pairs)
    check(len(fields) == len(pairs), "duplicate JSON field")
    return fields


def tool_major(tool):
    match = re.fullmatch(r"pg_dump \(PostgreSQL\) ([1-9][0-9]*)\.[0-9]+[ -~]*", tool)
    check(match, "unexpected pg_dump version")
    return int(match[1])


def validate_manifest(path, name, identity, key, *, raw=None, fd=None):
    """Check the exact published name, or the intended name while staging."""
    match = NAME.fullmatch(name)
    check(match, "invalid name")
    info = path.lstat() if fd is None else same_entry(fd, path)
    check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
          and stat.S_IMODE(info.st_mode) == 0o700, "expected private directory")
    if fd is not None:
        path = Path("/proc/self/fd") / str(fd)
        check(os.path.samestat(info, path.stat()), "cannot pin bundle directory")
    check({p.name for p in path.iterdir()} == {META, DUMP}, "unexpected bundle members")
    meta, archive = path / META, path / DUMP
    check(0 < private_file(meta).st_size <= 16384, "invalid manifest size")
    size = private_file(archive).st_size
    encoded = private_bytes(meta) if raw is None else raw
    data = json.loads(encoded.decode("utf-8"), object_pairs_hook=unique_fields)
    check(type(data) is dict and data.keys() == FIELDS, "invalid manifest fields")
    check(type(data["version"]) is int and data["version"] == 1, "unsupported schema")
    check(data["id"] == match[2] and data["utc"] == match[1], "name mismatch")
    created = dt.datetime.strptime(data["utc"], STAMP).replace(tzinfo=dt.timezone.utc)
    check(created.strftime(STAMP) == data["utc"] and created.timestamp() <= time.time(),
          "invalid creation time")
    # Restore checks the authenticated source against independent approval after snapshotting.
    if raw is not None:
        identity = data["source"]
    check(data["source"] == identity and isinstance(identity, dict), "source mismatch")
    env = identity.get("environment")
    check(re.fullmatch(r"[A-Za-z0-9_.-]+", env) and env not in (".", "..")
          and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}", identity.get("database")),
          "invalid source identity")
    if identity.get("mode") == "url":
        check(identity.keys() == {"mode", "environment", "database", "host", "port"}
              and re.fullmatch(r"[a-zA-Z0-9_.:-]+", identity["host"])
              and re.fullmatch(r"[1-9][0-9]{0,4}", identity["port"])
              and int(identity["port"]) <= 65535, "invalid URL source")
    else:
        check(identity.keys() == {"mode", "environment", "database", "project", "service"}
              and identity["mode"] == "compose" and env in SERVICES
              and identity["service"] == SERVICES[env]
              and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", identity["project"]), "invalid Compose source")
    check(data["archive"] == DUMP and data["format"] == FORMAT, "invalid archive descriptor")
    check(type(data["postgres_major"]) is int
          and data["postgres_major"] == tool_major(data["tool"]), "inconsistent tool version")
    check(data["revision"] is None or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", data["revision"]),
          "invalid revision")
    check(type(data["size"]) is int and data["size"] == size > 0, "incorrect archive size")
    check(re.fullmatch("[0-9a-f]{64}", data["sha256"])
          and re.fullmatch("[0-9a-f]{64}", data["signature"]), "invalid digest encoding")
    check(hmac.compare_digest(signature(key, path, data, info), data["signature"]),
          "unverified publication")
    return created.timestamp(), data


def validate_bundle(path, name, identity, key, fd=None):
    created, data = validate_manifest(path, name, identity, key, fd=fd)
    archive = (path if fd is None else Path("/proc/self/fd") / str(fd)) / DUMP
    check(digest(archive) == data["sha256"], "archive checksum mismatch")
    return created, data["signature"]


def publish(stage, final, source, tool, revision, prefix):
    check(stage.parent == final.parent and stage.name.startswith(".partial-"), "invalid staging")
    match = NAME.fullmatch(final.name)
    check(match, "invalid publication name")
    archive = stage / DUMP
    size = private_file(archive).st_size
    check(size > 0, "empty archive")
    checksum = digest(archive)
    verify(archive, prefix)
    with locked(stage, fcntl.LOCK_EX) as fd, locked(stage.parent, fcntl.LOCK_SH) as parent:
        with archive.open("rb") as stream:
            os.fsync(stream.fileno())
        key = publication_key(stage.parent, stage)
        write_manifest(stage, match, source, tool, revision, size, checksum, key)
        validate_bundle(stage, final.name, source, key, fd)
        os.fsync(fd)
        os.fsync(parent)
        same_entry(fd, stage)
        same_entry(parent, stage.parent)
        rename_new(stage.name, final.name, parent)
        try:
            os.fsync(parent)
        except OSError:
            raise InvalidBundle("bundle visible, publication durability uncertain, inspect root") from None


def write_manifest(stage, match, source, tool, revision, size, checksum, key):
    data = dict(version=1, id=match[2], source=source, utc=match[1],
                postgres_major=tool_major(tool), format=FORMAT, archive=DUMP,
                size=size, sha256=checksum, tool=tool, revision=revision)
    data["signature"] = signature(key, stage, data)
    with (stage / META).open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def discover(root, snapshots=False):
    candidates = {}
    for path in root.iterdir():
        match = NAME.fullmatch(path.name)
        if match:
            try:
                info = path.lstat()
            except OSError:
                print("WARNING: retention cannot inspect candidate", file=sys.stderr)
                info = None
            candidates.setdefault(match[2], []).append((path, info))
    for group in candidates.values():
        if len(group) == 1:
            path, info = group[0]
            if info is not None:
                yield (path, info) if snapshots else path
        else:
            print("WARNING: retention skipped duplicate bundle ID", file=sys.stderr)


def eligible(path, identity, cutoff, fd):
    try:
        if same_entry(fd, path).st_mtime >= cutoff:
            return None
        key = publication_key(path.parent)
        created, token = validate_bundle(path, path.name, identity, key, fd)
        return token if created < cutoff else None
    except (OSError, ValueError, TypeError, OverflowError, RecursionError) as error:
        # Never echo JSON, connection information or untrusted filesystem paths.
        reason = str(error) if isinstance(error, InvalidBundle) else type(error).__name__
        print(f"WARNING: retention skipped {path.name}: {reason}", file=sys.stderr)
        return None


def member_identity(fd):
    members = {}
    for name in os.listdir(fd):
        check(name in (DUMP, META), "unexpected bundle member")
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid()
              and stat.S_IMODE(info.st_mode) == 0o600, "unsafe bundle member")
        members[name] = (info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns)
    return members


def remove_claim(root_fd, name, fd, members):
    # Never recurse. A replacement at the old public name is irrelevant.
    for member in (DUMP, META):
        for directory_fd in (root_fd, fd):
            info = os.fstat(directory_fd)
            check(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                  "unsafe directory during removal")
        check(os.path.samestat(os.fstat(fd), os.stat(name, dir_fd=root_fd, follow_symlinks=False))
              and member_identity(fd) == members, "quarantine changed")
        os.unlink(member, dir_fd=fd)
        del members[member]
    os.fsync(fd)
    check(os.path.samestat(os.fstat(fd), os.stat(name, dir_fd=root_fd, follow_symlinks=False)),
          "quarantine replaced")
    os.rmdir(name, dir_fd=root_fd)
    os.fsync(root_fd)


def retire(path, fd, token, identity, cutoff):
    root = path.parent
    hidden = QUARANTINE + path.name + "-" + secrets.token_hex(8)
    # Lock order is always bundle then root. Never wait while sweeping.
    with locked(root, fcntl.LOCK_EX, 0) as parent:
        root_info = os.fstat(parent)
        check(root_info.st_dev == os.fstat(fd).st_dev, "different filesystem")
        suffix = path.name[-32:]
        check(not any(n != path.name and n.endswith(suffix) and NAME.fullmatch(n)
                      for n in os.listdir(parent)), "duplicate bundle ID")
        os.fsync(parent)  # refuse unsupported directory sync before changing names
        same_entry(parent, root)
        check(same_entry(fd, path).st_mtime < cutoff, "candidate age changed")
        rename_new(path.name, hidden, parent)
        os.fsync(parent)
    # A crash from this point leaves a self-identifying entry for manual review.
    with directory(root) as parent:
        check(os.path.samestat(root_info, os.fstat(parent)), "backup root replaced")
        claimed = root / hidden
        check(same_entry(fd, claimed).st_mtime < cutoff, "quarantine age changed")
        members = member_identity(fd)
        key = publication_key(root)
        created, current = validate_bundle(claimed, path.name, identity, key, fd)
        check(created < cutoff and current == token and hmac.compare_digest(key, publication_key(root)),
              "quarantine validation changed")
        same_entry(parent, root)
        same_entry(fd, claimed)
        remove_claim(parent, hidden, fd, members)


def expire(root, days, identity):
    if not days:
        return
    inspect_pending(root)
    cutoff = time.time() - days * 86400
    failures = 0
    for path, observed in discover(root, snapshots=True):
        if observed.st_mtime >= cutoff:
            continue
        try:
            with locked(path, fcntl.LOCK_EX, 0) as fd:
                info = os.fstat(fd)
                check(os.path.samestat(info, observed) and info.st_ctime_ns == observed.st_ctime_ns,
                      "candidate replaced since discovery")
                token = eligible(path, identity, cutoff, fd)
                if token and eligible(path, identity, cutoff, fd) == token:
                    retire(path, fd, token, identity, cutoff)
        except (OSError, ValueError, TypeError, OverflowError, RecursionError, AttributeError) as error:
            reason = str(error) if isinstance(error, InvalidBundle) else type(error).__name__
            print(f"WARNING: retention stopped for {path.name}: {reason}, inspect root", file=sys.stderr)
            if isinstance(error, OSError) and not isinstance(error, (NotADirectoryError, FileNotFoundError)):
                failures += 1
    if failures:
        raise OSError("retention I/O failure, inspect backup root")



def cleanup_stage(stage, original):
    # A complete-looking stage after a publication error needs inspection.
    try:
        info = stage.lstat()
    except FileNotFoundError:
        return
    check(os.path.samestat(info, original), "stage replaced, inspect root")
    with directory(stage) as fd:
        same_entry(fd, stage)
        names = set(os.listdir(fd))
        if not names <= {DUMP, KEY, KEY_ID}:
            print("WARNING: partial publication preserved, inspect backup root", file=sys.stderr)
            return
        for name in names:
            same_entry(fd, stage)
            private_file(stage / name)
            os.unlink(name, dir_fd=fd)
        os.fsync(fd)
        same_entry(fd, stage)
        stage.rmdir()
        sync_directory(stage.parent)


def backup(url):
    environment = os.getenv("BACKUP_ENV", "direct" if url else "")
    project = os.getenv("BACKUP_PROJECT", "")
    days = int(os.getenv("RETENTION_DAYS", "14"))
    require(days >= 0, "RETENTION_DAYS must be nonnegative")
    require(not (url and project), "Ambiguous URL and Compose project, select one")
    if url:
        db, env = connection(url)
        prefix = []
        flags = []
        source = dict(mode="url", environment=environment, database=db,
                      host=env["PGHOST"], port=env["PGPORT"])
    else:
        db, user, prefix = compose_target(environment, project)
        env = None
        flags = ["-h", "/var/run/postgresql", "-p", "5432", "-U", user]
        source = dict(mode="compose", environment=environment, database=db,
                      project=project, service=SERVICES[environment])
    require(re.fullmatch(r"[A-Za-z0-9_.-]+", environment)
            and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}", db), "Invalid environment or database name")
    tool = run(prefix + ["pg_dump", "--version"], "Cannot identify pg_dump").decode().strip()
    if url:
        match_client(tool, db, env)
    revision = None
    if shutil.which("git"):
        git = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if git.returncode == 0:
            revision = git.stdout.decode().strip()
    root = Path(os.getenv("BACKUP_DIR") or "/var/backups/api-sandbox").absolute()
    check(root.resolve() == root, "expected canonical backup root without symlinks")
    ensure_root(root)
    root_info = root.lstat()
    check(root_info.st_uid == os.geteuid() and stat.S_IMODE(root_info.st_mode) == 0o700,
          "expected private backup root")
    inspect_pending(root)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stage = Path(tempfile.mkdtemp(dir=root, prefix=".partial-"))
    original = stage.lstat()
    final = root / f"db_backup_{stamp}_{secrets.token_hex(16)}"
    try:
        dump = stage / DUMP
        with dump.open("xb") as stream:
            run(prefix + ["pg_dump", "-w", "-Fc", "-Z", "6", *flags, "-d", db],
                "Database connection or pg_dump failed", env=env, output=stream)
            os.fsync(stream.fileno())
        publish(stage, final, source, tool, revision, prefix)
    finally:
        cleanup_stage(stage, original)
    try:
        expire(root, days, source)
    except (OSError, ValueError):
        require(False, "Backup published but retention failed")
    print(final)


def private_bytes(path, limit=16384):
    """Read one bounded regular file, rejecting links and changed identity."""
    before = private_file(path)
    check(0 < before.st_size <= limit, "invalid private file size")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        check(os.path.samestat(before, info) and stat.S_ISREG(info.st_mode),
              "private file changed")
        raw = stream.read(limit + 1)
        after = private_file(path)
        check(os.path.samestat(info, after) and before.st_ctime_ns == after.st_ctime_ns
              and len(raw) == before.st_size, "private file changed")
        return raw


def parse_approval(raw):
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    check(type(data) is dict and data.keys() == {
        "version", "bundle", "id", "directory", "device", "inode", "manifest_sha256",
        "archive_sha256", "archive_size", "source", "target"
    } and type(data["version"]) is int and data["version"] == 2,
          "expected a version 2 restore plan")
    match = NAME.fullmatch(data["bundle"])
    check(match and data["id"] == match[2] and Path(data["directory"]).is_absolute()
          and Path(data["directory"]).name == data["bundle"]
          and all(type(data[k]) is int and data[k] >= 0 for k in ("device", "inode", "archive_size"))
          and data["archive_size"] > 0 and data["inode"] > 0
          and all(re.fullmatch("[0-9a-f]{64}", data[k]) for k in ("manifest_sha256", "archive_sha256"))
          and type(data["source"]) is dict and type(data["target"]) is dict,
          "invalid approved artifact")
    source, target = data["source"], data["target"]
    source_fields = {"mode", "environment", "database"}
    source_fields.update({"host", "port"} if source.get("mode") == "url" else {"project", "service"})
    check(source.keys() == source_fields and source["mode"] in ("url", "compose")
          and all(type(v) is str and v for v in source.values()), "invalid approved source")
    check(type(source) is dict and source.get("environment") in SERVICES,
          "explicit dev, qa or prod source required")
    check(type(target) is dict and target.keys() == {
        "environment", "database", "host", "port", "user", "system_id", "sslmode"
    } and all(type(v) is str for v in target.values())
          and target["environment"] == source["environment"]
          and re.fullmatch("[1-9][0-9]{0,19}", target["system_id"]),
          "invalid or cross-environment target")
    return data


def publish_restore_plan(path, raw):
    """Publish exact operator-supplied bytes once, never derive approval from a bundle."""
    check(path.is_absolute() and path.resolve() == path and 0 < len(raw) <= 16384,
          "invalid approval path or size")
    parse_approval(raw)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".approval-") as tmp:
        staged = Path(tmp) / "plan"
        with staged.open("xb") as out:
            os.fchmod(out.fileno(), 0o600)
            check(out.write(raw) == len(raw), "short approval write")
            out.flush()
            os.fsync(out.fileno())
        sync_directory(staged.parent)
        rename_new(staged, path)
        sync_directory(staged.parent)
        sync_directory(path.parent)
    sync_directory(path.parent)
    return hashlib.sha256(raw).hexdigest()


def restore_plan(plan, bundle, data, artifact, url, approval):
    raw = private_bytes(plan)
    pin = hashlib.sha256(raw).hexdigest()
    check(hmac.compare_digest(pin, os.getenv("RESTORE_PLAN_SHA256", "")),
          "missing or mismatched independent approval digest")
    approved = parse_approval(raw)
    check(approved["bundle"] == bundle.name and approved["id"] == data["id"]
          and approved["directory"] == str(bundle)
          and all(approved[k] == value for k, value in artifact.items()),
          "approved artifact differs from authenticated snapshot")
    source, target = approved["source"], approved["target"]
    check(source == data["source"], "source mismatch")
    check(url and urlsplit(url).port is not None, "explicit restore URL and port required")
    db, env = connection(url)
    check(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,62}", db)
          and db not in ("postgres", "template0", "template1")
          and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,62}", target["user"])
          and (db, env["PGHOST"], env["PGPORT"], env["PGUSER"]) ==
          (target["database"], target["host"], target["port"], target["user"]),
          "restore URL differs from approved target")
    # Never resolve a multi-address hostname separately for each connection.
    address = ipaddress.ip_address(target["host"])
    check(target["sslmode"] == env.get("PGSSLMODE", "prefer") and str(address) == target["host"] and
          (address.is_loopback or env.get("PGSSLMODE") == "verify-full"),
          "use a canonical IP and verify-full outside loopback")
    expected = f'{target["system_id"]}/{db}/{bundle.name}/{pin}'
    check(approval == (expected if target["environment"] == "prod" else None),
          "missing or unexpected production authorization")
    env["LC_ALL"] = "C"
    return source, target, env


def snapshot_archive(bundle, key, stream):
    directory = bundle.lstat()
    raw = private_bytes(bundle / META)
    _, data = validate_manifest(bundle, bundle.name, None, key, raw=raw)
    archive = bundle / DUMP
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(archive, flags), "rb") as original:
        info = os.fstat(original.fileno())
        check(stat.S_ISREG(info.st_mode) and info.st_size == data["size"]
              and os.path.samestat(info, private_file(archive)), "archive changed")
        digest_copy = hashlib.sha256()
        remaining = data["size"]
        while remaining:
            block = original.read(min(remaining, 1024 * 1024))
            check(block, "short archive")
            check(stream.write(block) == len(block), "short snapshot write")
            digest_copy.update(block)
            remaining -= len(block)
        check(not original.read(1) and digest_copy.hexdigest() == data["sha256"],
              "archive checksum mismatch")
    stream.seek(0)
    copied = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        copied.update(block)
    size = stream.tell()
    check(size == data["size"] and copied.hexdigest() == data["sha256"]
          and os.path.samestat(directory, bundle.lstat()), "invalid private snapshot")
    stream.seek(0)
    return data, dict(device=directory.st_dev, inode=directory.st_ino,
                      manifest_sha256=hashlib.sha256(raw).hexdigest(),
                      archive_sha256=copied.hexdigest(), archive_size=size)


def check_archive(stream, data):
    check(data["postgres_major"] == 16, "restore requires a PostgreSQL 16 dump")
    tools = {"LC_ALL": "C", "PATH": os.environ["PATH"]}
    for tool in ("pg_restore", "psql", "createdb"):
        version = run([tool, "--version"], "Cannot identify restore tools", env=tools)
        check(version.startswith(f"{tool} (PostgreSQL) 16.".encode()),
              "PostgreSQL 16 restore clients required")
    toc = run(["pg_restore", "--format=custom", "--list"], "Invalid custom archive",
              source=stream, env=tools).decode()
    header = toc.split("; Selected TOC Entries:", 1)[0]

    def field(label):
        values = re.findall(r"^;[ \t]+" + re.escape(label) + r":[ \t]*(.*)$", header, re.M)
        check(len(values) == 1, "missing or ambiguous archive header")
        return values[0]

    check(field("dbname") == data["source"]["database"] and field("Format") == "CUSTOM"
          and field("Compression") == "gzip"
          and field("Dumped from database version").startswith("16.")
          and field("Dumped by pg_dump version") == data["tool"].split(") ", 1)[1],
          "archive header contradicts manifest or PostgreSQL 16 policy")
    stream.seek(0)
    run(["pg_restore", "--format=custom", "--exit-on-error", "--file=/dev/null"],
        "Archive decode failed", source=stream, env=tools, output=subprocess.DEVNULL)
    stream.seek(0)


def check_cluster(target, env, db):
    # Static SQL only. Require an independently inventoried cluster and role.
    sql = ("SELECT current_setting('server_version_num')::int / 10000, "
           "current_setting('cluster_name'), system_identifier, current_database(), "
           "current_user, pg_is_in_recovery() FROM pg_catalog.pg_control_system()")
    result = run(["psql", "-XAtw", "-v", "ON_ERROR_STOP=1", "-d", db, "-c", sql],
                 "Cannot verify restore cluster", env=env)
    expected = "|".join(["16", target["environment"], target["system_id"], db, target["user"], "f"])
    check(result == (expected + "\n").encode(), "unexpected server version or target identity")


def restore(bundle, url, approval=None):
    plan = Path(os.getenv("RESTORE_PLAN", ""))
    check(plan.is_absolute() and plan.resolve() == plan and bundle.is_absolute()
          and bundle.resolve() == bundle and bundle.parent not in plan.parents,
          "use absolute trusted paths and an external restore plan")
    with locked(bundle, fcntl.LOCK_SH) as fd:
        restore_locked(bundle, url, approval, plan, fd)


def restore_locked(bundle, url, approval, plan, fd):
    key = private_bytes(plan.with_name(plan.name + ".key"), 32)
    check(len(key) == 32, "invalid independent restore key")
    with tempfile.TemporaryFile(dir="/tmp") as stream:
        same_entry(fd, bundle)
        data, artifact = snapshot_archive(bundle, key, stream)
        same_entry(fd, bundle)
        source, target, env = restore_plan(plan, bundle, data, artifact, url, approval)
        db = target["database"]
        check_archive(stream, data)
        check_cluster(target, env, "postgres")
        # psql quotes the variable as a SQL literal. createdb still guards races.
        with tempfile.TemporaryFile(dir="/tmp") as query:
            query.write(b"SELECT NOT EXISTS (SELECT FROM pg_catalog.pg_database "
                        b"WHERE datname = :'dest');\n")
            query.seek(0)
            available = run(["psql", "-XAtw", "-v", "ON_ERROR_STOP=1", "-v", "dest=" + db,
                             "-d", "postgres", "-f", "-"], "Cannot verify database availability",
                            env=env, source=query)
        check(available == b"t\n", "Cannot create fresh database (name unavailable)")
        print(f'Authorized {source["environment"]}/{source["database"]} -> '
              f'{target["environment"]}/{db} on cluster {target["system_id"]}', flush=True)
        run(["createdb", "-w", "--maintenance-db=postgres", "--template=template0", db],
            "Cannot create fresh database (already exists or unavailable)", env=env)
        try:
            check_cluster(target, env, db)
            run(["pg_restore", "-w", "--format=custom", "--single-transaction",
                 "--exit-on-error", "-d", db], "Restore failed", env=env, source=stream)
            check_cluster(target, env, db)
        except (SystemExit, InvalidBundle, OSError):
            require(False, "Restore failed or verification incomplete, inspect the new database")
    print("Restore completed successfully")


if __name__ == "__main__":
    os.umask(0o077)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    if "DATABASE_URL" in os.environ and not os.environ["DATABASE_URL"] and sys.argv[1:] == ["backup"]:
        require(False, "Empty DATABASE_URL, unset it explicitly for Compose")
    backup_url = os.environ.pop("DATABASE_URL", "")
    restore_url = os.environ.pop("RESTORE_DATABASE_URL", "")
    try:
        if sys.argv[1:] == ["inspect"]:
            root = Path(os.getenv("BACKUP_DIR", ""))
            check(root.is_absolute() and root.resolve() == root, "explicit absolute BACKUP_DIR required")
            pending = inspect_pending(root)
            print(f"Pending stages or quarantines: {pending}")
            if pending:
                raise SystemExit(2)
        elif sys.argv[1:] == ["backup"]:
            backup(backup_url)
        elif len(sys.argv) == 3 and sys.argv[1] == "restore":
            restore(Path(sys.argv[2]), restore_url)
        elif len(sys.argv) == 5 and sys.argv[1] == "restore" and sys.argv[3] == "--authorize-production":
            restore(Path(sys.argv[2]), restore_url, sys.argv[4])
        else:
            require(False, "Expected backup or restore BUNDLE [--authorize-production AUTHORIZATION]")
    except InvalidBundle as error:
        require(False, f"Validation rejected: {error}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError, RuntimeError):
        require(False, "Invalid configuration, unavailable tool, or archive I/O failure")
