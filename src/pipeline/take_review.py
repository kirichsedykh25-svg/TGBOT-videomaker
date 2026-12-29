"""Verify starts on the acoustic timeline, before trusting forced word times.

A script recognizer can return a single sentence for three recorded takes.
Use the unforced sounds only to compare neighbouring attempts. Neither the
phonetic spelling nor its guesses about names go into the subtitles.
"""

from __future__ import annotations

import tempfile
import wave
from bisect import bisect_right
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from src.core.edl import Word
from src.pipeline.audio import ASR_SAMPLE_RATE
from src.pipeline.retakes import Boundary, Listen, Span, _expanded_take, _key, _repeat

if TYPE_CHECKING:
    from src.core.config import Settings
    from src.pipeline.asr import ASRResult

NEGATIONS = {"не", "нет", "ни", "без", "not", "never", "no"}
NUMBERS = frozenset(
    "ноль один одна два две три четыре пять "  # noqa: SIM905
    "шесть семь восемь девять десять одиннадцать двенадцать тринадцать "
    "четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать двадцать тридцать "
    "сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто сто двести "
    "триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот тысяча "
    "миллион".split()
)


@dataclass
class Take:
    gap: Boundary
    tokens: list[str]
    script: list[Word]

    @property
    def sound(self) -> str:
        return "".join(self.tokens)


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _takes(
    gaps: list[Boundary], heard: Sequence[tuple[float, float, str]], words: Sequence[Word]
) -> list[Take]:
    """Join breaths inside a take, but not a rapid restart at a quiet valley."""
    times = [(b.tail + b.head) / 2 for b in gaps]
    rows = [Take(b, [], []) for b in [Boundary(0, 0, 0), *gaps]]
    for start, end, text in heard:
        key = _key(text)
        if key:
            rows[bisect_right(times, (start + end) / 2)].tokens.append(key)
    for w in words:
        rows[bisect_right(times, w.mid)].script.append(w)
    merged = []
    for row in rows:
        if merged and row.gap.head - row.gap.tail < 0.30:
            prev = merged[-1]
            if not (len(prev.sound) >= 6 and row.sound.startswith(prev.sound[:6])):
                prev.tokens.extend(row.tokens)
                prev.script.extend(row.script)
                continue
        merged.append(row)
    return merged


def _protected(attempt: Take, final: Take) -> bool:
    # Even one changed digit, name or negation can reverse the meaning.
    if any(any(c.isdigit() for c in w.text) for w in attempt.script + final.script):
        return True
    if any(t in NUMBERS for t in attempt.tokens + final.tokens):
        return True
    if attempt.script and attempt.script[-1].text.endswith(("?", "!")):
        return True
    for w in attempt.script[1:]:
        if w.text[:1].isupper() and _key(w.text) not in final.tokens:
            return True
    return False


def _prefix(first: Take, final: Take, *, chain: bool) -> bool:
    a, b = first.tokens, final.tokens
    if not a or not b or _protected(first, final):
        return False
    x, y = first.sound, final.sound
    if len(a) == 1 and len(x) >= 7 and len(b) >= 3 and a[0] == b[0]:
        # Where the script has only one instance, insist on an exact
        # independent reading on BOTH sides of a long pause.
        copies = sum(_key(w.text) == x for w in first.script + final.script)
        return _repeat(a, b, final.gap.head - final.gap.tail) or (
            copies == 1 and final.gap.head - final.gap.tail > 0.7
        )
    if len(a) == 3 and a[0] in {"и", "а"} and _repeat(a[1:], b, 0):
        return True
    if len(a) >= 3 and [t for t in a if t in NEGATIONS] != [t for t in b if t in NEGATIONS]:
        return False
    if _repeat(a, b, final.gap.head - final.gap.tail):
        return True
    if len(x) < 7 or len(y) < len(x) + 3:
        return False
    if x[:5] != y[:5]:
        return False
    if len(a) >= 3 and y.startswith(x):
        return True
    # Errors in the independent phonetic reading are expected, particularly
    # on a broken last syllable. Never forgive a changed complete statement.
    if [t for t in a if t in NEGATIONS] != [t for t in b[: len(a)] if t in NEGATIONS]:
        return False
    if len(a) < 3 and not chain:
        return False
    return _ratio(x, y[: len(x)]) >= (0.79 if chain else 0.89)


