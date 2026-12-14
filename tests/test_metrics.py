"""Tests for the live metrics that the command center reads."""

from __future__ import annotations

import pytest

from nebula.metrics import (energy_from_hashrate, format_hashrate,
                            format_uptime, parse_hashrate, parse_shares,
                            summarize_output)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        # XMRig: three averages, then the unit. The 60 second value is used.
        ("[2026-12-14 10:00:00.123]  miner      speed 10s/60s/15m "
         "3500.1 3400.2 n/a H/s max: 3510 H/s", 3400.2),
        ("[2026-12-14 10:00:00.123]  miner      speed 10s/60s/15m "
         "3.51 3.40 3.30 kH/s max: 3.6 kH/s", 3400.0),
        # cpuminer-opt and SRBMiner-Multi print the value next to the unit.
        ("[2026-12-14 10:00:00] accepted: 2/2 (100.0%), 2500.5 kH/s yes!",
         2500500.0),
        ("Total: 1.25 MH/s | 4/0/0", 1250000.0),
        ("idle line with no speed", None),
    ],
)
def test_parse_hashrate(line: str, expected) -> None:
    value = parse_hashrate(line)
    if expected is None:
        assert value is None
    else:
        assert value == pytest.approx(expected, rel=1e-6)


def test_parse_hashrate_ignores_the_interval_digits() -> None:
    # Without the fix, "10s/60s/15m" would be read as 10, 60 and 15.
    line = "speed 10s/60s/15m 100.0 200.0 n/a H/s max: 210 H/s"
    assert parse_hashrate(line) == pytest.approx(200.0)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("accepted (12/1) diff 4096 (120 ms)", (12, 1)),
        ("[2026-12-14] accepted: 2/2 (100.0%), 2500 kH/s yes!", (2, 0)),
        ("accepted: 8/10 (80.0%), 900 kH/s", (8, 2)),
        ("Total: 1.25 MH/s | 4/3/0", (4, 3)),
        ("Shares: 7 accepted, 2 rejected", (7, 2)),
        ("no shares here", None),
    ],
)
def test_parse_shares(line: str, expected) -> None:
    assert parse_shares(line) == expected


def test_summarize_output_uses_the_newest_lines() -> None:
    lines = [
        "speed 10s/60s/15m 100 120 n/a H/s",
        "accepted (1/0) diff 5000",
        "speed 10s/60s/15m 200 240 n/a H/s",
        "accepted (3/1) diff 5000",
    ]
    summary = summarize_output(lines)
    assert summary["hashrate"] == pytest.approx(240.0)
    assert summary["accepted"] == 3
    assert summary["rejected"] == 1


def test_summarize_output_is_empty_without_lines() -> None:
    summary = summarize_output([])
    assert summary == {"hashrate": 0.0, "accepted": 0, "rejected": 0}


def test_format_hashrate_units() -> None:
    assert format_hashrate(None) == "-"
    assert format_hashrate(0) == "0 H/s"
    assert format_hashrate(950) == "950 H/s"
    assert format_hashrate(2_310_000) == "2.31 MH/s"


def test_format_uptime() -> None:
    assert format_uptime(None) == "-"
    assert format_uptime(5) == "5s"
    assert format_uptime(65) == "1m 05s"
    assert format_uptime(3725) == "1h 02m 05s"


def test_energy_from_hashrate_stays_in_range() -> None:
    for hashrate in (0, 1, 1000, 1e9):
        energy = energy_from_hashrate(hashrate)
        assert 0.0 <= energy <= 1.0
    assert energy_from_hashrate(1e9) > energy_from_hashrate(100)
