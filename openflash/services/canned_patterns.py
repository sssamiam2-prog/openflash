"""Canned flash patterns for simulation preview (never live vehicle TX)."""

from __future__ import annotations

from openflash.models.lighting import FlashPattern, PatternStep

FRONT = {
    "headlight_l": 1.0,
    "headlight_r": 1.0,
    "high_beam_l": 1.0,
    "high_beam_r": 1.0,
    "drl_l": 1.0,
    "drl_r": 1.0,
    "fog_l": 1.0,
    "fog_r": 1.0,
    "park_l": 1.0,
    "park_r": 1.0,
}
REAR = {
    "brake": 1.0,
    "reverse": 1.0,
    "backup_camera": 1.0,
    "fog_rear": 1.0,
    "park_l": 0.6,
    "park_r": 0.6,
}
TURNS = {"turn_l": 1.0, "turn_r": 1.0}
ALL = {
    **FRONT,
    **REAR,
    **TURNS,
    "side_marker_l": 1.0,
    "side_marker_r": 1.0,
    "cargo": 1.0,
    "bed": 1.0,
}


def _p(
    pid: str,
    name: str,
    description: str,
    steps: list[PatternStep],
) -> FlashPattern:
    return FlashPattern(
        id=pid,
        name=name,
        description=description,
        loop=True,
        steps=steps,
        execution_mode="simulation_only",
    )


