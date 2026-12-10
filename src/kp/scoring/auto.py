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
        shown = f"{got:g}"
        return AutoResult(ok, shown, f"expected {g.value:g}, got {shown}" + where,
                          None if ok else ErrorTag.wrong_number)

    if item.answer_type is AnswerType.choice:
        letters = re.findall(r"(?<![A-Za-z])([A-Z])(?![A-Za-z])", segment)
        valid = [l for l in letters if l in g.options]
        if not valid:
            return AutoResult(False, None, "no option letter found" + where, ErrorTag.incomplete)
        got = valid[0] if had_line else valid[-1]
        ok = got == g.correct
        return AutoResult(ok, got, f"expected {g.correct}, got {got}" + where,
                          None if ok else ErrorTag.wrong_fact)

    if item.answer_type is AnswerType.exact_text:
        seg = normalise_text(segment)
        ok = any(normalise_text(a) and normalise_text(a) in seg for a in g.accepted)
        shown = segment[:80]
        return AutoResult(ok, shown, f"expected one of {g.accepted}, got '{shown}'" + where,
                          None if ok else ErrorTag.wrong_fact)

    raise ValueError("open items are graded by a person, not automatically")
