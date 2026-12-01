from openflash.api.deps import init_state
from openflash.models.vehicle_control import LightingCanMap


def test_host_info_has_phone_urls_and_checklist():
    from fastapi.testclient import TestClient
    from openflash.app import create_app

    with TestClient(create_app()) as client:
        res = client.get("/api/host")
        assert res.status_code == 200
        data = res.json()
        assert "checklist" in data
        assert "next_steps" in data
        assert isinstance(data["phone_urls"], list)


def test_assign_channel_frame_roundtrip(tmp_path, monkeypatch):
    st = init_state()
    map_path = tmp_path / "map.json"
    monkeypatch.setattr(st.vehicle, "_map_path", map_path)
    st.vehicle._lighting_map = LightingCanMap(
        vehicle="test",
        channels={
            "turn_l": {"on": [], "off": []},
            "brake": {"on": [], "off": []},
        },
    )
    updated = st.vehicle.assign_channel_frame(
        channel="turn_l",
        state="on",
        can_id="0x3B3",
        data_hex="01 02 03 00 00 00 00 00",
    )
    assert updated.channels["turn_l"].on
    assert updated.channels["turn_l"].on[0].can_id == "0x3B3"
    assert map_path.exists()
    status = st.vehicle.status()
    assert "turn_l" in status["map"]["configured_channels"]
    assert status["map"]["ready_for_tx"] is True
