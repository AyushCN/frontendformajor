"""Offline R2 tests. Real files and HMAC, recorded PostgreSQL command boundary."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import threading
import os
from pathlib import Path
import secrets
import shutil
import tempfile
import unittest
from unittest.mock import patch

import postgres_backup as b
from test_backup_db import fixture_approval


class RestoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.umask, os.umask(0o077))
        top = Path(temp.name).resolve()
        self.root = top / "backup"
        self.root.mkdir()
        self.plan = top / "plan"
        self.key = top / "plan.key"
        self.url = "postgresql://fixture@127.0.0.1:5432/fresh"
        self.target = dict(host="127.0.0.1", port="5432", database="fresh", user="fixture",
                           environment="dev", system_id="98765", sslmode="prefer")
        self.source = dict(host="localhost", port="5434", database="sample", mode="url",
                           environment="dev")
        self.calls = []
        self.header = (";     dbname: sample\n;     Format: CUSTOM\n;     Compression: gzip\n"
                       ";     Dumped from database version: 16.1\n;     Dumped by pg_dump version: 16.1\n")
        self.server = "16"
        self.available = b"t\n"
        env = patch.dict(os.environ, RESTORE_PLAN=str(self.plan), PGHOST="wrong", PGDATABASE="wrong")
        env.start()
        self.addCleanup(env.stop)
        self.publish()
        commands = patch.object(b, "run", self.record)
        commands.start()
        self.addCleanup(commands.stop)

    def publish(self):
        stage = Path(tempfile.mkdtemp(dir=self.root, prefix=".partial-"))
        (stage / b.DUMP).write_bytes(b"archive")
        self.bundle = self.root / ("db_backup_20240101T000000Z_" + secrets.token_hex(16))
        with patch.object(b, "verify"):
            b.publish(stage, self.bundle, self.source, "pg_dump (PostgreSQL) 16.1", None, [])
        if not self.key.exists():
            shutil.copy(self.root / b.KEY, self.key)
        self.meta = self.bundle / b.META
        self.original = json.loads(self.meta.read_text())
        self.write_plan()

    def write_plan(self):
        data = fixture_approval(self.bundle, self.source, self.target)
        self.pin(json.dumps(data).encode())

    def pin(self, raw):
        self.plan.write_bytes(raw)
        os.environ["RESTORE_PLAN_SHA256"] = hashlib.sha256(raw).hexdigest()

    def record(self, args, error, **kwargs):
        self.calls.append(args)
        if "--version" in args:
            return f"{args[0]} (PostgreSQL) 16.1".encode()
        if "--list" in args:
            return self.header.encode()
        if args[0] == "psql":
            self.assertEqual(kwargs["env"]["PGHOST"], "127.0.0.1")
            self.assertNotIn("PGDATABASE", kwargs["env"])
            if "-f" in args:
                self.assertTrue(kwargs["source"].read().startswith(b"SELECT NOT EXISTS"))
                return self.available
            db = args[args.index("-d") + 1]
            return f'{self.server}|{self.source["environment"]}|98765|{db}|fixture|f\n'.encode()
        if args[0] == "pg_restore":
            self.assertEqual(kwargs["source"].read(), b"archive")
        return b""

    def reject(self, url=None, approval=None):
        self.calls.clear()
        with self.assertRaises((b.InvalidBundle, SystemExit, ValueError, OSError, TypeError)):
            b.restore(self.bundle, self.url if url is None else url, approval)
        for cmd in self.calls:
            self.assertTrue("--version" in cmd or "--list" in cmd or "--file=/dev/null" in cmd
                            or (cmd[0] == "psql" and ("-f" in cmd or cmd[-1].startswith("SELECT "))), cmd)

    def signed(self, data):
        data["signature"] = b.signature(self.key.read_bytes(), self.bundle, data)
        self.meta.write_text(json.dumps(data))

    def test_exact_artifact_and_reuse(self):
        for _ in range(2):
            b.restore(self.bundle, self.url)
        self.assertEqual(sum("--single-transaction" in cmd for cmd in self.calls), 2)
        self.reject(self.url + "?sslmode=disable")
        self.reject(self.url.replace("fresh", "other"))
        archive = self.bundle / b.DUMP
        for content in (b"changed", b"different length"):
            archive.write_bytes(content)
            self.signed(dict(self.original, sha256=b.digest(archive), size=len(content)))
            self.reject()
            self.assertFalse(self.calls)
        archive.write_bytes(b"archive")
        self.signed(dict(self.original, revision="a"*40))
        self.reject()
        self.assertFalse(self.calls)

    def test_same_name_and_key_in_another_root(self):
        alternate = self.root.parent / "second"
        alternate.mkdir()
        shutil.copy(self.key, alternate / b.KEY)
        stage = alternate / ".partial-new"
        stage.mkdir()
        (stage / b.DUMP).write_bytes(b"another")
        self.bundle = alternate / self.bundle.name
        with patch.object(b, "verify"):
            b.publish(stage, self.bundle, self.source, self.original["tool"], None, [])
        self.reject()
        self.assertFalse(self.calls)

    def test_independent_artifact_fields(self):
        plan = json.loads(self.plan.read_bytes())
        for change in (dict(version=True), dict(id="a"*32), dict(inode=plan["inode"]+1),
                       dict(device=plan["device"]+1), dict(archive_size=True),
                       dict(archive_size=8), dict(archive_sha256="a"*64),
                       dict(manifest_sha256="f"*64), dict(extra=False)):
            with self.subTest(field=list(change)):
                self.pin(json.dumps(dict(plan, **change)).encode())
                self.reject()
                self.assertFalse(self.calls)
        self.write_plan()
        self.meta.write_bytes(self.meta.read_bytes() + b" ")
        self.reject()  # Even formatting changes invalidate exact-byte approval.
        self.assertFalse(self.calls)

    def test_snapshot_readback(self):
        # Same-length write corruption must fail before any PostgreSQL command.
        import io

        class Corrupt(io.BytesIO):
            def write(self, data):
                return super().write(b"X" * len(data))

        with patch.object(b.tempfile, "TemporaryFile", return_value=Corrupt()):
            self.reject()
        self.assertFalse(self.calls)

    def test_plan_substitution(self):
        data = json.loads(self.plan.read_bytes())
        data["target"]["database"] = "other"
        changed = json.dumps(data).encode()
        saved = self.plan.read_bytes()
        self.plan.write_bytes(changed)
        self.reject(self.url.replace("fresh", "other"))
        self.assertFalse(self.calls)
        self.plan.write_bytes(saved)

        def swap(args, *a, **kwargs):
            if "--version" in args and self.plan.read_bytes() == saved:
                other = self.root.parent / "replacement"
                other.write_bytes(changed)
                other.replace(self.plan)
            return self.record(args, *a, **kwargs)

        self.calls.clear()
        with patch.object(b, "run", swap):
            b.restore(self.bundle, self.url)
        self.assertEqual(self.plan.read_bytes(), changed)
        self.assertEqual([cmd[-1] for cmd in self.calls if "--template=template0" in cmd
                          or "--single-transaction" in cmd], ["fresh", "fresh"])

    def test_unsafe_or_partial_approval(self):
        valid = self.plan.read_bytes()
        with patch.dict(os.environ, RESTORE_PLAN_SHA256=""):
            self.reject()
        for raw in (b"", valid[:-1], b"{}", b"{", b'{"version":2,' + valid[1:]):
            self.pin(raw)
            self.reject()
            self.assertFalse(self.calls)
        self.pin(valid)
        self.plan.chmod(0o644)
        self.reject()
        self.plan.chmod(0o600)
        saved = self.root.parent / "saved"
        self.plan.rename(saved)
        self.plan.symlink_to(saved)
        self.reject()
        self.plan.rename(self.root.parent / "link")
        os.mkfifo(self.plan)
        self.reject()
        self.plan.rename(self.root.parent / "fifo")
        os.link(saved, self.plan)
        self.reject()

    def test_approval_publication(self):
        path = self.root.parent / "new"
        data = json.loads(self.plan.read_bytes())
        barrier = threading.Barrier(4, timeout=10)
        rename = b.rename_new

        def overlap(src, dst):
            barrier.wait()
            rename(src, dst)

        def submit(index):
            raw = json.dumps(dict(data, target=dict(self.target, database=f"db{index}"))).encode()
            try:
                return raw, b.publish_restore_plan(path, raw)
            except FileExistsError:
                return None

        with self.assertRaises(b.InvalidBundle):
            b.publish_restore_plan(path, json.dumps(dict(data, target={})).encode())
        self.assertFalse(path.exists())
        with patch.object(b.os, "fsync", side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                submit(0)
        self.assertFalse(path.exists())
        with patch.object(b, "rename_new", overlap), ThreadPoolExecutor(4) as pool:
            results = [r for r in pool.map(submit, range(4)) if r]
        self.assertEqual(len(results), 1)
        raw, pin = results[0]
        self.assertEqual(b.private_bytes(path), raw)
        self.assertEqual(pin, hashlib.sha256(raw).hexdigest())
        self.assertFalse(list(path.parent.glob(".approval-*")))
        self.assertFalse(self.calls)

    def test_metadata(self):
        self.meta.rename(self.root / "hidden")
        self.reject()
        for bad in ("{", "[]", '{"id":1,"id":2}'):
            self.meta.write_text(bad)
            self.reject()
        for field in b.FIELDS - {"signature"}:
            data = self.original.copy()
            del data[field]
            self.signed(data)
            self.reject()
        for field, value in (("version", 2), ("version", True), ("id", "bad"),
                             ("utc", "invalid"), ("postgres_major", 15), ("size", True),
                             ("size", 77), ("format", "plain"), ("sha256", "0"*64),
                             ("archive", "../database.dump"), ("archive", "/database.dump"),
                             ("archive", "other"), ("revision", "wrong"), ("extra", 0)):
            with self.subTest(field=field, value=value):
                self.signed(dict(self.original, **{field: value}))
                self.reject()
        self.meta.write_text(json.dumps(dict(self.original, signature="0"*64)))
        self.reject()

    def test_members_and_key(self):
        self.key.write_bytes(secrets.token_bytes(32))
        self.reject()
        shutil.copy(self.root / b.KEY, self.key)
        archive = self.bundle / b.DUMP
        archive.rename(self.root / "original")
        self.reject()
        archive.symlink_to(self.root / "original")
        self.reject()
        archive.rename(self.root / "alias")
        os.mkfifo(archive)
        self.reject()
        archive.rename(self.root / "fifo")
        archive.write_bytes(b"altered")
        self.reject()
        archive.write_bytes(b"")
        self.reject()

    def test_same_environment_and_production_authorization(self):
        for stage in ("dev", "qa", "prod"):
            self.source = dict(mode="compose", database="sample", project="example",
                               service=b.SERVICES[stage], environment=stage)
            self.target["environment"] = stage
            self.publish()
            approval = None
            if stage == "prod":
                self.reject()
                self.reject(approval="yes")
                approval = "98765/fresh/" + self.bundle.name + "/" + os.environ["RESTORE_PLAN_SHA256"]
            self.calls.clear()
            b.restore(self.bundle, self.url, approval)
            self.assertEqual(sum("--template=template0" in c for c in self.calls), 1)
            self.assertEqual(sum("--single-transaction" in c for c in self.calls), 1)
            for other in set(b.SERVICES) - {stage}:
                self.target["environment"] = other
                self.write_plan()
                self.reject()

    def test_source(self):
        for change in (dict(host="different"), dict(database="wrong"), dict(project="extra"),
                       dict(environment="other"), dict(port="5435"), dict(mode="compose")):
            self.signed(dict(self.original, source=dict(self.source, **change)))
            self.reject()
        for change in (dict(database="../bad"), dict(environment="direct"), dict(project="extra")):
            prior = self.source
            self.source = dict(prior, **change)
            self.write_plan()
            self.signed(dict(self.original, source=self.source))
            self.reject()
            self.source = prior

    def test_occupied_database(self):
        self.available = b"f\n"
        self.reject()
        self.assertIn("-f", self.calls[-1])

    def test_target(self):
        for value in ("", self.url.replace(":5432", ""), self.url + "?host=wrong",
                      self.url.replace("fresh", "existing"), self.url.replace("fixture", "other"),
                      self.url.replace("5432", "5433"), self.url.replace("127.0.0.1", "127.0.0.2")):
            self.reject(value)
        self.target["system_id"] = "123"
        self.write_plan()
        self.reject()
        self.target["system_id"] = "98765"
        self.write_plan()
        with patch.dict(os.environ, RESTORE_PLAN="", DATABASE_URL=self.url):
            self.reject()
        self.plan.write_text("{}")
        self.reject()

    def test_compatibility(self):
        header = self.header
        for old, new in (("sample", "wrong"), ("CUSTOM", "TAR"), ("16.", "15."), ("gzip", "none")):
            self.header = header.replace(old, new)
            self.reject()
        self.header = header
        self.server = "17"
        self.reject()

    def test_direct_snapshot_and_postcheck(self):
        def replace(args, *a, **kw):
            if "--template=template0" in args:
                (self.bundle / b.DUMP).write_bytes(b"changed")
            return self.record(args, *a, **kw)
        with patch.object(b, "run", replace):
            b.restore(self.bundle, self.url)
        self.assertIn("--single-transaction", self.calls[-2])
        self.assertEqual(self.calls[-1][0], "psql")
        self.publish()
        with patch.object(b, "check_cluster", side_effect=[None, None, b.InvalidBundle()]):
            with self.assertRaisesRegex(SystemExit, "verification incomplete"):
                b.restore(self.bundle, self.url)


if __name__ == "__main__":
    unittest.main()
