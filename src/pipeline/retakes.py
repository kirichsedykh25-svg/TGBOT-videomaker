"""Find adjacent takes, not arbitrary similar sentences anywhere in the script.

The long VAD windows used to protect speech are intentionally not phrase
boundaries. Here a second, shorter VAD pass only proposes boundaries; the
waveform and transcript must independently support the cut.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import groupby, pairwise
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from src.core.edl import Word
from src.core.text import strip_punctuation
from src.pipeline.audio import ASR_SAMPLE_RATE

if TYPE_CHECKING:
    from src.core.config import Settings
    from src.pipeline.asr import ASRResult

Span = tuple[float, float]
Listen = Callable[[float, float], list[Word]]


@dataclass(frozen=True)
class Boundary:
    tail: float  # last sound before the break
    head: float  # first sound after it
    index: int  # first word on the right

    @property
    def out(self) -> float:
        return round(self.head - min(0.10, (self.head - self.tail) * 0.5), 3)

    @property
    def start(self) -> float:
        return round(self.tail + min(0.12, (self.head - self.tail) * 0.5), 3)


def boundaries(audio: np.ndarray, words: Sequence[Word]) -> list[Boundary]:
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    hop = ASR_SAMPLE_RATE // 100
    if len(audio) < ASR_SAMPLE_RATE or not words:
        return []
    frames = audio[: len(audio) // hop * hop].reshape(-1, hop)
    db = 10 * np.log10(np.mean(frames * frames, axis=1) + 1e-10)
    floor, voice = np.percentile(db, [10, 90])
    if voice - floor < 20:
        return []
    threshold = min(-36, voice - 21)
    spans = get_speech_timestamps(
        audio,
        VadOptions(
            threshold=0.72,
            min_speech_duration_ms=100,
            min_silence_duration_ms=95,
            speech_pad_ms=0,
        ),
    )
    result = []
    mids = np.array([w.mid for w in words])
    for prev, nxt in pairwise(spans):
        lo = max(0, prev["end"] // hop - 15)
        hi = min(len(db), nxt["start"] // hop + 12)
        # Find a quiet valley near each side. A missed spoken passage
        # between VAD islands must not be swallowed as part of the gap.
        hot = np.flatnonzero(db[lo:hi] > threshold) + lo
        if not hot.size:
            continue
        edges = [(a + 1, b) for a, b in pairwise(hot) if b - a >= 9]
        if not edges:
            continue
        a, b = max(edges, key=lambda pair: pair[1] - pair[0])
        if (
            abs(a / 100 - prev["end"] / ASR_SAMPLE_RATE) > 0.18
            or abs(b / 100 - nxt["start"] / ASR_SAMPLE_RATE) > 0.32
        ):
            continue
        index = int(np.searchsorted(mids, (a + b) / 200))
        result.append(Boundary(float(a / 100), float(b / 100), index))
    return result


def _key(text: str) -> str:
    return strip_punctuation(text).strip("!?").casefold().replace("ё", "е")


def _repeat(first: list[str], second: list[str], pause: float) -> bool:
    """Only a restart with the same words, not a paraphrase or a list."""
    if not first or len(second) < len(first):
        return False
    if len(first) == 2 and len(second) >= 4:
        return (
            first[0] == second[0] == "если"
            and first[1] in {"я", "мы", "вы", "ты", "вам", "нам", "мне", "тебе"}
            and first[1] in second[1:3]
        )
    if len(first) == 1:
        return (
            len(first[0]) >= 7
            and first[0] == second[0]
            and pause >= 0.28
            and len(second) >= 3
            and second[1] in {"и", "and"}
            and first[0].isalpha()
        )
    if len(first) < 4 or len(set(first)) < 3 or first[0] != second[0]:
        return False
    prefix = second[: len(first)]
    if first == prefix:
        return True
    # An address added on the second attempt, or a moved discourse particle.
    if (
        len(second) > len(first)
        and second[1] in {"друзья", "ребята", "коллеги"}
        and first[1:] == second[2 : len(first) + 1]
    ):
        return True
    # A longer final take can refine a generic object. Do not generalize
    # this to arbitrary nouns: same syntax with another name/number is a list.
    if (
        len(first) >= 8
        and pause >= 1
        and first[:-1] == prefix[:-1]
        and first[-1] in {"видео", "ролик"}
        and len(second) > len(first)
        and prefix[-1] in {"этот", "каждый", "это", "каждое"}
        and second[len(first)] in {"ролик", "видео"}
    ):
        return True
    if first.count("просто") == prefix.count("просто") == 1:
        return [t for t in first if t != "просто"] == [t for t in prefix if t != "просто"]
    return False


def _spans(words: Sequence[Word], breaks: list[Boundary]) -> list[Span]:
    """A chain of failed starts is one edit. Never trim inside a voiced word."""
    tokens = [_key(w.text) for w in words]
    starts = [Boundary(0, 0, 0), *breaks]
    found = []
    for i, left in enumerate(starts[:-1]):
        if found and left.head < found[-1][1]:
            continue
        for k, right in enumerate(starts[i + 1 : i + 6], i + 1):
            a, b = left.index, right.index
            if b >= len(words) or right.tail - left.head > 8 or b - a > 16:
                break
            if b <= a or right.head - right.tail > 5:
                continue
            # An isolated quoted sentence or a chant is not a false start.
            if words[b - 1].text.endswith(("!", "?")) or (
                b - a == 1 and words[b - 1].text.endswith(".")
            ):
                continue
            if any(w.end - w.start > 1.65 for w in words[a:b]):
                continue
            if abs(words[a].start - left.head) > 0.32 or abs(words[b - 1].end - right.tail) > 0.22:
                continue
            if abs(words[b].start - right.head) > 0.5 or words[b].end <= right.head:
                continue
            if a and words[a - 1].end > left.start + 0.03:
                continue
            if any(
                y.start - x.end > 0.65
                and not any(
                    x.end - 0.25 <= gap.tail and gap.head <= y.start + 0.25
                    for gap in starts[i + 1 : k]
                )
                for x, y in pairwise(words[a:b])
            ):
                continue
            if min(words[b].mid - right.out, words[a].mid - left.start) <= 0:
                continue
            if not _repeat(tokens[a:b], tokens[b : b + 20], right.head - right.tail):
                continue
            if any(x.index == y.index for x, y in zip(starts[i:k], starts[i + 1 : k + 1])):
                continue  # an intervening phrase has no transcript
            # If both copies are freestanding, keep the first. Cutting the
            # second preserves the lead-in (and avoids showing both captions
            # when a subtitled source has already highlighted the first one).
            if b == a + 1 and k + 1 < len(starts):
                nxt = starts[k + 1]
                if (
                    nxt.index == b + 1
                    and abs(nxt.tail - words[b].end) <= 0.18
                    and 0.11 <= nxt.head - nxt.tail <= 0.8
                    and words[b + 1].start >= nxt.out
                    and words[a].prob >= 0.65
                    and right.start < words[b].mid < nxt.out
                ):
                    found.append((right.start, nxt.out))
                    break
            start = max(left.start, words[a - 1].end if a else 0)
            if found and left.out == found[-1][1]:
                start = found.pop()[0]
            found.append((start, right.out))
            break
    return found


def _realign(original: Sequence[Word], heard: Sequence[Word]) -> list[Word]:
    """Re-time only an exact transcript; allow ASR to split a compound word."""
    out = []
    i = 0
    for word in original:
        start = i
        key = _key(word.text)
        token = ""
        while len(token) < len(key) and i < len(heard):
            token += _key(heard[i].text)
            i += 1
        if not key or token != key:
            return []
        out.append(word.model_copy(update={"start": heard[start].start, "end": heard[i - 1].end}))
    return out if i == len(heard) else []


def _fragment(heard: Sequence[Word], target: str) -> bool:
    if not heard or len(heard) < 2:
        return False
    # A broken syllable at the end of a false start is often decoded as
    # another short word. Never forgive an arbitrary complete extra word.
    broken = heard[-1].text.endswith(("...", "…")) and heard[-1].prob < 0.75
    if broken:
        heard = heard[:-1]
    part = "".join(_key(w.text) for w in heard)
    if target.startswith(part):
        return len(part) >= 6
    # Two decodes may disagree on one unstressed vowel just before
    # the aborted syllable. No tolerance for names, digits or negation.
    if not broken or len(heard) < 4 or len(part) < 16 or heard[-1].prob >= 0.8:
        return False
    if len(target) < len(part) or not part.isalpha() or not heard[-1].text.islower():
        return False
    differences = [i for i, (a, b) in enumerate(zip(part, target)) if a != b]
    vowels = "аеёиоуыэюя"
    return (
        len(differences) == 1
        and differences[0] >= len(part) - 2
        and part[differences[0]] in vowels
        and target[differences[0]] in vowels
    )


def _expanded_take(first: Sequence[Word], second: Sequence[Word]) -> bool:
    """A full sentence followed by a failed start and a longer version.

    Require the entire first take in the same order. Permit one relative
    clause in the new one, never a change in a number, name or negation.
    """
    if not 8 <= len(first) <= len(second) <= 16:
        return False
    equivalents = {"этот": "это", "эта": "это", "ролик": "видео"}
    a, b = [
        [equivalents.get(k, k) for k in map(_key, (w.text for w in seq))] for seq in (first, second)
    ]
    if a == b:
        return True
    extra = len(b) - len(a)
    return 1 <= extra <= 5 and any(
        b[i] in {"который", "которая", "которое", "которые", "which", "that", "who"}
        and all(
            t.isalpha() and t not in {"не", "ни", "нет", "без", "not", "no", "never"}
            for t in b[i : i + extra]
        )
        and b[:i] + b[i + extra :] == a
        for i in range(4, len(a) - 2)
    )


def _collapsed(words: list[Word], breaks: list[Boundary], listen: Listen) -> list[Span]:
    """When ASR merged failed starts, verify each attempt in isolation.

    Recover timings of the *same* words on the complete take. Unknown speech,
    including another language, is not evidence of a failed take.
    """
    cuts = []
    for i, current in enumerate(breaks[1:-1], 1):
        following = breaks[i + 1]
        if not 0.7 <= following.tail - current.head <= 5:
            continue
        if not any(
            w.start < current.tail and w.end > current.head and w.end - w.start > 1.2
            for w in words[max(0, current.index - 1) : current.index + 1]
        ):
            continue
        final = listen(current.out, following.start)
        if len(final) < 3 or np.mean([w.prob for w in final]) < 0.7:
            continue
        end = following.index
        for j in range(i - 1, max(-1, i - 4), -1):
            left = breaks[j]
            if current.head - left.head > 7:
                break
            aligned = _realign(words[left.index : end], final)
            if (
                not aligned
                or aligned[0].start < current.out
                or aligned[-1].end > following.start
                or any(w.end <= w.start for w in aligned)
                or any(x.end > y.start for x, y in pairwise(aligned))
            ):
                continue
            target = "".join(_key(w.text) for w in aligned)
            if not all(
                _fragment(listen(a.out, b.start), target)
                for a, b in zip(breaks[j:i], breaks[j + 1 : i + 1])
            ):
                break
            if (left.index and words[left.index - 1].end > left.start) or (
                end < len(words) and words[end].start < aligned[-1].end
            ):
                break
            words[left.index : end] = aligned
            # The aborted take can itself follow a full first version.
            start = left.start
            for earlier in breaks[max(0, j - 3) : j]:
                part = words[earlier.index : left.index]
                if (
                    part
                    and left.tail - earlier.head <= 6
                    and abs(part[0].start - earlier.head) < 0.2
                    and abs(part[-1].end - left.tail) < 0.2
                    and (not earlier.index or words[earlier.index - 1].end <= earlier.start)
                    and _expanded_take(part, aligned)
                ):
                    start = earlier.start
                    break
            # After a series of takes a long pre-roll can show the end
            # of the rejected shot. Keep the attack, not the whole pause.
            resume = current.out
            if start < left.start and aligned[0].end > current.head + 0.04:
                resume = max(resume, round(current.head - 0.03, 3))
                aligned[0].start = max(aligned[0].start, resume)
            cuts.append((start, resume))
            break
    return cuts


def _mic_check(words: Sequence[Word], breaks: list[Boundary], listen: Listen) -> list[Span]:
    """An uncaptioned sequence of attempts ending in a microphone check.

    A gap in ASR alone is never silence. Require two attempts at the *next*
    phrase, then an explicit count-in and no other content.
    """
    found = []
    for idx, group in groupby(breaks, key=lambda x: x.index):
        run = list(group)
        if len(run) < 4 or not 0 < idx < len(words) - 1:
            continue
        a, b = run[0], run[-1]
        if not 2 < b.head - a.tail < 7 or words[idx - 1].end > a.start or words[idx].start < b.out:
            continue
        heard = listen(round(a.tail + 0.2, 3), round(b.head - 0.2, 3))
        tokens = [_key(w.text) for w in heard]
        if len(tokens) < 7 or tokens[-3:] not in (["раз"] * 3, ["one"] * 3):
            continue
        attempt = tokens[:-3]
        if attempt.count(attempt[0]) != 2 or len(attempt[0]) < 6:
            continue
        split = attempt.index(attempt[0], 1)
        target = _key(words[idx].text) + _key(words[idx + 1].text)
        restart = "".join(attempt[split:])
        if (
            split >= 2
            and restart.startswith("".join(attempt[:split]))
            and SequenceMatcher(None, target, restart).ratio() >= 0.82
            and all(t.isalpha() and t not in {"не", "нет", "not", "never"} for t in attempt)
        ):
            found.append((a.start, b.out))
    return found


def _single_restarts(words: list[Word], breaks: list[Boundary], listen: Listen) -> list[Span]:
    """ASR may hide a repeated word inside the next word's duration.

    Demand two timed instances plus two matching neighbours in a short
    independent decode. Keep the second instance, re-time its neighbour.
    """
    found = []
    for left, right in pairwise(breaks):
        i = left.index
        if right.index != i + 1 or i + 2 >= len(words):
            continue
        first, stretched, following = words[i : i + 3]
        key = _key(first.text)
        if (
            not key.isalpha()
            or len(key) < 5
            or first.text.endswith(("!", "?", "."))
            or key == _key(stretched.text)
            or abs(first.start - left.head) > 0.15
            or abs(first.end - right.tail) > 0.15
            or right.head - right.tail > 0.6
            or not 0.35 <= right.tail - left.head <= 1.1
            or not 0.85 <= stretched.end - right.head <= 2
            or following.end - left.out > 4
            or (i and words[i - 1].end > left.start)
        ):
            continue
        heard = listen(left.out, round(following.end + 0.12, 3))
        expected = [key, key, _key(stretched.text), _key(following.text)]
        if [_key(w.text) for w in heard[:4]] != expected:
            continue
        old, new, next_word = heard[:3]
        if (
            min(old.prob, new.prob, next_word.prob) < 0.65
            or abs(old.start - left.head) > 0.18
            or abs(old.end - right.tail) > 0.12
            or abs(new.start - right.head) > 0.14
            or new.end < right.head + 0.12
            or abs(next_word.end - stretched.end) > 0.16
            or new.end > stretched.end - 0.08
        ):
            continue
        first.start, first.end = right.head, new.end
        stretched.start = new.end
        found.append((left.start, right.out))
    return found


def analyze(
    audio: np.ndarray, original: list[Word], listen: Listen | None = None,
    *, breaks: list[Boundary] | None = None,
) -> tuple[list[Word], list[Span]]:
    if breaks is None:
        breaks = boundaries(audio, original)
    words = [w.model_copy() for w in original]
    confirmed = _collapsed(words, breaks, listen) if listen else []
    if listen:
        confirmed += _mic_check(words, breaks, listen)
        confirmed += _single_restarts(words, breaks, listen)
    confirmed += _spans(words, breaks)
    # Fail closed if two hypotheses disagree about the retained take.
    confirmed.sort()
    if (
        any(b > c for (_, b), (c, _) in pairwise(confirmed))
        or sum(b - a for a, b in confirmed) > len(audio) / ASR_SAMPLE_RATE * 0.6
    ):
        return original, []
    return words, confirmed


def review(src: Path, result: ASRResult, *, cfg: Settings | None = None) -> list[Span]:
    """Confirm recording attempts before the director sees a cleaned transcript."""
    import logging

    from faster_whisper.audio import decode_audio

    from src.core.config import settings
    from src.pipeline import take_review
    from src.pipeline.asr import _LOCAL_ASR_LOCK, _local_model

    audio = decode_audio(str(src), sampling_rate=ASR_SAMPLE_RATE)
    cache: dict[Span, list[Word]] = {}

    def listen(start: float, end: float) -> list[Word]:
        nonlocal remaining
        if (start, end) in cache:
            return cache[start, end]
        if not remaining or not 0 < end - start <= 7:
            return []
        remaining -= 1
        sample = audio[round(start * ASR_SAMPLE_RATE) : round(end * ASR_SAMPLE_RATE)]
        with _LOCAL_ASR_LOCK:
            segments, _ = _local_model(result.model).transcribe(
                sample,
                language=result.language,
                word_timestamps=True,
                beam_size=3,
                condition_on_previous_text=False,
            )
            cache[start, end] = [
                Word(
                    idx=i,
                    text=w.word.strip(),
                    start=round(w.start + start, 3),
                    end=round(w.end + start, 3),
                    prob=w.probability,
                )
                for segment in segments
                for i, w in enumerate(segment.words or ())
            ]

            return cache[start, end]

    gaps = boundaries(audio, result.words)
    local = listen if result.backend == "faster_whisper" else None
    if len(gaps) <= 48:
        remaining = len(gaps) + 4
        try:
            verified = take_review.review_recording(audio, gaps, result, local, cfg or settings)
            if verified:
                return verified
        except Exception as exc:  # noqa: BLE001 — keep the primary transcript on API/VAD failure
            logging.getLogger(__name__).warning("повторный проход по дублям пропущен: %s", type(exc).__name__)
    remaining = 8
    words, cuts = analyze(audio, result.words, local, breaks=gaps)
    result.words = take_review.trim_false_holds(words, gaps, result.meta.get("speech_spans", ()))
    return cuts
