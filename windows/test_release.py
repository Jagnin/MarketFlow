"""Offline contract tests. Fixtures are inert byte strings, never executed."""

import json
import shutil
import sys

import pytest

import draft
import release


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows PowerShell")
def test_windows_signature_module_reads_inert_file(tmp_path):
    sample = tmp_path / "未签名 示例.ps1"
    sample.write_bytes(b"# Inert signature test fixture. No commands.\r\n")
    assert release.signature_status(sample) == "NotSigned"


@pytest.fixture
def project(tmp_path):
    root = release.ROOT
    version = release.validate_project(root)
    for name in (
        ".env.example",
        "LICENSE",
        "backend/app/__init__.py",
        "backend/pyproject.toml",
        "frontend/package.json",
        "frontend/package-lock.json",
        f"docs/releases/{version}.md",
    ):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, tmp_path / name)
    return tmp_path, version


def test_release_contract(project):
    root, version = project
    assert release.validate_project(root, "v" + version) == version
    with pytest.raises(ValueError, match="tag"):
        release.validate_project(root, "v1.0.0")
    (root / "LICENSE").write_text("partial", "ascii")
    with pytest.raises(ValueError, match="license"):
        release.validate_project(root)


@pytest.mark.parametrize("where", ["backend", "lock", "stable", "notes"])
def test_unpublishable_version(project, where):
    root, version = project
    if where == "backend":
        (root / "backend/app/__init__.py").write_text('__version__ = "old"', "ascii")
    elif where == "notes":
        (root / f"docs/releases/{version}.md").write_text("placeholder", "ascii")
    else:
        file = root / ("frontend/package-lock.json" if where == "lock" else "frontend/package.json")
        data = json.loads(file.read_bytes())
        data["version"] = "1.0.0"
        file.write_text(json.dumps(data), "ascii")
    with pytest.raises(ValueError):
        release.validate_project(root)


def test_private_paths():
    release.check_tracked([".env.example", "backend/migrations/env.py", "docs/logs.md"])
    for name in [
        ".env",
        ".env.local",
        "public/cloud.env",
        "a/test.pFX.bak",
        "private/test",
        "work.sqlite3-wal",
        "backup-restore.json",
        "config/backup-schedule.json",
        "test.db-shm",
        "var/test",
        "exports/post.md",
        "config.PEM",
        "docs/marketflow-diagnostics-a.json",
        "data.gguf",
        "logs/a.log",
        "installer.exe",
    ]:
        with pytest.raises(ValueError, match="private"):
            release.check_tracked([name])


@pytest.mark.parametrize("key", ["DEEPSEEK_API_KEY", "export KIMI_API_KEY", "PRIVATE_TOKEN"])
def test_template_does_not_leak_credentials(key, tmp_path):
    (tmp_path / ".env.example").write_text(key + "=fictional-value", "ascii")
    with pytest.raises(ValueError) as exc:
        release.read_template(tmp_path)
    assert "fictional-value" not in str(exc.value)


@pytest.fixture
def candidate(project, monkeypatch):
    root, version = project
    folder = root / "dist/windows"
    folder.mkdir(parents=True)
    installer = folder / f"MarketFlow-{version}-windows-x64-setup.exe"
    installer.write_bytes(b"MZ fixture")
    (folder / (installer.name + ".sha256")).write_bytes(
        f"{release.digest(installer)}  {installer.name}\n".encode("ascii")
    )
    monkeypatch.setenv("SystemRoot", str(root))
    monkeypatch.setattr(release.subprocess, "check_output", lambda *a, **kw: b"NotSigned\r\n")
    release.record_build(root, "a" * 40, installer)
    outputs = release.prepare(root, version, "a" * 40)
    env = {
        "GITHUB_SHA": "a" * 40,
        "DRAFT_TAG": "v" + version,
        "GITHUB_REPOSITORY": draft.REPO,
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_RUN_ID": "123",
        "GITHUB_RUN_ATTEMPT": "2",
        "BUILD_ATTEMPT": "1",
        "EXE_HASH": outputs["installer"],
        "MANIFEST_HASH": outputs["manifest"],
        "NOTES_HASH": outputs["notes"],
    }
    return folder, env, installer


