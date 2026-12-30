"""Выход из говорящей головы перед отведением взгляда в паузу."""

from __future__ import annotations

import logging
import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np

from src.core.edl import EDL, MAX_JOIN_SHIFT, Cut
from src.core.text import strip_punctuation
from src.pipeline.cover import _Face, _face_finder

log = logging.getLogger(__name__)

LOOKBACK = 0.5
POSE_LOOKBACK = 0.8  # includes the quiet handle after a sentence
MAX_LEAD = 0.30
RETAKE_LEAD = 0.35  # только при подтверждённой тишине перед повторным дублем
TAIL_PAD = 0.04
MIN_PAD = 0.015  # больше длительности фейда, только за пределами слова и звука


def _eye_change(before: np.ndarray, after: np.ndarray, face: _Face) -> bool:
    """Движение обоих глаз относительно носа за ~65 мс, а не движение камеры."""
    if face.eyes is None or face.nose is None:
        return False
    distance = math.dist(*face.eyes)
    if distance < 44 or face.score < 0.85:
        return False
    radius = round(distance * 0.27)
    height, width = before.shape
    motion = []
    scores = []
    for px, py in (*face.eyes, face.nose):
        x, y = round(px), round(py)
        if min(x, y, width - x, height - y) < 2 * radius:
            return False
        patch = before[y - radius : y + radius, x - radius : x + radius]
        area = after[y - 2 * radius : y + 2 * radius, x - 2 * radius : x + 2 * radius]
        result = cv2.matchTemplate(area, patch, cv2.TM_CCOEFF_NORMED)
        _, score, _, point = cv2.minMaxLoc(result)
        scores.append(score)
        motion.append(np.array(point) - radius)
    # Нос остаётся надёжной опорой, а ОБЕ области глаз меняют вид.
    if scores[2] < 0.93 or max(scores[:2]) > 0.95 or min(scores[:2]) < 0.55:
        return False
    left, right = motion[0] - motion[2], motion[1] - motion[2]
    return min(np.linalg.norm(left), np.linalg.norm(right)) >= 0.018 * distance and (
        left @ right > 0 and np.linalg.norm(left + right) > 0.05 * distance
    )


@dataclass(slots=True)
class _Pose:
    time: float
    center: np.ndarray
    scale: np.ndarray
    patch: np.ndarray
    yaw: float | None = None


def _pose(t: float, gray: np.ndarray, face: _Face) -> _Pose | None:
    """Лицо в координатах кадра и образец в масштабе расстояния между глазами."""
    if not face.eyes or face.score < 0.85:
        return None
    height, width = gray.shape
    center = np.mean(face.eyes, axis=0)
    distance = math.dist(*face.eyes)
    if distance < 44:
        return None
    x, y = center
    left, right = round(x - distance), round(x + distance)
    top, bottom = round(y - 0.4 * distance), round(y + 1.5 * distance)
    if left < 0 or top < 0 or right > width or bottom > height:
        return None
    patch = cv2.resize(gray[top:bottom, left:right], (64, 60), interpolation=cv2.INTER_AREA)
    # Положение носа вдоль линии глаз не зависит от наклона телефона.
    yaw = None
    if face.nose is not None:
        axis = np.subtract(face.eyes[1], face.eyes[0])
        yaw = float((face.nose - center) @ axis / distance**2)
    return _Pose(t, center / (width, height), distance / np.array([width, height]), patch, yaw)


def _offset(before: _Pose, after: _Pose) -> tuple[float, float]:
    """Уточняем положение по глазам и носу: сами ориентиры дрожат при наклоне."""
    delta = before.center - after.center
    corrections = []
    for x, y in ((16, 13), (48, 13), (32, 31)):
        template = before.patch[y - 7 : y + 7, x - 9 : x + 9]
        region = after.patch[y - 13 : y + 13, x - 15 : x + 15]
        scores = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
        _, confidence, _, point = cv2.minMaxLoc(scores)
        if confidence > 0.8:
            corrections.append(np.array(point) - 6)
    if len(corrections) >= 2:
        # В образце расстояние между глазами — 32 пикселя.
        delta -= np.mean(corrections, axis=0) * after.scale / 32
    # Делим поправку между планами. Обрезаем не более 2.5% с каждой стороны.
    dx, dy = np.clip(delta * 0.48, -MAX_JOIN_SHIFT, MAX_JOIN_SHIFT)
    return round(float(dx), 6), round(float(dy), 6)


