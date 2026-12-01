import time

from openflash.hardware.mock import MockAdapter
from openflash.services.monitor import MonitorService
from openflash.services.lighting import LightingService
from openflash.models.lighting import FlashPattern, PatternStep


def test_mock_monitor_emits():
    mon = MonitorService(buffer_size=100)
    adapter = MockAdapter(rate_hz=80)
    adapter.on_message(mon.ingest)
    info = adapter.connect()
    assert info.firmware
    ok, _ = adapter.verify_monitor_safe()
    assert ok
    adapter.start_monitor()
    time.sleep(0.25)
    adapter.stop_monitor()
    adapter.disconnect()
    assert mon.total_messages > 0
    snap = mon.snapshot(limit=10)
    assert snap
    assert "can_id_hex" in snap[0]


def test_lighting_isolation_and_pattern():
    lights = LightingService()
    patterns = lights.list_patterns()
    assert patterns
    names = {p["name"] for p in patterns}
    assert "All Front" in names
    assert "All Wigwag" in names
    assert "Backup Camera Light" in names
    assert "backup_camera" in lights.preview().lights
    pid = next(p["id"] for p in patterns if p["id"] == "canned-backup-camera")
    preview = lights.play(pid)
    assert preview.live_vehicle_linked is False
    time.sleep(0.25)
    lights.stop()
    custom = FlashPattern(
        name="UnitTest",
        steps=[PatternStep(duration_ms=50, channels={"brake": 1.0, "backup_camera": 1.0})],
    )
    saved = lights.upsert_pattern(custom)
    assert saved.execution_mode == "simulation_only"
