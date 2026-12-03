from openflash.models.discovery import DiscoveryMarkRequest, DiscoveryStartRequest
from openflash.services.light_discovery import LightDiscoveryService


class _FakeMap:
    class uds:
        bcm_request_id = "726"
        bcm_response_id = "72E"


class _FakeVehicle:
    vehicles = None
    _adapter = None
    _last_probe = {
        "hits": [
            {"did_hex": "D0A8", "supported": True},
            {"did_hex": "D0A9", "supported": True},
        ]
    }

    def get_map(self):
        return _FakeMap()

    def status(self):
        return {"arm": {"armed": False, "lighting_tx_enabled": False}}

    def assign_uds_did(self, channel, did_hex, *, enable=True):
        class _M:
            def model_dump(self, mode="json"):
                return {"channel": channel, "did_hex": did_hex, "enabled": enable}

        return _M()


def test_queue_from_discovered():
    lab = LightDiscoveryService(_FakeVehicle())
    q = lab._build_queue(
        DiscoveryStartRequest(
            acknowledge_risk=True,
            acknowledge_legal=True,
            source="discovered",
            limit=10,
        )
    )
    assert q == [0xD0A8, 0xD0A9]


def test_start_requires_acks():
    lab = LightDiscoveryService(_FakeVehicle())
    try:
        lab.start(DiscoveryStartRequest(mode="return_control", source="discovered"))
        assert False, "expected PermissionError"
    except PermissionError:
        pass


def test_status_idle():
    st = LightDiscoveryService(_FakeVehicle()).status()
    assert st.active is False
    assert "Idle" in st.message