def _scan(
    src: Path,
    gaps: list[tuple[float, float]],
    fillers: set[float] | None = None,
) -> tuple[dict[float, float], list[_Pose]]:
    """Один проход: движение глаз перед паузой и возможные пары кадров на стыке."""
    finder = _face_finder()
    if finder.name != "yunet":
        return {}, []
    cap = cv2.VideoCapture(str(src))
    history: deque[tuple[float, np.ndarray, _Face]] = deque(maxlen=12)
    departures = {}
    poses = []
    index = 0
    try:
        while index < len(gaps) and cap.grab():
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            while index < len(gaps) and t > gaps[index][1] + 0.45:
                index += 1
                history.clear()
            if index == len(gaps):
                break
            edge, resume = gaps[index]
            outgoing = edge - LOOKBACK <= t < edge and edge not in departures
            inside = (
                0.8 <= resume - edge <= 1.5 or fillers and edge in fillers
            ) and edge <= t <= resume
            if not inside and not edge - POSE_LOOKBACK <= t < edge + 0.28 and t < resume - RETAKE_LEAD - 0.04:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                continue
            scale = min(1.0, 900 / max(frame.shape[:2]))
            if scale < 1:
                frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            faces = finder.find(frame)
            if len(faces) != 1:
                history.clear()
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            pose = _pose(t, gray, faces[0])
            if pose is not None:
                poses.append(pose)
            if not outgoing:
                continue
            while history and t - history[0][0] > 0.085:
                history.popleft()
            history.append((t, gray, faces[0]))
            first, reference, face = history[0]
            if (
                t - first >= 0.045
                and reference.shape == gray.shape
                and _eye_change(reference, gray, face)
            ):
                departures[edge] = t - 0.001
    finally:
        cap.release()
    return departures, poses


def _match(
    poses: list[_Pose], exit_at: float, earliest: float, latest: float, target: float
) -> tuple[float, tuple[float, float] | None]:
    """Сравнить лицо и глаза до/после склейки. Вне коридора тишины не ищем."""
    before = next((p for p in reversed(poses) if p.time < exit_at - 0.001), None)
    if before is None or exit_at - before.time > 0.08:
        return target, None
    best = math.inf
    chosen = None
    for after in poses:
        if not earliest <= after.time <= latest:
            continue
        delta = before.center - after.center
        size_change = abs(math.log(before.scale[0] / after.scale[0]))
        if size_change > 0.17 or np.max(np.abs(delta)) > 0.09:
            continue
        # Сравниваем не фон, а область глаз и артикуляцию после выравнивания лица.
        diff = cv2.absdiff(before.patch, after.patch)
        if diff.mean() > 38:
            continue
        # Смена открытого рта на закрытый особенно заметна даже при совпадении глаз.
        # Небольшой поиск по вертикали учитывает наклон головы.
        mouth = cv2.matchTemplate(
            after.patch[33:59, 17:47], before.patch[39:53, 23:41], cv2.TM_CCOEFF_NORMED
        )
        score = (
            diff.mean()
            + diff[6:21].mean()
            + 28 * (1 - mouth.max())
            + 70 * size_change
            + 180 * np.linalg.norm(delta)
            + 40 * abs(after.time - target)
        )
        if score < best:
            best = score
            chosen = after
    if chosen is None:
        return target, None
    return chosen.time, _offset(before, chosen)


