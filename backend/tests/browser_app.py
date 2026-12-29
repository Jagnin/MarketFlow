"""Playwright-only factory. Do not load the operator's .env or reload paid settings."""

from pathlib import Path
from tempfile import TemporaryDirectory

from app.config import Settings
from app.main import create_app


def create_workspace():
    workspace = TemporaryDirectory(prefix="marketflow-e2e-")
    app = create_app(Settings(Path(workspace.name)))
    # Keep the directory alive while the ASGI server owns the app.
    app.state.test_workspace = workspace
    return app