def _full(first: Take, final: Take) -> bool:
    """Same complete take, possibly with a moved particle or a clarification."""
    if (
        _protected(first, final)
        or first.sound[:5] != final.sound[:5]
        or [t for t in first.tokens if t in NEGATIONS]
        != [t for t in final.tokens if t in NEGATIONS]
    ):
        return False
    a, b = first.tokens, final.tokens
    if a.count("просто") == b.count("просто") == 1 and len(a) >= 6:
        left, right = ([t for t in seq if t != "просто"] for seq in (a, b))
        if len(left) == len(right) and all(
            x == y or (min(len(x), len(y)) >= 6 and x[:3] == y[:3] and _ratio(x, y) >= 0.80)
            for x, y in zip(left, right)
        ):
            return True
    if len(first.script) < 8 or len(final.script) < 7:
        return False
    return _expanded_take(first.script, final.script) or _repeat(
        [_key(w.text) for w in first.script],
        [_key(w.text) for w in final.script],
        final.gap.head - final.gap.tail,
    )


def _expanded(first: Take, fragment: Take, final: Take) -> bool:
    # Two complete readings separated by an aborted opening. The forced
    # transcript may have put the opening of the good reading on the fragment.
    if (
        not first.sound
        or not fragment.sound
        or len(fragment.sound) > 24
        or len(fragment.sound) < 6
        or _protected(first, final)
        or _protected(fragment, final)
        or final.gap.head - first.gap.head > 18
        or not first.sound.startswith(fragment.sound[:5])
        or not final.sound.startswith(fragment.sound[:5])
        or _ratio(fragment.sound, final.sound[: len(fragment.sound)]) < 0.72
    ):
        return False
    second = fragment.script + final.script
    if any(_expanded_take(first.script, second[k:]) for k in range(len(fragment.script) + 1)):
        return True
    # Sometimes even the two complete sentences are compressed to ONE in
    # the script. Require matching bookends and an inserted relative clause.
    a, b = first.sound, final.sound
    return (
        len(a) >= 35
        and 6 <= len(b) - len(a) <= 30
        and a[:14] == b[:14]
        and _ratio(a[-18:], b[-18:]) >= 0.87
        and _ratio(a, b) >= 0.72
        and any(t.startswith("котор") for t in final.tokens)
        and not any(t in {"не", "без", "нет", "ни"} for t in first.tokens + final.tokens)
        and len(first.script + second) <= len(final.tokens) + 3
    )


def _count_in(rows: list[Take], j: int, listen: Listen | None) -> bool:
    # Never drop a short interjection on its own. Two aborted readings,
    # an explicit sound check, and a third complete reading are required.
    first, second, mic, final = rows[j - 3 : j + 1]
    x, y, z = first.sound, second.sound, final.sound
    if not (
        10 <= len(x) <= len(y) < len(z)
        and len(mic.sound) <= 14
        and not _protected(first, final)
        and not _protected(second, final)
        and not any(t in NEGATIONS for t in first.tokens + second.tokens + mic.tokens)
        and final.gap.head - mic.gap.head < 3
        and mic.gap.head - first.gap.head < 7
        and x[:7] == z[:7]
        and _ratio(y, z[: len(y)]) >= 0.78
        and _ratio(x, z[: len(x)]) >= 0.79
    ):
        return False
    if mic.sound in {"разразраз", "oneoneone"} or (
        not mic.script and mic.sound.startswith("разраз") and len(mic.sound) <= 9
    ):
        return True
    if listen:
        check = listen(second.gap.out, final.gap.start)
        return [_key(w.text) for w in check[-3:]] in (["раз"] * 3, ["one"] * 3)
    return False


