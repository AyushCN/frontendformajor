#!/usr/bin/env python3
"""REL-09. Run offline by default, --retention for R1 only, --docker to add live tests."""
from concurrent.futures import ThreadPoolExecutor
import errno
import hashlib
import threading
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

import postgres_backup as b

ROOT = Path(__file__).resolve().parents[1]
SECRET = secrets.token_hex(24)
BASE = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
BACKUP = ROOT / "scripts/backup_db.sh"
RESTORE = ROOT / "scripts/restore_db.sh"


def run(args, env, *, fail=False, sql=None):
    p = subprocess.run(args, input=sql, env=env, capture_output=True, text=True, timeout=90)
    assert SECRET not in p.stdout + p.stderr, "credential in output"
    assert (p.returncode != 0) == fail, f"{Path(args[0]).name} unexpected exit {p.returncode}" + (p.stderr if args[0] == RESTORE else "")
    if fail:
        assert "ERROR:" in p.stderr and "success" not in p.stdout.lower()
        return p.stderr
    return p.stdout.strip()


def offline(tmp):
    output = tmp / "output"
    url = f"postgresql://fixture:{SECRET}@127.0.0.1:1/fixture"
    env = dict(BASE, DATABASE_URL=url, BACKUP_DIR=str(output))
    assert "Ambiguous" in run([BACKUP], dict(env, BACKUP_PROJECT="other"), fail=True)
    assert "single PostgreSQL" in run([BACKUP], dict(env, DATABASE_URL=url+"?host=other"), fail=True)
    psql = tmp / "psql"
    psql.write_text("#!/bin/sh\necho 160000\n")
    psql.chmod(0o700)
    fake = tmp / "pg_dump"
    fake.write_text("""#!/bin/sh
if [ "$1" = --version ]; then echo 'pg_dump (PostgreSQL) 16.0'; exit 0; fi
printf partial
printf '%s' "$PGPASSWORD" >&2
exit 7
""")
    fake.chmod(0o700)
    failed = dict(env, PATH=str(tmp)+":"+env["PATH"])
    psql.write_text("#!/bin/sh\necho 150000\n")
    assert "matching" in run([BACKUP], failed, fail=True)
    psql.write_text("#!/bin/sh\necho 160000\n")
    assert "pg_dump failed" in run([BACKUP], failed, fail=True)
    assert not list(output.iterdir())
    fake.write_text("#!/bin/sh\necho 'pg_dump (PostgreSQL) 16.0'\n")
    assert "verification failed" in run([BACKUP], failed, fail=True)
    assert not list(output.iterdir())
    print("PASS ambiguous and invalid targets, failed and invalid dump, redaction, cleanup")


