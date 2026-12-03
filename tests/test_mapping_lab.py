from openflash.services.mapping_lab import MappingLabService


def test_playbooks_exist_for_toyota_and_police():
    lab = MappingLabService()
    ids = {p["id"] for p in lab.list_playbooks()}
    assert "toyota_main_body" in ids
    assert "ford_police_upfitter" in ids


def test_toyota_playbook_has_phases_and_candidates():
    book = MappingLabService().get("toyota_main_body")
    assert book["status"] == "no_public_tx_map"
    assert any(p["id"] == "active_test_capture" for p in book["phases"])
    assert book["candidate_frames"]["can_id"] == "614"


def test_police_playbook_rejects_obd_for_warn():
    book = MappingLabService().get("ford_police_upfitter")
    assert book["status"] == "obd_not_primary_path"
    scope = book["openflash_scope"]
    assert any("red/blue" in x.lower() or "warn" in x.lower() for x in scope["will_not_claim"])


def test_vehicle_playbook_lookup_and_candidates():
    lab = MappingLabService()
    camry = lab.for_vehicle("toyota_camry_2023_2028")
    assert len(camry) == 1
    cand = lab.experimental_candidates("toyota_rav4_2023_2028")
    assert cand is not None
    assert cand["status"] == "unverified_candidates"
