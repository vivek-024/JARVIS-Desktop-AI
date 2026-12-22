import os

import pytest
from fastapi.testclient import TestClient

from jarvis.config import Settings
from jarvis.server import create_app


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    for k in os.environ.copy():
        if k.startswith("JARVIS_"):
            monkeypatch.delenv(k)
    cfg = Settings(_env_file=None, data_dir=tmp_path / "state")
    cfg.prepare()
    return cfg


@pytest.fixture
def headers(cfg):
    return {"Authorization": "Bearer " + cfg.token()}


@pytest.fixture
def client(cfg, headers):
    with TestClient(create_app(cfg), base_url=cfg.base_url, headers=headers) as client:
        yield client
