"""Collect third-party notices from the exact npm installation and staged Python wheels."""

import json
from email.parser import BytesHeaderParser
from pathlib import Path

NOTICE_NAMES = ("license", "licence", "copying", "notice", "copyright")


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


def _backend(packages: Path):
    for folder in sorted(packages.glob("*.dist-info")):
        with (folder / "METADATA").open("rb") as stream:
            meta = BytesHeaderParser().parse(stream)
        if not meta["Name"] or not meta["Version"]:
            raise ValueError(f"Missing package name or version: {folder.name}")
        yield f"{meta['Name']} {meta['Version']}", folder, set(meta.get_all("License-File", []))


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


def write_notices(frontend: Path, packages: Path, output: Path) -> None:
    """Write only distribution names, versions, relative filenames and license text."""
    sections = ["MarketFlow\nThird-party notices"]
    errors = []
    for group, distributions in (
        ("Web interface", _frontend(frontend)),
        ("Python packages", _backend(packages)),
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
