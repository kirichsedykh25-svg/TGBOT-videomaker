"""Вокализованные паузы, которые Whisper пропустил или разметил как часть слова."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from src.core.edl import Word
from src.pipeline.audio import ASR_SAMPLE_RATE

Span = tuple[float, float]


def _runs(mask: np.ndarray, gap: int) -> list[tuple[int, int]]:
    hot = np.flatnonzero(mask)
    if not hot.size:
        return []
    parts = np.split(hot, np.flatnonzero(np.diff(hot) > gap + 1) + 1)
    return [(int(part[0]), int(part[-1]) + 1) for part in parts]


def _tones(frames: np.ndarray, db: np.ndarray, minimum: int) -> list[tuple[int, int]]:
    """Кадры по 40 мс, шаг 10 мс. Ищем устойчивую гласную на краю реплики."""
    power = np.abs(np.fft.rfft(frames * np.hanning(frames.shape[1]))) ** 2
    # Относительная энергия по полосам: меняется при артикуляции, а не от
    # громкости. Шипящие и атаки согласных не считаем частью заминки.
    bands = np.add.reduceat(power, [2, 10, 18, 31, 51, 69, 92], axis=1)
    levels = 10 * np.log10(bands / (bands.sum(axis=1, keepdims=True) + 1e-12) + 1e-10)
    voiced = (levels[:, -1] < -15) & (db > db.max() - 20)
    vowel = voiced & (levels[:, 2] > -13) & (levels[:, 3] > -19)
    nasal = (levels[:, 0] > -4) & (levels[:, 2] < -12) & (levels[:, -1] < -17)
    if nasal.mean() > 0.85 and np.median(levels[:, 1]) > -19 and len(frames) >= max(minimum, 60):
        return [(0, len(frames))]
    tones = []
    for start, stop in _runs(vowel, 4):
        # На тихую атаку и затухание оставляем до 60 мс вне устойчивого ядра.
        if stop - start < minimum - 6 or np.std(levels[start:stop, :4], axis=0).max() > 4:
            continue
        # У «э-э-м» смыкание губ даёт гул на низких частотах, часто до
        # самой тишины. Но если за ним есть слоги, их начало оставляем.
        tail = nasal[stop:]
        if len(tail) and (tail.mean() > 0.8 or (
            db[stop:].max() < db.max() - 7 and tail.mean() > 0.2
        )):
            stop = len(frames)
        if start <= 10:
            start = 0
        if len(frames) - stop <= 10:
            stop = len(frames)
        if start == 0 or stop == len(frames):
            tones.append((start, stop))
    return tones


def candidates(audio: np.ndarray, min_seconds: float, speech_spans: Sequence[Span]) -> list[Span]:
    """Только гипотезы: удалять их без повторной проверки слов нельзя."""
    hop = ASR_SAMPLE_RATE // 100
    if len(audio) < ASR_SAMPLE_RATE:
        return []
    frames = np.lib.stride_tricks.sliding_window_view(audio, hop * 4)[::hop]
    db = 10 * np.log10(np.mean(frames ** 2, axis=1) + 1e-10)
    floor, speech = np.percentile(db, [10, 90])
    if speech - floor < 20:
        return []
    threshold = min(speech - 20, max(speech - 27, floor + 12))
    islands = [
        (a, b) for a, b in _runs(db > threshold, 15)
        if b - a >= 30 or db[a:b].max() > speech - 12
        or any(x < (b + 3) / 100 and y > a / 100 for x, y in speech_spans)
    ]
    minimum = max(25, round(min_seconds * 100) - 4)
    found = []
    last_tone = -2
    for i, (a, b) in enumerate(islands):
        if not minimum <= b - a <= 800 or db[a:b].max() < speech - 12:
            continue
        for start, stop in _tones(frames[a:b], db[a:b], minimum):
            # До тишины — с запасом, у смычки со словом — до смены тембра.
            left = a + start
            right = a + stop + 1
            if right - left + 3 < minimum and start != 0:
                continue
            if start == 0 and i:
                left = min(left, islands[i - 1][1] + 16)
            if stop == b - a and i + 1 < len(islands):
                right = max(right, islands[i + 1][0] - 12)
            if last_tone == i - 1 and start == 0:
                left = round(found.pop()[0] * 100)
            if stop == b - a:
                last_tone = i
            found.append((left / 100, right / 100))
    return [(a, b) for a, b in found if 0.3 <= a and b <= len(audio) / ASR_SAMPLE_RATE - 0.3]


def without_tones(audio: np.ndarray, cuts: Sequence[Span]) -> np.ndarray:
    """Один пробный звук на все заминки, не по запросу на каждый стык."""
    cursor = 0
    parts = []
    for start, end in cuts:
        parts.append(audio[cursor:round(start * ASR_SAMPLE_RATE)])
        cursor = round(end * ASR_SAMPLE_RATE)
    return np.concatenate([*parts, audio[cursor:]])


def _same_word(first: str, second: str) -> bool:
    if first == second:
        return bool(first)
    # Два распознавания иногда расходятся в одной букве. Никогда не
    # приравниваем числа, короткие слова или слова с разными окончаниями.
    if (min(len(first), len(second)) < 5 or not first.isalpha() or not second.isalpha()
            or first[-2:] != second[-2:] or first[0] != second[0]):
        return False
    vowels = "аеиоуыэюяaeiou"
    if len(first) == len(second):
        diff = [(a, b) for a, b in zip(first, second) if a != b]
        return len(diff) == 1 and diff[0][0] in vowels and diff[0][1] in vowels
    short, long = sorted((first, second), key=len)
    return any(ch in vowels and long[:i] + long[i + 1:] == short for i, ch in enumerate(long))


def verify(
    words: list[Word], heard: list[Word], cuts: Sequence[Span],
) -> tuple[list[Word], list[Span]]:
    """Подтверждаем соседей по обе стороны шва. Текст и индексы не меняются."""
    from src.pipeline.asr import _key

    original = [_key(w.text) for w in words]
    check = [_key(w.text) for w in heard]
    adjusted = [w.model_copy() for w in words]
    confirmed = []
    removed = 0.0
    for start, end in cuts:
        # В пробной записи нет ВСЕХ кандидатов, даже если часть отклонена.
        at = start - removed
        removed += end - start
        j = next((i for i, w in enumerate(heard) if w.end > at + 0.08), len(heard))
        if not 0 < j < len(heard) or heard[j - 1].end < at - 0.6:
            continue
        if min(heard[j - 1].prob, heard[j].prob) < 0.55 or heard[j].start > at + 0.6:
            continue
        # Не принимаем совпадение соседней фразы с теми же словами.
        matches = [
            i for i in range(1, len(words))
            if start - 0.7 <= adjusted[i - 1].end <= start + 0.25
            and start - 0.5 <= adjusted[i].start <= end + 0.7
            and _same_word(original[i - 1], check[j - 1])
            and _same_word(original[i], check[j])
        ]
        if len(matches) != 1:
            continue
        i = matches[0]
        left, right = adjusted[i - 1:i + 1]
        if left.start >= start or right.end > end + 2:
            continue
        if left.end > start and start - left.start < 0.06:
            continue
        if right.start < end < right.end and right.end - end < 0.06:
            continue
        # Метка начала следующей фразы может целиком оказаться на «э-э».
        # Переносим её только вместе с подтверждённым следующим словом.
        if right.end <= end:
            boundary = round(heard[j].end + removed, 3)
            if (i + 1 >= len(words) or j + 1 >= len(heard)
                    or original[i + 1] != check[j + 1]
                    or not end + 0.04 <= boundary <= adjusted[i + 1].end - 0.04):
                continue
            right.end = boundary
            adjusted[i + 1].start = max(adjusted[i + 1].start, boundary)
        left.end = min(left.end, start)
        right.start = max(right.start, end)
        confirmed.append((start, end))
    return adjusted, confirmed
