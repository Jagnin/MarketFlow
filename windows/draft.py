"""Create one private release draft from a reviewed main-branch workflow run.

Runs separately with the GitHub CLI on a fresh runner. Do not import application
code, run downloaded files, overwrite a release or publish from this job.
"""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

REPO = "Jagnin/MarketFlow"
MANIFEST = "MarketFlow-windows-x64.json"


def gh(*args: str) -> str:
    return subprocess.check_output(["gh", *args], encoding="utf-8").strip()


def check_context(env: dict[str, str]) -> str:
    tag = env["DRAFT_TAG"]
    if (
        env["GITHUB_REPOSITORY"] != REPO
        or env["GITHUB_REF"] != "refs/heads/main"
        or env["GITHUB_EVENT_NAME"] != "workflow_dispatch"
        or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+-rc\.[1-9][0-9]*", tag)
        or not re.fullmatch("[a-f0-9]{40}", env["GITHUB_SHA"])
        or not env["GITHUB_RUN_ID"].isdecimal()
        or not env["BUILD_ATTEMPT"].isdecimal()
    ):
        raise ValueError("Expected an explicit upstream main candidate request")
    return tag


def check_files(folder: Path, env: dict[str, str], tag: str) -> dict[str, str]:
    exe = f"MarketFlow-{tag[1:]}-windows-x64-setup.exe"
    checksum = exe + ".sha256"
    expected = {
        exe: env["EXE_HASH"],
        MANIFEST: env["MANIFEST_HASH"],
        "release.md": env["NOTES_HASH"],
    }
    if {f.name for f in folder.iterdir()} != set(expected) | {checksum}:
        raise ValueError("Unexpected artifact contents")
    for file in folder.iterdir():
        if not file.is_file() or file.resolve() != file.absolute():
            raise ValueError("Unexpected artifact file type")
        if file.name in expected:
            with file.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected[file.name]:
                    raise ValueError(f"Changed artifact: {file.name}")
    line = f"{expected[exe]}  {exe}\n".encode("ascii")
    if (folder / checksum).read_bytes() != line:
        raise ValueError("Changed checksum file")
    data = json.loads((folder / MANIFEST).read_bytes())
    if (
        data["tag"] != tag
        or data["version"] != tag[1:]
        or data["schema_version"] != 1
        or data["platform"] != "windows-x64"
        or data["commit"] != env["GITHUB_SHA"]
        or data["code_signing"] != "unsigned"
        or data["channel"] != "prerelease"
        or data["installer"]
        != {"name": exe, "size": (folder / exe).stat().st_size, "sha256": expected[exe]}
    ):
        raise ValueError("Unexpected candidate manifest")
    return {
        exe: expected[exe],
        checksum: hashlib.sha256(line).hexdigest(),
        MANIFEST: expected[MANIFEST],
    }


def create_draft(env: dict[str, str], folder: Path) -> None:
    tag = check_context(env)
    gh(
        "run",
        "download",
        env["GITHUB_RUN_ID"],
        "--repo",
        REPO,
        "--name",
        "MarketFlow-Windows-x64-" + env["BUILD_ATTEMPT"],
        "--dir",
        str(folder),
    )
    files = check_files(folder, env, tag)
    api = f"repos/{REPO}"
    releases = api + "/releases?per_page=100"
    if gh("api", api + "/git/ref/heads/main", "--jq", ".object.sha") != env["GITHUB_SHA"]:
        raise ValueError("main moved during the build")
    tags = gh("api", api + "/git/matching-refs/tags/" + tag, "--jq", ".[].ref")
    versions = gh("api", "--paginate", releases, "--jq", ".[].tag_name")
    if f"refs/tags/{tag}" in tags.splitlines() or tag in versions.splitlines():
        raise ValueError("A tag or release already exists. Inspect it before continuing")
    gh(
        "release",
        "create",
        tag,
        "--repo",
        REPO,
        "--draft",
        "--prerelease",
        "--target",
        env["GITHUB_SHA"],
        "--title",
        f"MarketFlow {tag} · Windows x64",
        "--notes-file",
        str(folder / "release.md"),
        *(str(folder / name) for name in files),
    )
    # An upload may be incomplete even if the draft was created. Never auto-replace it.
    results = json.loads(gh("api", "--paginate", "--slurp", releases))
    matches = [r for page in results for r in page if r["tag_name"] == tag]
    if len(matches) != 1:
        raise ValueError("Review the release list before proceeding")
    draft = matches[0]
    if (
        not draft["draft"]
        or not draft["prerelease"]
        or draft["target_commitish"] != env["GITHUB_SHA"]
        or draft["body"].strip().replace("\r\n", "\n")
        != (folder / "release.md").read_text("utf-8").strip()
        or len(draft["assets"]) != len(files)
        or {a["name"]: a["digest"] for a in draft["assets"] if a["state"] == "uploaded"}
        != {name: "sha256:" + sha for name, sha in files.items()}
    ):
        raise ValueError("Draft verification failed. Inspect it without publishing")
    print(f"Verified draft for {tag}. A maintainer must review it before publication.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        create_draft(dict(os.environ), Path(temp))
