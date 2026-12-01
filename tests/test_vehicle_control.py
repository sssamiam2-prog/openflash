import pytest

from openflash.models.vehicle_control import CanFrameSpec, ChannelFrameMap, LightingCanMap, VehicleArmRequest
from openflash.services.lighting import LightingService
from openflash.services.vehicle_control import VehicleControlService


class _FakeAdapter:
    adapter_type = "fake"
    connected = True

    def __init__(self):
        self.tx = []
        self._vehicle_tx_allowed = False

    def set_vehicle_tx_allowed(self, allowed: bool) -> None:
        self._vehicle_tx_allowed = allowed

    def transmit(self, can_id, data, *, vehicle_session=False, extended=False, bench_isolated=False):
        assert self._vehicle_tx_allowed and vehicle_session
        self.tx.append((can_id, data))


def test_arm_requires_acks(tmp_path, monkeypatch):
    from openflash import config as cfg

    monkeypatch.setattr(cfg.settings, "config_dir", tmp_path)
    lights = LightingService()
    vc = VehicleControlService(lighting=lights)
    with pytest.raises(PermissionError):
        vc.arm(VehicleArmRequest(acknowledge_risk=True, acknowledge_legal=False))


def test_arm_requires_configured_map(tmp_path, monkeypatch):
    from openflash import config as cfg

    monkeypatch.setattr(cfg.settings, "config_dir", tmp_path)
    (tmp_path / "f150_2019_lighting_map.json").write_text(
        LightingCanMap(vehicle="test").model_dump_json(), encoding="utf-8"
    )
    lights = LightingService()
    vc = VehicleControlService(lighting=lights)
    vc.bind_adapter(_FakeAdapter())
    with pytest.raises(RuntimeError):
        vc.arm(VehicleArmRequest(acknowledge_risk=True, acknowledge_legal=True, enable_lighting_tx=True))


def test_arm_and_tx_with_map(tmp_path, monkeypatch):
    from openflash import config as cfg

    monkeypatch.setattr(cfg.settings, "config_dir", tmp_path)
    lighting_map = LightingCanMap(
        vehicle="test",
        channels={
            "brake": ChannelFrameMap(
                on=[CanFrameSpec(can_id="0x100", data_hex="01")],
                off=[CanFrameSpec(can_id="0x100", data_hex="00")],
            )
        },
    )
    (tmp_path / "f150_2019_lighting_map.json").write_text(lighting_map.model_dump_json(), encoding="utf-8")
    lights = LightingService()
    vc = VehicleControlService(lighting=lights)
    fake = _FakeAdapter()
    vc.bind_adapter(fake)
    arm = vc.arm(VehicleArmRequest(acknowledge_risk=True, acknowledge_legal=True, enable_lighting_tx=True))
    assert arm.armed is True
    lights.set_manual("brake", 1.0)
    vc._sync_tx_to_preview()
    assert fake.tx
    vc.disarm()
    assert vc.status()["arm"]["armed"] is False