def build_canned_patterns() -> list[FlashPattern]:
    return [
        _p(
            "canned-all-front",
            "All Front",
            "All forward-facing lamps on/off",
            [
                PatternStep(duration_ms=350, channels=dict(FRONT), label="front on"),
                PatternStep(duration_ms=350, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-all-rear",
            "All Rear",
            "Brake / reverse / backup camera / rear fog pulse",
            [
                PatternStep(duration_ms=350, channels=dict(REAR), label="rear on"),
                PatternStep(duration_ms=350, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-all-strobe",
            "All (Strobe Effect)",
            "Fast full-vehicle strobe",
            [
                PatternStep(duration_ms=70, channels=dict(ALL), label="on"),
                PatternStep(duration_ms=70, channels={}, label="off"),
                PatternStep(duration_ms=70, channels=dict(ALL), label="on"),
                PatternStep(duration_ms=180, channels={}, label="gap"),
            ],
        ),
        _p(
            "canned-all-wigwag",
            "All Wigwag",
            "Left vs right alternating across the truck",
            [
                PatternStep(
                    duration_ms=140,
                    channels={
                        "headlight_l": 1,
                        "high_beam_l": 1,
                        "drl_l": 1,
                        "turn_l": 1,
                        "park_l": 1,
                        "side_marker_l": 1,
                        "brake": 0.4,
                    },
                    label="left",
                ),
                PatternStep(
                    duration_ms=140,
                    channels={
                        "headlight_r": 1,
                        "high_beam_r": 1,
                        "drl_r": 1,
                        "turn_r": 1,
                        "park_r": 1,
                        "side_marker_r": 1,
                        "reverse": 0.5,
                    },
                    label="right",
                ),
            ],
        ),
        _p(
            "canned-front-wigwag",
            "Front Wigwag",
            "Alternating headlights / high beams",
            [
                PatternStep(
                    duration_ms=120,
                    channels={"headlight_l": 1, "high_beam_l": 1, "drl_l": 1},
                    label="L",
                ),
                PatternStep(
                    duration_ms=120,
                    channels={"headlight_r": 1, "high_beam_r": 1, "drl_r": 1},
                    label="R",
                ),
            ],
        ),
        _p(
            "canned-beam-circle-left",
            "Beam Circle Left",
            "Headlights + brights chase counterclockwise (L low → L high → R high → R low)",
            [
                PatternStep(duration_ms=100, channels={"headlight_l": 1}, label="HL L"),
                PatternStep(duration_ms=100, channels={"high_beam_l": 1}, label="HB L"),
                PatternStep(duration_ms=100, channels={"high_beam_r": 1}, label="HB R"),
                PatternStep(duration_ms=100, channels={"headlight_r": 1}, label="HL R"),
            ],
        ),
        _p(
            "canned-beam-circle-right",
            "Beam Circle Right",
            "Headlights + brights chase clockwise (R low → R high → L high → L low)",
            [
                PatternStep(duration_ms=100, channels={"headlight_r": 1}, label="HL R"),
                PatternStep(duration_ms=100, channels={"high_beam_r": 1}, label="HB R"),
                PatternStep(duration_ms=100, channels={"high_beam_l": 1}, label="HB L"),
                PatternStep(duration_ms=100, channels={"headlight_l": 1}, label="HL L"),
            ],
        ),
        _p(
            "canned-beam-circle-lr",
            "Beam Circle L↔R",
            "Full circle left, then full circle right, repeating",
            [
                PatternStep(duration_ms=100, channels={"headlight_l": 1}, label="L·HL L"),
                PatternStep(duration_ms=100, channels={"high_beam_l": 1}, label="L·HB L"),
                PatternStep(duration_ms=100, channels={"high_beam_r": 1}, label="L·HB R"),
                PatternStep(duration_ms=100, channels={"headlight_r": 1}, label="L·HL R"),
                PatternStep(duration_ms=100, channels={"headlight_r": 1}, label="R·HL R"),
                PatternStep(duration_ms=100, channels={"high_beam_r": 1}, label="R·HB R"),
                PatternStep(duration_ms=100, channels={"high_beam_l": 1}, label="R·HB L"),
                PatternStep(duration_ms=100, channels={"headlight_l": 1}, label="R·HL L"),
            ],
        ),
        _p(
            "canned-front-ring-left",
            "Front Ring Left",
            "Fog + low + bright + DRL chase around the front (L→R)",
            [
                PatternStep(duration_ms=140, channels={"fog_l": 1}, label="fog L"),
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="HL L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="HB L"),
                PatternStep(duration_ms=140, channels={"drl_l": 1}, label="DRL L"),
                PatternStep(duration_ms=140, channels={"drl_r": 1}, label="DRL R"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="HB R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="HL R"),
                PatternStep(duration_ms=140, channels={"fog_r": 1}, label="fog R"),
            ],
        ),
        _p(
            "canned-front-ring-right",
            "Front Ring Right",
            "Fog + low + bright + DRL chase around the front (R→L)",
            [
                PatternStep(duration_ms=140, channels={"fog_r": 1}, label="fog R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="HL R"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="HB R"),
                PatternStep(duration_ms=140, channels={"drl_r": 1}, label="DRL R"),
                PatternStep(duration_ms=140, channels={"drl_l": 1}, label="DRL L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="HB L"),
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="HL L"),
                PatternStep(duration_ms=140, channels={"fog_l": 1}, label="fog L"),
            ],
        ),
        _p(
            "canned-front-ring-lr",
            "Front Ring L↔R",
            "Full front ring left, then full ring right, repeating",
            [
                PatternStep(duration_ms=140, channels={"fog_l": 1}, label="L·fog L"),
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="L·HL L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="L·HB L"),
                PatternStep(duration_ms=140, channels={"drl_l": 1}, label="L·DRL L"),
                PatternStep(duration_ms=140, channels={"drl_r": 1}, label="L·DRL R"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="L·HB R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="L·HL R"),
                PatternStep(duration_ms=140, channels={"fog_r": 1}, label="L·fog R"),
                PatternStep(duration_ms=140, channels={"fog_r": 1}, label="R·fog R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="R·HL R"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="R·HB R"),
                PatternStep(duration_ms=140, channels={"drl_r": 1}, label="R·DRL R"),
                PatternStep(duration_ms=140, channels={"drl_l": 1}, label="R·DRL L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="R·HB L"),
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="R·HL L"),
                PatternStep(duration_ms=140, channels={"fog_l": 1}, label="R·fog L"),
            ],
        ),
        _p(
            "canned-headlight-turn-ring",
            "Headlight + Turn Ring",
            "Low beam → turn → high beam around the front (turn sits between low & bright)",
            [
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="HL L"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="turn L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="HB L"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="HB R"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="turn R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="HL R"),
            ],
        ),
        _p(
            "canned-headlight-turn-fog-ring",
            "Headlight + Turn + Fog/DRL Ring",
            "Same as Headlight + Turn Ring, with fog and DRL in the chase",
            [
                PatternStep(duration_ms=140, channels={"fog_l": 1}, label="fog L"),
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="HL L"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="turn L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="HB L"),
                PatternStep(duration_ms=140, channels={"drl_l": 1}, label="DRL L"),
                PatternStep(duration_ms=140, channels={"drl_r": 1}, label="DRL R"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="HB R"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="turn R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="HL R"),
                PatternStep(duration_ms=140, channels={"fog_r": 1}, label="fog R"),
            ],
        ),
        _p(
            "canned-headlight-turn-full-ring",
            "Headlight + Turn Full Ring",
            "Front headlight/turn ring, then rear lamps continue the circle",
            [
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="F HL L"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="F turn L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="F HB L"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="F HB R"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="F turn R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="F HL R"),
                PatternStep(duration_ms=140, channels={"park_r": 1}, label="R park R"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="R turn R"),
                PatternStep(duration_ms=140, channels={"reverse": 1}, label="R reverse"),
                PatternStep(duration_ms=140, channels={"backup_camera": 1}, label="R camera"),
                PatternStep(duration_ms=140, channels={"brake": 1}, label="R brake"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="R turn L"),
                PatternStep(duration_ms=140, channels={"park_l": 1}, label="R park L"),
            ],
        ),
        _p(
            "canned-headlight-turn-fog-full-ring",
            "Headlight + Turn + Fog/DRL Full Ring",
            "Front fog/HL/turn/HB/DRL ring, then rear lamps continue the circle",
            [
                PatternStep(duration_ms=140, channels={"fog_l": 1}, label="F fog L"),
                PatternStep(duration_ms=140, channels={"headlight_l": 1}, label="F HL L"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="F turn L"),
                PatternStep(duration_ms=140, channels={"high_beam_l": 1}, label="F HB L"),
                PatternStep(duration_ms=140, channels={"drl_l": 1}, label="F DRL L"),
                PatternStep(duration_ms=140, channels={"drl_r": 1}, label="F DRL R"),
                PatternStep(duration_ms=140, channels={"high_beam_r": 1}, label="F HB R"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="F turn R"),
                PatternStep(duration_ms=140, channels={"headlight_r": 1}, label="F HL R"),
                PatternStep(duration_ms=140, channels={"fog_r": 1}, label="F fog R"),
                PatternStep(duration_ms=140, channels={"park_r": 1}, label="R park R"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="R turn R"),
                PatternStep(duration_ms=140, channels={"reverse": 1}, label="R reverse"),
                PatternStep(duration_ms=140, channels={"backup_camera": 1}, label="R camera"),
                PatternStep(duration_ms=140, channels={"brake": 1}, label="R brake"),
                PatternStep(duration_ms=140, channels={"fog_rear": 1}, label="R fog"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="R turn L"),
                PatternStep(duration_ms=140, channels={"park_l": 1}, label="R park L"),
            ],
        ),
        _p(
            "canned-rear-ring-left",
            "Rear Ring Left",
            "Rear lamps chase around the tail (L→R via center)",
            [
                PatternStep(duration_ms=140, channels={"park_l": 1}, label="park L"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="turn L"),
                PatternStep(duration_ms=140, channels={"brake": 1}, label="brake"),
                PatternStep(duration_ms=140, channels={"backup_camera": 1}, label="camera"),
                PatternStep(duration_ms=140, channels={"reverse": 1}, label="reverse"),
                PatternStep(duration_ms=140, channels={"fog_rear": 1}, label="fog rear"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="turn R"),
                PatternStep(duration_ms=140, channels={"park_r": 1}, label="park R"),
            ],
        ),
        _p(
            "canned-rear-ring-right",
            "Rear Ring Right",
            "Rear lamps chase around the tail (R→L via center)",
            [
                PatternStep(duration_ms=140, channels={"park_r": 1}, label="park R"),
                PatternStep(duration_ms=140, channels={"turn_r": 1}, label="turn R"),
                PatternStep(duration_ms=140, channels={"fog_rear": 1}, label="fog rear"),
                PatternStep(duration_ms=140, channels={"reverse": 1}, label="reverse"),
                PatternStep(duration_ms=140, channels={"backup_camera": 1}, label="camera"),
                PatternStep(duration_ms=140, channels={"brake": 1}, label="brake"),
                PatternStep(duration_ms=140, channels={"turn_l": 1}, label="turn L"),
                PatternStep(duration_ms=140, channels={"park_l": 1}, label="park L"),
            ],
        ),
        _p(
            "canned-rear-wigwag",
            "Rear Wigwag",
            "Alternating brake emphasis (sim)",
            [
                PatternStep(
                    duration_ms=130,
                    channels={"brake": 1, "fog_rear": 1, "park_l": 1},
                    label="L bias",
                ),
                PatternStep(
                    duration_ms=130,
                    channels={"reverse": 1, "backup_camera": 1, "park_r": 1},
                    label="R bias",
                ),
            ],
        ),
        _p(
            "canned-hazards",
            "Hazards",
            "Four-way flashers (both turn signals)",
            [
                PatternStep(duration_ms=400, channels=dict(TURNS), label="on"),
                PatternStep(duration_ms=400, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-left-turn",
            "Left Turn",
            "Left turn signal",
            [
                PatternStep(duration_ms=350, channels={"turn_l": 1, "side_marker_l": 0.8}, label="on"),
                PatternStep(duration_ms=350, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-right-turn",
            "Right Turn",
            "Right turn signal",
            [
                PatternStep(duration_ms=350, channels={"turn_r": 1, "side_marker_r": 0.8}, label="on"),
                PatternStep(duration_ms=350, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-cruise",
            "Cruise / DRL",
            "Steady DRL + parks (no flash)",
            [
                PatternStep(
                    duration_ms=1000,
                    channels={"drl_l": 1, "drl_r": 1, "park_l": 0.5, "park_r": 0.5},
                    label="steady",
                ),
            ],
        ),
        _p(
            "canned-brake-tap",
            "Brake Tap",
            "Brake lamp pulse",
            [
                PatternStep(duration_ms=220, channels={"brake": 1}, label="on"),
                PatternStep(duration_ms=220, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-reverse-strobe",
            "Reverse Strobe",
            "Reverse lamps + backup camera light strobe",
            [
                PatternStep(
                    duration_ms=90,
                    channels={"reverse": 1, "backup_camera": 1},
                    label="on",
                ),
                PatternStep(duration_ms=90, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-backup-camera",
            "Backup Camera Light",
            "Tailgate camera illumination (often with reverse)",
            [
                PatternStep(
                    duration_ms=400,
                    channels={"backup_camera": 1, "reverse": 0.35},
                    label="on",
                ),
                PatternStep(duration_ms=200, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-fog-sweep",
            "Fog Sweep",
            "Front fog then rear fog",
            [
                PatternStep(duration_ms=250, channels={"fog_l": 1, "fog_r": 1}, label="front fog"),
                PatternStep(duration_ms=100, channels={}, label="off"),
                PatternStep(duration_ms=250, channels={"fog_rear": 1}, label="rear fog"),
                PatternStep(duration_ms=100, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-quad-strobe",
            "Quad Corner Strobe",
            "Corners fire in sequence",
            [
                PatternStep(duration_ms=90, channels={"headlight_l": 1, "turn_l": 1}, label="FL"),
                PatternStep(duration_ms=90, channels={"headlight_r": 1, "turn_r": 1}, label="FR"),
                PatternStep(duration_ms=90, channels={"brake": 1, "park_r": 1}, label="RR"),
                PatternStep(duration_ms=90, channels={"reverse": 1, "park_l": 1}, label="RL"),
            ],
        ),
        _p(
            "canned-bed-cargo",
            "Bed / Cargo",
            "Bed and cargo lamp flash",
            [
                PatternStep(duration_ms=300, channels={"bed": 1, "cargo": 1}, label="on"),
                PatternStep(duration_ms=300, channels={}, label="off"),
            ],
        ),
        _p(
            "canned-pursuit",
            "Pursuit Chase (Sim)",
            "Aggressive multi-phase demo — simulation only",
            [
                PatternStep(duration_ms=60, channels={"headlight_l": 1, "high_beam_l": 1, "turn_l": 1}, label="L1"),
                PatternStep(duration_ms=60, channels={"headlight_r": 1, "high_beam_r": 1, "turn_r": 1}, label="R1"),
                PatternStep(duration_ms=60, channels={"brake": 1, "fog_rear": 1}, label="rear"),
                PatternStep(duration_ms=60, channels=dict(ALL), label="all"),
                PatternStep(duration_ms=120, channels={}, label="gap"),
            ],
        ),
    ]