def _pose_distance(a: _Pose, b: _Pose) -> float:
    diff = cv2.absdiff(a.patch, b.patch)
    return float(
        0.6 * diff.mean()
        + 0.4 * diff[5:21].mean()
        + 120 * np.linalg.norm(a.center - b.center)
        + 45 * abs(math.log(a.scale[0] / b.scale[0]))
    )


def _join_cost(a: _Pose, b: _Pose) -> float:
    yaw_a, yaw_b = a.yaw or 0.0, b.yaw or 0.0
    return _pose_distance(a, b) + 80 * abs(yaw_a - yaw_b) + 90 * (abs(yaw_a) + abs(yaw_b))


def _lip_change(a: _Pose, b: _Pose) -> float:
    """Change of articulation, ignoring slight landmark jitter or a nod."""
    def similarity(src: _Pose, dst: _Pose) -> float:
        scores = cv2.matchTemplate(
            dst.patch[31:59, 15:49], src.patch[37:53, 22:42], cv2.TM_CCOEFF_NORMED
        )
        return float(scores.max())

    return 1 - (similarity(a, b) + similarity(b, a)) / 2


def _settled_join(gap: Cut, poses: list[_Pose], room: float) -> None:
    """Use the silent tail of a sentence to leave before a blink or slow turn.

    Compare synchronized pairs, walking back from the existing match. Require
    three good pairs: one flattering frame can be halfway through a blink.
    The incoming run will be shown in full, so stop at a missing or turned face.
    """
    if room < 0.1:
        return
    # The outer sample is evidence only, never permission to exceed room.
    left = [a for a in poses if gap.src_in - room - 0.12 <= a.time < gap.src_in]
    right = [b for b in poses if gap.src_out - room - 0.06 <= b.time <= gap.src_out + 0.001]
    if not right or gap.src_out - right[-1].time > 0.001:
        return

    pairs = []
    for b in reversed(right):
        lead = max(0.0, gap.src_out - b.time)
        at = gap.src_in - lead
        a = next((p for p in reversed(left) if p.time < at - 0.001), None)
        if (
            a is None
            or at - a.time > 0.06
            or a.yaw is None
            or b.yaw is None
            or abs(b.yaw) >= 0.085
            or abs(math.log(a.scale[0] / b.scale[0])) > 0.17
            or np.max(abs(a.center - b.center)) > 0.09
        ):
            break
        if pairs:
            _, previous_a, previous_b, _ = pairs[-1]
            if not (0 < previous_b.time - b.time <= 0.06 and 0 < previous_a.time - a.time <= 0.06):
                break
            # Every frame back to the original entry will play. A good
            # splice must not uncover a flash or a jump later in that run.
            if (
                np.max(abs(previous_b.center - b.center)) > 0.045
                or _pose_distance(previous_b, b) > 38
            ):
                break
        pairs.append((_join_cost(a, b), a, b, lead))

    if len(pairs) < 4:
        return
    baseline, first_a, first_b, _ = pairs[0]
    # Do not trade an expression or lighting mismatch for a better yaw.
    appearance = _pose_distance(first_a, first_b)
    best = min(baseline * 0.8, baseline - 4.0)
    for i, (before, current, after) in enumerate(zip(pairs, pairs[1:], pairs[2:]), 1):
        cost, a, b, lead = current
        # Prefer a stable neighbourhood over a single minimum, then the
        # shortest advance. Neither audio boundaries nor shot speed change.
        score = (before[0] + 2 * cost + after[0]) / 4 + 13 * lead
        # Pairs run backwards. Avoid the last instant of a lip closure
        # followed by an abrupt reopening, even if the eyes match perfectly.
        change = _lip_change(after[1], a)
        if i + 2 < len(pairs) and a.time - pairs[i + 2][1].time <= 0.1:
            change = max(change, _lip_change(pairs[i + 2][1], after[1]))
        change = min(change, _lip_change(a, b))
        score += min(5.0, 55 * max(0.0, change - 0.05))
        if (
            lead <= room
            and max(before[0], cost, after[0]) < baseline
            and score < best
            and _pose_distance(a, b) <= appearance
        ):
            gap.picture_lead = round(lead, 3)
            gap.shot_offset = _offset(a, b)
            best = score


