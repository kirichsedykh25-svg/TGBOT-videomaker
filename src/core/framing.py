"""Крупность по кускам: EDL → интервалы на выходном таймлайне.

Чистая арифметика без ffmpeg и без OpenCV. Жила она в `pipeline/crop.py`, но
нужна двум потребителям сразу: кроп по этим интервалам меняет окно, а камера
рендера (`core/camera.py`) по ним же ведёт наезд. Границы обязаны совпасть
кадр в кадр — поэтому формула одна, и лежит она в `core`, а не дублируется.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from itertools import pairwise
from typing import Any

from src.core.edl import EDL

Span = tuple[float, float, str]


def matched_starts(edl: EDL) -> set[float]:
    """Only count intact matches; manual edits can move or remove either edge."""
    if not edl.camera or edl.split_until is not None:
        return set()
    joins = {(c.src_in, c.src_out) for c in edl.cuts if not c.kept and c.shot_offset is not None}
    kept = sorted(edl.kept_cuts, key=lambda c: c.src_in)
    return {b.src_in for a, b in pairwise(kept) if (a.src_out, b.src_in) in joins}


def continuous_framing(edl: EDL) -> bool:
    """Repeated face matches indicate a single camera, not a shot/reverse shot."""
    matched = len(matched_starts(edl))
    return matched >= 3 and matched * 2 > len(edl.kept_cuts) - 1


def picture_advances(edl: EDL) -> dict[float, float]:
    """Начало следующего куска → опережение. После ручной правки стыка оно снимается."""
    leads = {(c.src_in, c.src_out): c.picture_lead for c in edl.cuts if not c.kept and c.picture_lead}
    if not leads:
        return {}
    kept = sorted(edl.kept_cuts, key=lambda c: c.src_in)
    out = {}
    for previous, following in pairwise(kept):
        lead = leads.get((previous.src_out, following.src_in), 0.0)
        # Два сдвига не должны съесть весь короткий план между ними.
        before = previous.duration + out.get(previous.src_in, 0.0)
        available = before if lead > 0 else following.duration
        if 0 < abs(lead) < min(available, following.src_in - previous.src_out):
            out[following.src_in] = lead
    return out


def no_punch() -> bool:
    """Выключатель «без укрупнений вообще»: `FRAMING_NO_PUNCH=1` в окружении.

    Для роликов с ОДНИМ человеком, когда нужен кадр 1:1 с исходником: кроп берёт
    наибольшее окно и не меняет его на резах, камера рендера не едет и не
    наезжает, переходы не масштабируют кадр. Кадру на двоих выключатель не
    нужен — там это правило, а не настройка (`as_shot`). Читается из окружения,
    а не из настроек ролика: это решение владельца сервиса на все ролики сразу.
    """
    return os.environ.get("FRAMING_NO_PUNCH", "0").strip().lower() in ("1", "true", "yes", "on")


def as_shot(track: Any = None) -> bool:
    """Снимать ли ролик «как снято», без единого укрупнения.

    Да — когда в кадре двое и больше (`FaceTrack.group`: укрупнение на одного
    отрезает второго, а наезд на слово читается как потеря собеседника) или
    когда укрупнения выключены целиком (`no_punch`). Спрашивают одно и то же
    камера (`core/camera.py`) и переходы (`core/transitions.py`).
    """
    return no_punch() or bool(getattr(track, "group", False))


def _merge_spans(spans: Sequence[Span]) -> list[Span]:
    out: list[Span] = []
    for start, end, framing in spans:
        if end - start <= 1e-6:
            continue
        if out and out[-1][2] == framing and abs(out[-1][1] - start) < 1e-6:
            out[-1] = (out[-1][0], end, framing)
        else:
            out.append((start, end, framing))
    return out


def framing_spans(edl: EDL, *, applied_cuts: bool = True) -> list[Span]:
    """EDL → интервалы крупности в том времени, которое увидит `autocrop`.

    Кроп работает уже после нарезки, поэтому времена нужны выходные: kept-куски
    склеены встык, дырок между ними нет.

    `applied_cuts=False` значит, что паузы не вырезаны и настоящих резов в
    картинке нет вообще. Тогда любая смена крупности пришлась бы на середину
    непрерывного плана и читалась бы как самопроизвольный зум — весь ролик
    снимаем одной крупностью.
    """
    kept = sorted(edl.kept_cuts, key=lambda c: c.src_in)
    if not kept:
        return []
    if not applied_cuts:
        return [(0.0, edl.source_duration, "wide")]
    if continuous_framing(edl):
        # The cut pass already matched position and scale. A new punch or
        # resetting drift on each take would reintroduce a jump at its seam.
        return [(0.0, edl.out_duration, "wide")]
    spans: list[Span] = []
    advances = picture_advances(edl)
    acc = 0.0
    for i, c in enumerate(kept):
        start = acc - advances.get(c.src_in, 0.0)
        acc += c.duration
        end = acc - advances.get(kept[i + 1].src_in, 0.0) if i + 1 < len(kept) else acc
        spans.append((start, end, c.framing))
    return _merge_spans(spans)


# Насколько покрытие может разойтись с фактической длительностью, чтобы разницу
# можно было считать накопленным округлением кадров, а не другим таймлайном.
SPAN_DRIFT_TOLERANCE = 0.05


def _fit_spans(spans: Sequence[Span], duration: float) -> list[Span]:
    """Границы крупности — на кадровую сетку файла, который увидит кроп.

    `framing_spans` складывает ТОЧНЫЕ длительности EDL, а `cut.py` режет каждый
    кусок фильтром `fps=` и склеивает, то есть каждый кусок округляется до целого
    числа кадров. Ошибка копится по числу резов: на эталонном EDL три kept-куска
    (4.565 + 6.225 + 7.68 = 18.47 с) дают в cut.mp4 445 кадров при 24 fps, то есть
    18.54 с — плюс 1.7 кадра. Раньше эту разницу целиком съедал последний span, а
    все внутренние границы оставались ранними, и смена крупности приходилась не на
    рез, а на несколько кадров ВНУТРЬ предыдущего плана — то есть выглядела
    самопроизвольным зумом, ради запрета которого вся схема и построена.

    Растягиваем покрытие пропорционально: округление набегает примерно поровну на
    кусок, поэтому пропорция раскладывает его обратно почти без остатка. Правка
    применяется только когда расхождение похоже на округление кадров
    (SPAN_DRIFT_TOLERANCE); всё, что больше, — это другой таймлайн, и его честнее
    оставить клипу.
    """
    covered = spans[-1][1] - spans[0][0]
    if covered <= 0 or spans[0][0] > 1e-6:
        return list(spans)
    k = duration / covered
    if abs(k - 1.0) > SPAN_DRIFT_TOLERANCE:
        return list(spans)
    return [(s * k, e * k, f) for s, e, f in spans]


def normalize_spans(spans: Sequence[Span] | None, duration: float) -> list[Span]:
    """Интервалы крупности → непрерывное покрытие [0, duration] без дырок."""
    if duration <= 0:
        return [(0.0, 0.0, "wide")]
    if spans:
        spans = _fit_spans(sorted(spans, key=lambda sp: sp[0]), duration)
    clipped = [
        (max(0.0, s), min(duration, e), f if f in ("wide", "tight") else "wide")
        for s, e, f in sorted(spans or [], key=lambda sp: sp[0])
        if min(duration, e) - max(0.0, s) > 1e-6
    ]
    if not clipped:
        return [(0.0, duration, "wide")]

    out: list[Span] = []
    cursor = 0.0
    for start, end, framing in clipped:
        if start > cursor + 1e-6:
            # Дырку отдаём предыдущей крупности: смена обязана происходить на резе,
            # а в середине куска для неё нет повода.
            out.append((cursor, start, out[-1][2] if out else framing))
        out.append((max(cursor, start), end, framing))
        cursor = end
    if duration - cursor > 1e-6:
        out.append((cursor, duration, out[-1][2]))
    return _merge_spans(out)
