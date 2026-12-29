"""Project settings and the legacy products API in disposable local workspaces."""

from concurrent.futures import ThreadPoolExecutor

import pytest
import test_calendar as calendar
import test_covers as sample
import test_publishing as desk
from alembic import command
from sqlalchemy import inspect
from test_event_log import events, trace
from test_library import BASE, product, workspace
from test_library import client as client

from app.schema import migration_config

FIRST = BASE + "/1/profile"
SECOND = BASE + "/2/profile"
DEFAULTS = {
    "scene": "自定义项目",
    "goal": "",
    "audience": "",
    "tone": "",
    "language": "中文",
    "channels": [],
    "preference": "",
}
PREFERENCES = {
    "scene": "社团与组织",
    "goal": "招募新成员",
    "audience": "在校大学生",
    "tone": "清楚亲切",
    "language": "中英双语",
    "channels": ["微信公众号", "小红书", "X"],
    "preference": "先写报名时间。\n注明活动地点。",
}


def read_json(response):
    assert response.status_code == 200, response.text
    trace(response)
    return response.json()


def test_legacy_create_list_and_default_reads_do_not_create_preferences(client):
    item = {"id": 1, "name": "校园", "demo": False}
    created = client.post(BASE, json={"name": " 校园 "})
    assert created.status_code == 201 and created.json() == item
    default = DEFAULTS | {"name": item["name"], "revision": 0}
    assert read_json(client.get(FIRST)) == default
    assert read_json(client.put(FIRST, json=default)) == default
    with client.app.state.engine.connect() as db:
        assert db.exec_driver_sql("SELECT count(*) FROM project_profiles").scalar_one() == 0
    saved = read_json(client.put(FIRST, json=default | PREFERENCES))
    assert saved == default | PREFERENCES | {"revision": 1}
    assert read_json(client.put(FIRST, json=saved)) == saved
    assert client.get(BASE).json() == [item]


def test_legacy_name_outside_current_input_rules_can_still_be_read_and_corrected(client):
    legacy = "校园\u200b旧名"
    with client.app.state.engine.begin() as db:
        db.exec_driver_sql(
            "INSERT INTO products (name, name_key, demo) VALUES (?, ?, 0)", (legacy, legacy)
        )
    old = read_json(client.get(FIRST))
    assert old == dict(DEFAULTS, name=legacy, revision=0)
    assert client.put(FIRST, json=old).status_code == 422
    fixed = read_json(client.put(FIRST, json=old | {"name": "校园新名"}))
    assert fixed == dict(DEFAULTS, name="校园新名", revision=1)


def test_explicit_creation_normalizes_text_and_preserves_channel_order(tmp_path):
    name = "校园通讯"
    raw = PREFERENCES | {
        "audience": " 在校大学生 ",
        "preference": "  先写报名时间。\r\n注明活动地点。  ",
    }
    with workspace(tmp_path) as c:
        response = c.post(BASE, json={"name": name, "profile": raw})
        assert response.status_code == 201
        assert response.json() == {"id": 1, "name": name, "demo": False}
        saved = read_json(c.get(FIRST))
        assert saved == dict(PREFERENCES, name=name, revision=1)
        channels = ["X", "小红书", "微信公众号"]
        reordered = read_json(c.put(FIRST, json=saved | {"channels": channels}))
        assert reordered == saved | {"revision": 2, "channels": channels}
        assert c.post(BASE, json={"name": "另一个", "profile": DEFAULTS}).status_code == 201
        assert read_json(c.get(SECOND)) == dict(DEFAULTS, name="另一个", revision=1)
    with workspace(tmp_path) as fresh:
        assert read_json(fresh.get(FIRST)) == reordered
        assert fresh.get(BASE).json() == [
            response.json(),
            {"id": 2, "name": "另一个", "demo": False},
        ]


def test_scenes_languages_and_inclusive_limits(client):
    product(client)
    allowed = [
        "软件与互联网产品",
        "个人自媒体",
        "电商与商品推广",
        "本地生活与实体门店",
        "教育与知识分享",
        "企业品牌",
        "社团与组织",
        "自定义项目",
    ]
    settings = {
        "name": "名" * 60,
        "goal": "目" * 120,
        "tone": "风" * 60,
        "audience": "校" * 60,
        "language": "英文",
        "channels": ["B站", "通用", "抖音", "小红书", "X", "微信公众号"],
        "preference": "说明 API Key 的用途。".ljust(400, "文"),
    }
    for rev, scene in enumerate(allowed):
        requested = settings | {"scene": scene, "revision": rev}
        assert read_json(client.put(FIRST, json=requested)) == requested | {"revision": rev + 1}


