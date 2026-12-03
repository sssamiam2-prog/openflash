from openflash.services.public_access import get_public_base_url, scout_url, set_public_base_url


def test_set_and_clear_public_base():
    assert set_public_base_url("https://demo.trycloudflare.com/extra/") == "https://demo.trycloudflare.com"
    assert get_public_base_url() == "https://demo.trycloudflare.com"
    assert scout_url() == "https://demo.trycloudflare.com/m#scout"
    assert set_public_base_url("") == ""
    assert get_public_base_url() == ""


def test_rejects_bad_url():
    try:
        set_public_base_url("not-a-url")
        assert False, "expected ValueError"
    except ValueError:
        pass
