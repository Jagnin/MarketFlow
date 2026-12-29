"""Exercise the settings center against isolated workspaces and on-disk snapshots."""

import stat
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from types import SimpleNamespace

from test_library import client as client
from test_library import product, workspace

from app.backup import backup, verify
from app.system import backups

URL = "/api/settings/backups"
CONFIRM = {"confirmed": True}
VALID = "marketflow-manual-20261230T120000Z-000000000001.sqlite3"


def test_create_and_check_workspace_backup_without_exposing_content(client, tmp_path):
    product(client, "本地示例产品")
    folder = tmp_path / "backups"
    assert client.get(URL).json() == {"items": [], "total": 0}
    assert not folder.exists()
    response = client.post(URL, json=CONFIRM)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    assert str(tmp_path) not in response.text and "本地示例产品" not in response.text
    item = response.json()
    assert set(item) == {"kind", "created_at", "size_bytes", "name"}
    assert item["kind"] == "manual"
    assert datetime.fromisoformat(item["created_at"]).tzinfo == UTC
    path = folder / item["name"]
    assert item["size_bytes"] == path.stat().st_size > 0
    schema = verify(path)
    assert client.get(URL).json() == {"items": [item], "total": 1}
    check = client.post(URL + "/verify", json={"name": item["name"]})
    assert check.json() == {"name": path.name, "schema_version": schema}
    auto = backup(tmp_path, before_upgrade=True)
    assert {i["kind"] for i in client.get(URL).json()["items"]} == {"manual", "pre-upgrade"}
    assert client.post(URL + "/verify", json={"name": auto.name}).is_success
    with workspace(tmp_path / "different") as other:
        assert other.get(URL).json() == {"items": [], "total": 0}
        assert other.post(URL + "/verify", json={"name": path.name}).status_code == 404


def test_backup_needs_explicit_local_confirmation(client, tmp_path):
    for data in [{}, {"confirmed": 1}, {"confirmed": "true"}, {**CONFIRM, "path": "outside"}]:
        assert client.post(URL, json=data).status_code == 422
    assert client.post(URL, json={"confirmed": False}).status_code == 403
    assert client.post(URL, json=CONFIRM, headers={"X-MarketFlow": ""}).status_code == 403
    assert (
        client.post(URL, json=CONFIRM, headers={"Origin": "https://example.org"}).status_code == 403
    )
    assert not (tmp_path / "backups").exists()


def test_only_known_snapshots_are_listed_newest_first_and_names_are_confined(client, tmp_path):
    folder = tmp_path / "backups"
    folder.mkdir()
    for minute in range(22):
        (folder / VALID.replace("120000", f"12{minute:02}00")).touch()
    (folder / VALID.replace("120000", "250000")).touch()
    (folder / "private.sqlite3").touch()
    (folder / VALID.replace("manual", "pre-upgrade")).mkdir()
    data = client.get(URL).json()
    assert data["total"] == 22 and len(data["items"]) == 20
    assert data["items"][0]["name"] == VALID.replace("120000", "122100")
    assert data["items"][-1]["name"] == VALID.replace("120000", "120200")
    for name in [
        "private.sqlite3",
        "../" + VALID,
        "..\\" + VALID,
        "C:\\backups\\" + VALID,
        "/backups/" + VALID,
        VALID + ":extra",
        VALID + ".",
        VALID.replace("120000", "250000"),
        VALID.replace("manual", "pre-upgrade"),
    ]:
        assert client.post(URL + "/verify", json={"name": name}).status_code == 404
    assert client.post(URL + "/verify", json={"name": VALID, "path": VALID}).status_code == 422
    assert client.post(URL + "/verify", json={"name": VALID}).status_code == 422


def test_refuses_hard_links_and_reparse_points(client, tmp_path, monkeypatch):
    folder = tmp_path / "backups"
    folder.mkdir()
    external = tmp_path / "other.sqlite3"
    external.write_bytes(b"private")
    linked = folder / VALID
    linked.hardlink_to(external)
    assert client.get(URL).json()["total"] == 0
    assert client.post(URL + "/verify", json={"name": VALID}).status_code == 404
    assert external.read_bytes() == b"private"

    # Junction creation needs OS-specific privileges. Simulate its lstat metadata.
    original = Path.lstat

    def reparse(path):
        if path == folder:
            return SimpleNamespace(
                st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT
            )
        return original(path)

    monkeypatch.setattr(Path, "lstat", reparse)
    assert client.get(URL).status_code == 409
    assert client.post(URL, json=CONFIRM).status_code == 409
    assert client.post(URL + "/verify", json={"name": VALID}).status_code == 409


def test_busy_operation_rejects_backup_and_verification_and_hides_errors(client, monkeypatch):
    started, proceed = Event(), Event()

    def blocked(_directory):
        started.set()
        assert proceed.wait(5)
        raise OSError("private-path")

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=1) as pool:
        patch.setattr(backups, "backup", blocked)
        pending = pool.submit(client.post, URL, json=CONFIRM)
        try:
            assert started.wait(5)
            assert client.post(URL, json=CONFIRM).status_code == 409
            assert client.post(URL + "/verify", json={"name": VALID}).status_code == 409
            assert client.get(URL).json()["total"] == 0
        finally:
            proceed.set()
        failed = pending.result(timeout=5)
        assert failed.status_code == 503 and "private-path" not in failed.text
    assert client.post(URL, json=CONFIRM).status_code == 201
