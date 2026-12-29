"""Exercise prompt slots in temporary product libraries, without contacting a provider."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
import test_covers as sample
from alembic import command
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.prompts.models import PromptSlot, PromptVersion
from app.prompts.service import Active, current
from app.schema import migration_config

URL = sample.BASE + "/prompts"
OTHER = "/api/products/2/prompts"
WRITING = {"scope": "writing", "channel": None}
PLAN = {"scope": "planning", "channel": None}
RED = {"scope": "platform", "channel": "小红书"}
NEW = WRITING | {"revision": 0, "name": "课堂", "content": "先介绍使用场景。\n再描述限制。"}


@pytest.fixture
def client(tmp_path):
    with sample.local(tmp_path) as workspace:
        yield workspace


def test_all_slots_exist_without_inserting_defaults(client):
    slots = client.get(URL).json()
    assert [(s["scope"], s["channel"]) for s in slots] == [
        ("writing", None),
        ("platform", "通用"),
        ("platform", "小红书"),
        ("platform", "抖音"),
        ("platform", "B站"),
        ("platform", "微信公众号"),
        ("platform", "X"),
        ("planning", None),
    ]
    assert all(s["active"] == s["revision"] == 0 and not s["versions"] for s in slots)
    assert client.put(URL, json=WRITING | {"revision": 0, "number": 0}).json() == slots[0]
    assert client.get("/api/products/404/prompts").status_code == 404
    assert client.post("/api/products/404/prompts", json=NEW).status_code == 404
    with Session(client.app.state.engine) as db:
        db.execute(text("BEGIN IMMEDIATE"))
        assert current(db, 1, "writing") == Active(0, 0, "")
        assert current(db, 1, "platform", "通用") == Active(0, 0, "")
        assert not db.scalar(select(PromptSlot))


def test_append_switch_reset_and_reactivate_preserve_original_history(client, tmp_path):
    response = client.post(URL, json=NEW)
    assert response.status_code == 201
    (first,) = response.json()["versions"]
    assert first["name"] == NEW["name"] and first["content"] == NEW["content"]
    assert first["number"] == 1
    assert datetime.fromisoformat(first["created_at"]).utcoffset() == timedelta(hours=8)
    second = client.post(URL, json=NEW | {"revision": 1, "content": " 换行\r\n说明 "}).json()
    assert second["revision"] == second["active"] == 2
    assert second["versions"][0]["content"] == "换行\n说明"
    assert second["versions"][1] == first
    for revision, number in [(2, 1), (3, 0), (4, 1)]:
        switch = WRITING | {"revision": revision, "number": number}
        result = client.put(URL, json=switch)
        assert result.json() == second | {"active": number, "revision": revision + 1}
        assert client.put(URL, json=switch).status_code == 409
        with Session(client.app.state.engine) as db:
            assert current(db, 1, "writing") == Active(
                number, revision + 1, NEW["content"] if number else ""
            )
    # A restored number and an old confirmation are not interchangeable.
    assert client.post(URL, json=NEW | {"revision": 1}).status_code == 409
    assert client.put(URL, json=WRITING | {"revision": 5, "number": 1}).json()["revision"] == 5
    latest = client.post(URL, json=NEW | {"revision": 5}).json()
    assert latest["revision"] == 6 and latest["active"] == 3
    assert [v["number"] for v in latest["versions"]] == [3, 2, 1]
    with sample.local(tmp_path) as peer:
        assert peer.get(URL).json()[0] == latest


def test_platform_product_and_scope_do_not_share_instructions(client):
    assert client.post(URL, json=NEW | RED).status_code == 201
    for address in [WRITING, PLAN, RED | {"channel": "通用"}]:
        assert client.put(URL, json=address | {"revision": 0, "number": 1}).status_code == 404
    assert client.put(OTHER, json=RED | {"revision": 0, "number": 1}).status_code == 404
    assert client.post(OTHER, json=NEW | RED | {"content": "另一产品"}).status_code == 201
    assert client.post(URL, json=NEW | PLAN | {"content": "策划分镜"}).status_code == 201
    assert "另一产品" not in client.get(URL).text and "策划分镜" not in client.get(OTHER).text
    with Session(client.app.state.engine) as db:
        assert current(db, 1, "writing") == Active(0, 0, "")
        assert current(db, 1, "platform", "小红书") == Active(1, 1, NEW["content"])
        assert current(db, 2, "platform", "小红书") == Active(1, 1, "另一产品")
        assert current(db, 1, "platform", "通用") == Active(0, 0, "")
        assert current(db, 1, "planning") == Active(1, 1, "策划分镜")


def test_validation_rejects_controls_credentials_and_invalid_addresses_without_echo(client):
    marker = "private-fixture-only"
    invalid = [
        {"scope": "unknown"},
        {"channel": "小红书"},
        {"scope": "platform"},
        {"scope": "platform", "channel": "未知平台"},
        {"revision": False},
        {"revision": "0"},
        {"revision": -1},
        {"revision": 2**63},
        {"active": 1},
        {"name": " "},
        {"name": "一行\n两行"},
        {"name": "换行\u2028字符"},
        {"name": "长" * 41},
        {"content": "长" * 601},
        {"content": "\n "},
        {"content": "非法\x00字符"},
        {"content": "不可见\u200b字符"},
        {"content": "sk-" + marker},
        {"content": "Bearer " + marker},
        {"name": "github_pat_" + marker},
        {"content": "API_KEY=" + marker},
        {"content": "密码：" + marker},
        {"content": "Cookie: " + marker},
    ]
    for patch in invalid:
        response = client.post(URL, json=NEW | patch)
        assert response.status_code == 422 and marker not in response.text
    for number in [-1, False, 2**63, "1", None]:
        body = WRITING | {"revision": 0, "number": number}
        assert client.put(URL, json=body).status_code == 422
    with Session(client.app.state.engine) as db:
        assert not db.scalar(select(PromptVersion))
    boundary = NEW | {"name": "名" * 40, "content": "说明 API Key 的用途。".ljust(600, "文")}
    assert client.post(URL, json=boundary).status_code == 201


def test_concurrent_appends_and_switches_cannot_overwrite_each_other(client):
    with ThreadPoolExecutor(max_workers=2) as pool:
        saves = [pool.submit(client.post, URL, json=NEW | {"name": n}) for n in ("甲", "乙")]
        assert sorted(f.result().status_code for f in saves) == [201, 409]
        change = pool.submit(client.post, URL, json=NEW | {"revision": 1})
        reset = pool.submit(client.put, URL, json=WRITING | {"revision": 1, "number": 0})
        assert sorted([change.result().status_code, reset.result().status_code]) in (
            [200, 409],
            [201, 409],
        )
    final = client.get(URL).json()[0]
    assert final["revision"] == 2
    assert final["active"] == (2 if len(final["versions"]) == 2 else 0)


def test_migration_keeps_existing_drafts_and_guards_inactive_history(client):
    assert client.post(sample.BASE + "/drafts/template", json=sample.CHOICE).is_success
    original = client.get(sample.ONE).json()
    config = migration_config()
    with client.app.state.engine.connect() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0015_templates")
        assert "prompt_versions" not in {c["name"] for c in inspect(conn).get_columns("draft_runs")}
    with client.app.state.engine.connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
        assert conn.scalar(text("SELECT prompt_versions FROM draft_runs WHERE id=1")) is None
    assert client.get(sample.ONE).json() == original
    assert client.post(URL, json=NEW).status_code == 201
    assert client.put(URL, json=WRITING | {"revision": 1, "number": 0}).is_success
    with client.app.state.engine.connect() as conn:
        config.attributes["connection"] = conn
        with pytest.raises(RuntimeError, match="提示词"):
            command.downgrade(config, "0015_templates")
    assert client.get(URL).json()[0]["versions"][0]["content"] == NEW["content"]
