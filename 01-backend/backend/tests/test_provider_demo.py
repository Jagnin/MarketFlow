"""Exercise the real HTTP adapter on loopback, with no hosted accounts or model weights."""

import test_planning as planning
import test_writing as writing
from fastapi.testclient import TestClient
from provider_demo import MODEL, create_workspace
from test_system_settings import URL, update


def test_disposable_provider_demo():
    app = create_workspace()
    with TestClient(app, base_url="http://127.0.0.1:8000", headers={"X-MarketFlow": "1"}) as client:
        folder = app.state.settings.data_dir
        snapshot = client.get(URL).json()
        assert snapshot["effective"]["generator"] == "mock"
        assert {p["id"] for p in snapshot["providers"] if p["configured"]} == {"mock", "local"}
        probe = client.post(
            URL + "/providers/local/check",
            json={
                "version": snapshot["version"],
                "confirmed": True,
            },
        )
        assert probe.json() == {"model": MODEL}
        update(client, generator="local")
        quote = writing.preview(client)
        assert quote["provider"]["destination"].startswith("http://127.0.0.1:")
        assert quote["estimate_micro"] == 0
        draft = writing.confirm(client, quote).json()
        assert "模拟" in draft["body"] and writing.CHOICE["topic"] not in draft["body"]
        plan = planning.confirm(client, planning.preview(client, count=4)).json()
        assert len(plan["pages"]) == 4 and all("模拟" in page["heading"] for page in plan["pages"])
        assert plan["model"] == draft["model"] == "local:" + MODEL
        assert client.get(URL).json()["budget"]["month"] == 0
        assert client.get(planning.PLAN).json()["plan"] is None
    assert not folder.exists()
