import time

from openflash.services.horn import HornService


def test_horn_canned_and_preview():
    horn = HornService()
    patterns = horn.list_patterns()
    names = {p["name"] for p in patterns}
    assert "Siren Wail" in names
    assert "Siren Yelp" in names
    assert "Single Honk" in names
    assert horn.preview().live_vehicle_linked is False

    preview = horn.play("horn-siren-hilo")
    assert preview.playing is True
    time.sleep(0.25)
    mid = horn.preview()
    assert mid.frequency_hz > 0 or mid.level >= 0
    horn.stop()
    assert horn.preview().playing is False
    assert horn.preview().level == 0.0


def test_manual_honk_sim_only():
    horn = HornService()
    p = horn.manual_honk(duration_ms=120)
    assert p.live_vehicle_linked is False
    time.sleep(0.2)
    horn.stop()