def test_changed_or_signed_file_stops_preparation(candidate, monkeypatch):
    folder, env, installer = candidate
    root = folder.parents[1]
    with pytest.raises(ValueError, match="Rebuild"):
        release.validate_installer(root, "b" * 40, installer)
    monkeypatch.setattr(release.subprocess, "check_output", lambda *a, **kw: b"Valid")
    with pytest.raises(ValueError, match="signature"):
        release.validate_installer(root, env["GITHUB_SHA"], installer)
    installer.write_bytes(b"MZ modified")
    with pytest.raises(ValueError, match="checksum"):
        release.validate_installer(root, env["GITHUB_SHA"], installer)
    (folder / (installer.name + ".sha256")).write_bytes(
        f"{release.digest(installer)}  other.exe\n".encode("ascii")
    )
    with pytest.raises(ValueError, match="filename"):
        release.validate_installer(root, env["GITHUB_SHA"], installer)


@pytest.mark.parametrize(
    "key,value",
    [
        ("GITHUB_EVENT_NAME", "pull_request"),
        ("GITHUB_REPOSITORY", "other/MarketFlow"),
        ("GITHUB_REF", "refs/heads/develop"),
        ("DRAFT_TAG", "v1.0.0"),
        ("DRAFT_TAG", "v1.0.0-rc.1\n--publish"),
    ],
)
def test_forbidden_draft(candidate, key, value):
    _, env, _ = candidate
    with pytest.raises(ValueError, match="upstream"):
        draft.check_context({**env, key: value})


@pytest.mark.parametrize("file", ["release.md", "installer", "checksum", "extra", "manifest"])
def test_transfer_integrity(candidate, file):
    folder, env, installer = candidate
    paths = {
        "installer": installer.name,
        "manifest": release.MANIFEST,
        "checksum": installer.name + ".sha256",
    }
    (folder / paths.get(file, file)).write_bytes(b"changed")
    with pytest.raises(ValueError):
        draft.check_files(folder, env, env["DRAFT_TAG"])


@pytest.mark.parametrize("case", ["ok", "tag", "draft", "main", "incomplete"])
def test_github_draft_is_explicit_and_verified(candidate, case, monkeypatch):
    folder, env, installer = candidate
    tag = env["DRAFT_TAG"]
    files = draft.check_files(folder, env, tag)
    assert set(files) == {installer.name, installer.name + ".sha256", release.MANIFEST}
    body = (folder / "release.md").read_text("utf-8")
    assert env["EXE_HASH"] in body and "未进行代码签名" in body and env["GITHUB_SHA"] in body
    calls = []

    def fake_gh(*args):
        if args[0] == "run":
            assert args[1:3] == ("download", "123")
            assert args[args.index("--name") + 1] == "MarketFlow-Windows-x64-1"
            return ""
        if args[0] == "release":
            assert args[1:3] == ("create", tag)
            assert "--draft" in args and "--prerelease" in args
            assert args[args.index("--target") + 1] == env["GITHUB_SHA"]
            assert all(str(folder / name) in args for name in files)
            calls.append(args)
            return ""
        assert args[0] == "api"
        if ".object.sha" in args:
            return "old" if case == "main" else env["GITHUB_SHA"]
        if ".[].ref" in args:
            return "refs/tags/" + tag if case == "tag" else ""
        if ".[].tag_name" in args:
            return tag if case == "draft" else "v0.0.1"
        assert "--slurp" in args
        assets = [
            {"name": name, "digest": "sha256:" + digest, "state": "uploaded"}
            for name, digest in files.items()
        ]
        return json.dumps(
            [
                [
                    {
                        "tag_name": tag,
                        "draft": True,
                        "prerelease": True,
                        "target_commitish": env["GITHUB_SHA"],
                        "body": body,
                        "assets": assets[1:] if case == "incomplete" else assets,
                    }
                ]
            ]
        )

    monkeypatch.setattr(draft, "gh", fake_gh)
    if case == "ok":
        draft.create_draft(env, folder)
    else:
        with pytest.raises(ValueError):
            draft.create_draft(env, folder)
    assert len(calls) == int(case in {"ok", "incomplete"})
