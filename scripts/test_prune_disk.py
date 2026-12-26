"""Offline BuildKit maintenance contract. Only config parsing uses real Compose."""
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CID = "a" * 64
IMAGE = "moby/buildkit:v0.19.0-rootless"
LABEL = "com.docker.compose."
HOST = ["--host", "unix:///var/run/docker.sock"]
FAKE = r"""#!/usr/bin/env python3
import json, sys
from pathlib import Path
base = Path(__file__).parent
log = base / "log"
index = len(log.read_text().splitlines())
with log.open("a") as out:
    print(json.dumps(sys.argv[1:]), file=out)
reply = json.loads((base / "responses").read_text())[index]
if reply == "simulate-timeout":
    import time
    time.sleep(30)
if reply == "simulate-bad-encoding":
    sys.stdout.buffer.write(b"PID COMMAND\n123 private-diagnostic\xff\n")
    sys.exit(0)
if reply == "sample-local-ps":
    import os, subprocess
    # Model the daemon's PID requirement using only this fake's own PID.
    output = subprocess.check_output(["ps", *sys.argv[5:], "-q" + str(os.getpid())])
    if b"PID" not in output.splitlines()[0].split():
        sys.exit(1)
    sys.stdout.buffer.write(output)
    sys.exit(0)
if isinstance(reply, dict):
    print(reply["error"], file=sys.stderr)
    sys.exit(1)
print(reply, flush=True)
if index == 3 and (base / "race").exists():
    (base / "active").touch()
"""