def detect(
    gaps: list[Boundary],
    heard: Sequence[tuple[float, float, str]],
    words: Sequence[Word],
    listen: Listen | None = None,
) -> list[Span]:
    rows = _takes(gaps, heard, words)
    cuts = []
    j = len(rows) - 1
    while j > 0:
        winner = rows[j]
        i = j
        if j >= 3 and _count_in(rows, j, listen):
            i -= 3
        elif j >= 2 and _expanded(rows[j - 2], rows[j - 1], winner):
            i -= 2
        while i > 0 and j - i < 6:
            prev = rows[i - 1]
            if (
                not prev.sound
                or not winner.sound
                or winner.gap.head - prev.gap.head > 20
                or rows[i].gap.head - rows[i].gap.tail > 6
            ):
                break
            # Two attempts sharing a long onset before a complete take
            # support each other even if the final syllable is unintelligible.
            chain = i < j or (
                i >= 2
                and len(rows[i - 2].sound) >= 10
                and rows[i - 2].sound[:10] == prev.sound[:10] == winner.sound[:10]
            )
            if _prefix(prev, winner, chain=chain) or _full(prev, winner):
                i -= 1
                continue
            # A pause between the greeting and the abandoned first sentence.
            if (
                i >= 2
                and len(rows[i - 2].tokens) == 1
                and not _protected(prev, winner)
                and prev.gap.head - prev.gap.tail <= 1.5
            ):
                joined = rows[i - 2].tokens + prev.tokens
                if (
                    len(joined) >= 4
                    and joined[0] == winner.tokens[0]
                    and (
                        joined[1:] == winner.tokens[2 : len(joined) + 1]
                        and winner.tokens[1:2] in (["друзья"], ["друзя"], ["ребята"], ["коллеги"])
                    )
                ):
                    i -= 2
                    continue
            break
        if i < j:
            cuts.append((rows[i].gap.start, winner.gap.out))
        j = i - 1
    return list(reversed(cuts))


def compact_gaps(
    gaps: list[Boundary], cuts: list[Span], speech: Sequence[Span], max_gap: float
) -> list[Span]:
    """Shorten only pauses confirmed both by the waveform and the long VAD."""
    edits = cuts.copy()
    for gap in gaps:
        if gap.head - gap.tail <= max(0.7, max_gap):
            continue
        a, b = gap.tail + 0.19, gap.head - 0.16
        if any(lo < b and hi > a for lo, hi in edits):
            continue
        if any(lo < b - 0.1 and hi > a + 0.1 for lo, hi in speech):
            continue
        edits.append((round(a, 3), round(b, 3)))
    return sorted(edits)


def trim_false_holds(words: list[Word], gaps: list[Boundary], speech: Sequence[Span]) -> list[Word]:
    """A single forced word cannot span a long, independently quiet valley.

    Narrow the timestamp, never discard a token. The director still protects
    every speech island, even if there are no words on it.
    """
    if not speech:
        return words
    out = list(words)
    for a, b in compact_gaps(gaps, [], speech, 1.2):
        for i, word in enumerate(out):
            if word.start < a and word.end > b:
                if a - word.start > word.end - b and a - word.start >= 0.10:
                    out[i] = word.model_copy(update={"end": a})
                elif word.end - b >= 0.10:
                    out[i] = word.model_copy(update={"start": b})
    return out


def restore_clock(words: Sequence[Word], cuts: list[Span], duration: float) -> list[Word]:
    """Invert the audio-only edit. A word straddling a seam stays on ONE side."""
    offsets = [0.0]
    seams = []
    for a, b in cuts:
        seams.append(a - offsets[-1])
        offsets.append(offsets[-1] + b - a)
    bounds = [0.0, *seams, duration - offsets[-1]]
    out = []
    for word in words:
        i = bisect_right(seams, word.mid)
        start = round(max(bounds[i], word.start) + offsets[i], 3)
        end = round(min(bounds[i + 1], word.end) + offsets[i], 3)
        if end <= start:
            return []
        out.append(word.model_copy(update={"start": start, "end": end}))
    return out


