"""Rule-based risk flag: chemical advice always needs a human to confirm the label."""
import re

_RATE = re.compile(
    r"\b\d+(\.\d+)?\s*(ml|l|litres?|g|kg)\s*(/|per)\s*(ha|hectare|l|litre|100\s?l|\d+\s?l)\b",
    re.IGNORECASE,
)
_WORDS = re.compile(
    r"\b(spray|sprays|sprayed|pesticide|fungicide|herbicide|insecticide|miticide|"
    r"chemical|withholding|dose|dosage|glyphosate|mancozeb|copper oxychloride|"
    r"tank.?mix|application rate)\b",
    re.IGNORECASE,
)

LABEL_NOTE = (
    "Safety note: check the current product label or APVMA permit for rates, "
    "withholding periods and safety directions before any chemical is used."
)


def is_high_risk(*texts: str) -> bool:
    """True when the question or the draft mentions chemicals or application rates."""
    return any(_RATE.search(t) or _WORDS.search(t) for t in texts if t)
