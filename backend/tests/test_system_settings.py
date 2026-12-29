"""Workspace settings tests use disposable data and never read the operator's configuration."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from alembic import command
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_writing import DRAFTS, KEY, OTHER, workspace
from test_writing import upstream as upstream

from app import __version__, config
from app.art import engine
from app.backup import restore
from app.config import DATABASE_NAME, ROOT, Settings
from app.schema import migration_config
from app.system.models import WorkspaceSettings

URL = "/api/settings"
DIAGNOSTICS = URL + "/diagnostics"


def update(client, **changes):
    previous = client.get(URL).json()
    response = client.post(
        URL, json={"version": previous["version"], "preferences": previous["effective"] | changes}
    )
    assert response.status_code == 200, response.text
    return response.json()


def reset(client):
    response = client.post(
        URL, json={"version": client.get(URL).json()["version"], "preferences": None}
    )
    assert response.status_code == 200
    return response.json()


def test_settings_shared_persisted_and_restored_without_secrets(tmp_path, monkeypatch, upstream):
    settings = Settings(tmp_path / "one", deepseek_key=KEY, local_art=True)
    monkeypatch.setattr(engine, "installed", lambda: True)
    with workspace(settings) as client:
        response = client.get(URL)
        assert response.headers["cache-control"] == "no-store"
        first = response.json()
        assert not first["customized"] and first["installed"]
        assert first["defaults"] == first["effective"]
        assert first["effective"]["generator"] == "deepseek"
        assert KEY not in response.text and str(tmp_path) not in response.text
        saved = update(
            client, daily_limit=250000, monthly_limit=1500000, generator="mock", local_art=False
        )
        assert saved["customized"] and saved["version"] != first["version"]
        assert saved["defaults"] == first["defaults"]
        for path in (DRAFTS, OTHER):
            desk = client.get(path).json()
            assert not desk["enabled"]
            assert desk["budget"]["daily_limit"] == 250000
            assert desk["budget"]["monthly_limit"] == 1500000
        with Session(client.app.state.engine) as db:
            persisted = db.scalar(select(WorkspaceSettings.preferences))
            assert persisted == saved["effective"]
        backup = client.post(URL + "/backups", json={"confirmed": True}).json()
    with workspace(settings) as client:
        assert client.get(URL).json() == saved
        default = reset(client)
        assert default["effective"] == first["defaults"] and not default["customized"]
        assert default["version"] != first["version"]
    source = settings.data_dir / "backups" / backup["name"]
    assert KEY.encode() not in source.read_bytes()
    destination = tmp_path / "restored"
    restore(source, destination)
    with workspace(Settings(destination, deepseek_key=KEY, local_art=True)) as client:
        assert client.get(URL).json() == saved
    assert upstream["calls"] == []


def test_empty_workspace_and_invalid_input_do_not_grant_capabilities(tmp_path, upstream):
    with workspace(Settings(tmp_path, demo=False)) as client:
        assert client.get("/api/products").json() == []
        initial = client.get(URL).json()
        valid = {"version": initial["version"], "preferences": initial["effective"]}
        for patch, status in (
            ({"daily_limit": -10000}, 422),
            ({"daily_limit": 1000001}, 422),
            ({"monthly_limit": 21000000}, 422),
            ({"daily_limit": 11001}, 422),
            ({"daily_limit": True}, 422),
            ({"local_art": "false"}, 422),
            ({"generator": "other"}, 422),
            ({"api_key": KEY}, 422),
            ({"generator": "deepseek"}, 403),
            ({"local_art": True}, 403),
        ):
            response = client.post(URL, json=valid | {"preferences": initial["effective"] | patch})
            assert response.status_code == status, patch
            assert KEY not in response.text
        assert client.post(URL, json=valid | {"credentials": KEY}).status_code == 422
        assert client.post(URL, json=valid | {"credentials": "x" * 5000}).status_code == 413
        assert (
            client.post(URL, json=valid, headers={"Origin": "https://invalid.example"}).status_code
            == 403
        )
        assert client.get(URL).json() == initial
        assert not upstream["calls"]


def test_concurrent_edit_and_reset_do_not_overwrite_newer_settings(tmp_path):
    with workspace(Settings(tmp_path)) as client:
        initial = client.get(URL).json()
        gate = Barrier(2)

        def write(amount):
            gate.wait(timeout=5)
            return client.post(
                URL,
                json={
                    "version": initial["version"],
                    "preferences": initial["effective"] | {"daily_limit": amount},
                },
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(write, [200000, 300000]))
        assert sorted(r.status_code for r in responses) == [200, 409]
        [winner] = [r.json() for r in responses if r.status_code == 200]
        assert (
            client.post(URL, json={"version": initial["version"], "preferences": None}).status_code
            == 409
        )
        assert client.get(URL).json() == winner


def test_host_reload_clamps_saved_limits_and_rejects_stale_edits(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for name in list(config.os.environ):
        if name.startswith("MARKETFLOW_") or name == "DEEPSEEK_API_KEY":
            monkeypatch.delenv(name)
    monkeypatch.setattr(engine, "installed", lambda: False)
    path = tmp_path / ".env"
    path.write_text(f"MARKETFLOW_GENERATOR=deepseek\nDEEPSEEK_API_KEY={KEY}\n")
    with workspace(None) as client:
        before = path.read_bytes()
        saved = update(client, daily_limit=800000)
        assert path.read_bytes() == before
        path.write_text("MARKETFLOW_DAILY_BUDGET=0.05\nMARKETFLOW_LOCAL_ART=off\n")
        current = client.get(URL).json()
        assert current["effective"]["generator"] == "mock"
        assert not current["effective"]["local_art"]
        assert current["effective"]["daily_limit"] == 50000
        assert client.get(DRAFTS).json()["budget"]["daily_limit"] == 50000
        assert (
            client.post(URL, json={"version": saved["version"], "preferences": None}).status_code
            == 409
        )
        path.write_text("MARKETFLOW_MONTHLY_BUDGET=bad")
        assert client.get(URL).status_code == 503
        assert client.get(DIAGNOSTICS).is_success
        path.write_text("MARKETFLOW_DATA_DIR=var/other")
        assert client.get(URL).status_code == 409


def test_diagnostics_checks_schema_without_returning_private_paths(tmp_path, upstream):
    with workspace(Settings(tmp_path, deepseek_key=KEY)) as client:
        result = client.get(DIAGNOSTICS)
        assert result.headers["cache-control"] == "no-store"
        payload = result.json()
        package = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
        assert payload["app_version"] == __version__ == package["version"]
        assert payload["schema_version"] == client.app.state.schema_version
        assert payload["active_jobs"] == 0 and payload["free_bytes"] > 0
        assert payload["database_bytes"] == (tmp_path / DATABASE_NAME).stat().st_size
        assert payload["sqlite_version"] and payload["python_version"] and payload["checked_at"]
        assert KEY not in result.text and tmp_path.name not in result.text
        with client.app.state.engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE workspace_settings")
        failure = client.get(DIAGNOSTICS)
        assert failure.status_code == 503
        assert "workspace_settings" not in failure.text and tmp_path.name not in failure.text
        assert not upstream["calls"]


def test_downgrade_requires_explicit_reset(tmp_path):
    with workspace(Settings(tmp_path)) as client:
        saved = update(client, daily_limit=0)
        cfg = migration_config()
        with client.app.state.engine.connect() as conn:
            cfg.attributes["connection"] = conn
            with pytest.raises(RuntimeError, match="自定义系统设置"):
                command.downgrade(cfg, "0012_jobs")
        assert client.get(URL).json() == saved
        reset(client)
        with client.app.state.engine.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0012_jobs")
            command.upgrade(cfg, "head")
        assert not client.get(URL).json()["customized"]
