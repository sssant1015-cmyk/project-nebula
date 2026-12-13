"""Small data helpers.

pandas is used when it is installed, with a pure-Python fallback so the
application keeps working without it.
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, List


def classification_breakdown(coins: List[Dict]) -> Dict[str, int]:
    """Count coins per classification.

    Uses pandas when available, otherwise collections.Counter.
    """
    if not coins:
        return {}
    try:
        import pandas as pd  # type: ignore

        frame = pd.DataFrame(coins)
        if "classification" not in frame.columns:
            return {}
        counts = frame["classification"].fillna("unknown").value_counts()
        return {str(key): int(value) for key, value in counts.items()}
    except Exception:
        return dict(Counter(coin.get("classification", "unknown") for coin in coins))
