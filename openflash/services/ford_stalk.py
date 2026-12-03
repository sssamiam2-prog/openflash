"""2019 F-150 HS-CAN steering stalk lighting frames (0x083 / Steering_Data_FD1).

Verified on-truck for turns; high / flash-to-pass from commaai opendbc
(ford_lincoln_base_pt.dbc) bit layout matching the same captured base payload.
"""

from __future__ import annotations

from dataclasses import dataclass

# Captured idle stalk payload (turns off, hi-flash null) on the user's 2019 F-150.
STALK_CAN_ID = 0x083
STALK_BASE = bytes.fromhex("00E0800000020000")

# DBC Motorola: TurnLghtSwtch_D_Stat @ byte0 bits 5|2, HeadLghtHiFlash_D_Stat @ bits 7|2
TURN_OFF = 0
TURN_LEFT = 1
TURN_RIGHT = 2
HI_NULL = 0
HI_FLASH_TO_PASS = 1
HI_HIGH = 2

STALK_CHANNELS = frozenset(
    {
        "turn_l",
        "turn_r",
        "high_beam_l",
        "high_beam_r",
    }
)


@dataclass(frozen=True)
class StalkState:
    turn: int = TURN_OFF  # 0 off, 1 left, 2 right
    hi_flash: int = HI_NULL  # 0 null, 1 FTP, 2 high


def compose_stalk_frame(
    *,
    turn: int = TURN_OFF,
    hi_flash: int = HI_NULL,
    base: bytes = STALK_BASE,
) -> bytes:
    """Build an 8-byte 0x083 payload from stalk signal enums."""
    if len(base) < 8:
        base = (base + bytes(8))[:8]
    turn = int(turn) & 0x3
    hi_flash = int(hi_flash) & 0x3
    b0 = base[0] & 0x0F  # clear turn + hi-flash nibbles in high nibble area
    # bits7-6 = hi_flash, bits5-4 = turn  → high nibble = (hi<<2)|turn then <<4
    b0 |= ((hi_flash << 2) | turn) << 4
    return bytes([b0, *base[1:8]])


def stalk_state_from_lights(lights: dict[str, float], *, on_threshold: float = 0.15) -> StalkState:
    """Merge lighting preview channels into one stalk command."""
    left = float(lights.get("turn_l", 0.0) or 0.0) > on_threshold
    right = float(lights.get("turn_r", 0.0) or 0.0) > on_threshold
    high = (
        float(lights.get("high_beam_l", 0.0) or 0.0) > on_threshold
        or float(lights.get("high_beam_r", 0.0) or 0.0) > on_threshold
    )
    if left and right:
        # Hazard-style: alternate isn't possible on one stalk enum — prefer left;
        # patterns should alternate channels instead of both-on.
        turn = TURN_LEFT
    elif left:
        turn = TURN_LEFT
    elif right:
        turn = TURN_RIGHT
    else:
        turn = TURN_OFF
    return StalkState(turn=turn, hi_flash=HI_HIGH if high else HI_NULL)


def frame_for_lights(lights: dict[str, float], *, base: bytes = STALK_BASE) -> bytes:
    st = stalk_state_from_lights(lights)
    return compose_stalk_frame(turn=st.turn, hi_flash=st.hi_flash, base=base)
