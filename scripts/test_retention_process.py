"""Linux-only process tests. No external clients or configured backup roots."""
from contextlib import redirect_stderr
import errno
import fcntl
import io
import json
import multiprocessing
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import postgres_backup as b
import test_backup_db as fixtures


class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.ctx = multiprocessing.get_context("fork")
        self.fx = fixtures.RetentionTests()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)
        self.root = self.fx.root / 'bundles'
        self.root.mkdir()
        self.fx.root = self.root
        self.source = self.fx.source

    def old(self):
        return self.fx.age(self.fx.bundle())

    def sweep(self):
        b.expire(self.root, 14, self.source)

    def start(self, work):
        p = self.ctx.Process(target=work)
        p.start()

        def cleanup():
            if p.is_alive():
                p.kill()
            p.join(5)

        self.addCleanup(cleanup)
        return p

    def pause(self, obj, method, work, *, after=False, occurrence=1):
        # Barrier at an actual operation. Never replace the lock or unlink with a mock.
        ready, resume = self.ctx.Event(), self.ctx.Event()
        original = getattr(obj, method)

        def child():
            count = 0

            def gated(*args, **kwargs):
                nonlocal count
                count += 1
                if count != occurrence:
                    return original(*args, **kwargs)
                if after:
                    result = original(*args, **kwargs)
                ready.set()
                if not resume.wait(20):
                    raise TimeoutError
                return result if after else original(*args, **kwargs)

            with patch.object(obj, method, gated):
                work()

        p = self.start(child)
        self.assertTrue(ready.wait(8), method)
        return p, resume

    def finish(self, p, resume=None):
        if resume is None:
            p.kill()
        else:
            resume.set()
        p.join(10)
        self.assertEqual(p.exitcode, -signal.SIGKILL if resume is None else 0)

    def reader(self, path):
        # Real restore plan, HMAC, snapshot and cluster checks. Only client I/O is simulated.
        with tempfile.TemporaryDirectory(dir=self.root.parent) as d:
            plan = Path(d) / "approved"
            key = plan.with_name("approved.key")
            key.write_bytes((self.root / b.KEY).read_bytes())
            target = dict(host="127.0.0.1", port="5432", database="fresh", user="fixture",
                          environment="dev", system_id="98765", sslmode="prefer")
            raw = json.dumps(fixtures.fixture_approval(path, self.source, target)).encode()
            pin = b.publish_restore_plan(plan, raw)

            def client(args, *unused, **kwargs):
                if "--version" in args:
                    return f"{args[0]} (PostgreSQL) 16.0".encode()
                if "--list" in args:
                    return (b"; dbname: fixture\n; Format: CUSTOM\n; Compression: gzip\n"
                            b"; Dumped from database version: 16.0\n; Dumped by pg_dump version: 16.0\n")
                if args[0] == "psql":
                    if "-f" in args:
                        return b"t\n"
                    db = args[args.index("-d")+1]
                    return f"16|dev|98765|{db}|fixture|f\n".encode()
                if "--single-transaction" in args:
                    self.assertEqual(kwargs["source"].read(), b"synthetic archive")
                return b""

            with patch.dict(os.environ, RESTORE_PLAN=str(plan), RESTORE_PLAN_SHA256=pin), \
                    patch.object(b, "run", client):
                b.restore(path, "postgresql://fixture@127.0.0.1:5432/fresh")

    def test_two_readers_unrelated_expiry_and_killed_reader(self):
        path, other = self.old(), self.old()
        one, go = self.pause(b, "snapshot_archive", lambda: self.reader(path))
        two, next_go = self.pause(b, "check_cluster", lambda: self.reader(path), occurrence=3)
        self.sweep()
        self.assertFalse(other.exists())
        self.assertTrue(path.exists())
        self.finish(one, go)
        self.sweep()
        self.assertTrue(path.exists())
        self.finish(two)
        self.sweep()
        self.assertFalse(path.exists())

    def test_contended_claim_and_two_sweepers(self):
        path = self.old()
        p, go = self.pause(b, "retire", self.sweep)
        with redirect_stderr(io.StringIO()) as msg:
            self.sweep()
        self.assertIn("lock busy", msg.getvalue())
        with self.assertRaisesRegex(b.InvalidBundle, "lock busy"):
            self.reader(path)
        self.assertTrue(path.exists())
        self.finish(p, go)
        self.assertFalse(path.exists())
        self.assertFalse(list(self.root.glob(b.QUARANTINE + "*")))

    def test_exception_release_and_disappearing_name(self):
        path = self.old()
        with self.assertRaises(RuntimeError):
            with b.locked(path, fcntl.LOCK_SH):
                raise RuntimeError
        p, go = self.pause(b, "remove_claim", self.sweep)
        with self.assertRaises(FileNotFoundError):
            self.reader(path)
        self.finish(p, go)
        self.assertFalse(path.exists())

    def test_reader_and_publication_during_discovery(self):
        path = self.old()
        p, go = self.pause(b, "locked", self.sweep)
        fresh = self.fx.bundle()
        reader, release = self.pause(b, "snapshot_archive", lambda: self.reader(path))
        self.finish(p, go)
        self.assertTrue(path.exists() and fresh.exists())
        self.finish(reader, release)

    def test_publication_during_removal(self):
        path = self.old()
        p, go = self.pause(b, "remove_claim", self.sweep)
        new = self.fx.bundle()
        self.finish(p, go)
        self.assertFalse(path.exists())
        b.validate_bundle(new, new.name, self.source, b.publication_key(self.root))

    def test_discovery_replacement_and_duplicate(self):
        path = self.old()
        p, go = self.pause(b, "locked", self.sweep)
        saved = self.root / "saved"
        path.rename(saved)
        path.mkdir()
        (path / "untouched").write_text("safe")
        self.finish(p, go)
        self.assertEqual((path / "untouched").read_text(), "safe")
        self.assertTrue((saved / b.DUMP).exists())
        other = self.old()
        p, go = self.pause(b, "retire", self.sweep)
        (self.root / ("db_backup_20210101T000000Z_" + other.name[-32:])).mkdir()
        self.finish(p, go)
        self.assertTrue(other.exists())

    def test_symlink_at_claim(self):
        path = self.old()
        protected = self.fx.bundle()
        p, go = self.pause(b, "rename_new", self.sweep)
        path.rename(self.root / "saved")
        path.symlink_to(protected)
        self.finish(p, go)
        self.assertTrue((protected / b.DUMP).exists())
        self.assertTrue((self.root / "saved" / b.META).exists())
        self.assertTrue(next(self.root.glob(b.QUARANTINE+"*")).is_symlink())

    def test_quarantine_and_member_replacement(self):
        for member in (False, True):
            self.old()
            p, go = self.pause(b, "remove_claim", self.sweep)
            q = next(q for q in self.root.glob(b.QUARANTINE+"*") if (q / b.DUMP).exists())
            if member:
                (q / b.DUMP).rename(self.root / "kept")
                (q / b.DUMP).write_bytes(b"replacement")
            else:
                q.rename(self.root / "kept-bundle")
                q.mkdir()
            self.finish(p, go)
            self.assertTrue(q.is_dir())
            if member:
                self.assertEqual((q / b.DUMP).read_bytes(), b"replacement")
                self.assertEqual((self.root / "kept").read_bytes(), b"synthetic archive")
            else:
                self.assertTrue((self.root / "kept-bundle" / b.DUMP).exists())

    def test_killed_sweepers(self):
        unrelated = self.fx.bundle()
        legacy = self.root / "legacy.sql.gz"
        legacy.write_bytes(b"legacy")
        cases = [(b, "locked", False, "available"), (b, "eligible", False, "available"),
                 (b, "retire", False, "available"), (b, "rename_new", True, "whole"),
                 (b, "remove_claim", False, "whole"), (os, "unlink", True, "partial"),
                 (os, "rmdir", True, "absent")]
        for obj, method, after, state in cases:
            with self.subTest(state=state, method=method):
                path = self.old()
                p, unused = self.pause(obj, method, self.sweep, after=after)
                self.finish(p)
                q = list(self.root.glob(b.QUARANTINE + path.name + "*"))
                self.assertEqual(path.exists(), state == "available")
                self.assertEqual(len(q), int(state in ("whole", "partial")))
                if q:
                    self.assertTrue((q[0] / b.META).exists())
                    self.assertEqual((q[0] / b.DUMP).exists(), state == "whole")
                before = self.fx.snapshot()
                self.assertEqual(b.inspect_pending(self.root), b.inspect_pending(self.root))
                self.assertEqual(before, self.fx.snapshot())
                self.sweep()
                self.assertFalse(path.exists())
                self.assertTrue(all(item.exists() for item in q))
                self.assertEqual(legacy.read_bytes(), b"legacy")
                self.assertTrue((unrelated / b.DUMP).exists())

    def stage(self):
        stage = Path(tempfile.mkdtemp(dir=self.root, prefix=".partial-"))
        (stage / b.DUMP).write_bytes(b"synthetic archive")
        return stage

    def publish(self, stage, final):
        with patch.object(b, "verify"):
            b.publish(stage, final, self.source, self.fx.tool, None, [])

    def test_killed_publication_and_cleanup(self):
        self.fx.bundle()
        for after in (False, True):
            final = self.root / ("db_backup_20210101T000000Z_" + ("c" if after else "b")*32)
            stage = self.stage()
            p, unused = self.pause(b, "rename_new", lambda: self.publish(stage, final), after=after)
            self.finish(p)
            self.assertEqual(stage.exists(), not after)
            self.assertEqual(final.exists(), after)
            if after:
                b.validate_bundle(final, final.name, self.source, b.publication_key(self.root))
        partial = self.stage()
        p, unused = self.pause(os, "unlink", lambda: b.cleanup_stage(partial, partial.lstat()), after=True)
        self.finish(p)
        self.assertTrue(partial.is_dir())
        self.sweep()
        self.assertTrue(partial.exists())
        self.assertEqual(b.inspect_pending(self.root), 2)

    def test_inspect_cli_is_read_only(self):
        def inspect(code):
            before = self.fx.snapshot()
            cmd = [sys.executable, "-B", b.__file__, "inspect"]
            run = subprocess.run(cmd, env={"BACKUP_DIR": str(self.root)},
                                 text=True, capture_output=True, timeout=5)
            self.assertEqual(run.returncode, code)
            self.assertEqual(before, self.fx.snapshot())
            return run.stdout, run.stderr

        inspect(0)
        self.stage()
        (self.root / (b.QUARANTINE + "unknown")).symlink_to(self.root)
        output = inspect(2)
        self.assertEqual(inspect(2), output)
        self.assertIn("quarantine", output[1])
        self.assertIn("partial", output[1])
        self.assertIn(": 2", output[0])

    def test_replaced_key_after_claim_preserves_bundle(self):
        path = self.old()
        p, go = self.pause(b, "rename_new", self.sweep, after=True)
        (self.root / b.KEY).rename(self.root / "offline")
        self.finish(p, go)
        q = next(self.root.glob(b.QUARANTINE + path.name + "*"))
        self.assertEqual((q / b.DUMP).read_bytes(), b"synthetic archive")
        self.assertTrue((q / b.META).exists())
        before = self.fx.snapshot()
        self.sweep()
        self.assertEqual(self.fx.snapshot(), before)

    def test_unsafe_permissions_at_unlink(self):
        path = self.old()
        p, go = self.pause(b, "remove_claim", self.sweep)
        q = next(self.root.glob(b.QUARANTINE + path.name + "*"))
        q.chmod(0o755)
        self.finish(p, go)
        self.assertEqual((q / b.DUMP).read_bytes(), b"synthetic archive")
        self.assertTrue((q / b.META).exists())

    def test_directory_sync_after_removal(self):
        for fail in (3, 4):
            path = self.old()
            original = os.fsync
            synced = []

            def sync(fd):
                synced.append(os.fstat(fd).st_ino)
                if len(synced) == fail:
                    raise OSError("fixture")
                original(fd)

            inode = path.stat().st_ino
            root = self.root.stat().st_ino
            with patch.object(os, "fsync", sync), self.assertRaises(OSError):
                self.sweep()
            self.assertEqual(synced, [root, root, inode, root][:fail])
            self.assertFalse(path.exists())
            self.assertEqual(len(list(self.root.glob(b.QUARANTINE + path.name + "*"))),
                             int(fail == 3))

    def test_publisher_at_rename_and_sweep(self):
        path = self.old()
        stage = self.stage()
        final = self.root / ("db_backup_20210101T000000Z_" + "d"*32)
        p, go = self.pause(b, "rename_new", lambda: self.publish(stage, final))
        with redirect_stderr(io.StringIO()) as messages:
            self.sweep()
        self.assertIn("lock busy", messages.getvalue())
        self.assertTrue(path.exists() and stage.exists())
        self.assertFalse(final.exists())
        self.finish(p, go)
        self.assertFalse(stage.exists())
        b.validate_bundle(final, final.name, self.source, b.publication_key(self.root))
        self.sweep()
        self.assertFalse(path.exists())
        self.assertTrue(final.exists())

    def test_sync_and_claim_failures(self):
        path = self.old()
        for error in (errno.EXDEV, errno.ENOSYS):
            with patch.object(b, "rename_new", side_effect=OSError(error, "fixture")):
                with self.assertRaises(OSError):
                    self.sweep()
            self.assertTrue(path.exists())
        for after in (False, True):
            original = os.fsync

            def sync(fd):
                if not after or not path.exists():
                    raise OSError("fixture")
                original(fd)

            with patch.object(os, "fsync", sync), self.assertRaises(OSError):
                self.sweep()
            self.assertTrue(path.exists() if not after else
                            (next(self.root.glob(b.QUARANTINE+"*")) / b.DUMP).exists())

    def test_publication_fsync_boundaries(self):
        self.fx.bundle()
        for fail in range(1, 6):
            stage = self.stage()
            final = self.root / ("db_backup_20210101T000000Z_" + f"{fail+100:032x}")
            sync = os.fsync
            calls = []

            def fault(fd):
                calls.append(stat.S_ISDIR(os.fstat(fd).st_mode))
                if len(calls) == fail:
                    raise OSError("fixture")
                sync(fd)

            with patch.object(os, "fsync", fault), self.assertRaises((OSError, b.InvalidBundle)):
                self.publish(stage, final)
            self.assertEqual(calls, [False, False, True, True, True][:fail])
            self.assertEqual(final.exists(), fail == 5)
            self.assertEqual(stage.exists(), fail < 5)


if __name__ == "__main__":
    unittest.main()
