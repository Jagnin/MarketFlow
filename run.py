"""Install local dependencies on first use and serve MarketFlow on loopback."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
LOCK = ROOT / "backend" / "requirements.lock"


def setup(build: bool) -> None:
    if not PYTHON.is_file():
        print("Creating a project-local Python environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(ENV)

    stamp = ENV / "marketflow.lock"
    digest = hashlib.sha256(LOCK.read_bytes()).hexdigest().upper()
    if (
        build
        or not stamp.exists()
        or stamp.read_text(encoding="ascii").strip() != digest
    ):
        subprocess.run(
            [
                PYTHON,
                "-m",
                "pip",
                "--disable-pip-version-check",
                "install",
                "--only-binary=:all:",
                "-r",
                LOCK,
            ],
            cwd=ROOT,
            check=True,
        )
        subprocess.run([PYTHON, "-m", "pip", "check"], cwd=ROOT, check=True)
        stamp.write_text(digest, encoding="ascii")

    frontend = ROOT / "frontend"
    if build or not (frontend / "dist" / "index.html").is_file():
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            sys.exit("Install Node.js 24 with npm before building the interface.")
        subprocess.run(
            [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
            cwd=frontend,
            check=True,
        )
        subprocess.run([npm, "run", "build"], cwd=frontend, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build", action="store_true", help="Refresh dependencies and rebuild UI"
    )
    parser.add_argument(
        "--setup-only", action="store_true", help="Prepare the project and exit"
    )
    args = parser.parse_args()
    if sys.version_info < (3, 14):
        sys.exit("Please use py -3.15 run.py")
    try:
        setup(args.build)
        if args.setup_only:
            return 0
        print("MarketFlow  http://127.0.0.1:8000  (Ctrl+C to stop)", flush=True)
        return subprocess.run(
            [PYTHON, "-m", "app"], cwd=ROOT / "backend", check=False
        ).returncode
    except subprocess.CalledProcessError as exc:
        return exc.returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
