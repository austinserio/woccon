"""Normalize community pronunciation guides for storage and display."""
import json
import re
from functools import lru_cache
from pathlib import Path

_SOUND_GUIDES = Path(__file__).resolve().parents[2] / "woccon_language" / "sound_guides.json"
_MULTI_ALT_RE = re.compile(r"\s+or\s+", re.I)
# Remarks in the word lists' parentheses, read as guides by mistake: (because -re is "he is"), (reduplication as is Woccon way, ...)
_REMARK_RE = re.compile(r"[\u201c\u201d\"]|\b(?:because|reduplication|literally|using)\b", re.I)
_HYPHENATED_GUIDE_RE = re.compile(r"^[a-z][a-z-]*$", re.I)


@lru_cache(maxsize=1)
def _corrected_guides() -> dict[str, str]:
    """Older guide -> the guide under the community's current sound key (woccon_language/sound_guides.json)."""
    if not _SOUND_GUIDES.is_file():
        return {}
    data = json.loads(_SOUND_GUIDES.read_text(encoding="utf-8"))
    return {c["old"]: c["new"] for c in data["changes"]}


def _strip_dangling_parens(value: str) -> str:
    """Fix guides like 'AY-JAH-OH) or (YAH' missing an opening parenthesis."""
    s = value.strip()
    if s.endswith(")") and not s.startswith("("):
        s = s[:-1].strip()
    if s.startswith("(") and not s.endswith(")"):
        s = s[1:].strip()
    return s


def normalize_pronunciation(value: str | None) -> str | None:
    """Strip wrapping parentheses, slashes and whitespace, and bring an older guide up to the current sound key."""
    if not value:
        return None
    s = value.strip()
    if not s:
        return None
    # Remove outer parens only when the whole string is one group: (rue-sa-may) -> rue-sa-may
    if s.startswith("(") and s.endswith(")") and s.count("(") == 1:
        s = s[1:-1].strip()
    # Remove IPA-style slashes: /foo/ -> foo
    if s.startswith("/") and s.endswith("/") and len(s) > 2:
        s = s[1:-1].strip()
    # Collapse internal whitespace
    s = re.sub(r"\s+", " ", s).strip()
    if _REMARK_RE.search(s):
        return None
    return _corrected_guides().get(s, s) or None


def pronunciation_guide_candidates(value: str | None) -> list[str]:
    """
    Expand a guide into preferred lookup/display variants.

    Handles LLM noise like "(AY-JAH-OH) or (YAH)" by preferring the first
    parenthetical alternative before the combined string.
    """
    if not value:
        return []
    raw = value.strip()
    if not raw:
        return []

    seen: set[str] = set()
    out: list[str] = []

    def add(candidate: str | None) -> None:
        clean = normalize_pronunciation(candidate)
        if not clean:
            return
        key = clean.casefold()
        if key in seen:
            return
        seen.add(key)
        out.append(clean)

    for group in re.findall(r"\(([^)]+)\)", raw):
        add(group)
    if _MULTI_ALT_RE.search(raw):
        first_alt = _strip_dangling_parens(_MULTI_ALT_RE.split(raw, maxsplit=1)[0])
        add(first_alt)
        for part in _MULTI_ALT_RE.split(raw):
            add(_strip_dangling_parens(part))
    dangling = re.match(r"^([A-Za-z-]+)\)\s*(?:or\s|$)", raw)
    if dangling:
        add(dangling.group(1))
    add(_strip_dangling_parens(raw))
    return out


def primary_pronunciation_guide(value: str | None) -> str | None:
    """Return the best single guide string for display/TTS lookup."""
    candidates = pronunciation_guide_candidates(value)
    if not candidates:
        return None
    for candidate in candidates:
        if _HYPHENATED_GUIDE_RE.match(candidate) and not _MULTI_ALT_RE.search(candidate):
            return candidate
    for candidate in candidates:
        if not _MULTI_ALT_RE.search(candidate) and not (
            candidate.endswith(")") and not candidate.startswith("(")
        ):
            return candidate
    return candidates[0]