def _real_join(
    gap: Cut,
    poses: list[_Pose],
    *,
    early: float,
    late: float,
    departure: float | None = None,
) -> None:
    """Двигаем только момент смены двух непрерывных планов, звук не трогаем.

    Два независимых «лучших кадра» потребовали бы дорисовать между ними
    недостающее время. Здесь сдвиг один и тот же с обеих сторон.
    """
    left = [p for p in poses if gap.src_in - early - 0.14 <= p.time <= gap.src_in + late]
    right = [p for p in poses if gap.src_out - early <= p.time <= gap.src_out + late + 0.1]
    if not left or not right:
        return
    best = math.inf
    for b in right:
        shift = gap.src_out - b.time
        if shift < -late - 0.035:
            break
        lead = max(-late, min(early, shift))
        at = gap.src_in - lead
        a = next((p for p in reversed(left) if p.time < at - 0.001), None)
        if a is None or at - a.time > 0.06:
            continue
        if np.max(abs(a.center - b.center)) > 0.16 or abs(math.log(a.scale[0] / b.scale[0])) > 0.22:
            continue
        # Учитываем не только сходство, но и сам поворот к экрану.
        score = _join_cost(a, b) + 28 * abs(lead)
        if departure is not None:
            score += 140 * min(0.25, max(0.0, a.time - departure + 0.065))
        if score < best:
            gap.picture_lead = round(lead, 3)
            gap.shot_offset = _offset(a, b)
            best = score


def _match_retake(
    gap: Cut,
    poses: list[_Pose],
    lead_limit: float,
    departure: float | None = None,
    late: float = 0.0,
) -> None:
    _real_join(gap, poses, early=lead_limit, late=late, departure=departure)


def _match_filler(gap: Cut, poses: list[_Pose], room: float) -> None:
    """При большом скачке используем только реальный непрерывный поворот.

    Берём короткую последовательность без изменения скорости. Оба её края
    должны быть лучше исходного стыка. Звук вырезанной заминки не возвращаем.
    """
    if room < 0.1:
        return
    silent = gap.reason == "drop_silence"
    near = [p for p in poses if gap.src_in - LOOKBACK <= p.time <= gap.src_out + 0.08]
    before = [p for p in near if p.time < gap.src_in - (0.001 if silent else 0.015)]
    after = next((p for p in near if p.time >= gap.src_out - 0.015), None)
    if not before or not after or gap.src_in - before[-1].time > 0.08:
        return
    travel = after.center - before[-1].center
    direct = _pose_distance(before[-1], after)
    min_travel = 0.065 if silent else 0.09
    if direct < 38 or np.linalg.norm(travel) < min_travel:
        return
    middle = [p for p in near if gap.src_in + 0.12 < p.time < gap.src_out - 0.12]
    best = min(48.0, direct * 0.8)
    for lead in (0.2, 0.233, 0.267, 0.3):
        # A silent turn starts AFTER the spoken tail. Its duration comes
        # from unused punctuation padding, not from the preceding syllable.
        if lead > (room if silent else room + 0.10):
            continue
        exit_at = gap.src_in if silent else gap.src_in - lead
        left = next((p for p in reversed(before) if p.time < exit_at - 0.001), None)
        if left is None or exit_at - left.time > 0.075:
            continue
        for i, first in enumerate(middle):
            if silent and first.time <= gap.src_in + lead + MIN_PAD:
                continue
            window = [p for p in middle[i:] if p.time < first.time + lead - 0.005]
            if not window or window[-1].time < first.time + lead - 0.06:
                continue
            last = window[-1]
            if (last.center - first.center) @ travel < 0.45 * (travel @ travel):
                continue
            if any(
                b.time - a.time > 0.07 or _pose_distance(a, b) > 38 for a, b in pairwise(window)
            ):
                continue
            a, b = _pose_distance(left, first), _pose_distance(last, after)
            if silent and (
                max(a, b) > 0.60 * direct
                or any(p.yaw is None or abs(p.yaw) > 0.35 for p in window)
                or any(np.linalg.norm(v.center - u.center) > 0.045 for u, v in pairwise(window))
            ):
                continue
            score = max(a, b) + 0.4 * min(a, b)
            if score < best:
                best = score
                gap.picture_lead = lead
                gap.bridge_start = first.time
                # Маркер склейки из реальных кадров: никакого оптического потока.
                gap.shot_offset = (0.0, 0.0)