class Maintenance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        fake = self.base / "docker"
        fake.write_text(FAKE)
        fake.chmod(0o700)
        self.env = {"PATH": f"{self.base}:{os.environ['PATH']}"}

    def check_script(self, env="dev", project="demo", options=(), stop=4, message=None,
                     change=None, error=None, no_args=False):
        service = "qa_buildkit" if env == "qa" else "buildkit"
        path = str(ROOT / f"docker-compose.{env}.yml")
        expected = [
            ["compose", "-p", project, "-f", path, "--env-file", "/dev/null", "config",
             "--no-interpolate", "--no-env-resolution", "--format", "json"],
            ["ps", "--all", "--no-trunc", "--filter", f"label={LABEL}project={project}",
             "--filter", f"label={LABEL}service={service}", "--format", "{{.ID}}"],
            ["container", "inspect", "--format",
             "{{json .Id}} {{json .Config.Image}} {{json .State.Status}} {{json .Config.Labels}}", CID],
            ["top", CID, "-eo", "pid,comm"],
        ]
        model = {"name": project, "services": {service: {"image": IMAGE}}}
        labels = {LABEL+"project": project, LABEL+"service": service,
                  LABEL+"project.config_files": path, LABEL+"oneoff": "False"}
        info = [CID, IMAGE, "running", labels]
        responses = [model, CID, info, "PID    COMMAND\n123    buildkitd"]
        if change:
            change(responses)
        responses[0] = json.dumps(responses[0])
        responses[2] = " ".join(map(json.dumps, responses[2]))
        if error:
            responses[stop-1] = {"error": error + " private-diagnostic"}
        (self.base / "responses").write_text(json.dumps(responses))
        log = self.base / "log"
        log.write_text("")
        args = [] if no_args else [env, project, *options]
        run = subprocess.run([ROOT / "scripts/prune_disk.sh", *args], env=self.env,
                             text=True, capture_output=True, timeout=25)
        self.assertEqual([json.loads(line) for line in log.read_text().splitlines()],
                         [HOST + cmd for cmd in expected[:stop]])
        self.assertNotIn("private-diagnostic", run.stdout + run.stderr)
        if message:
            self.assertNotIn("Dry run only", run.stdout)
            self.assertNotIn("Pruning disabled", run.stdout)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(message, run.stderr)
        else:
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(f"project={project} service={service} id={CID}", run.stdout)
            self.assertIn("Pruning disabled", run.stdout)

    def test_actual_compose_files_without_daemon(self):
        for env in ("dev", "qa", "prod"):
            qa = env == "qa"
            command = ["docker", "--host", f"unix://{self.base}/absent.sock", "compose",
                       "-p", "demo", "-f", str(ROOT / f"docker-compose.{env}.yml"),
                       "--env-file", "/dev/null", "config", "--no-interpolate",
                       "--no-env-resolution", "--format", "json"]
            model = json.loads(subprocess.check_output(command, env={"PATH": os.environ["PATH"]}))
            self.assertEqual(model["name"], "demo")
            service = model["services"]["qa_buildkit" if qa else "buildkit"]
            self.assertEqual(service["image"], IMAGE)
            self.assertEqual(service["container_name"],
                             "api-sandbox-qa-buildkit" if qa else "sandbox-platform-buildkit")
            self.assertEqual(service["volumes"][0]["source"], "qa_buildkit_data" if qa else "buildkit_data")

    def test_projects_and_dry_run(self):
        self.check_script()
        self.check_script("qa", "second", ["--dry-run"])
        self.check_script("prod", "third")

    def test_selection_required(self):
        self.check_script(no_args=True, stop=0, message="required")
        self.check_script(project="-a", stop=0, message="error")
        self.env["DOCKER_CONTEXT"] = "unselected"
        self.check_script(stop=0, message="overrides")

    def test_services(self):
        for services in ({}, {"buildkit": {"image": "unrelated"}},
                         {"one": {"image": IMAGE}, "two": {"image": IMAGE}}):
            self.check_script(stop=1, message="ambiguous", change=lambda r: r[0].update(services=services))

    def test_container_count(self):
        for ids in ("", "buildkit", CID+"\n"+"b"*64):
            self.check_script(stop=2, message="one full", change=lambda r: r.__setitem__(1, ids))

    def test_wrong_labels(self):
        for key in ("service", "project", "project.config_files", "oneoff"):
            self.check_script(stop=3, message="disagree",
                              change=lambda r: r[2][3].update({LABEL+key: "other"}))

    def test_stopped_or_unrelated(self):
        for i, value in enumerate(("b"*64, "unrelated", "exited")):
            self.check_script(stop=3, message="stopped" if i == 2 else "disagree",
                              change=lambda r: r[2].__setitem__(i, value))

    def test_active_worker(self):
        self.check_script(options=["--confirm", CID], message="active build",
                          change=lambda r: r.__setitem__(3, "PID COMMAND\n123 buildkit-runc"))

    def check_top_failure(self, output, message="Docker top"):
        for mode in (["--dry-run"], ["--confirm", CID]):
            with self.subTest(output=output, mode=mode[0]):
                self.check_script(options=mode, message=message,
                                  change=lambda r: r.__setitem__(3, output))

    def test_top_linux_ps(self):
        self.check_script(change=lambda r: r.__setitem__(3, "sample-local-ps"))

    def test_top_header_order_and_spaces(self):
        for output in (" PID\tCOMMAND\n  1\tbuildkitd\n42 worker with spaces private-diagnostic",
                       "COMMAND  PID\nworker with spaces  123\nbuildkitd 456"):
            self.check_script(change=lambda r: r.__setitem__(3, output))
        self.check_top_failure("COMMAND PID\nbuildkitd 1\nbuildkit-runc worker 2", "active build")
        self.check_top_failure("PID COMMAND\n1 buildkitd\n2 runc worker", "active build")

    def test_top_invalid_header(self):
        for header in ("COMMAND", "PID", "PID PID COMMAND", "PID COMMAND COMMAND",
                       "pid COMMAND", "PID Command", "PID CMD", "PID USER COMMAND"):
            self.check_top_failure(header + "\n123 private-diagnostic")

    def test_top_empty_and_partial(self):
        for sample in ("", "  \t ", "PID COMMAND", "PID COMMAND\n  ", "PID COMMAND\n123",
                       "PID COMMAND\nbuildkitd", "PID COMMAND\n1 buildkitd\n\n2 worker",
                       "PID COMMAND\n1 buildkitd\n1 worker", "COMMAND PID\nworker bad",
                       "PID COMMAND\n1 private-diagnostic\x00", "unexpected response"):
            self.check_top_failure(sample)

    def test_top_invalid_pid(self):
        for pid in ("0", "-2", "+1", "01", "1.0", "١", "4194304", "9999999999999999"):
            self.check_top_failure(f"PID COMMAND\n{pid} private-diagnostic")

    def test_top_encoding(self):
        self.check_top_failure("simulate-bad-encoding", "encoding")

    def test_top_timeout(self):
        self.check_top_failure("simulate-timeout", "timed out")

    def test_top_command_failure(self):
        self.check_top_failure({"error": "private-diagnostic"}, "Docker top failed")
        self.check_top_failure({"error": "cannot connect private-diagnostic"}, "daemon unavailable")

    def test_top_missing_executable(self):
        # Restrict PATH so Docker cannot fall through to the host executable.
        tools = self.base / "tools"
        tools.mkdir()
        for name in ("bash", "dirname", "python3"):
            (tools / name).symlink_to(shutil.which(name))
        self.env["PATH"] = str(tools)
        for mode in (["--dry-run"], ["--confirm", CID]):
            self.check_script(options=mode, stop=0, message="unavailable")

    def test_new_build_after_sample(self):
        (self.base / "race").touch()
        self.check_script(options=["--confirm", CID], message="cannot be fenced")
        self.assertTrue((self.base / "active").exists())

    def test_confirmation_and_no_mutating_commands(self):
        self.check_script(options=["--confirm", "b"*64], stop=3, message="confirmation")
        self.check_script(options=["--confirm", CID], message="cannot be fenced")
        self.check_script(options=["--all"], stop=0, message="error")

    def test_docker_errors(self):
        for stage, reason, message in [(1, "bad config", "failed"), (2, "cannot connect", "unavailable"),
                                       (3, "permission denied", "permission"), (4, "failed", "failed")]:
            self.check_script(stop=stage, error=reason, message=message)


if __name__ == "__main__":
    unittest.main()