def test_duplicate_names_and_failed_renames_leave_every_setting_intact(client):
    product(client, "Flow 123")
    product(client, "校园")
    duplicate = " ＦＬＯＷ １２３ "
    assert client.post(BASE, json={"name": duplicate, "profile": PREFERENCES}).status_code == 409
    before = read_json(client.get(SECOND))
    collision = before | PREFERENCES | {"name": duplicate}
    assert client.put(SECOND, json=collision).status_code == 409
    assert read_json(client.get(SECOND)) == before
    assert read_json(client.get(FIRST)) == dict(DEFAULTS, name="Flow 123", revision=0)
    renamed = read_json(client.put(SECOND, json=before | {"name": " 读书会 "}))
    assert renamed == before | {"name": "读书会", "revision": 1}
    assert client.post(BASE, json={"name": "读书会"}).status_code == 409
    assert client.post(BASE, json={"name": "校园"}).status_code == 201
    assert [row["name"] for row in client.get(BASE).json()] == ["Flow 123", "读书会", "校园"]


def test_profile_isolation_missing_projects_and_local_access_checks(client):
    product(client, "甲")
    product(client, "乙")
    original = read_json(client.get(FIRST))
    other = read_json(client.get(SECOND))
    first = read_json(client.put(FIRST, json=original | PREFERENCES))
    assert read_json(client.get(SECOND)) == other
    unknown = BASE + "/900/profile"
    assert client.get(unknown).status_code == 404
    assert client.put(unknown, json=other).status_code == 404
    assert client.get(FIRST, headers={"origin": "https://example.invalid"}).status_code == 403
    for headers in ({"X-MarketFlow": "0"}, {"Sec-Fetch-Site": "cross-site"}):
        assert client.put(SECOND, headers=headers, json=other | PREFERENCES).status_code == 403
    assert read_json(client.get(SECOND)) == other
    assert client.put(SECOND, json=other | {"product_id": 1}).status_code == 422
    saved = read_json(client.put(SECOND, json=other | {"goal": "举办比赛"}))
    assert saved == other | {"goal": "举办比赛", "revision": 1}
    assert read_json(client.get(FIRST)) == first


def test_create_rejects_incomplete_or_invalid_settings(client):
    for bad in [
        None,
        {},
        PREFERENCES | {"revision": 0},
        PREFERENCES | {"channels": ["X", "X"]},
        PREFERENCES | {"audience": "读者\n作者"},
        PREFERENCES | {"preference": "读" * 401},
    ]:
        assert client.post(BASE, json={"name": "读书会", "profile": bad}).status_code == 422
    assert client.get(BASE).json() == []
    valid = client.post(BASE, json={"name": "读书会", "profile": PREFERENCES})
    assert valid.status_code == 201
    assert read_json(client.get(FIRST)) == dict(PREFERENCES, name="读书会", revision=1)


def test_database_failure_after_product_insert_rolls_back_the_whole_create(client):
    with client.app.state.engine.begin() as db:
        db.exec_driver_sql(
            "CREATE TRIGGER fail_profile BEFORE INSERT ON project_profiles "
            "BEGIN SELECT RAISE(ABORT, 'fixture-only'); END"
        )
    response = client.post(BASE, json={"name": "读书会", "profile": PREFERENCES})
    assert response.status_code == 409 and "fixture-only" not in response.text
    assert client.get(BASE).json() == []


def test_oversized_create_and_update_are_rejected_before_storage(client):
    product(client)
    before = read_json(client.get(FIRST))
    large = PREFERENCES | {"preference": "大" * 16385}
    assert client.post(BASE, json={"name": "读书会", "profile": large}).status_code == 413
    assert client.put(FIRST, json=before | large).status_code == 413
    assert len(client.get(BASE).json()) == 1
    assert read_json(client.get(FIRST)) == before


def test_update_requires_a_complete_strict_profile_without_control_characters(client):
    product(client)
    before = read_json(client.get(FIRST))
    valid = before | PREFERENCES
    for key in valid:
        incomplete = valid.copy()
        del incomplete[key]
        assert client.put(FIRST, json=incomplete).status_code == 422, key
    invalid = {
        "revision": [-1, True, "0", 2**63, None],
        "name": [" ", "名" * 61, "测试\u2028项目"],
        "scene": ["未列出的场景"],
        "goal": ["目" * 121, "上\n下", 123],
        "audience": ["人" * 61, "甲\x00乙"],
        "tone": ["风" * 61, "严肃\u200b认真"],
        "preference": ["文" * 401, "甲\r乙", "甲\t乙"],
        "language": ["简体中文", 1],
        "channels": ["小红书", ["X", "X"], ["未知渠道"], [None]],
        "profile": [PREFERENCES],
    }
    for field, values in invalid.items():
        for value in values:
            assert client.put(FIRST, json=valid | {field: value}).status_code == 422, field
    assert read_json(client.get(FIRST)) == before


