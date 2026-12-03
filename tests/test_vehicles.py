from openflash.api.deps import init_state
from openflash.services.vehicles import VehicleCatalogService


def test_vehicle_catalog_lists_ford_and_toyotas():
    catalog = VehicleCatalogService()
    ids = {v["id"] for v in catalog.list_vehicles()}
    assert "ford_f150_2019" in ids
    assert "toyota_camry_2023_2028" in ids
    assert "toyota_rav4_2023_2028" in ids
    assert "mazda_cx5_2017_2025" in ids
    assert "ford_expedition_2023_2027" in ids
    assert "ford_explorer_interceptor" in ids
    assert "ford_taurus_police" in ids


def test_vehicle_catalog_active_switch(tmp_path, monkeypatch):
    catalog = VehicleCatalogService()
    monkeypatch.setattr(catalog, "_active_path", tmp_path / "active_vehicle.json")
    profile = catalog.set_active("toyota_rav4_2023_2028")
    assert profile["id"] == "toyota_rav4_2023_2028"
    assert catalog.active_id() == "toyota_rav4_2023_2028"
    assert "front" in profile["images"]
    assert "front" in profile["light_map"]


def test_vehicles_in_app_state():
    st = init_state()
    listed = st.vehicles.list_vehicles()
    assert len(listed) >= 6
    active = st.vehicles.get()
    assert active["light_map"]["front"]


def test_save_light_layout_roundtrip(tmp_path, monkeypatch):
    catalog = VehicleCatalogService()
    # Work on a temp copy so we don't mutate real profiles in CI unexpectedly
    src = catalog.root / "ford_f150_2019" / "profile.json"
    dest_dir = tmp_path / "ford_f150_2019"
    dest_dir.mkdir()
    dest = dest_dir / "profile.json"
    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(catalog, "root", tmp_path)
    monkeypatch.setattr(catalog, "_active_path", tmp_path / "active_vehicle.json")

    before = catalog.get("ford_f150_2019")
    side_before = before["light_map"]["side"]
    updated = catalog.save_light_layout(
        "ford_f150_2019",
        light_map={
            "front": {
                "headlight_l": {"x": 70.5, "y": 48.25, "s": 11, "c": "#fff4c2", "shape": "burst"}
            },
            "side": {},
            "rear": {},
        },
        extras={"front": [], "side": [], "rear": []},
    )
    assert updated["light_map"]["front"]["headlight_l"]["x"] == 70.5
    assert updated["light_map"]["front"]["headlight_l"]["y"] == 48.25
    # Empty side/rear payloads must not wipe existing calibrated views
    assert updated["light_map"]["side"] == side_before
    assert (tmp_path / "ford_f150_2019" / "profile.json.bak").exists()
