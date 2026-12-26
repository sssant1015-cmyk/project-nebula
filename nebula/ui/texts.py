"""Short plain words that the screens show.

The wording lives here so that two screens that report the same scan result
use the same words.
"""

from __future__ import annotations

from typing import Dict


def scan_summary_text(summary: Dict) -> str:
    """Return a plain report for a finished scan.

    A scan that found nothing often means no internet, or a source that does
    not answer. Say that in clear words instead of a count of failures.
    """
    if summary.get("cancelled"):
        return "Scan cancelled."
    new = int(summary.get("coins_new") or 0)
    merged = int(summary.get("coins_merged") or 0)
    failed = int(summary.get("failed_sources") or 0)
    if not new and not merged:
        if failed:
            return ("The scan found nothing. The internet may be down, or a "
                    "source may not answer. Try again later.")
        return "The scan found no new coins."
    text = f"Scan finished. New coins: {new:,}. Merged records: {merged:,}."
    if failed:
        plural = "s" if failed != 1 else ""
        text += f" {failed} source{plural} did not answer."
    return text


def source_failed_text(source: str, error: str) -> str:
    """Return plain words for one source that did not answer."""
    name = source or "The source"
    reason = (error or "").strip()
    if not reason:
        return f"{name} did not answer. Check the internet connection."
    return f"{name} did not answer: {reason}"
