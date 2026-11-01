import re

from rapidfuzz import fuzz, process
import webcolors

from ..config import settings

_names = webcolors.names(spec=webcolors.CSS3)


def resolve_color(text, confidence=1.0):
    """Return a CSS hex color and an optional spelling correction."""
    key = re.sub(r'[^a-z]', '', text.lower())
    if not key or confidence < settings['ocr']['min_confidence']:
        return None, None
    if key in _names:
        return webcolors.name_to_hex(key), None
    matches = process.extract(key, _names, scorer=fuzz.ratio, limit=2, score_cutoff=75)
    if not matches:
        return None, None
    name, score, _ = matches[0]
    runner_up = matches[1][1] if len(matches) > 1 else 0
    if len(key) >= 4 and score >= 85 and score-runner_up >= 10:
        return webcolors.name_to_hex(name), name
    return None, name