def test_credentials_rejected_without_echoing_profile_in_responses_or_logs(client):
    marker = "fixture-private-value"
    product(client)
    before = read_json(client.get(FIRST))
    for field, prefix in [
        ("name", "密钥："),
        ("goal", "api_key="),
        ("tone", "sk-"),
        ("audience", "Bearer "),
        ("preference", "第一行\nCookie: "),
        ("preference", "github_pat_"),
    ]:
        request = before | PREFERENCES | {field: prefix + marker}
        response = client.put(FIRST, json=request)
        assert response.status_code == 422
        [item] = events(client, source="projects", q=trace(response))["items"]
        assert item["code"] == "validation_failed"
        for private in (marker, PREFERENCES["goal"], PREFERENCES["audience"]):
            assert private not in response.text + str(item)
        settings = {key: request[key] for key in PREFERENCES}
        create = client.post(BASE, json={"name": request["name"] + "二", "profile": settings})
        assert create.status_code == 422 and marker not in create.text
    assert len(client.get(BASE).json()) == 1
    assert read_json(client.get(FIRST)) == before


def test_concurrent_first_saves_keep_one_complete_profile_and_reject_stale_revision(
    client, tmp_path
):
    product(client, "原名")
    initial = read_json(client.get(FIRST))
    proposed = [
        initial | {"name": "甲项目", "tone": "平实"},
        initial | {"name": "乙项目", "tone": "亲切"},
    ]
    with workspace(tmp_path) as peer, ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [
            pool.submit(c.put, FIRST, json=req)
            for c, req in zip((client, peer), proposed, strict=True)
        ]
        results = [task.result() for task in tasks]
        assert sorted(r.status_code for r in results) == [200, 409]
        i = next(i for i, response in enumerate(results) if response.is_success)
        winner = proposed[i] | {"revision": 1}
        assert read_json(results[i]) == read_json(peer.get(FIRST)) == winner
        assert client.get(BASE).json()[0]["name"] == winner["name"]
        restored = read_json(client.put(FIRST, json=initial | {"revision": 1}))
        assert restored == initial | {"revision": 2}
        assert peer.put(FIRST, json=initial | PREFERENCES).status_code == 409
        assert read_json(client.get(FIRST)) == restored


def related_data(c):
    paths = (
        sample.BASE + "/documents",
        sample.BASE + "/documents/3/versions/2",
        sample.ONE,
        desk.PATH,
    )
    data = {path: read_json(c.get(path)) for path in paths}
    schedule = read_json(c.get(calendar.PATH))
    data[calendar.PATH] = {key: schedule[key] for key in ("drafts", "plans", "records")}
    return data


def test_upgrade_and_rename_preserve_legacy_data_and_prevent_loss_on_downgrade(tmp_path):
    config = migration_config()
    with workspace(tmp_path, demo=True) as old:
        assert old.post(sample.BASE + "/drafts/template", json=sample.CHOICE).status_code == 201
        desk.add_account(old)
        assert old.post(calendar.PATH, json=calendar.LINKED).status_code == 201
        desk.start(old)
        before = related_data(old)
        assert before[sample.ONE]["card"]["status"] == "approved"
        assert before[calendar.PATH]["plans"][0]["record_id"] == 1
        with old.app.state.engine.connect() as db:
            config.attributes["connection"] = db
            command.downgrade(config, "0017_calendar")
            assert "project_profiles" not in inspect(db).get_table_names()
    with workspace(tmp_path, demo=True) as upgraded:
        assert read_json(upgraded.get(FIRST)) == dict(DEFAULTS, name="松页笔记", revision=0)
        assert related_data(upgraded) == before
        new = dict(PREFERENCES, name="松页校园", revision=0)
        assert read_json(upgraded.put(FIRST, json=new)) == new | {"revision": 1}
        assert upgraded.get(BASE).json()[0] == {"id": 1, "name": new["name"], "demo": True}
        assert related_data(upgraded) == before
        with upgraded.app.state.engine.connect() as db:
            config.attributes["connection"] = db
            with pytest.raises(RuntimeError, match="项目配置"):
                command.downgrade(config, "0017_calendar")
    with workspace(tmp_path, demo=True) as fresh:
        assert len(fresh.get(BASE).json()) == 2
        assert read_json(fresh.get(FIRST)) == new | {"revision": 1}
        assert related_data(fresh) == before
