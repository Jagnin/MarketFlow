"""Brand defaults, saved snapshots and paid model boundaries on temporary SQLite only."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
import test_planning as planning
import test_writing as writing
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError
from test_planning import client as client
from test_writing import upstream as upstream

from app.config import ROOT

BRAND = writing.ROOT + "/brand"
OTHER = "/api/products/2/brand"
MISSING = "/api/products/999/brand"
SAVE = planning.PLAN + "/save"
DEFAULT = {"version": 0, "name": "松页笔记", "font": "sans", "palette": "pine"}
LOOK = {"name": "虚构品牌", "font": "serif", "palette": "clay"}
POINTS = ["概念", "举例", "问题"]
PAGE = planning.PAGE | {"variant": "knowledge", "points": POINTS}
PLAN = planning.SAVE | {"brand": LOOK, "pages": [planning.COVER, PAGE]}


def test_default_name_hidden_name_and_product_isolation(client, upstream):
    assert client.get(BRAND).json() == DEFAULT
    assert client.get(OTHER).json() == DEFAULT | {"name": "晴格清单"}
    assert client.get(MISSING).status_code == 404
    assert client.post(MISSING, json=DEFAULT).status_code == 404
    for name in ("长" * 17, "<书>"):
        product_id = client.post("/api/products", json={"name": name}).json()["id"]
        assert client.get(f"/api/products/{product_id}/brand").json() == DEFAULT | {"name": ""}
    custom = client.post(BRAND, json={"version": 0, **LOOK})
    assert custom.json() == {"version": 1, **LOOK}
    with writing.workspace(client.app.state.settings) as peer:
        assert peer.get(BRAND).json() == custom.json()
        hidden = peer.post(BRAND, json={"version": 1, **LOOK, "name": ""})
        assert hidden.json() == {"version": 2, **LOOK, "name": ""}
    assert client.get(BRAND).json() == hidden.json()
    assert client.get(OTHER).json() == DEFAULT | {"name": "晴格清单"}
    assert not upstream["calls"]


def test_brand_concurrent_updates_cannot_overwrite_a_peer(client):
    with ThreadPoolExecutor() as pool:
        tasks = [pool.submit(client.post, BRAND, json=DEFAULT | {"name": n}) for n in ("甲", "乙")]
        replies = [task.result() for task in tasks]
    assert sorted(r.status_code for r in replies) == [200, 409]
    assert client.get(BRAND).json() == next(r.json() for r in replies if r.is_success)
    assert client.post(BRAND, json=DEFAULT).status_code == 409


def test_plan_snapshot_is_independent_of_product_and_approval(client):
    prior = client.get(planning.ONE).json()
    stored = client.post(SAVE, json=PLAN).json()
    assert stored["brand"] == LOOK and stored["pages"] == PLAN["pages"]
    assert client.get(BRAND).json() == DEFAULT
    assert client.post(BRAND, json=DEFAULT | {"palette": "ocean"}).is_success
    assert client.get(planning.PLAN).json()["plan"] == stored
    assert client.get(planning.ONE).json() == prior
    for i, variant in enumerate(["auto", "cover", "step", "knowledge", "summary", "classic"], 1):
        updated = PAGE | {"variant": variant}
        reply = client.post(SAVE, json=PLAN | {"version": i, "pages": [updated]})
        assert reply.json()["pages"] == [updated]
    classic = client.post(SAVE, json=planning.SAVE | {"version": 7}).json()
    assert "brand" not in classic and classic["pages"] == [planning.COVER]


def test_invalid_brand_and_points_do_not_change_settings(client):
    for key, value in [
        ("font", "https://example.invalid"),
        ("palette", "magenta"),
        ("name", "字" * 17),
        ("name", "甲\n乙"),
        ("name", "看\u202e不清"),
        ("name", "待核对品牌"),
        ("url", writing.KEY),
    ]:
        bad = LOOK | {key: value}
        response = client.post(BRAND, json=DEFAULT | bad)
        assert response.status_code == 422 and writing.KEY not in response.text
        assert client.post(SAVE, json=PLAN | {"brand": bad}).status_code == 422
    for version in ("0", True, -1, None):
        assert client.post(BRAND, json=DEFAULT | {"version": version}).status_code == 422
    for change in [
        {"variant": "unknown"},
        {"points": ["一"]},
        {"points": ["一", "二", "三", "四"]},
        {"points": ["字" * 11, "二"]},
        {"points": ["   ", "二"]},
        {"points": ["一", "<二>"]},
        {"points": ["一", " 一 "]},
        {"points": ["一", "待补充"]},
        {"points": ["一", 2]},
    ]:
        assert client.post(SAVE, json=PLAN | {"pages": [PAGE | change]}).status_code == 422
    assert client.get(BRAND).json() == DEFAULT
    assert client.get(planning.PLAN).json()["plan"] is None


def test_visual_choices_never_sent_or_accepted_from_the_model(client, upstream):
    assert client.post(SAVE, json=PLAN).is_success
    assert client.post(BRAND, json=DEFAULT | LOOK).is_success
    for changes in [{"brand": LOOK}, {"points": []}, {"variant": "auto"}]:
        assert (
            client.post(planning.PLAN + "/preview", json=planning.BRIEF | changes).status_code
            == 422
        )
    assert not upstream["calls"]
    for page in [PAGE, planning.PAGE | {"variant": "summary"}, planning.PAGE | {"points": []}]:
        upstream["result"]["choices"][0]["message"]["content"] = json.dumps(
            {"pages": [planning.COVER, page]}
        )
        quote = planning.preview(client)
        response = planning.confirm(client, quote)
        assert response.status_code == 502
        outbound = json.loads(upstream["calls"][-1].content)
        assert outbound["messages"] == quote["messages"]
        assert LOOK["name"] not in str(outbound)
        assert set(json.loads(outbound["messages"][1]["content"])) == {
            "标题",
            "正文",
            "受众",
            "总张数",
            "画风",
        }
    assert client.get(planning.PLAN).json()["plan"]["pages"] == PLAN["pages"]


def test_upgrade_existing_plan_and_prevent_partial_downgrades(client):
    config = Config()
    config.set_main_option("script_location", str(ROOT / "backend/migrations").replace("%", "%%"))
    legacy = client.post(SAVE, json=planning.SAVE).json()
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0010_planning")
        command.upgrade(config, "head")
        with pytest.raises(RuntimeError, match="图文策划"):
            command.downgrade(config, "0009_gallery")
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == ScriptDirectory.from_config(config).get_current_head()
        )
        assert inspect(connection).has_table("product_brands")
    assert client.get(planning.PLAN).json()["plan"] == legacy
    assert client.post(SAVE, json=PLAN | {"version": 1}).is_success
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        with pytest.raises(RuntimeError, match="品牌"):
            command.downgrade(config, "0010_planning")
    assert client.get(planning.PLAN).json()["plan"]["brand"] == LOOK


def test_migration_respects_outer_sqlite_transaction(client):
    config = Config()
    config.set_main_option("script_location", str(ROOT / "backend/migrations").replace("%", "%%"))
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        command.downgrade(config, "0010_planning")
        assert not inspect(connection).has_table("product_brands")
        connection.rollback()
        assert inspect(connection).has_table("product_brands")
        assert (
            connection.scalar(text("SELECT version_num FROM alembic_version"))
            == ScriptDirectory.from_config(config).get_current_head()
        )
    assert client.get(BRAND).json() == DEFAULT


def test_failed_upgrade_does_not_leave_half_a_schema(client):
    config = Config()
    config.set_main_option("script_location", str(ROOT / "backend/migrations").replace("%", "%%"))
    with client.app.state.engine.connect() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "0010_planning")
        # Simulate a conflicting local column. CREATE TABLE must roll back with the failed ALTER.
        connection.exec_driver_sql("ALTER TABLE saved_plans ADD COLUMN brand JSON")
        connection.commit()
        with pytest.raises(OperationalError, match="duplicate column"):
            command.upgrade(config, "head")
        assert not inspect(connection).has_table("product_brands")
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0010_planning"
        connection.exec_driver_sql("ALTER TABLE saved_plans DROP COLUMN brand")
        connection.commit()
        command.upgrade(config, "head")
    assert client.get(BRAND).json() == DEFAULT
