"""Launcher tests use a temporary project and simulated Python/npm commands."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

INDEX = """
<script type="module" src="/assets/app.js?v=1"></script>
<link rel="stylesheet" href="./assets/app.css">
<link rel="icon" href="/mark.svg">
"""


def install_modules(frontend):
    bins = frontend / "node_modules/.bin"
    bins.mkdir(parents=True, exist_ok=True)
    for tool in ("vite", "tsc"):
        (bins / (tool + (".cmd" if os.name == "nt" else ""))).touch()


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    import run

    env = tmp_path / ".venv"
    env.mkdir()
    (env / "python").touch()
    lock = tmp_path / "requirements.lock"
    lock.write_text("example==1")
    frontend = tmp_path / "frontend"
    dist = frontend / "dist"
    for name in ("src", "public", "e2e", "dist/assets"):
        (frontend / name).mkdir(parents=True)
    for name in (
        "index.html",
        "src/main.tsx",
        "vite.config.ts",
        "public/mark.svg",
        "tsconfig.json",
    ):
        (frontend / name).write_text("a")
    (frontend / "package.json").write_text("{}")
    (frontend / "package-lock.json").write_text(
        '{"packages":{"":{}, "node_modules/vite":{}, "other-os":{"optional":true}}}'
    )
    calls = []

    def command(args, *, cwd, check):
        assert check
        if args[0] == env / "python":
            assert args[1:3] == ["-m", "pip"] and cwd == tmp_path
            calls.append("pip check" if args[3] == "check" else "pip install")
        elif args[:2] == ["npm", "ci"]:
            assert cwd == frontend
            calls.append("ci")
            install_modules(frontend)
        else:
            assert args == ["npm", "run", "build"] and cwd == frontend
            calls.append("build")
            (dist / "index.html").write_text(INDEX)
            for name in ("assets/app.js", "assets/app.css", "mark.svg"):
                (dist / name).write_text("built")

    fake = SimpleNamespace(
        run=Mock(side_effect=command), CalledProcessError=subprocess.CalledProcessError
    )
    for key, value in {
        "ROOT": tmp_path,
        "ENV": env,
        "PYTHON": env / "python",
        "LOCK": lock,
    }.items():
        monkeypatch.setattr(run, key, value)
    monkeypatch.setattr(run, "subprocess", fake)
    monkeypatch.setattr(run, "shutil", SimpleNamespace(which=Mock(return_value="npm")))
    return run, frontend, calls


def test_setup_only_forced_refresh_and_offline_reuse(project, monkeypatch):
    run, frontend, calls = project
    (frontend / "dist/index.html").write_text("stale")
    monkeypatch.setattr(sys, "argv", ["run.py", "--setup-only"])
    assert run.main() == 0
    assert calls == ["pip install", "pip check", "ci", "build"]
    calls.clear()
    run.setup(True)
    assert calls == ["pip install", "pip check", "ci", "build"]
    calls.clear()
    shutil.rmtree(frontend / "node_modules")
    run.shutil.which.side_effect = AssertionError("current build must work offline")
    run.setup(False)
    assert calls == []


def test_first_build_reuses_matching_installed_npm_lock(project):
    run, frontend, calls = project
    install_modules(frontend)
    (frontend / "node_modules/.package-lock.json").write_text(
        '{"packages":{"node_modules/vite":{}}}'
    )
    run.setup_frontend(frontend, False)
    assert calls == ["build"]


@pytest.mark.parametrize(
    "name",
    [
        "src/main.tsx",
        "public/mark.svg",
        "index.html",
        "tsconfig.json",
        "vite.config.ts",
        "e2e/new.ts",
    ],
)
def test_build_inputs_detected_by_content(project, name):
    run, frontend, calls = project
    run.setup(False)
    calls.clear()
    path = frontend / name
    path.write_text("b")
    os.utime(path, (1, 1))
    run.setup(False)
    path.touch()
    run.setup(False)
    assert calls == ["build"]


@pytest.mark.parametrize("name", ["package-lock.json", "package.json"])
def test_dependency_changes_reinstall_once(project, name):
    run, frontend, calls = project
    run.setup(False)
    calls.clear()
    (frontend / name).write_text("{}\n")
    run.setup(False)
    run.setup(False)
    assert calls == ["ci", "build"]


def test_missing_and_corrupt_outputs_trigger_build(project):
    run, frontend, calls = project
    run.setup(False)
    calls.clear()
    (frontend / "dist/assets/app.js").unlink()
    run.setup(False)
    (frontend / "dist/assets/app.css").write_text("wrong")
    run.setup(False)
    assert calls == ["build", "build"]


@pytest.mark.parametrize("failure", ["command", "asset", "index", "script", "source"])
def test_bad_build_does_not_leave_current_stamp(project, failure):
    run, frontend, calls = project
    run.setup(False)
    command = run.subprocess.run.side_effect

    def broken(*args, **kwargs):
        command(*args, **kwargs)
        if calls[-1] != "build":
            return
        if failure == "command":
            raise subprocess.CalledProcessError(1, "npm")
        if failure == "asset":
            (frontend / "dist/mark.svg").unlink()
        if failure == "index":
            (frontend / "dist/index.html").unlink()
        if failure == "script":
            (frontend / "dist/index.html").write_text("<html></html>")
        if failure == "source":
            (frontend / "src/main.tsx").write_text("edited while building")

    run.subprocess.run.side_effect = broken
    with pytest.raises(subprocess.CalledProcessError if failure == "command" else SystemExit):
        run.setup_frontend(frontend, True)
    run.subprocess.run.side_effect = command
    calls.clear()
    run.setup(False)
    assert calls == ["build"]