class RetentionTests(unittest.TestCase):
    """Only synthetic files. The recorder never deletes a candidate."""
    source = dict(mode="url", database="fixture", environment="dev", host="localhost", port="5434")
    tool = "pg_dump (PostgreSQL) 16.0"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rel09-retention-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.addCleanup(os.umask, os.umask(0o077))
        self.old = time.time() - 30 * 86400
        self.counter = 0

    def bundle(self, *, recent=False, source=None):
        self.counter += 1
        stamp = time.strftime(b.STAMP, time.gmtime(time.time() if recent else self.old))
        final = self.root / f"db_backup_{stamp}_{self.counter:032x}"
        stage = Path(tempfile.mkdtemp(dir=self.root, prefix=".partial-"))
        (stage / b.DUMP).write_bytes(b"synthetic archive")
        with patch.object(b, "verify") as verify:
            b.publish(stage, final, source or self.source, self.tool, None, [])
            verify.assert_called_once_with(stage / b.DUMP, [])
        self.assertFalse(stage.exists())
        return final

    def snapshot(self):
        result = {}
        for path in self.root.rglob("*"):
            info = path.lstat()
            content = None
            if path.is_symlink():
                content = os.readlink(path)
            elif path.is_file():
                content = b.digest(path)
            result[path] = (info.st_ino, info.st_mode, info.st_mtime_ns, content)
        return result

    def sweep(self, expected=(), *, days=14, source=None):
        before = self.snapshot()
        messages = io.StringIO()
        with patch.object(b, "retire") as recorder, redirect_stderr(messages):
            b.expire(self.root, days, source or self.source)
        self.assertCountEqual([call.args[0] for call in recorder.call_args_list], expected)
        self.assertEqual(before, self.snapshot())
        self.assertNotIn(SECRET, messages.getvalue())
        return messages.getvalue()

    def age(self, path):
        os.utime(path, (self.old, self.old), follow_symlinks=False)
        return path

    def edit(self, path, changes):
        file = path / b.META
        data = json.loads(file.read_text())
        data.update(changes)
        file.write_text(json.dumps(data))

    def stage(self):
        return Path(tempfile.mkdtemp(dir=self.root, prefix=".partial-"))

    def rejected_key(self, reason):
        stage = self.stage()
        before = self.snapshot()
        with patch.object(b.secrets, "token_bytes", side_effect=AssertionError("regeneration")):
            with self.assertRaisesRegex(b.InvalidBundle, reason):
                b.publication_key(self.root, stage)
            self.assertIn(reason, self.sweep())
        self.assertEqual(before, self.snapshot())

    def test_key_missing_history(self):
        self.age(self.bundle())
        (self.root / b.KEY).rename(self.root / "offline")
        self.rejected_key("missing")
        (self.root / b.KEY_ID).rename(self.root / "old-id")
        self.rejected_key("missing")
        # A renamed historical directory must also block initialization.
        next(b.discover(self.root)).rename(self.root / "moved")
        before = self.snapshot()
        with self.assertRaisesRegex(b.InvalidBundle, "historical"):
            b.publication_key(self.root, self.root)
        self.assertEqual(before, self.snapshot())

    def test_key_wrong_and_pre_id_upgrade(self):
        self.age(self.bundle())
        key = self.root / b.KEY
        key.rename(self.root / "original")
        key.write_bytes(secrets.token_bytes(32))
        self.rejected_key("mismatch")
        (self.root / b.KEY_ID).rename(self.root / "old-id")
        before = self.snapshot()
        with self.assertRaisesRegex(b.InvalidBundle, "authenticate"):
            b.publication_key(self.root, self.root)
        self.assertIn("unverified publication", self.sweep())
        self.assertEqual(before, self.snapshot())
        key.rename(self.root / "wrong")
        (self.root / "original").rename(key)
        self.age(self.bundle())
        self.sweep(list(b.discover(self.root)))
        self.assertTrue((self.root / b.KEY_ID).is_file())

    def test_key_id_without_history_blocks_regeneration(self):
        stage = self.stage()
        b.publication_key(self.root, stage)
        (self.root / b.KEY).rename(self.root / "offline")
        before = self.snapshot()
        with patch.object(b.secrets, "token_bytes", side_effect=AssertionError("regeneration")):
            with self.assertRaisesRegex(b.InvalidBundle, "missing historical"):
                b.publication_key(self.root, stage)
        self.assertEqual(before, self.snapshot())
        self.sweep()

    def test_key_invalid_id(self):
        self.age(self.bundle())
        pin = self.root / b.KEY_ID
        pin.write_bytes(b"")
        self.rejected_key("length")
        pin.write_bytes(secrets.token_bytes(32))
        self.rejected_key("mismatch")

    def test_key_invalid_history(self):
        self.age(self.bundle())
        key = self.root / b.KEY
        key.rename(self.root / "saved")
        key.symlink_to(self.root / "saved")
        self.rejected_key("unsafe")
        key.rename(self.root / "link")
        os.link(self.root / "saved", key)
        self.rejected_key("unsafe")
        key.rename(self.root / "alias")
        key.write_bytes(secrets.token_bytes(32))
        key.chmod(0o644)
        self.rejected_key("unsafe")
        key.chmod(0o600)
        for size in (0, 31, 33):
            key.write_bytes(secrets.token_bytes(size))
            self.rejected_key("length")

    def test_key_inaccessible_history(self):
        self.age(self.bundle())
        original = b.private_file

        def denied(path):
            if path.name == b.KEY:
                raise PermissionError(SECRET)
            return original(path)

        with patch.object(b, "private_file", side_effect=denied):
            self.rejected_key("inaccessible")

    def test_key_concurrent_initialization(self):
        stages = [self.stage() for _ in range(6)]
        barrier = threading.Barrier(len(stages), timeout=10)
        rename = b.rename_new

        def race(src, dst):
            if dst.name == b.KEY:
                barrier.wait()
            rename(src, dst)

        with patch.object(b, "rename_new", race), ThreadPoolExecutor(len(stages)) as pool:
            keys = list(pool.map(lambda stage: b.publication_key(self.root, stage), stages))
        self.assertTrue(all(key == b.publication_key(self.root) for key in keys))
        self.assertTrue(all(not list(stage.iterdir()) for stage in stages))
        for name in (b.KEY, b.KEY_ID):
            self.assertEqual(b.private_file(self.root / name).st_size, 32)

    def test_key_interrupted_initialization(self):
        legacy = self.root / "legacy.sql.gz"
        legacy.touch()
        before = self.snapshot()
        with patch.object(b.os, "fsync", side_effect=InterruptedError):
            with self.assertRaises(b.InvalidBundle):
                b.publication_key(self.root, self.stage())
        self.assertFalse((self.root / b.KEY).exists())
        self.assertFalse((self.root / b.KEY_ID).exists())
        self.assertEqual(before[legacy], self.snapshot()[legacy])
        self.sweep()
        rename = b.rename_new

        def interrupt(src, dst):
            if dst.name == b.KEY_ID:
                raise InterruptedError
            rename(src, dst)

        with patch.object(b, "rename_new", interrupt), self.assertRaises(b.InvalidBundle):
            b.publication_key(self.root, self.stage())
        key = self.root / b.KEY
        self.assertEqual(b.private_file(key).st_size, 32)
        self.assertFalse((self.root / b.KEY_ID).exists())
        installed = self.snapshot()[key]
        self.sweep()
        self.age(self.bundle())
        self.assertEqual(installed, self.snapshot()[key])
        self.assertEqual(before[legacy], self.snapshot()[legacy])

    def test_key_changed_second_token(self):
        path = self.age(self.bundle())
        with patch.object(b, "eligible", side_effect=["first", "second"]) as eligible:
            self.sweep()
        self.assertEqual([call.args[0] for call in eligible.call_args_list], [path, path])

    def test_key_publication_rename_failures(self):
        self.bundle()
        target = self.root / ("db_backup_20200101T000000Z_" + "c" * 32)
        for error in (errno.ENOSYS, errno.EOPNOTSUPP, errno.EXDEV):
            stage = self.stage()
            (stage / b.DUMP).write_bytes(b"synthetic")
            before = self.snapshot()
            with patch.object(b, "verify"), patch.object(b.ctypes, "CDLL") as libc, \
                    patch.object(b.ctypes, "get_errno", return_value=error):
                libc.return_value.renameat2.return_value = -1
                with self.assertRaises(OSError) as raised:
                    b.publish(stage, target, self.source, self.tool, None, [])
                self.assertEqual(raised.exception.errno, error)
            self.assertFalse(target.exists())
            after = self.snapshot()
            for path, info in before.items():
                if path != stage:
                    self.assertEqual(after[path], info)
            self.sweep()

    def test_cli_publication_with_stub_clients(self):
        # No database, client connection, or actual restore. Disable expiry in
        # the child process and exercise selection with the recorder below.
        tools = self.root / "bin"
        tools.mkdir()
        for name, script in {
            "psql": "echo 160000",
            "pg_dump": """if [ "$1" = --version ]; then echo 'pg_dump (PostgreSQL) 16.0'; exit 0; fi
printf 'synthetic archive'""",
            "pg_restore": """test "$(cat)" = 'synthetic archive'""",
        }.items():
            file = tools / name
            file.write_text("#!/bin/sh\n" + script + "\n")
            file.chmod(0o700)
        env = dict(BASE, PATH=str(tools)+":"+BASE["PATH"], BACKUP_DIR=str(self.root),
                   BACKUP_ENV="dev", RETENTION_DAYS="0",
                   DATABASE_URL=f"postgresql://fixture:{SECRET}@localhost:5434/fixture")
        published = Path(run([BACKUP], env))
        self.assertEqual(published.parent, self.root)
        data = (published / b.META).read_text()
        self.assertNotIn(SECRET, data)
        self.assertEqual(json.loads(data)["source"], self.source)
        self.assertEqual(json.loads(data)["sha256"], b.digest(published / b.DUMP))
        with patch.object(b.time, "time", return_value=time.time() + 30 * 86400):
            self.sweep([published])
        key = self.root / b.KEY
        key.rename(self.root / "offline")
        before = self.snapshot()
        self.assertIn("missing historical retention key", run([BACKUP], env, fail=True))
        self.assertEqual(before, self.snapshot())
        (self.root / "offline").rename(key)
        # An unusable retention key must not be replaced or publish a bundle.
        (self.root / b.KEY).chmod(0o644)
        before = self.snapshot()
        run([BACKUP], env, fail=True)
        self.assertEqual(before, self.snapshot())
        self.sweep()

    def test_valid_recent_disabled_and_multiple(self):
        first, second = self.age(self.bundle()), self.age(self.bundle())
        self.bundle()  # Old manifest, fresh directory.
        self.age(self.bundle(recent=True))  # Fresh manifest, old directory.
        self.sweep(days=0)
        self.sweep([first, second])
        info = json.loads((first / b.META).read_text())
        self.assertEqual(set(info), b.FIELDS)
        self.assertEqual(info["postgres_major"], 16)
        for path in [first / b.META, first / b.DUMP, self.root / b.KEY]:
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(first.stat().st_mode & 0o777, 0o700)

    def test_compose_and_source_isolation(self):
        src = dict(mode="compose", environment="qa", database="fixture",
                   project="example", service="qa_postgres")
        good = self.age(self.bundle(source=src))
        self.sweep()
        self.sweep(source=dict(src, project="different"))
        self.sweep(source=dict(self.source, environment="prod"))
        self.sweep([good], source=src)

    def test_manifest_rejections_and_continued_sweep(self):
        for key in sorted(b.FIELDS):
            path = self.bundle()
            file = path / b.META
            data = json.loads(file.read_text())
            del data[key]
            file.write_text(json.dumps(data))
            self.age(path)
        for text in ["", "{", "null", "[]", '{"version":1,"version":1}',
                     "[" * 1200, "x" * 16385, SECRET]:
            path = self.bundle()
            (path / b.META).write_text(text)
            self.age(path)
        for change in [
            {"version": 2}, {"version": True}, {"id": "../invalid"},
            {"id": "f" * 32}, {"utc": "not-utc"}, {"utc": "20250101T000000Z"},
            {"archive": "../database.dump"}, {"archive": "/tmp/database.dump"},
            {"format": "sql"}, {"postgres_major": 17}, {"tool": None},
            {"revision": "bad"}, {"size": 1}, {"size": False},
            {"sha256": "0" * 64}, {"sha256": "bad"}, {"signature": "a" * 64},
            {"source": dict(self.source, database="other")},
            {"source": dict(self.source, environment="prod")}, {"extra": SECRET},
        ]:
            path = self.bundle()
            self.edit(path, change)
            self.age(path)
        path = self.bundle()
        invalid = path.with_name("db_backup_20250231T000000Z_" + path.name[-32:])
        path.rename(invalid)
        self.edit(invalid, {"utc": "20250231T000000Z"})
        self.age(invalid)
        good = self.age(self.bundle())
        self.assertIn("JSONDecodeError", self.sweep([good]))

    def test_filesystem_rejections(self):
        for member in [b.DUMP, b.META]:
            for kind in ["missing", "symlink", "directory", "fifo", "hardlink", "mode"]:
                path = self.bundle()
                file = path / member
                if kind == "mode":
                    file.chmod(0o644)
                elif kind == "hardlink":
                    os.link(file, self.root / ("linked-" + member))
                else:
                    spare = self.root / (kind + member)
                    file.rename(spare)
                    if kind == "symlink":
                        file.symlink_to(spare)
                    elif kind == "directory":
                        file.mkdir()
                    elif kind == "fifo":
                        os.mkfifo(file)
                self.age(path)
        for data in [b"", b"synthetic", b"Synthetic archive"]:
            path = self.bundle()
            (path / b.DUMP).write_bytes(data)
            self.age(path)
        path = self.bundle()
        (path / "extra").touch()
        self.age(path)
        path = self.bundle()
        (path / "extra").mkdir()
        self.age(path)
        path = self.bundle()
        link = self.root / ".hidden"
        path.rename(link)
        path.symlink_to(link, target_is_directory=True)
        self.age(path)
        self.sweep()

    def test_legacy_manual_staging_and_fabrication(self):
        original = self.bundle()
        legacy = self.root / "db_backup_legacy.sql.gz"
        legacy.touch()
        self.age(legacy)
        for name in ["db_backup_manual_copy", "db_backup_20200101T000000Z_abcd1234",
                     "db_backup_20200101T000000Z_" + "a" * 32]:
            path = self.root / name
            path.mkdir()
            (path / b.DUMP).write_bytes(b"synthetic archive")
            (path / b.META).write_text(json.dumps({"source": self.source}))
            self.age(path)
        hidden = self.root / ".partial-signed"
        original.rename(hidden)
        self.age(hidden)
        shutil.copytree(hidden, original)  # Exact bytes, different inode.
        self.age(original)
        changed = self.bundle()
        (changed / b.DUMP).write_bytes(b"manually fabricated")
        self.edit(changed, {"sha256": b.digest(changed / b.DUMP),
                            "size": (changed / b.DUMP).stat().st_size})
        self.age(changed)
        self.sweep()

    def test_duplicate_ids_preserve_both(self):
        path = self.age(self.bundle())
        copy = self.root / ("db_backup_20200101T000000Z_" + path.name[-32:])
        shutil.copytree(path, copy)
        self.age(copy)
        self.assertIn("duplicate", self.sweep())

    def test_unreadable_and_revalidation(self):
        bad, good = self.age(self.bundle()), self.age(self.bundle())
        original = b.validate_bundle
        for failure in (PermissionError, OSError):
            for fail_at in (1, 2):
                calls = 0

                def inspect(path, *args):
                    nonlocal calls
                    if path == bad:
                        calls += 1
                        if calls == fail_at:
                            raise failure(SECRET)
                    return original(path, *args)

                with patch.object(b, "validate_bundle", side_effect=inspect):
                    self.assertIn(failure.__name__, self.sweep([good]))
                self.assertEqual(calls, fail_at)
        (self.root / b.KEY).rename(self.root / "missing-key")
        self.sweep()

    def test_no_overwrite_or_publication_on_failure(self):
        final = self.bundle()
        original = self.snapshot()
        for target in [final, self.root / ("db_backup_20200101T000000Z_" + "e" * 32)]:
            target.mkdir(exist_ok=True)
            occupied = self.snapshot()[target]
            stage = Path(tempfile.mkdtemp(dir=self.root, prefix=".partial-"))
            (stage / b.DUMP).write_bytes(b"second archive")
            with patch.object(b, "verify"), self.assertRaises(FileExistsError):
                b.publish(stage, target, self.source, self.tool, None, [])
            self.assertEqual(occupied, self.snapshot()[target])
            self.age(stage)
        for path, value in original.items():
            self.assertEqual(self.snapshot()[path], value)
        stage = Path(tempfile.mkdtemp(dir=self.root, prefix=".partial-"))
        (stage / b.DUMP).write_bytes(b"invalid")
        target = self.root / ("db_backup_20200101T000000Z_" + "b" * 32)
        with patch.object(b, "verify"), patch.object(b, "validate_bundle",
                                                      side_effect=ValueError), self.assertRaises(ValueError):
            b.publish(stage, target, self.source, self.tool, None, [])
        self.assertFalse(target.exists())
        self.sweep()


