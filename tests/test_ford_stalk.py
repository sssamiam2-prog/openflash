from openflash.services.ford_stalk import (
    HI_HIGH,
    TURN_LEFT,
    TURN_RIGHT,
    compose_stalk_frame,
    stalk_state_from_lights,
)


def test_compose_matches_captured_turns():
    base = bytes.fromhex("00E0800000020000")
    left = compose_stalk_frame(turn=TURN_LEFT, hi_flash=0, base=base)
    right = compose_stalk_frame(turn=TURN_RIGHT, hi_flash=0, base=base)
    high = compose_stalk_frame(turn=0, hi_flash=HI_HIGH, base=base)
    assert left.hex().upper() == "10E0800000020000"
    assert right.hex().upper() == "20E0800000020000"
    assert high.hex().upper() == "80E0800000020000"


def test_stalk_state_merge():
    st = stalk_state_from_lights({"turn_l": 1.0, "high_beam_l": 1.0})
    assert st.turn == TURN_LEFT
    assert st.hi_flash == HI_HIGH
    off = stalk_state_from_lights({"turn_l": 0.0})
    assert off.turn == 0 and off.hi_flash == 0
