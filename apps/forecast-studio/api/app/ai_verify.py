"""The checker of AI text (FORECAST_STUDIO.md section 6.2, "code calculates, AI explains").

The AI is given facts that code computed and formatted. Every sentence it writes says which facts it used. This module refuses a text
when:
  * a number is not one of the figures of the cited facts, written exactly the same way (the display rounding);
  * a direction word next to a number (higher/lower, up/down, more/less, adds/takes away, increase/decrease and their like)
    does not match the sign of the change it cites;
  * a month or fiscal period was not given, a quantity is spelled out in words, or a sentence mixes euro styles (€K and €M).

It is strict on purpose: when in doubt it refuses, the caller asks once more and then shows the text written by code.
It cannot judge everything: a sentence can use the right figure and direction and still give a wrong reason.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Fact:
    id: str
    metric: str  # "revenue", "ebitda", "payroll" ...: ties an amount to its change
    values: tuple[str, ...]  # the exact strings the text may copy, unsigned: ("€410K", "9.2%") or ("Dec 26",)
    names: tuple[str, ...] = ()  # how the text may call it: ("ebitda",), ("payroll",)
    change: int | None = None  # a change: +1 the amount went up, -1 down, 0 not at all. None: a level, not a change
    effect: int | None = None  # what that change does to EBITDA or cash: +1 helps, -1 hurts. None: the same as `change`

    @property
    def is_change(self) -> bool:
        return self.change is not None


@dataclass(frozen=True)
class Problem:
    code: str  # logged (the message is not: it quotes the text)
    message: str  # sent back to the model when it is asked once more


MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
_DATE = re.compile(rf"\b(?:{MONTHS})[a-z]*\.?[ -]'?\d{{2,4}}\b")
_PERIOD = re.compile(r"\b(?:FY ?\d{2,4}|Q[1-4]|H[12])\b")
_NUMBER = re.compile(
    r"(?P<sign>[+\-])?(?P<currency>€)?(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<unit>%|\s?pp\b|[KMB](?![A-Za-z])|\s?×)?"
)
_SPELLED = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|dozen|hundred|thousand|million|billion|"
    r"half|halved|halves|double|doubled|doubles|doubling|twice|triple|tripled|triples)\b",
    re.IGNORECASE,
)
_PERCENT_WORD = re.compile(r"\d\s*(?:percent|per cent|percentage)", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z€])")
_CLAUSE = re.compile(
    r",\s|;\s?|:\s|\s[–—]\s|[()]|\s(?=(?:and|while|whereas|but|with|as|because|although|though|which|where|offset)\s)",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(not|no|never|neither|nor|without)\b|n't\b", re.IGNORECASE)
_RESULT_WORD = re.compile(r"\b(ebitda|profit|margin)\b", re.IGNORECASE)


def _words(*patterns: str) -> re.Pattern:
    return re.compile(r"(?<![\w-])(?:" + "|".join(patterns) + r")(?![\w-])", re.IGNORECASE)


# "amount" words describe the figure itself; "effect" words describe what it does to the result.
_UP = {
    "amount": _words(
        "higher", r"(?<!make )(?<!makes )(?<!made )up(?!\s+to)", "more", r"increas(?:e|es|ed|ing)", r"ris(?:e|es|ing|en)", "rose",
        r"grow(?:s|n|ing|th)?", "grew", r"climb(?:s|ed|ing)?", "above", "ahead", r"exceed(?:s|ed|ing)?", r"rais(?:e|es|ed|ing)",
        r"gain(?:s|ed|ing)?", r"over-?spen(?:d|ds|t|ding)", r"over-?runs?",
    ),
    "effect": _words(
        r"add(?:s|ed|ing)?(?!\s+up)", r"boost(?:s|ed|ing)?", r"improv(?:e|es|ed|ing|ement)", r"help(?:s|ed|ing)?",
        r"lift(?:s|ed|ing)?", "better", "favou?rable", "positive", r"tailwinds?",
    ),
}  # fmt: skip
_DOWN = {
    "amount": _words(
        "lower", "down", "less", "fewer", r"decreas(?:e|es|ed|ing)", r"fall(?:s|en|ing)?", "fell", r"drop(?:s|ped|ping)?",
        r"declin(?:e|es|ed|ing)", r"reduc(?:e|es|ed|ing|tion|tions)", r"shrink(?:s|ing)?", "shrank", "shrunk", "below", "behind",
        r"(?<![Ii]n )short(?:fall)?", r"cut(?:s|ting)?", r"slip(?:s|ped|ping)?", r"sav(?:e|es|ed|ing|ings)", r"under-?spen(?:d|ds|t|ding)",
        r"los(?:e|es|ing|s|ses)", "lost",
    ),
    "effect": _words(
        r"tak(?:e|es|ing|en)\s+(?:away|off)", r"took\s+(?:away|off)", r"subtract(?:s|ed|ing)?", r"drag(?:s|ged|ging)?",
        r"hurt(?:s|ing)?", r"worsen(?:s|ed|ing)?", r"weigh(?:s|ed|ing)?", "worse", "unfavou?rable", "negative", r"erod(?:e|es|ed|ing)",
        r"headwinds?",
    ),
}  # fmt: skip


@dataclass
class _Number:
    start: int
    end: int
    text: str
    sign: int  # +1 / -1 as written, 0 when no sign was written
    key: str  # currency, digits and unit without spaces and thousands separators
    facts: list[Fact]


@dataclass
class _Word:
    start: int
    end: int
    text: str
    sign: int  # +1 up / helps, -1 down / hurts
    kind: str  # "amount" or "effect"


def _plain(text: str) -> str:
    for old, new in (("−", "-"), ("‑", "-"), (" ", " "), (" ", " "), (" ", " "), ("’", "'")):
        text = text.replace(old, new)
    return " ".join(text.split())


def _key(match: re.Match) -> str:
    unit = (match.group("unit") or "").strip()
    return f"{match.group('currency') or ''}{match.group('number').replace(',', '')}{unit}"


def _figure_keys(value: str) -> list[str]:
    value = _DATE.sub(" ", _PERIOD.sub(" ", _plain(value)))
    return [_key(m) for m in _NUMBER.finditer(value)]


def _euro_style(key: str) -> str | None:
    return (key[-1] if key[-1] in "KMB" else "€") if key.startswith("€") else None


def _numbers(clause: str, cited: Sequence[Fact]) -> list[_Number]:
    out = []
    for m in _NUMBER.finditer(clause):
        key = _key(m)
        sign = {"+": 1, "-": -1}.get(m.group("sign") or "", 0)
        facts = [f for f in cited if any(key in _figure_keys(v) for v in f.values)]
        out.append(_Number(m.start(), m.end(), m.group(0), sign, key, facts))
    return out


def _directions(clause: str) -> list[_Word]:
    found = [
        _Word(m.start(), m.end(), m.group(0), sign, kind)
        for sign, table in ((1, _UP), (-1, _DOWN))
        for kind, pattern in table.items()
        for m in pattern.finditer(clause)
    ]
    return sorted(found, key=lambda w: w.start)


def direction_words(text: str) -> list[tuple[int, str]]:
    """(+1 up or helps / -1 down or hurts, "amount" or "effect") for each direction word of a text."""
    return [(w.sign, w.kind) for w in _directions(_plain(text))]


def _about_the_result(clause: str, word: _Word) -> bool:
    """"lowers EBITDA", "EBITDA falls", "adds to profit": the word speaks of the result, not of the line next to it."""
    before = clause[: word.start].split()[-2:]
    after = clause[word.end :].split()[:2]
    return any(_RESULT_WORD.search(w) for w in (*before, *after))


def _matches(clause: str, word: _Word, fact: Fact) -> bool:
    effect = fact.effect if fact.effect is not None else fact.change
    expected = effect if word.kind == "effect" or _about_the_result(clause, word) else fact.change
    return word.sign == expected


def _distance(word: _Word, number: _Number) -> int:
    return number.start - word.end if number.start >= word.end else word.start - number.end


def _check_clause(clause: str, numbers: Sequence[_Number], words: Sequence[_Word], cited: Sequence[Fact]) -> Iterable[Problem]:
    if not words:
        return
    if _NEGATION.search(clause):
        yield Problem("negation", f'Say what happened without a negation: "{clause}".')
        return
    changes = [n for n in numbers if any(f.is_change for f in n.facts)]
    for word in words:
        if changes:  # the nearest figure that is a change
            near = min(changes, key=lambda n: _distance(word, n))
            facts = [f for f in near.facts if f.is_change]
            about = near.text
        else:  # no change next to the word: it must be true of a change the sentence cites
            named = {f.metric for n in numbers for f in n.facts}
            named |= {f.metric for f in cited if any(re.search(rf"\b{re.escape(name)}", clause, re.IGNORECASE) for name in f.names)}
            facts = [f for f in cited if f.is_change and (not named or f.metric in named)]
            about = clause
        if not any(_matches(clause, word, f) for f in facts):
            yield Problem("direction", f'"{word.text}" does not match the direction of the change at "{about}".')


def _clauses(sentence: str, cited: Sequence[Fact]) -> Iterable[tuple[str, list[_Number], list[_Word]]]:
    """The sentence in clauses. A clause with a direction word but no figure is read together with a neighbour that has a figure
    and no direction word of its own ("EBITDA is lower than Budget, by €410K")."""
    parts = [p.strip() for p in _CLAUSE.split(sentence) if p and p.strip()]
    items = [(p, bool(_NUMBER.search(p)), bool(_directions(p))) for p in parts]
    i = 0
    while i < len(items):
        text, has_number, has_word = items[i]
        if has_word and not has_number and i + 1 < len(items) and items[i + 1][1] and not items[i + 1][2]:
            items[i : i + 2] = [(f"{text} {items[i + 1][0]}", True, True)]
        elif has_word and not has_number and i > 0 and items[i - 1][1] and not items[i - 1][2]:
            items[i - 1 : i + 1] = [(f"{items[i - 1][0]} {text}", True, True)]
        else:
            i += 1
    for text, _, _ in items:
        yield text, _numbers(text, cited), _directions(text)


def check_text(text: str, cited: Sequence[Fact], periods: Iterable[str] = ()) -> list[Problem]:
    """The problems of one piece of text (a bullet or a sentence) against the facts it cites. `periods` are the months and fiscal
    labels any sentence may name ("Dec 26", "FY27", "12 months")."""
    problems: list[Problem] = []
    plain = _plain(text)
    spelled = (m.group(0) for m in _SPELLED.finditer(plain))
    problems += [Problem("spelled_number", f'Write "{word}" as a figure from the facts, or leave it out.') for word in spelled]
    if _PERCENT_WORD.search(plain):
        problems.append(Problem("unknown_number", "Write percentages with the % sign, exactly as in the facts."))
    allowed = {_plain(p) for p in periods} | {_plain(v) for f in cited for v in f.values if _DATE.search(v) or _PERIOD.search(v)}
    for sentence in _SENTENCE.split(plain):
        for label in sorted(allowed, key=len, reverse=True):  # their digits are not figures
            sentence = re.sub(rf"(?<![\w€]){re.escape(label)}(?!\w|\.\d)", "that period", sentence)
        unknown = [m.group(0) for pattern in (_DATE, _PERIOD) for m in pattern.finditer(sentence)]
        problems += [Problem("unknown_period", f'"{u}" is not a period of the facts.') for u in unknown]
        sentence = _DATE.sub("that period", _PERIOD.sub("that period", sentence))

        styles: set[str] = set()
        for clause, numbers, words in _clauses(sentence, cited):
            for number in numbers:
                styles |= {s for s in [_euro_style(number.key)] if s}
                if not number.facts:
                    problems.append(Problem("unknown_number", f'"{number.text}" is not a figure of the cited facts.'))
                elif re.match(r"[A-Za-z]", clause[number.end : number.end + 1]):
                    problems.append(Problem("unknown_number", f'Copy "{number.text}" exactly as in the facts, with nothing attached.'))
                elif number.sign and not any(f.change == number.sign for f in number.facts):
                    problems.append(Problem("direction", f'The sign of "{number.text}" does not match its change.'))
            problems += _check_clause(clause, numbers, words, cited)
        if len(styles) > 1:
            problems.append(Problem("mixed_style", "Use one style of euro amounts in a sentence (all in thousands or all in millions)."))
    return problems


def check(items: Sequence[tuple[str, Sequence[str]]], facts: Mapping[str, Fact], periods: Iterable[str] = ()) -> list[Problem]:
    """`items`: (text, ids of the facts it cites), one per bullet or sentence."""
    periods = list(periods)
    problems: list[Problem] = []
    for text, ids in items:
        problems += [Problem("unknown_fact", f'There is no fact "{i}".') for i in ids if i not in facts]
        problems += check_text(text, [facts[i] for i in ids if i in facts], periods)
    return problems
