"""Install local dependencies on first use and serve MarketFlow on loopback."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import venv
from collections.abc import Iterable
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
LOCK = ROOT / "backend" / "requirements.lock"


def fingerprint(root: Path, paths: Iterable[Path]) -> bytes:
    digest = hashlib.sha256()
    for path in sorted(paths):
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest().encode("ascii")


def frontend_inputs(frontend: Path) -> tuple[bytes, bytes]:
    packages = fingerprint(
        frontend, [frontend / "package.json", frontend / "package-lock.json"]
    )
    files = [frontend / "index.html", frontend / "playwright.config.ts"]
    for pattern in (
        "vite.config.*",
        "tsconfig*.json",
        "src/**/*",
        "public/**/*",
        "e2e/**/*",
    ):
        files.extend(frontend.glob(pattern))
    return packages, fingerprint(frontend, files)


def installed_packages_match(frontend: Path, packages: bytes) -> bool:
    modules = frontend / "node_modules"
    suffix = ".cmd" if os.name == "nt" else ""
    if not all(
        (modules / ".bin" / (tool + suffix)).is_file() for tool in ("vite", "tsc")
    ):
        return False
    stamp = modules / ".marketflow.lock"
    if stamp.is_file():
        return stamp.read_bytes() == packages

    # Adopt an existing npm installation on the first launch. npm omits
    # optional packages for other operating systems from its installed lock.
    try:
        locked = json.loads((frontend / "package-lock.json").read_bytes())["packages"]
        installed = json.loads((modules / ".package-lock.json").read_bytes())[
            "packages"
        ]
        return (
            bool(installed)
            and all(locked.get(k) == v for k, v in installed.items())
            and all(k in installed or v.get("optional") for k, v in locked.items() if k)
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


class BuiltPage(HTMLParser):
    def __init__(self, dist: Path):
        super().__init__()
        self.dist = dist.resolve()
        self.has_script = False

    def handle_starttag(self, tag, attrs):
        if tag not in ("script", "link"):
            return
        ref = dict(attrs).get("src" if tag == "script" else "href")
        if not ref:
            return
        url = urlsplit(ref)
        if url.scheme or url.netloc or not url.path:
            return
        asset = (self.dist / unquote(url.path).lstrip("/")).resolve()
        if (
            not asset.is_relative_to(self.dist)
            or not asset.is_file()
            or not asset.stat().st_size
        ):
            sys.exit(f"Missing or empty frontend asset: {ref}")
        if tag == "script":
            self.has_script = True


def setup_frontend(frontend: Path, build: bool) -> None:
    dist = frontend / "dist"
    index = dist / "index.html"
    stamp = ENV / "marketflow.frontend"
    packages, sources = frontend_inputs(frontend)
    if (
        not build
        and index.is_file()
        and stamp.is_file()
        and stamp.read_bytes()
        == packages + sources + fingerprint(dist, dist.rglob("*"))
    ):
        return

    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        sys.exit("Install Node.js 24 with npm before building the interface.")
    stamp.unlink(missing_ok=True)
    if build or not installed_packages_match(frontend, packages):
        subprocess.run(
            [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
            cwd=frontend,
            check=True,
        )
    (frontend / "node_modules/.marketflow.lock").write_bytes(packages)
    subprocess.run([npm, "run", "build"], cwd=frontend, check=True)
    if not index.is_file():
        sys.exit("Frontend build did not produce dist/index.html.")
    page = BuiltPage(dist)
    page.feed(index.read_text(encoding="utf-8"))
    page.close()
    if not page.has_script:
        sys.exit("Frontend build did not produce a local application script.")
    if frontend_inputs(frontend) != (packages, sources):
        sys.exit("Frontend inputs changed during the build. Please run again.")
    stamp.write_bytes(packages + sources + fingerprint(dist, dist.rglob("*")))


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

    setup_frontend(ROOT / "frontend", build)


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
