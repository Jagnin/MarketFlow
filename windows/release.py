"""Validate a Windows candidate and prepare review files. Never publish or install."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/Jagnin/MarketFlow"
RC = r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}-rc\.[1-9]\d*"
APACHE_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
MANIFEST = "MarketFlow-windows-x64.json"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_template(root: Path) -> str:
    path = root / ".env.example"
    if path.resolve() != path.absolute():
        raise ValueError("Redirected configuration template")
    sample = path.read_text("utf-8")
    for line in sample.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not re.fullmatch("[A-Z][A-Z0-9_]*", key.strip()):
            raise ValueError("Use plain uppercase assignments in the configuration template")
        if key.strip().endswith(("KEY", "TOKEN", "SECRET", "PASSWORD")) and value.strip():
            raise ValueError("The configuration template contains a credential")
    return sample


def validate_project(root: Path, tag: str = "") -> str:
    read_template(root)
    web = json.loads((root / "frontend/package.json").read_bytes())
    lock = json.loads((root / "frontend/package-lock.json").read_bytes())
    backend = tomllib.loads((root / "backend/pyproject.toml").read_text("utf-8"))["project"]
    version = web["version"]
    if not re.fullmatch(RC, version, re.ASCII):
        raise ValueError("Only numbered unsigned release candidates are supported")
    if tag and tag != "v" + version:
        raise ValueError(f"Requested tag must equal v{version}")
    init = (root / "backend/app/__init__.py").read_text("utf-8")
    if (
        lock["version"] != version
        or lock["packages"][""]["version"] != version
        or backend["version"] != version.replace("-rc.", "rc")
        or re.findall(r'^__version__ = "([^"]+)"$', init, re.M) != [version]
    ):
        raise ValueError("Backend, frontend and lockfile versions must match")
    license_text = (root / "LICENSE").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(license_text).hexdigest() != APACHE_SHA256 or any(
        item.get("license") != "Apache-2.0" for item in (web, lock["packages"][""], backend)
    ):
        raise ValueError("Review the project license and package metadata")
    notes = (root / f"docs/releases/{version}.md").read_text("utf-8")
    if not notes.startswith(f"# MarketFlow {version} ") or "未进行代码签名" not in notes:
        raise ValueError("Missing version or unsigned warning in the release notes")
    return version


def check_tracked(files: list[str]) -> None:
    """Check names only. Never open a local workspace, credentials or its backups."""
    for name in files:
        path = Path(name.lower())
        if name == ".env.example":
            continue
        if (
            re.search(r"\.env($|\.)", path.name)
            or path.match("marketflow-diagnostics*.json")
            or path.name
            in {
                ".npmrc",
                ".envrc",
                "cookies.txt",
                "cookies.json",
                "credentials.json",
                "backup-schedule.json",
                "backup-restore.json",
                "secrets.json",
                "storagestate.json",
            }
            or set(path.parts)
            & {
                "var",
                "backups",
                "exports",
                "private",
                ".auth",
                ".venv",
                "node_modules",
                "dist",
                "build",
                "uploads",
            }
            or re.search(
                r"\.(db3?|sqlite3?|p12|pfx|p7b|key|pem|pvk|p8|snk|keystore|jks|gguf|safetensors|"
                r"ckpt|dump|bak|log|exe)([.-]|$)",
                path.name,
            )
        ):
            raise ValueError(f"Remove private or generated file from Git: {name}")


def check_source(root: Path) -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=root).decode("utf-8").strip()

    check_tracked(git("ls-files", "-z").rstrip("\0").split("\0"))
    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("Commit or set aside tracked changes before preparing release files")
    commit = git("rev-parse", "HEAD")
    if not re.fullmatch("[a-f0-9]{40}", commit) or commit != os.getenv("GITHUB_SHA", commit):
        raise ValueError("The checkout does not match the requested commit")
    return commit


def record_build(root: Path, commit: str, installer: Path) -> None:
    # Local guard against attaching a previous build to a new commit. Not a signature.
    record = root / "build/windows-build.json"
    record.parent.mkdir(exist_ok=True)
    record.write_text(
        json.dumps({"commit": commit, "name": installer.name, "sha256": digest(installer)}),
        encoding="ascii",
    )


def validate_installer(root: Path, commit: str, path: Path) -> str:
    sidecar = path.with_name(path.name + ".sha256")
    for file in (path, sidecar):
        if not file.is_file() or file.resolve() != file.absolute():
            raise ValueError(f"Missing or redirected release input: {file.name}")
    with path.open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise ValueError("Expected a Windows installer")
    sha = digest(path)
    if sidecar.read_bytes() != f"{sha}  {path.name}\n".encode("ascii"):
        raise ValueError("Installer checksum or filename mismatch")
    record = json.loads((root / "build/windows-build.json").read_bytes())
    if record != {"commit": commit, "name": path.name, "sha256": sha}:
        raise ValueError("Build inputs changed. Rebuild from the requested commit")
    # This pipeline must not label an arbitrary signer as the project publisher.
    if signature_status(path) != "NotSigned":
        raise ValueError("Unexpected signature status. Review the signing policy before continuing")
    return sha


def signature_status(path: Path) -> str:
    status = subprocess.check_output(
        [
            Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop'; "
            # PowerShell 7 may pass its own, incompatible module path to Windows PowerShell.
            r"Import-Module -Name ($PSHOME + '\Modules\Microsoft.PowerShell.Security"
            r"\Microsoft.PowerShell.Security.psd1'); "
            "(Get-AuthenticodeSignature -LiteralPath $env:MF_INSTALLER).Status.ToString()",
        ],
        env={**os.environ, "MF_INSTALLER": str(path)},
        timeout=45,
    )
    return status.decode("ascii").strip()


def prepare(root: Path, version: str, commit: str) -> dict[str, str]:
    out = root / "dist/windows"
    installer = out / f"MarketFlow-{version}-windows-x64-setup.exe"
    sha = validate_installer(root, commit, installer)
    tag = "v" + version
    manifest = {
        "schema_version": 1,
        "version": version,
        "tag": tag,
        "commit": commit,
        "channel": "prerelease",
        "platform": "windows-x64",
        "code_signing": "unsigned",
        "installer": {"name": installer.name, "size": installer.stat().st_size, "sha256": sha},
    }
    metadata = out / MANIFEST
    metadata.write_text(json.dumps(manifest, indent=2) + "\n", encoding="ascii", newline="\n")
    notes = (root / f"docs/releases/{version}.md").read_text("utf-8").rstrip()
    docs = f"{REPOSITORY}/blob/{commit}/docs"
    url = f"{REPOSITORY}/releases/download/{tag}/{installer.name}"
    notes += (
        f"\n\n[下载 Windows x64 安装包]({url}) · [校验文件]({url}.sha256) · "
        f"[安装指南]({docs}/windows.md) · [隐私说明]({docs}/privacy.md) · "
        f"[Code signing policy]({docs}/code-signing.md)\n\n"
        f"SHA-256 `{sha}`\n\n[源代码 {commit[:7]}]({REPOSITORY}/tree/{commit})\n"
    )
    body = out / "release.md"
    body.write_text(notes, encoding="utf-8", newline="\n")
    return {
        "version": version,
        "installer": sha,
        "manifest": digest(metadata),
        "notes": digest(body),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", default="")
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    version = validate_project(ROOT, args.tag)
    commit = check_source(ROOT)
    print(f"MarketFlow v{version} at {commit}")
    if args.prepare:
        outputs = prepare(ROOT, version, commit)
        print(f"Prepared unsigned candidate {version}, SHA-256 {outputs['installer']}")
        if os.getenv("GITHUB_OUTPUT"):
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
                for key, value in outputs.items():
                    print(f"{key}={value}", file=output)
