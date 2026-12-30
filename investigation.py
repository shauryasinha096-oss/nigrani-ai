"""Pure helpers for the MP directory and evidence summaries."""
from __future__ import annotations


def search_mp_names(names, prefix: str = "") -> list[str]:
    """Return unique MP names beginning with prefix, case-insensitively."""
    cleaned = {str(name).strip() for name in names if str(name).strip()}
    ordered = sorted(cleaned, key=str.casefold)
    needle = str(prefix or "").strip().casefold()
    if not needle:
        return ordered
    return [name for name in ordered if name.casefold().startswith(needle)]
