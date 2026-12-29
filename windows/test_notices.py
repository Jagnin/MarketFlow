"""Verify distribution inputs without downloading or launching an installer."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest

import build
from notices import PROJECT_DOCUMENTS, THIRD_PARTY_DOCUMENTS, check_documents, write_notices


def put(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_copy_only_tracked_project_documents(tmp_path, monkeypatch):
    root, app = tmp_path / "checkout", tmp_path / "payload"
    monkeypatch.setattr(build, "ROOT", root)
    tracked = ["backend/app/__init__.py", "docs/other.md", *PROJECT_DOCUMENTS]
    for name in tracked:
        put(root / name, f"Document {name}")
    put(root / "backend/app/__init__.py", f'__version__ = "{build.VERSION}"')
    put(root / ".env.example", "EXAMPLE=true")
    monkeypatch.setattr(
        build.subprocess, "check_output", lambda *a, **kw: "\0".join(tracked).encode()
    )
    build.copy_sources(tmp_path, app)
    assert not (app / "docs/other.md").exists()
    for name in THIRD_PARTY_DOCUMENTS:
        put(app / name, "Third-party license")
    check_documents(root, app)
    put(app / "LICENSE", "Wrong text")
    with pytest.raises(ValueError, match="differs from source"):
        check_documents(root, app)
    tracked.remove("LICENSE")
    with pytest.raises(ValueError, match="Missing tracked.*LICENSE"):
        build.copy_sources(tmp_path, app)


@pytest.mark.parametrize("name", PROJECT_DOCUMENTS + THIRD_PARTY_DOCUMENTS)
def test_missing_or_empty_document(tmp_path, name):
    app = tmp_path / "app"
    for document in PROJECT_DOCUMENTS + THIRD_PARTY_DOCUMENTS:
        put(tmp_path / document, "Notice")
        if document != name:
            put(app / document, "Notice")
    with pytest.raises(ValueError, match="Missing"):
        check_documents(tmp_path, app)
    put(app / name, " \n")
    with pytest.raises(ValueError, match="empty"):
        check_documents(tmp_path, app)


@pytest.fixture
def inputs(tmp_path):
    web, site = tmp_path / "web", tmp_path / "site"
    module = web / "node_modules/ui"
    meta = {"name": "ui", "version": "1"}
    lock = {"": {"dependencies": {"ui": "1"}}, "node_modules/ui": meta}
    put(web / "package-lock.json", json.dumps({"packages": lock}))
    put(module / "package.json", json.dumps(meta))
    put(module / "LICENSE", "UI license")
    info = site / "sample_api-2.dist-info"
    put(info / "METADATA", "Name: Sample-API\nVersion: 2\nLicense-File: data/CREDITS\n")
    put(info / "licenses/LICENSE", "Backend license")
    put(info / "licenses/data/CREDITS", "Bundled license")
    return web, site, tmp_path / "notices.txt", {"sample_api==2"}


def test_collects_runtime_licenses(inputs):
    write_notices(*inputs)
    result = inputs[2].read_text(encoding="utf-8")
    for text in ("UI license", "Backend license", "Bundled license"):
        assert text in result
    assert str(inputs[0].parent) not in result


@pytest.mark.parametrize(
    "path", ["web/node_modules/ui/LICENSE", "site/sample_api-2.dist-info/licenses/data/CREDITS"]
)
def test_missing_license_does_not_produce_partial_notice(inputs, tmp_path, path):
    put(tmp_path / path, "")
    with pytest.raises(ValueError, match="Missing or empty third-party"):
        write_notices(*inputs)
    assert not inputs[2].exists()


def test_missing_runtime_distribution(inputs):
    inputs[3].add("missing==1")
    with pytest.raises(ValueError, match="Missing Python package metadata"):
        write_notices(*inputs)


def test_upstream_runner_path_requires_exact_locked_extension(tmp_path, monkeypatch):
    app = tmp_path / "payload"
    cache = tmp_path / "wheels"
    cache.mkdir()
    monkeypatch.setattr(build, "CACHE", tmp_path)
    monkeypatch.setattr(build, "HERE", tmp_path)
    monkeypatch.setattr(build, "check_documents", lambda *_: None)
    monkeypatch.setattr(Path, "home", lambda: Path("C:/Users/runneradmin"))
    rel = "example/native.pyd"
    target = app / "runtime/packages" / rel
    target.parent.mkdir(parents=True)
    original = b"upstream C:\\Users\\runneradmin\\.cargo\\registry\\src"
    wheel = cache / "example.whl"
    with ZipFile(wheel, "w") as archive:
        archive.writestr(rel, original)
    lock = put(tmp_path / "runtime.lock", "example==1 --hash=sha256:" + build.sha(wheel))
    target.write_bytes(original)
    build.audit(app)
    for other in (original.lower(), original + b"local"):
        target.write_bytes(other)
        with pytest.raises(ValueError, match="Build machine path"):
            build.audit(app)
    target.write_bytes(original)
    monkeypatch.setattr(build, "ROOT", Path("C:/Users/runneradmin/.cargo"))
    with pytest.raises(ValueError, match="Build machine path"):
        build.audit(app)
    monkeypatch.setattr(build, "ROOT", tmp_path)
    put(lock, "example==1 --hash=sha256:" + "0" * 64)
    with pytest.raises(ValueError, match="Build machine path"):
        build.audit(app)