def consensus(
    words: list[Word],
    primary: Sequence[tuple[str, float, float]] | None,
    compact: Sequence[tuple[str, float, float]] | None,
) -> list[Word]:
    """A text-only polish may change the same spoken verb more than once.

    Require the same correction in two different three-word contexts on
    BOTH timed passes. Keep proper nouns, numbers, punctuation and timing.
    """
    if not primary or not compact:
        return words
    before = [_key(w[0]) for w in primary]
    after = [_key(w[0]) for w in compact]
    polished = [_key(w.text) for w in words]
    contexts = set(zip(before, before[1:], before[2:]))
    proposals = {}
    for tag, i, end, j, stop in SequenceMatcher(
        None, polished, after, autojunk=False
    ).get_opcodes():
        if tag != "replace" or end != i + 1 or stop != j + 1 or not 0 < i < len(words) - 1:
            continue
        a, b = polished[i], after[j]
        if not (
            a.isalpha()
            and b.isalpha()
            and min(len(a), len(b)) >= 5
            and any(
                a.endswith(s) and b.endswith(s)
                for s in ("ал", "ала", "али", "ил", "или", "ить", "ать")
            )
            and _ratio(a, b) >= 0.55
            and words[i].text.islower()
            and compact[j][0].islower()
        ):
            continue
        key = (polished[i - 1], b, polished[i + 1])
        if key in contexts and tuple(after[j - 1 : j + 2]) == key:
            proposals[i] = (a, b, key)
    counts = Counter((a, b) for a, b, _ in set(proposals.values()))
    out = list(words)
    for i, (a, b, _) in proposals.items():
        if counts[a, b] >= 2:
            out[i] = words[i].model_copy(update={"text": words[i].text.replace(a, b)})
    return out


def review_recording(
    audio: np.ndarray, gaps: list[Boundary], result: ASRResult, listen: Listen | None, cfg: Settings
) -> list[Span] | None:
    """Re-listen once on the selected takes if the long decode lost restarts.

    Returning None always leaves the old word timeline intact. The compact
    track is for ASR only: never edit or re-encode the actual video here.
    """
    from src.pipeline import asr, hesitations

    if result.language != "ru" or len(gaps) < 2:
        return None
    heard = result.meta.get("acoustic_words")
    if (
        not heard
        and listen
        and 8 <= len(gaps) <= 48
        and sum(g.head - g.tail >= 1 for g in gaps) >= 4
        and any(w.end - w.start > 1.3 for w in result.words)
    ):
        # Offline path: only an already loaded local decoder, never a new model.
        heard = []
        for a, b in zip(
            [0.0, *(g.out for g in gaps)], [*(g.start for g in gaps), len(audio) / ASR_SAMPLE_RATE]
        ):
            if 0.35 <= b - a <= 7:
                heard.extend((w.start, w.end, w.text) for w in listen(a, b))
    if not heard:
        return None
    cuts = detect(gaps, heard, result.words, listen)
    duration = len(audio) / ASR_SAMPLE_RATE
    if not cuts or sum(b - a for a, b in cuts) > 0.6 * duration:
        return None
    if len(cuts) < 2 and not any(
        w.end - w.start > 1.5 and w.start < cuts[0][1] and w.end > cuts[0][0] for w in result.words
    ):
        return None
    edits = compact_gaps(gaps, cuts, result.meta["speech_spans"], cfg.cut_max_gap)
    if any(
        0 < b - a < cfg.cut_min_segment
        for a, b in zip([0.0, *(b for _, b in edits)], [*(a for a, _ in edits), duration])
    ):
        return None
    sample = hesitations.without_tones(audio, edits)
    if len(sample) < len(audio) * max(0.15, cfg.min_speech_ratio):
        return None
    with tempfile.TemporaryDirectory(prefix="cliply-takes-") as tmp:
        wav = Path(tmp) / "review.wav"
        with wave.open(str(wav), "wb") as out:
            out.setparams((1, 2, ASR_SAMPLE_RATE, 0, "NONE", ""))
            out.writeframes((sample * 32768).clip(-32768, 32767).astype("<i2").tobytes())
        check = asr.transcribe(
            wav,
            language=result.language,
            backend=result.backend,
            model=result.model if result.backend == "faster_whisper" else None,
        )
    if check.meta.get("cost_usd"):
        result.meta["cost_usd"] = round(result.meta.get("cost_usd", 0) + check.meta["cost_usd"], 5)
    if check.language != result.language or not check.words:
        return None
    before = [_key(w.text) for w in result.words]
    after = [_key(w.text) for w in check.words]
    matches = sum(
        m.size for m in SequenceMatcher(None, before, after, autojunk=False).get_matching_blocks()
    )
    if matches < 0.65 * len(after) or matches < 0.4 * len(before):
        return None
    words = restore_clock(check.words, edits, duration)
    if not words or any(not any(b <= w.mid < b + 1.1 for w in words) for _, b in cuts):
        return None
    result.words = consensus(words, result.meta.get("heard_words"), check.meta.get("heard_words"))
    result.meta["take_review"] = len(cuts)
    result.meta["review_edits"] = edits
    return cuts