def fixture_approval(bundle, source, target):
    # Only synthetic fixtures may derive approval evidence from the test bundle.
    info = bundle.stat()
    archive = bundle / b.DUMP
    return dict(version=2, bundle=bundle.name, id=bundle.name[-32:], directory=str(bundle),
                device=info.st_dev, inode=info.st_ino, manifest_sha256=b.digest(bundle / b.META),
                archive_sha256=b.digest(archive), archive_size=archive.stat().st_size,
                source=source, target=target)


def integration(tmp, stage):
    service = "qa_postgres" if stage == "qa" else "postgres"
    project = "rel09_" + secrets.token_hex(8)
    db = "synthetic_" + stage
    env = dict(BASE, BACKUP_ENV=stage, BACKUP_PROJECT=project, BACKUP_DIR=str(tmp/"bundles"),
               RETENTION_DAYS="0",
               POSTGRES_USER="fixture", POSTGRES_DB=db, POSTGRES_PASSWORD=SECRET)
    scripts = tmp / "scripts"
    scripts.mkdir()
    for name in ("backup_db.sh", "postgres_backup.py"):
        shutil.copy2(ROOT / "scripts" / name, scripts)
    backup = scripts / "backup_db.sh"
    path = tmp / f"docker-compose.{stage}.yml"
    compose = ["docker", "compose", "--env-file", "/dev/null", "-p", project, "-f", str(path)]
    # Resolve the checked-in service key and image in isolation. Never start the original stack.
    shutil.copyfile(ROOT / path.name, path)
    assert service in run(compose + ["config", "--services"], env).splitlines()
    image = run(compose + ["config", "--images", service], env)
    assert image == "postgres:16-alpine"
    path.write_text("services: [")
    assert "Invalid Compose" in run([backup], env, fail=True)
    path.write_text(json.dumps({"services": {"other": {"image": image}}}))
    assert "missing" in run([backup], env, fail=True)
    # Use a fixture definition without passwords, original ports, volumes or fixed names.
    fixture = {"image": image, "network_mode": "bridge",
               "command": ["postgres", "-c", "cluster_name=" + stage],
               "ports": ["127.0.0.1::5432"], "tmpfs": ["/var/lib/postgresql/data"],
               "environment": ["POSTGRES_USER", "POSTGRES_DB", "POSTGRES_PASSWORD"]}
    path.write_text(json.dumps({"services": {service: fixture}}))
    assert "exactly one" in run([backup], env, fail=True)
    assert not run(["docker", "ps", "-aq", "--filter", "label=com.docker.compose.project=" + project], env)
    run(compose + ["up", "-d", "--pull", "never", "--no-build", "--no-deps", service], env)
    ids = run(compose + ["ps", "-q", service], env).splitlines()
    assert len(ids) == 1
    labels = json.loads(run(["docker", "inspect", "--format", "{{json .Config.Labels}}", ids[0]], env))
    assert labels["com.docker.compose.project"] == project
    assert labels["com.docker.compose.project.config_files"] == str(path)
    assert labels["com.docker.compose.service"] == service
    try:
        storage = run(["docker", "inspect", "--format", "{{json .HostConfig.Tmpfs}}", ids[0]], env)
        assert "/var/lib/postgresql/data" in json.loads(storage)
        endpoint = run(compose + ["port", service, "5432"], env)
        assert endpoint.startswith("127.0.0.1:")
        port = endpoint.split(":")[-1]
        pg = dict(BASE, PGHOST="127.0.0.1", PGPORT=port, PGUSER="fixture", PGPASSWORD=SECRET)
        for _ in range(60):
            if subprocess.run(["pg_isready", "-q", "-d", db], env=pg).returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("disposable cluster unavailable")

        def query(name, statement):
            return run(["psql", "-XAtw", "-v", "ON_ERROR_STOP=1", "-d", name], pg, sql=statement)

        def url(name):
            return f"postgresql://fixture:{SECRET}@127.0.0.1:{port}/{name}?sslmode=disable"

        assert query(db, "SELECT current_database(),current_user,current_setting('cluster_name')") == (
            f"{db}|fixture|{stage}")
        query(db, f"""CREATE ROLE fixture_owner;
CREATE EXTENSION hstore;
CREATE SCHEMA sample AUTHORIZATION fixture_owner;
CREATE TABLE sample.records(id int PRIMARY KEY, label text);
INSERT INTO sample.records SELECT i, '{stage}-' || i FROM generate_series(1,7) i;
ALTER TABLE sample.records OWNER TO fixture_owner;
CREATE DATABASE unrelated;""")
        query("unrelated", "CREATE TABLE sentinel(v int); INSERT INTO sentinel VALUES(42)")
        check = """SELECT count(*) FROM sample.records;
SELECT * FROM sample.records ORDER BY id;
SELECT tableowner FROM pg_tables WHERE schemaname='sample' AND tablename='records';
SELECT extname FROM pg_extension WHERE extname='hstore';"""
        expected = query(db, check)
        assert expected.startswith("7\n") and expected.endswith("fixture_owner\nhstore")
        direct = dict(BASE, BACKUP_DIR=env["BACKUP_DIR"], DATABASE_URL=url(db), BACKUP_ENV=stage,
                      RETENTION_DAYS="0")
        # Run matching PostgreSQL 16 network clients without installing packages.
        # Forward only the libpq variables by name. No archive mounts or persistent clients.
        client = tmp / "clients"
        client.mkdir()
        for name in ("pg_dump", "pg_restore", "psql", "createdb"):
            wrapper = client / name
            wrapper.write_text(f"""#!/bin/sh
exec docker run --rm -i --pull never --network host --tmpfs /var/lib/postgresql/data \\
    -e PGHOST -e PGPORT -e PGUSER -e PGPASSWORD -e PGSSLMODE -e PGCONNECT_TIMEOUT \\
    --entrypoint {name} postgres:16-alpine "$@"
""")
            wrapper.chmod(0o700)
        client_env = dict(BASE, PATH=str(client) + ":" + BASE["PATH"])
        direct.update(client_env)
        assert "Cannot connect" in run([backup], dict(direct, DATABASE_URL=url("missing")), fail=True)
        if stage != "qa":
            other = "dev" if stage == "prod" else "prod"
            shutil.copyfile(path, tmp / f"docker-compose.{other}.yml")
            assert "does not match" in run([backup], dict(env, BACKUP_ENV=other), fail=True)
        assert "differ" in run([backup], dict(env, POSTGRES_DB="unrelated"), fail=True)
        assert not list((tmp/"bundles").glob("*"))
        with ThreadPoolExecutor(max_workers=3) as pool:
            bundles = list(pool.map(lambda e: Path(run([backup], e)), [direct, env, direct]))
        assert len(set(bundles)) == 3 and set((tmp/"bundles").iterdir()) == set(bundles) | {tmp/"bundles"/b.KEY, tmp/"bundles"/b.KEY_ID}
        for bundle, mode in zip(bundles, ["url", "compose", "url"]):
            metadata = (bundle/"metadata.json").read_text()
            assert SECRET not in metadata
            info = json.loads(metadata)
            assert info["source"]["mode"] == mode and info["source"]["database"] == db
            if mode == "compose":
                assert info["source"]["service"] == service
            assert hashlib.sha256((bundle/"database.dump").read_bytes()).hexdigest() == info["sha256"]
        system_id = query(db, "SELECT system_identifier FROM pg_control_system()")

        def replay(index, name, failure=None, wrong_source=False, wrong_target=False):
            bundle = bundles[index]
            source = dict(environment=stage, database=db, mode="url", host="127.0.0.1", port=port)
            if index == 1:
                source = dict(environment=stage, database=db, mode="compose", project=project, service=service)
            if wrong_source:
                source["database"] = "different"
            target = dict(environment=stage, database=name, host="127.0.0.1", port=port,
                          user="fixture", system_id="123" if wrong_target else system_id)
            target["sslmode"] = "disable"
            plan = tmp / secrets.token_hex(16)
            shutil.copy(tmp / "bundles" / b.KEY, plan.with_name(plan.name + ".key"))
            raw = json.dumps(fixture_approval(bundle, source, target)).encode()
            pin = b.publish_restore_plan(plan, raw)
            if name == "substituted":
                # Same physical directory, ID and source, valid new signature, different dump.
                archive = bundle / b.DUMP
                metadata = bundle / b.META
                original, saved = archive.read_bytes(), metadata.read_bytes()
                archive.write_bytes((bundles[-1] / b.DUMP).read_bytes())
                assert original != archive.read_bytes()
                changed = json.loads(saved)
                changed.update(size=archive.stat().st_size, sha256=b.digest(archive))
                key = (tmp / "bundles" / b.KEY).read_bytes()
                changed["signature"] = b.signature(key, bundle, changed)
                metadata.write_text(json.dumps(changed))
                b.validate_bundle(bundle, bundle.name, source, key)
            args = [RESTORE, bundle]
            if stage == "prod":
                args += ["--authorize-production", f'{target["system_id"]}/{name}/{bundle.name}/{pin}']
            result = run(args, dict(client_env, RESTORE_DATABASE_URL=url(name), RESTORE_PLAN=str(plan),
                                    RESTORE_PLAN_SHA256=pin),
                         fail=bool(failure))
            if name == "substituted":
                archive.write_bytes(original)
                metadata.write_bytes(saved)
            assert (failure or "success") in result, result

        for index, mode in enumerate(["url", "compose"]):
            target = "restored_" + mode
            replay(index, target)
            assert query(target, check) == expected
            replay(index, target, "Cannot create")
            print(stage, mode, "7 rows, owner, extension verified", flush=True)
        query(db, "CREATE TABLE alternate_fixture AS SELECT 8 AS marker")
        alternate = Path(run([backup], direct))
        bundles.append(alternate)
        replay(0, "substituted", "approved artifact differs")
        replay(0, "unrelated", "Cannot create")
        replay(0, "badsource", "source mismatch", wrong_source=True)
        replay(0, "badtarget", "target identity", wrong_target=True)
        query(db, "ALTER ROLE fixture_owner RENAME TO fixture_unavailable")
        replay(0, "rejected", "Restore failed")
        assert query("rejected", "SELECT to_regclass('sample.records') IS NULL") == "t"
        query(db, "ALTER ROLE fixture_unavailable RENAME TO fixture_owner")
        meta = bundles[2] / b.META
        saved = meta.read_bytes()
        meta.write_text("{}")
        replay(2, "badmeta", "manifest fields")
        data = json.loads(saved)
        data.update(postgres_major=15, tool="pg_dump (PostgreSQL) 15.1")
        data["signature"] = b.signature((tmp / "bundles" / b.KEY).read_bytes(), bundles[2], data)
        meta.write_text(json.dumps(data))
        replay(2, "badversion", "PostgreSQL 16 dump")
        meta.write_bytes(saved)
        damaged = bundles[2] / b.DUMP
        with damaged.open("r+b") as archive:
            archive.write(b"X")
        replay(2, "damaged", "checksum mismatch")
        assert query(db, """SELECT count(*) FROM pg_database WHERE datname IN
            ('badsource','badtarget','badmeta','badversion','damaged','substituted')""") == "0"
        assert query("unrelated", "SELECT v FROM sentinel") == "42"
        assert query(db, check) == expected
        print("PASS", stage, "service selection, failure handling, concurrency and preservation")
    finally:
        # Stop only this run's random project. No removal, pruning or shared daemon cleanup.
        run(["docker", "stop", ids[0]], env)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Tests require assertions")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RetentionTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)
    if sys.argv[1:] == ["--retention"]:
        raise SystemExit(0)
    with tempfile.TemporaryDirectory(prefix="rel09-") as directory:
        offline(Path(directory))
    if sys.argv[1:] == ["--docker"]:
        for environment in ("dev", "prod", "qa"):
            with tempfile.TemporaryDirectory(prefix="rel09-") as directory:
                integration(Path(directory), environment)
