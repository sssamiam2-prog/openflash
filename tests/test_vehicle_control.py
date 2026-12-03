import pytest

from openflash.models.vehicle_control import (
    CanFrameSpec,
    ChannelFrameMap,
    LightingCanMap,
    StalkMapConfig,
    VehicleArmRequest,
)
from openflash.services.lighting import LightingService
from openflash.services.vehicle_control import VehicleControlService


class _FakeAdapter:
    adapter_type = "fake"
    connected = True

    def __init__(self):
        self.tx = []
        self._vehicle_tx_allowed = False
        self.bus = None

    def set_vehicle_tx_allowed(self, allowed: bool) -> None:
        self._vehicle_tx_allowed = allowed

    def set_bus(self, bus) -> None:
        self.bus = bus

    def transmit(self, can_id, data, *, vehicle_session=False, extended=False, bench_isolated=False):
        assert self._vehicle_tx_allowed and vehicle_session
        self.tx.append((can_id, bytes(data)))

    def diagnostic_exchange(self, request_id, response_id, payload, *, timeout_s=1.0, vehicle_session=False):
        assert self._vehicle_tx_allowed and vehicle_session
        # Positive extended-session / IOControl stubs
        uds = payload[1 : 1 + (payload[0] & 0x0F)]
        if uds[:1] == b"\x10":
            return bytes([0x02, 0x50, 0x03, 0, 0, 0, 0, 0])
        if uds[:1] == b"\x2F":
            return bytes([0x03, 0x6F, uds[1], uds[2], 0, 0, 0, 0])
        if uds[:1] == b"\x3E":
            return bytes([0x02, 0x7E, 0x00, 0, 0, 0, 0, 0])
        return None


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
        LightingCanMap(vehicle="test", stalk=StalkMapConfig(enabled=False, channels=[])).model_dump_json(),
        encoding="utf-8",
    )
    lights = LightingService()
    vc = VehicleControlService(lighting=lights)
    vc.bind_adapter(_FakeAdapter())
    with pytest.raises(RuntimeError):
        vc.arm(VehicleArmRequest(acknowledge_risk=True, acknowledge_legal=True, enable_lighting_tx=True))


def test_arm_and_tx_stalk(tmp_path, monkeypatch):
    from openflash import config as cfg

    monkeypatch.setattr(cfg.settings, "config_dir", tmp_path)
    lighting_map = LightingCanMap(
        vehicle="test",
        preferred_bus="HS-CAN",
        stalk=StalkMapConfig(enabled=True, channels=["turn_l", "turn_r", "high_beam_l", "high_beam_r"]),
        channels={
            "turn_l": ChannelFrameMap(method="stalk"),
            "turn_r": ChannelFrameMap(method="stalk"),
            "high_beam_l": ChannelFrameMap(method="stalk"),
            "brake": ChannelFrameMap(
                method="raw",
                on=[CanFrameSpec(can_id="0x100", data_hex="01")],
                off=[CanFrameSpec(can_id="0x100", data_hex="00")],
            ),
        },
    )
    (tmp_path / "f150_2019_lighting_map.json").write_text(lighting_map.model_dump_json(), encoding="utf-8")
    lights = LightingService()
    vc = VehicleControlService(lighting=lights)
    fake = _FakeAdapter()
    vc.bind_adapter(fake)
    arm = vc.arm(VehicleArmRequest(acknowledge_risk=True, acknowledge_legal=True, enable_lighting_tx=True))
    assert arm.armed is True
    lights.set_manual("turn_l", 1.0)
    vc._sync_tx_to_preview()
    assert fake.tx
    assert fake.tx[-1][0] == 0x083
    assert fake.tx[-1][1][0] == 0x10
    lights.set_manual("high_beam_l", 1.0)
    vc._sync_tx_to_preview()
    assert fake.tx[-1][1][0] == 0x90  # turn left + high
    vc.disarm()
    assert vc.status()["arm"]["armed"] is False


def test_arm_and_tx_with_map(tmp_path, monkeypatch):
    from openflash import config as cfg

    monkeypatch.setattr(cfg.settings, "config_dir", tmp_path)
    lighting_map = LightingCanMap(
        vehicle="test",
        stalk=StalkMapConfig(enabled=False, channels=[]),
        channels={
            "brake": ChannelFrameMap(
                method="raw",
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
