"""The desktop install must stay separate from a developer's local workspace."""

from app import config


def test_desktop_home_ignores_developer_credentials_and_workspace(monkeypatch, tmp_path):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    profile = tmp_path / "用户 数据"
    profile.mkdir()
    monkeypatch.setattr(config, "ROOT", checkout)
    monkeypatch.setenv("MARKETFLOW_DESKTOP_HOME", str(profile))
    monkeypatch.setenv("MARKETFLOW_DATA_DIR", str(tmp_path / "other-workspace"))
    monkeypatch.setenv("MARKETFLOW_GENERATOR", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "not-a-real-key")
    (checkout / ".env").write_text("MARKETFLOW_DEMO=false", encoding="utf-8")
    settings = config.Settings.load()
    assert settings.data_dir == profile / "var"
    assert settings.demo and not settings.deepseek_key
    assert settings.target().id == "mock"
    (profile / ".env").write_text(
        "MARKETFLOW_DEMO=false\nMARKETFLOW_DATA_DIR=../../other\nMARKETFLOW_DAILY_BUDGET=3.20",
        encoding="utf-8-sig",
    )
    updated = config.Settings.load()
    assert not updated.demo and updated.daily_budget == 3_200_000
    assert updated.data_dir == settings.data_dir
    assert not updated.data_dir.exists()
