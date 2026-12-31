"""Upgrade a real pre-campaign calendar, exercise a backup, refuse a lossy downgrade."""

import pytest
from alembic import command
from test_calendar import PATH as CALENDAR
from test_campaigns import BRIEF, EXPENSE, FIRST, LINK, PATH, PLAN, create, desk, latest
from test_library import workspace

from app import db
from app.backup import backup, restore, verify
from app.schema import migration_config


def test_campaign_upgrade_preserves_calendar_and_recovery(tmp_path):
    source = tmp_path / "before"
    engine = db.connect(source)
    config = migration_config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0021_briefings")
        conn.exec_driver_sql("INSERT INTO products(name,name_key,demo) VALUES ('甲','甲',0)")
        conn.exec_driver_sql(
            "INSERT INTO calendar_plans(product_id,version,planned_at,note,topic,channel,kind) "
            "VALUES(1,1,?,?,?,?,?)",
            (
                PLAN["planned_at"],
                PLAN["note"],
                PLAN["target"]["topic"],
                PLAN["target"]["channel"],
                PLAN["target"]["kind"],
            ),
        )
    engine.dispose()
    with workspace(source) as c:
        (prior,) = (source / "backups").iterdir()
        assert verify(prior) == "0021_briefings"
        original = desk(c.get(PATH))
        assert not original["campaigns"] and original["plans"][0]["note"] == PLAN["note"]
        create(c)
        assert latest(c.post(FIRST + "/link", json=LINK))["progress"]["items"][0]["plan_id"] == 1
        after = latest(c.post(FIRST + "/expenses", json=EXPENSE | {"version": 2}))
        assert after["spent_fen"] == EXPENSE["amount_fen"]
    safe = backup(source)
    assert verify(safe) == "0022_campaigns"
    copy = tmp_path / "after"
    restore(safe, copy)
    with workspace(copy) as c:
        assert latest(c.get(PATH)) == after
        (plan,) = c.get(CALENDAR).json()["plans"]
        assert plan == original["plans"][0] | {"campaign_name": BRIEF["name"]}
        with c.app.state.engine.connect() as conn:
            config.attributes["connection"] = conn
            with pytest.raises(RuntimeError, match="停止回退"):
                command.downgrade(config, "0021_briefings")
        assert latest(c.get(PATH)) == after
        result = desk(c.post(FIRST + "/unlink", json=LINK | {"version": 3, "confirmed": True}))
        assert result["plans"] == original["plans"]
        assert c.get(CALENDAR).json()["plans"] == original["plans"]
