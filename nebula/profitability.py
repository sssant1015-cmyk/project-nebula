"""Phase 8: estimate mining revenue, power cost and profit.

Only public numbers are used: the coin price can be fetched, and the network
hash rate can come from the pool directory. Block reward and block time must
be entered by the user, because no free source here publishes them reliably.
Every result states its inputs, so the estimate is never a hidden guess.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

PAPRIKA_TICKER = "https://api.coinpaprika.com/v1/tickers/{id}"

UNIT_MULTIPLIERS = {
    "h/s": 1.0,
    "kh/s": 1e3,
    "mh/s": 1e6,
    "gh/s": 1e9,
    "th/s": 1e12,
    "ph/s": 1e15,
    "eh/s": 1e18,
}


def unit_multiplier(unit: str) -> float:
    """Return how many hashes per second one unit means."""
    return UNIT_MULTIPLIERS.get((unit or "").strip().lower(), 1.0)


@dataclass
class ProfitInputs:
    """All numbers used by one estimate."""

    hashrate_hs: float = 0.0
    network_hashrate_hs: float = 0.0
    block_reward: float = 0.0
    block_time_seconds: float = 0.0
    price_usd: float = 0.0
    pool_fee_percent: float = 0.0
    power_watts: float = 0.0
    power_cost_per_kwh: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return asdict(self)


def estimate(inputs: ProfitInputs) -> Dict[str, Any]:
    """Return coins per day, revenue, power cost and profit."""
    errors: List[str] = []
    if inputs.hashrate_hs <= 0:
        errors.append("Your hash rate must be above zero.")
    if inputs.network_hashrate_hs <= 0:
        errors.append("The network hash rate must be above zero.")
    if inputs.block_reward <= 0:
        errors.append("The block reward must be above zero.")
    if inputs.block_time_seconds <= 0:
        errors.append("The block time must be above zero.")
    if inputs.price_usd < 0:
        errors.append("The price cannot be negative.")
    if not 0 <= inputs.pool_fee_percent < 100:
        errors.append("The pool fee must be between 0 and 100 percent.")

    if errors:
        return {"errors": errors, "notes": [], "coins_per_day": 0.0,
                "revenue_usd_day": 0.0, "power_usd_day": 0.0,
                "profit_usd_day": 0.0, "profit_usd_month": 0.0,
                "inputs": inputs.to_dict()}

    blocks_per_day = 86400.0 / inputs.block_time_seconds
    share = inputs.hashrate_hs / inputs.network_hashrate_hs
    fee_factor = 1.0 - inputs.pool_fee_percent / 100.0
    coins_per_day = share * inputs.block_reward * blocks_per_day * fee_factor
    revenue = coins_per_day * inputs.price_usd
    power = (inputs.power_watts / 1000.0) * 24.0 * inputs.power_cost_per_kwh
    profit = revenue - power

    notes = [
        "Estimate only. The real result changes with luck, difficulty and "
        "pool luck.",
    ]
    if inputs.price_usd == 0:
        notes.append("Price is zero, so revenue is zero.")
    if inputs.power_watts == 0:
        notes.append("Power use is zero, so power cost is not counted.")

    return {
        "errors": [],
        "notes": notes,
        "coins_per_day": coins_per_day,
        "revenue_usd_day": revenue,
        "power_usd_day": power,
        "profit_usd_day": profit,
        "profit_usd_month": profit * 30.0,
        "blocks_per_day": blocks_per_day,
        "inputs": inputs.to_dict(),
    }


async def fetch_price(paprika_id: Optional[str]) -> Optional[float]:
    """Return the current USD price from CoinPaprika, or None."""
    if not paprika_id:
        return None
    url = PAPRIKA_TICKER.format(id=paprika_id)
    try:
        async with httpx.AsyncClient(
                headers={"Accept": "application/json"}, timeout=20) as client:
            response = await client.get(url)
            if response.status_code >= 400:
                return None
            payload = response.json()
        price = ((payload.get("quotes") or {}).get("USD") or {}).get("price")
        return float(price) if price is not None else None
    except Exception as exc:  # noqa: BLE001 - a price is optional
        logger.error("Could not fetch price for %s: %s", paprika_id, exc)
        return None
