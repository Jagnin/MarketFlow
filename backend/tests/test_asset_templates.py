"""Editable defaults and previously approved work are independent of named templates."""

from concurrent.futures import ThreadPoolExecutor

import pytest
import test_brand as brand
import test_covers as sample
import test_planning as planning
from alembic import command
from sqlalchemy import inspect

from app.schema import migration_config

URL = sample.BASE + "/assets/templates"
OTHER = "/api/products/2/assets/templates"
NEW = {"title": "松页 Campus", "brand": brand.LOOK}
CONFIRM = {"confirmed": True}
APPLY = CONFIRM | {"version": 0}


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as workspace:
        yield workspace


def test_templates_copy_to_defaults_protecting_past_plans_and_approvals(client, tmp_path):
    assert client.get(URL).json() == {"defaults": brand.DEFAULT, "templates": []}
    assert client.post(sample.BASE + "/drafts/template", json=sample.CHOICE).is_success
    old = brand.PLAN | {"brand": brand.LOOK | {"palette": "ocean"}}
    saved = client.post(brand.SAVE, json=old)
    assert saved.is_success
    sample.approve(client)
    original = client.get(planning.ONE).json()
    assert original["card"]["status"] == "approved"

    created = client.post(URL, json=NEW)
    assert created.status_code == 201
    assert created.json() == {"defaults": brand.DEFAULT, "templates": [NEW | {"id": 1}]}
    defaults = {"version": 1, **brand.LOOK}
    applied = client.post(URL + "/1/apply", json=APPLY)
    assert applied.json()["defaults"] == client.get(brand.BRAND).json() == defaults
    removed = client.post(URL + "/1/delete", json=CONFIRM)
    assert removed.json() == {"defaults": defaults, "templates": []}
    with sample.local(tmp_path) as peer:
        assert peer.get(URL).json() == removed.json()
        assert peer.get(planning.PLAN).json()["plan"] == saved.json()
        assert peer.get(planning.ONE).json() == original


def test_product_scope_title_normalization_and_strict_confirmation(client):
    assert client.get("/api/products/999/assets/templates").status_code == 404
    for change in [
        {"title": " "},
        {"title": "<模板>"},
        {"title": "长" * 41},
        {"brand": brand.LOOK | {"font": "remote"}},
        {"brand": brand.LOOK | {"palette": "orange"}},
        {"brand": brand.LOOK | {"name": "待补充"}},
        {"brand": brand.DEFAULT},
        {"unexpected": "never-echo-me"},
    ]:
        response = client.post(URL, json=NEW | change)
        assert response.status_code == 422 and "never-echo-me" not in response.text
    assert client.post(URL, json=NEW).is_success
    assert client.post(URL, json=NEW | {"title": " 松页 ＣＡＭＰＵＳ "}).status_code == 409
    assert client.post(OTHER, json=NEW).is_success
    assert len(client.get(OTHER).json()["templates"]) == 1
    for action, payload in [("apply", APPLY), ("delete", CONFIRM)]:
        assert client.post(OTHER + "/1/" + action, json=payload).status_code == 404
        for value in [False, 1, "true", None]:
            invalid = payload | {"confirmed": value}
            assert client.post(URL + "/1/" + action, json=invalid).status_code == 422
    assert client.get(brand.BRAND).json() == brand.DEFAULT
    assert len(client.get(URL).json()["templates"]) == 1


def test_old_confirmations_cannot_retarget_recreated_templates_or_overwrite_defaults(client):
    assert client.post(URL, json=NEW).is_success
    assert client.post(URL + "/1/delete", json=CONFIRM).is_success
    replacement = client.post(URL, json=NEW).json()["templates"][0]
    assert replacement["id"] != 1
    assert client.post(URL + "/1/delete", json=CONFIRM).status_code == 404
    assert client.post(URL + "/1/apply", json=APPLY).status_code == 404
    choice = client.post(brand.BRAND, json=brand.DEFAULT | {"name": "另一份设置"}).json()
    path = f"{URL}/{replacement['id']}/apply"
    assert client.post(path, json=APPLY).status_code == 409
    assert client.get(brand.BRAND).json() == choice
    with ThreadPoolExecutor() as pool:
        attempts = [pool.submit(client.post, path, json=APPLY | {"version": 1}) for _ in range(2)]
        assert sorted(f.result().status_code for f in attempts) == [200, 409]
    assert client.get(brand.BRAND).json() == brand.LOOK | {"version": 2}


def test_downgrade_protects_saved_templates(client):
    assert client.post(URL, json=NEW).is_success
    config = migration_config()
    with client.app.state.engine.connect() as conn:
        config.attributes["connection"] = conn
        with pytest.raises(RuntimeError, match="品牌模板"):
            command.downgrade(config, "0014_assets")
        assert inspect(conn).has_table("brand_templates")
    assert client.post(URL + "/1/delete", json=CONFIRM).is_success
    with client.app.state.engine.connect() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0014_assets")
        assert not inspect(conn).has_table("brand_templates")
        command.upgrade(config, "head")
        assert inspect(conn).has_table("brand_templates")
