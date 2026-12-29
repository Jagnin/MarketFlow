"""Collect and check the project documents and notices shipped with MarketFlow."""

import json
import re
from email.parser import BytesHeaderParser
from pathlib import Path

PROJECT_DOCUMENTS = ("LICENSE", "NOTICE", "SECURITY.md", "docs/privacy.md", "docs/code-signing.md")
THIRD_PARTY_DOCUMENTS = ("THIRD-PARTY-NOTICES.txt", "NSIS-COPYING.txt", "runtime/LICENSE.txt")
NOTICE_NAMES = ("license", "licence", "copying", "notice", "copyright")


def check_documents(root: Path, app: Path) -> None:
    """Check both the staging directory and the files extracted by the installer."""
    app = app.resolve()
    for name in PROJECT_DOCUMENTS + THIRD_PARTY_DOCUMENTS:
        path = app / name
        data = path.read_bytes() if path.is_file() and path.resolve() == path else b""
        if not data.removeprefix(b"\xef\xbb\xbf").strip():
            raise ValueError(f"Missing, empty or redirected release document: {name}")
        if name in PROJECT_DOCUMENTS and data != (root / name).read_bytes():
            raise ValueError(f"Release document differs from source: {name}")


def _frontend(frontend: Path):
    lock = json.loads((frontend / "package-lock.json").read_bytes())["packages"]
    # The lock includes hoisted transitive packages (e.g. scheduler). npm also
    # marks optional development peers such as @types/react with devOptional.
    runtime = {
        path: entry
        for path, entry in lock.items()
        if path and not entry.get("dev") and not entry.get("devOptional")
    }
    for name in lock[""]["dependencies"]:
        if f"node_modules/{name}" not in runtime:
            raise ValueError(f"Missing runtime dependency in package-lock.json: {name}")
    for path, entry in sorted(runtime.items()):
        folder = frontend / path
        if not folder.resolve().is_relative_to(frontend.resolve() / "node_modules"):
            raise ValueError("Unexpected runtime package location in package-lock.json")
        meta = json.loads((folder / "package.json").read_bytes())
        name = path.rsplit("node_modules/", 1)[-1]
        if meta["name"] != name or meta["version"] != entry["version"]:
            raise ValueError(f"Installed npm package differs from package-lock.json: {name}")
        yield f"{name} {meta['version']}", folder, set()


def _wheel_id(pin: str) -> str:
    name, version = pin.split("==")
    return re.sub(r"[-_.]+", "-", name.lower()) + "==" + version


def _backend(packages: Path, pins: set[str]):
    # A missing .dist-info directory would otherwise silently skip a package.
    remaining = {_wheel_id(pin) for pin in pins}
    for folder in sorted(packages.glob("*.dist-info")):
        with (folder / "METADATA").open("rb") as stream:
            meta = BytesHeaderParser().parse(stream)
        if not meta["Name"] or not meta["Version"]:
            raise ValueError(f"Missing package name or version: {folder.name}")
        wheel = _wheel_id(f"{meta['Name']}=={meta['Version']}")
        if wheel not in remaining:
            raise ValueError(f"Unexpected or duplicate Python package: {wheel}")
        remaining.remove(wheel)
        yield f"{meta['Name']} {meta['Version']}", folder, set(meta.get_all("License-File", []))
    if remaining:
        raise ValueError(f"Missing Python package metadata: {sorted(remaining)}")


def _licenses(folder: Path, declared: set[str]) -> dict[str, str]:
    # Wheels use licenses/ for declared files, including nested, bundled
    # notices. Older wheels (mdurl) and npm packages use the package root.
    files = {}
    for base in (folder, folder / "licenses"):
        if not base.is_dir():
            continue
        candidates = base.iterdir() if base == folder else base.rglob("*")
        for path in candidates:
            relative = path.relative_to(base).as_posix()
            if relative not in declared and not path.name.lower().startswith(NOTICE_NAMES):
                continue
            if path.is_file() and path.resolve().is_relative_to(folder.resolve()):
                content = path.read_text(encoding="utf-8-sig")
                if content.strip():
                    files[relative] = content.rstrip("\n")
    return files


def write_notices(frontend: Path, packages: Path, output: Path, pins: set[str]) -> None:
    """Write only distribution names, versions, relative filenames and license text."""
    sections = ["MarketFlow\nThird-party notices"]
    errors = []
    for group, distributions in (
        ("Web interface", _frontend(frontend)),
        ("Python packages", _backend(packages, pins)),
    ):
        sections.append(f"{group}\n{'=' * len(group)}")
        count = 0
        for label, folder, declared in distributions:
            count += 1
            files = _licenses(folder, declared)
            if not files or declared.difference(files):
                errors.append(label)
                continue
            sections.append(f"{label}\n{'-' * len(label)}")
            sections.extend(f"[{name}]\n{files[name]}" for name in sorted(files))
        if not count:
            raise ValueError(f"No installed packages found for {group}")
    if errors:
        raise ValueError("Missing or empty third-party license files: " + ", ".join(errors))
    output.write_text("\n\n".join(sections) + "\n", encoding="utf-8", newline="\n")