def _sustained_turn(poses: list[_Pose], left: _Pose, right: _Pose, onset: float) -> bool:
    """A glance that ends before speech resumes should disappear, not be replayed."""
    if left.yaw is None or right.yaw is None or abs(right.yaw - left.yaw) < 0.10:
        return False
    run = [p for p in poses if right.time <= p.time <= right.time + 0.2]
    return (
        len(run) >= 3 and run[-1].time >= max(right.time + 0.12, onset + 0.08)
        and all(b.time - a.time <= 0.06 for a, b in pairwise(run))
        and all(p.yaw is not None and abs(p.yaw - right.yaw) < 0.06 for p in run)
    )


def refine_gaze_cuts(
    edl: EDL, src: Path, speech_edges: Sequence[tuple[float, float]], min_segment: float,
    *, retakes: Sequence[tuple[float, float]] = (),
) -> None:
    """Убираем только хвост паузы. Если взгляд ушёл раньше слова, звук продолжается."""
    if not speech_edges:
        return
    speech_tails = [end for _, end in speech_edges]
    edges = [
        (c.src_in, c.src_out)
        for c in edl.cuts
        if not c.kept and c.duration >= LOOKBACK and c.src_in > 0
    ]
    if not edges:
        return
    try:
        fillers = {
            c.src_in
            for c in edl.cuts
            if c.reason == "drop_filler"
            and (c.src_in, c.src_out) not in retakes
            and not any(c.src_in <= w.mid < c.src_out for w in edl.words)
        }
        # Внутри длинной заминки может быть непрерывный поворот между двумя
        # противоположными положениями. Не берём повторные дубли/чужие реплики.
        search = {
            a
            for a, b in edges
            if a in fillers and 1.5 <= b - a <= 6 and any(a < end <= b for _, end in speech_edges)
        }
        departures, poses = _scan(src, edges, search) if search else _scan(src, edges)
    except Exception as exc:  # noqa: BLE001 — монтаж по звуку уже собран
        log.warning("анализ взгляда пропущен: %s", exc)
        return

    for i, gap in enumerate(edl.cuts):
        if not i or gap.kept or gap.duration < LOOKBACK:
            continue
        previous = edl.cuts[i - 1]
        if not previous.kept or previous.src_out != gap.src_in:
            continue
        if gap.src_in in fillers:
            if i + 1 < len(edl.cuts) and edl.cuts[i + 1].kept:
                _real_join(gap, poses, early=0.0, late=0.0)
                if edl.camera and gap.src_in in search:
                    tail = max(
                        (w.end for w in edl.words if w.end <= gap.src_in), default=previous.src_in
                    )
                    _match_filler(
                        gap, poses, min(previous.duration - min_segment, gap.src_in - tail)
                    )
            continue
        last_sound = max(
            (t for t in speech_tails if previous.src_in < t <= gap.src_in), default=None
        )
        last = next((w for w in reversed(edl.words) if previous.src_in <= w.mid < gap.src_in), None)
        last_word = last.end if last else previous.src_in
        # Sentence padding is measured from ASR, not from the acoustic tail.
        # A small difference between them must not disable the entire pose
        # match. Only use the extra frames when both agree on the last word.
        padded = (
            gap.reason == "drop_silence" and last_sound is not None and last is not None
            and 0 <= gap.src_in - last_word <= LOOKBACK
            and 0 <= last_word - last_sound <= POSE_LOOKBACK - LOOKBACK
            and not any(a < gap.src_in < b for a, b in speech_edges)
        )
        if last_sound is None or (gap.src_in - last_sound > LOOKBACK and not padded):
            if gap.reason == "drop_filler" and edl.camera and i + 1 < len(edl.cuts):
                lead = 0.0
                if gap.src_in in departures and not any(
                    a < gap.src_out < b for a, b in speech_edges
                ):
                    end = max((b for b in speech_tails if b <= gap.src_out), default=gap.src_out)
                    end = max(
                        end, max((w.end for w in edl.words if w.mid < gap.src_out), default=end)
                    )
                    lead = max(
                        0.0,
                        min(
                            RETAKE_LEAD,
                            gap.src_out - end - TAIL_PAD,
                            previous.duration - min_segment,
                        ),
                    )
                # После одиночного повтора можно чуть позже открыть картинку:
                # моргание успеет закончиться, не мелькнёт подпись второго дубля.
                late = 0.0
                dropped = [w for w in edl.words if gap.src_in <= w.mid < gap.src_out]
                if (
                    last
                    and len(dropped) == 1
                    and gap.src_in - last.end >= 0.10
                    and strip_punctuation(last.text).casefold()
                    == strip_punctuation(dropped[0].text).casefold()
                ):
                    late = max(0.0, min(0.14, edl.cuts[i + 1].duration - min_segment))
                _match_retake(gap, poses, lead, None if late else departures.get(gap.src_in), late)
            continue
        # На тишине можно уйти на кадр раньше пика движения. Во время
        # слова оставляем артикуляцию до последнего спокойного кадра.
        departure = departures.get(gap.src_in, gap.src_in)
        if gap.src_in in departures and departure - last_sound > TAIL_PAD:
            departure -= 0.033
        picture = max(departure, previous.src_in + min_segment)
        audio = min(gap.src_in, max(picture, last_sound + TAIL_PAD, last_word + TAIL_PAD))
        # Захватываем только немой предролл следующего плана, не предыдущий дубль.
        if i + 1 < len(edl.cuts) and edl.cuts[i + 1].kept and edl.cuts[i + 1].src_in == gap.src_out:
            following = edl.cuts[i + 1]
            # Не искать похожий кадр, пока оба плана всё ещё смотрят на экран.
            # Убираем только подтверждённую тишину, звук на повороте не режем.
            onset = next((a for a, b in speech_edges if b > gap.src_out), gap.src_out)
            word = next((w.start for w in edl.words if w.mid >= gap.src_out), gap.src_out)
            tail = min(
                gap.src_in,
                max(previous.src_in + min_segment, last_sound + MIN_PAD, last_word + MIN_PAD),
            )
            head = max(
                gap.src_out,
                min(
                    onset - MIN_PAD,
                    word - MIN_PAD,
                    following.src_out - min_segment,
                    gap.src_out + 0.18,
                ),
            )
            left = next((p for p in reversed(poses) if p.time < tail), None)
            right = next((p for p in poses if p.time >= head - 0.015), None)
            if (
                gap.reason == "drop_silence"
                and edl.camera
                and left
                and right
                and tail - left.time < 0.07
                and right.time - head < 0.07
                and max(abs(left.yaw or 0), abs(right.yaw or 0)) >= 0.085
            ):
                # Если в паузе человек действительно перешёл в другую позу,
                # вернём движение, не перепрыгивая с одного профиля на другой.
                # Если он успел вернуться обратно, показывать паузу незачем.
                spare = gap.src_in - tail
                previous.src_out = gap.src_in = round(tail, 3)
                following.src_in = gap.src_out = round(head, 3)
                if (
                    0.8 <= gap.duration <= 1.5 and spare >= 0.2
                    and abs(right.yaw or 0) >= 0.12
                    and _sustained_turn(poses, left, right, onset)
                    and not any(a < gap.src_out and b > gap.src_in for a, b in speech_edges)
                    and not any(w.start < gap.src_out and w.end > gap.src_in for w in edl.words)
                ):
                    _match_filler(gap, poses, spare)
                    if gap.bridge_start is not None:
                        previous.src_out = gap.src_in = round(tail + gap.picture_lead, 3)
                        continue
                _real_join(
                    gap,
                    poses,
                    early=max(0.0, min(0.22, previous.duration - min_segment)),
                    late=max(0.0, min(0.18, following.duration - min_segment)),
                )
                continue
            # При ранней смене картинки лишний запас перед следующим словом
            # может вернуть моргание из паузы. Двигаемся только по тихому краю.
            earliest = gap.src_out
            start = min(onset - TAIL_PAD, word - TAIL_PAD, following.src_out - min_segment)
            if gap.src_in in departures and gap.src_out < start <= gap.src_out + 0.15:
                following.src_in = gap.src_out = round(start, 3)
            occupied = max(
                (w.end for w in edl.words if gap.src_in <= w.mid < gap.src_out), default=gap.src_in
            )
            occupied = max(
                occupied,
                max((t for t in speech_tails if gap.src_in < t < gap.src_out), default=gap.src_in),
            )
            room = max(0.0, gap.src_out - occupied - TAIL_PAD)
            lead = min(MAX_LEAD, room, audio - picture)
            if lead > 0.01:
                gap.picture_lead = round(lead, 3)
            # Выбираем начало следующего плана между исходным запасом и краем
            # звука. Оставляем чуть больше воздуха после конца предложения.
            lead = gap.picture_lead
            normal = gap.src_out - lead
            earliest = max(earliest - lead, occupied + TAIL_PAD, normal - 0.12)
            # Если на границе моргание, используем часть запаса тишины с
            # обеих сторон, не заходя на акустическую границу или слово.
            headroom = min(onset - MIN_PAD, word - MIN_PAD, following.src_out - min_segment)
            allowance = TAIL_PAD - MIN_PAD if gap.src_in in departures else 0.07
            headroom = max(0.0, min(allowance, headroom - gap.src_out))
            tailroom = max(0.0, min(lead, audio - max(last_sound, last_word) - MIN_PAD))
            latest = normal + headroom + tailroom
            sentence = last and last.text.rstrip('»"').endswith((".", "!", "?", "…"))
            target = max(earliest, normal - (0.09 if sentence else 0.025))
            chosen, offset = _match(poses, audio - lead, earliest, latest, target)
            if offset is not None:
                shorten = max(0.0, chosen - normal - headroom)
                gap.picture_lead = round(lead - shorten, 3)
                audio -= shorten
                following.src_in = gap.src_out = round(chosen + gap.picture_lead, 3)
                gap.shot_offset = offset
            if gap.reason == "drop_silence" and edl.camera:
                # Моргание выглядит как отвод глаз. Если поза уже вернулась,
                # сравним шов после моргания вместо раннего ухода на немой рот.
                if gap.picture_lead > 0.15:
                    gap.src_in = round(audio, 3)
                    _real_join(gap, poses, early=gap.picture_lead, late=0.0)
                elif (
                    offset is not None
                    and not gap.picture_lead
                    and last is not None
                    and gap.src_in not in departures
                    and occupied == gap.src_in
                    and not any(a < gap.src_out and b > audio for a, b in speech_edges)
                ):
                    # No departure detected: only move the picture inside two
                    # quiet handles, never across the last syllable or a take.
                    quiet = min(
                        MAX_LEAD,
                        room,
                        audio - max(last_sound, last_word) - TAIL_PAD,
                        audio - previous.src_in - min_segment,
                    )
                    _settled_join(gap, poses, quiet)
        previous.src_out = gap.src_in = round(audio, 3)
