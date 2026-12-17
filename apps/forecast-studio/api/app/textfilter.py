"""The three texts of a visitor that everyone can read in Power BI: the version's name, its comment and the nickname.

A basic filter for a public demo, not a moderation system: a limited set of characters, no links, no e-mail addresses, no long
numbers (they can be phone numbers) and a short list of rude words. The owner can hide any version that slips through
(`database/tools/hide_version.py`). Nothing else a visitor types is published.
"""

from __future__ import annotations

import re
import unicodedata

PUNCTUATION = set(" .,:;!?'’\"()&+-–—/%€$#_·=")
_LINK = re.compile(
    r"://|\bwww\.|\bhttps?\b|[a-z0-9-]\.(?:com|net|org|io|pl|eu|co|uk|de|fr|ru|info|biz|xyz|app|dev|ai|me|ly|gg|tv|shop|site|online)\b",
    re.IGNORECASE,
)
_YEAR = re.compile(r"(?<!\d)20[2-4]\d(?!\d)")  # "2026-2027" is a period, not a phone number
_LONG_NUMBER = re.compile(r"\d(?:[ .\-–/()]*\d){6,}")
_WORD_STARTS = ("fuck", "shit", "bitch", "cunt", "porn", "nigg", "fagg", "asshole", "hitler", "kurw", "chuj", "huj", "pierdol",
                "spierdal", "wypierdal", "jeban", "pizd")  # fmt: skip
_WORDS = {"ass", "dick", "cock", "rape", "slut", "whore", "nazi", "retard", "cipa", "dupa"}
_LOOKALIKE = str.maketrans("013457$", "oieasts")


class TextError(ValueError):
    """The message says what to change."""


def _words(text: str) -> list[str]:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    out = []
    for token in re.findall(r"[a-z0-9$]+", plain):
        out.append(token.translate(_LOOKALIKE) if re.search(r"[a-z]", token) else token)
    return out


def clean(value: str | None, what: str, max_length: int) -> str:
    """The text as it will be stored: trimmed, single spaces. `what` names it in the message ("name", "comment", "nickname")."""
    text = " ".join((value or "").split())
    if len(text) > max_length:
        raise TextError(f"The {what} can be at most {max_length} characters.")
    if any(not (c.isalpha() or c.isdecimal() or c in PUNCTUATION) for c in text):
        raise TextError(f"The {what} can use letters, digits, spaces and common punctuation only (no @ and no symbols).")
    if _LINK.search(text):
        raise TextError(f"The {what} cannot contain a link or a web address.")
    if _LONG_NUMBER.search(_YEAR.sub("y", text)):
        raise TextError(f"The {what} cannot contain a long number (7 or more digits): it could be a phone number.")
    if any(w in _WORDS or w.startswith(_WORD_STARTS) for w in _words(text)):
        raise TextError(f"Please choose other words for the {what}.")
    return text
