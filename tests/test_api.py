import pytest
from httpx import ASGITransport, AsyncClient

from openflash.api.deps import init_state
from openflash.app import create_app
from openflash.config import ensure_directories
from openflash.database import db
from openflash.logging_config import setup_logging


@pytest.fixture
async def client(tmp_path, monkeypatch):
    # Isolate DB / data dirs
    from openflash import config as cfg

    monkeypatch.setattr(cfg.settings, "db_path", tmp_path / "test.db")
    monkeypatch.setattr(cfg.settings, "recordings_dir", tmp_path / "recordings")
    monkeypatch.setattr(cfg.settings, "exports_dir", tmp_path / "exports")
    monkeypatch.setattr(cfg.settings, "profiles_dir", tmp_path / "profiles")
    monkeypatch.setattr(cfg.settings, "data_dir", tmp_path)
    cfg.settings.recordings_dir.mkdir(parents=True, exist_ok=True)
    cfg.settings.exports_dir.mkdir(parents=True, exist_ok=True)
    cfg.settings.profiles_dir.mkdir(parents=True, exist_ok=True)

    setup_logging()
    ensure_directories()
    await db.init()
    init_state()

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health_and_ports(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["app"] == "OpenFlash"

    r = await client.get("/api/ports")
    assert r.status_code == 200
    assert "ports" in r.json()


@pytest.mark.asyncio
async def test_mock_connect_monitor_record(client):
    r = await client.post(
        "/api/connection/connect",
        json={
            "adapter": "mock",
            "use_simulation": True,
            "read_only": True,
            "can_bus": "HS-CAN",
            "baud_rate": 38400,
        },
    )
    assert r.status_code == 200
    assert r.json()["read_only"] is True

    r = await client.post("/api/connection/monitor/start")
    assert r.status_code == 200

    r = await client.post("/api/recordings/start", json={"name": "pytest_rec", "bus": "SIMULATED"})
    assert r.status_code == 200
    assert r.json()["active"] is True

    import asyncio

    await asyncio.sleep(0.3)

    r = await client.post("/api/recordings/stop")
    assert r.status_code == 200
    assert r.json()["message_count"] >= 0

    r = await client.get("/api/monitor/messages?limit=20")
    assert r.status_code == 200

    r = await client.post("/api/connection/disconnect")
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_rejects_non_readonly_intent(client):
    # API forces read_only True even if client lies — should still succeed as RO
    r = await client.post(
        "/api/connection/connect",
        json={"adapter": "mock", "read_only": False, "use_simulation": True},
    )
    assert r.status_code == 200
    assert r.json()["read_only"] is True
