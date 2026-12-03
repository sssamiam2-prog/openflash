from openflash.services.capabilities import capability_banner, normalize_capabilities
from openflash.services.vehicles import VehicleCatalogService


def test_ford_f150_is_partial_obd_ready():
    catalog = VehicleCatalogService()
    profile = catalog.get("ford_f150_2019")
    caps = profile["capabilities"]
    assert caps["obd_lighting_tx"] is True
    assert "turn_l" in caps["supported_channels"]
    banner = profile["capability_banner"]
    assert banner["obd_lighting_tx"] is True
    assert banner["summary"]


def test_toyota_and_mazda_are_preview_only():
    catalog = VehicleCatalogService()
    for vid in ("toyota_camry_2023_2028", "toyota_rav4_2023_2028", "mazda_cx5_2017_2025"):
        profile = catalog.get(vid)
        caps = profile["capabilities"]
        assert caps["obd_lighting_tx"] is False
        assert caps["status"] in {"preview_only", "research", "unsupported"}
        assert caps["limitations"]
        banner = capability_banner(profile)
        assert banner["obd_lighting_tx"] is False
        assert caps["summary"]
        if vid.startswith("toyota_"):
            assert caps.get("mapping_playbook") == "toyota_main_body"


def test_ford_police_have_upfitter_playbook():
    catalog = VehicleCatalogService()
    for vid in ("ford_explorer_interceptor", "ford_taurus_police"):
        caps = catalog.get(vid)["capabilities"]
        assert caps["obd_lighting_tx"] is False
        assert caps.get("mapping_playbook") == "ford_police_upfitter"


def test_normalize_fills_unsupported_channels():
    caps = normalize_capabilities(
        {
            "channels": ["turn_l", "fog_l"],
            "capabilities": {
                "obd_lighting_tx": True,
                "status": "partial",
                "supported_channels": ["turn_l"],
            },
        }
    )
    assert caps["unsupported_channels"] == ["fog_l"]
