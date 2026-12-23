"""Read-only local Compose BuildKit diagnostics. No build admission fence exists."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOCKET = "unix:///var/run/docker.sock"
LABEL = "com.docker.compose."
FIELDS = "{{json .Id}} {{json .Config.Image}} {{json .State.Status}} {{json .Config.Labels}}"


class Unsafe(Exception):
    pass


def docker(*args):
    # No ambient Docker contexts, Compose overrides or application environment.
    try:
        result = subprocess.run(
            ["docker", "--host", SOCKET, *args], cwd=ROOT,
            env={"PATH": os.environ["PATH"]}, capture_output=True, timeout=20,
            stdin=subprocess.DEVNULL, check=True,
        )
    except subprocess.CalledProcessError as exc:
        error = exc.stderr.lower()
        if b"permission denied" in error:
            raise Unsafe("Docker permission denied") from None
        if b"cannot connect" in error or b"connection refused" in error:
            raise Unsafe("local Docker daemon unavailable") from None
        raise Unsafe(f"Docker {args[0]} failed (exit {exc.returncode})") from None
    except (OSError, subprocess.TimeoutExpired):
        raise Unsafe(f"Docker {args[0]} unavailable or timed out") from None
    return result.stdout.decode()


def discover(env, project):
    path = ROOT / f"docker-compose.{env}.yml"
    if not path.is_file() or path.is_symlink():
        raise Unsafe("missing or unsafe Compose file")
    model = json.loads(docker("compose", "-p", project, "-f", str(path),
                              "--env-file", "/dev/null", "config", "--no-interpolate",
                              "--no-env-resolution", "--format", "json"))
    services = [(name, spec["image"]) for name, spec in model["services"].items()
                if re.fullmatch(r"moby/buildkit:[A-Za-z0-9_.-]+", spec.get("image", ""))]
    if model["name"] != project or len(services) != 1:
        raise Unsafe("missing or ambiguous BuildKit service or wrong project")
    service, image = services[0]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", service):
        raise Unsafe("invalid service identity")
    ids = docker("ps", "--all", "--no-trunc", "--filter", f"label={LABEL}project={project}",
                 "--filter", f"label={LABEL}service={service}", "--format", "{{.ID}}").splitlines()
    if len(ids) != 1 or not re.fullmatch("[0-9a-f]{64}", ids[0]):
        raise Unsafe("expected one full container ID including stopped instances")
    cid = ids[0]
    raw = docker("container", "inspect", "--format", FIELDS, cid)
    actual, ref, status, labels = map(json.loads, raw.strip().split(" ", 3))
    expected = {"project": project, "service": service, "project.config_files": str(path),
                "oneoff": "False"}
    if actual != cid or ref != image or any(labels.get(LABEL+k) != v for k, v in expected.items()):
        raise Unsafe("container ID, image or Compose labels disagree")
    if status != "running":
        raise Unsafe("BuildKit container stopped or not running")
    return service, cid


def inspect_processes(cid):
    # Docker's Linux daemon needs PID to filter ps output to this container.
    # comm supplies the worker name without requesting full command lines.
    try:
        output = docker("top", cid, "-eo", "pid,comm")
    except UnicodeDecodeError:
        raise Unsafe("invalid Docker top encoding") from None

    lines = output.removesuffix("\n").split("\n")
    header = lines[0].split()
    if header not in (["PID", "COMMAND"], ["COMMAND", "PID"]):
        raise Unsafe("expected Docker top PID and COMMAND columns")
    if len(lines) < 2:
        raise Unsafe("Docker top returned no process rows")

    pid_index = header.index("PID")
    seen = set()
    for line in lines[1:]:
        # Split only at the PID boundary. COMMAND can contain spaces.
        fields = line.split(None, 1) if pid_index == 0 else line.rsplit(None, 1)
        if len(fields) != 2:
            raise Unsafe("incomplete Docker top row")
        pid = fields[pid_index]
        command = fields[1 - pid_index].strip(" \t")
        if (not re.fullmatch(r"[1-9][0-9]{0,6}", pid) or int(pid) >= 4194304
                or pid in seen or not command or not command.isprintable()):
            raise Unsafe("invalid Docker top process row")
        seen.add(pid)
        if command.startswith(("buildkit-runc", "runc", "buildkit-qemu")):
            raise Unsafe("possible active build worker observed")


def main():
    parser = argparse.ArgumentParser(prog="prune_disk.sh", allow_abbrev=False,
                                     description=__doc__)
    parser.add_argument("deployment", choices=("dev", "qa", "prod"))
    parser.add_argument("project")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="inspect only (default)")
    mode.add_argument("--confirm", metavar="FULL_ID", help="request pruning (always refused)")
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9][a-z0-9_-]*", args.project):
        parser.error("invalid Compose project")
    if any(os.environ.get(k) for k in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY")):
        raise Unsafe("explicit Docker overrides unsupported, local socket only")
    service, cid = discover(args.deployment, args.project)
    print(f"deployment={args.deployment} project={args.project} service={service} id={cid}",
          flush=True)
    if args.confirm is not None and args.confirm != cid:
        raise Unsafe("confirmation differs from discovered container")
    # A positive hint only. Cached solves and new arrivals can be invisible.
    inspect_processes(cid)
    if args.confirm is not None:
        raise Unsafe("build admission cannot be fenced, even after an idle-looking sample")
    print("Dry run only. Build activity unknown. Pruning disabled.")


if __name__ == "__main__":
    try:
        main()
    except Unsafe as error:
        sys.exit(f"Refused. {error}. No cleanup performed.")
    except (ValueError, KeyError, AttributeError, TypeError):
        sys.exit("Refused. Invalid Docker response. No cleanup performed.")
