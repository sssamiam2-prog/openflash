"""Canned horn / siren patterns — audio simulation only."""

from __future__ import annotations

from openflash.models.horn import HornPattern, HornStep


def _p(pid: str, name: str, description: str, steps: list[HornStep], loop: bool = True) -> HornPattern:
    return HornPattern(
        id=pid,
        name=name,
        description=description,
        loop=loop,
        steps=steps,
        execution_mode="simulation_only",
    )


def build_canned_horn_patterns() -> list[HornPattern]:
    return [
        _p(
            "horn-single",
            "Single Honk",
            "One short horn blast",
            [
                HornStep(duration_ms=280, level=1.0, frequency_hz=420, label="honk"),
                HornStep(duration_ms=400, level=0.0, frequency_hz=420, label="rest"),
            ],
            loop=False,
        ),
        _p(
            "horn-double",
            "Double Honk",
            "Two short blasts",
            [
                HornStep(duration_ms=180, level=1.0, frequency_hz=420, label="1"),
                HornStep(duration_ms=120, level=0.0, frequency_hz=420, label="gap"),
                HornStep(duration_ms=180, level=1.0, frequency_hz=420, label="2"),
                HornStep(duration_ms=500, level=0.0, frequency_hz=420, label="rest"),
            ],
            loop=False,
        ),
        _p(
            "horn-triple",
            "Triple Pulse",
            "Three rapid horn pulses",
            [
                HornStep(duration_ms=120, level=1.0, frequency_hz=440, label="1"),
                HornStep(duration_ms=80, level=0.0, frequency_hz=440, label="."),
                HornStep(duration_ms=120, level=1.0, frequency_hz=440, label="2"),
                HornStep(duration_ms=80, level=0.0, frequency_hz=440, label="."),
                HornStep(duration_ms=120, level=1.0, frequency_hz=440, label="3"),
                HornStep(duration_ms=450, level=0.0, frequency_hz=440, label="rest"),
            ],
        ),
        _p(
            "horn-air-blast",
            "Air Horn Blast",
            "Low long air-horn style tone",
            [
                HornStep(duration_ms=900, level=1.0, frequency_hz=180, label="blast"),
                HornStep(duration_ms=500, level=0.0, frequency_hz=180, label="rest"),
            ],
        ),
        _p(
            "horn-siren-wail",
            "Siren Wail",
            "Slow rising/falling siren sweep",
            [
                HornStep(
                    duration_ms=1600,
                    level=0.95,
                    sweep_from_hz=650,
                    sweep_to_hz=1450,
                    label="up",
                ),
                HornStep(
                    duration_ms=1600,
                    level=0.95,
                    sweep_from_hz=1450,
                    sweep_to_hz=650,
                    label="down",
                ),
            ],
        ),
        _p(
            "horn-siren-yelp",
            "Siren Yelp",
            "Fast yelp sweep (pursuit-style sim)",
            [
                HornStep(
                    duration_ms=220,
                    level=1.0,
                    sweep_from_hz=700,
                    sweep_to_hz=1600,
                    label="up",
                ),
                HornStep(
                    duration_ms=220,
                    level=1.0,
                    sweep_from_hz=1600,
                    sweep_to_hz=700,
                    label="down",
                ),
            ],
        ),
        _p(
            "horn-siren-hilo",
            "Siren Hi-Lo",
            "Alternating high / low tones",
            [
                HornStep(duration_ms=350, level=1.0, frequency_hz=980, label="hi"),
                HornStep(duration_ms=350, level=1.0, frequency_hz=620, label="lo"),
            ],
        ),
        _p(
            "horn-siren-phaser",
            "Siren Phaser",
            "Rapid alternating phaser",
            [
                HornStep(duration_ms=70, level=1.0, frequency_hz=1100, label="a"),
                HornStep(duration_ms=70, level=1.0, frequency_hz=750, label="b"),
            ],
        ),
        _p(
            "horn-siren-priority",
            "Priority / Piercer",
            "Sharp high burst pattern",
            [
                HornStep(duration_ms=60, level=1.0, frequency_hz=1800, label="pip"),
                HornStep(duration_ms=40, level=0.0, frequency_hz=1800, label="."),
                HornStep(duration_ms=60, level=1.0, frequency_hz=1800, label="pip"),
                HornStep(duration_ms=40, level=0.0, frequency_hz=1800, label="."),
                HornStep(duration_ms=60, level=1.0, frequency_hz=1800, label="pip"),
                HornStep(duration_ms=280, level=0.0, frequency_hz=1800, label="gap"),
            ],
        ),
        _p(
            "horn-manual-hold",
            "Manual Hold (Sim)",
            "Steady horn while pattern loops a long on-step",
            [
                HornStep(duration_ms=1000, level=1.0, frequency_hz=400, label="hold"),
            ],
        ),
    ]
