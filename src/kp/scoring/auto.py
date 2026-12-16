"""Automatic scoring for items with one exact answer (numbers, short text, choices).

The model was asked to end with a line "Igisubizo: <answer>". We read that line;
if it is missing we fall back to the whole answer and note it.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from kp.schema import AnswerType, ErrorTag, Item

ANSWER_LINE = re.compile(r"igisubizo\s*[:：]\s*(.+)", re.IGNORECASE)
NUMBER = re.compile(r"-?\d[\d\s.,']*\d|-?\d")


@dataclass
class AutoResult:
    correct: bool
    extracted: str | None
    note: str
    tag: ErrorTag | None = None


def answer_segment(text: str) -> tuple[str, bool]:
    """The text after the last 'Igisubizo:' marker, or the whole text if there is none."""
    clean = text.replace("**", "").replace("__", "")
    matches = ANSWER_LINE.findall(clean)
    if matches:
        return matches[-1].strip(), True
    return clean.strip(), False


def parse_number(raw: str) -> float | None:
    """Read one number written with thousand separators: 2,200 / 2.200 / 2 200 / 7900 / 7.5 / 1,450.25."""
    s = raw.strip().replace("'", "").replace(" ", " ")
    s = re.sub(r"(?<=\d) (?=\d{3}\b)", "", s)
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            s = s.replace(sep, "")          # thousands separator
        else:
            s = s.replace(sep, ".")         # decimal point
    s = s.replace(" ", "")
    try:
        return float(s)
    except ValueError:
        return None


def numbers_in(text: str) -> list[float]:
    out = []
    for m in NUMBER.finditer(text):
        n = parse_number(m.group(0))
        if n is not None:
            out.append(n)
    return out


def normalise_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[^\w:]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def contains_phrase(text: str, phrase: str) -> bool:
    """True if phrase appears in text as whole words: '1 gicurasi' is not found in '11 gicurasi'."""
    return bool(phrase) and re.search(rf"(?<![\w:]){re.escape(phrase)}(?![\w:])", text) is not None


def fmt(n: float) -> str:
    """2200 -> '2,200'; 7.5 -> '7.5'; -1950500 -> '-1,950,500'."""
    return f"{n:,.0f}" if float(n).is_integer() else f"{n:,.2f}".rstrip("0").rstrip(".")


OPTION_LINE = re.compile(r"^\s*([A-Z])\)\s*(.+?)\s*$", re.MULTILINE)


def option_from_value(item: Item, segment: str) -> str | None:
    """If the model gave the option's value (e.g. '2000') instead of its letter, find which option it is.
    Option texts are read from the question itself (lines like 'B) 2.000 Frw'). Returns None unless exactly one option matches."""
    options = dict(OPTION_LINE.findall(item.prompt_rw))
    if not options:
        return None
    seg_nums, seg_text = numbers_in(segment), normalise_text(segment)
    hits = set()
    for letter, text in options.items():
        opt_nums = numbers_in(text)
        if opt_nums and seg_nums and any(abs(a - b) < 1e-9 for a in seg_nums for b in opt_nums):
            hits.add(letter)
        elif not opt_nums and normalise_text(text) and normalise_text(text) in seg_text:
            hits.add(letter)
    return hits.pop() if len(hits) == 1 else None


def score_item(item: Item, output_text: str) -> AutoResult:
    segment, had_line = answer_segment(output_text)
    where = "" if had_line else " (no 'Igisubizo:' line; read the whole answer)"
    g = item.gold

    if item.answer_type is AnswerType.exact_number:
        nums = numbers_in(segment)
        if not had_line and nums:
            nums = nums[-1:]  # without the marker, the final number is the most likely answer
        if not nums:
            return AutoResult(False, None, "no number found" + where, ErrorTag.incomplete)
        got = nums[0]
        ok = abs(got - g.value) <= g.tolerance + 1e-9
        shown = fmt(got)
        return AutoResult(ok, shown, f"expected {fmt(g.value)}, got {shown}" + where,
                          None if ok else ErrorTag.wrong_number)

    if item.answer_type is AnswerType.choice:
        letters = re.findall(r"(?<![A-Za-z])([A-Z])(?![A-Za-z])", segment)
        valid = [l for l in letters if l in g.options]
        if not valid:
            matched = option_from_value(item, segment)
            if matched is None:
                return AutoResult(False, None, "no option letter found" + where, ErrorTag.incomplete)
            ok = matched == g.correct
            return AutoResult(ok, matched, f"expected {g.correct}, got {matched} (answer matched that option's value, not its letter)" + where,
                              None if ok else ErrorTag.wrong_fact)
        got = valid[0] if had_line else valid[-1]
        ok = got == g.correct
        return AutoResult(ok, got, f"expected {g.correct}, got {got}" + where,
                          None if ok else ErrorTag.wrong_fact)

    if item.answer_type is AnswerType.exact_text:
        seg = normalise_text(segment)
        ok = any(contains_phrase(seg, normalise_text(a)) for a in g.accepted)
        shown = segment[:80]
        return AutoResult(ok, shown, f"expected one of {g.accepted}, got '{shown}'" + where,
                          None if ok else ErrorTag.wrong_fact)

    raise ValueError("open items are graded by a person, not automatically")
