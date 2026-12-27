"""Выход из говорящей головы перед отведением взгляда в паузу."""

from __future__ import annotations

import logging
import math
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from src.core.edl import EDL, MAX_JOIN_SHIFT, Cut
from src.pipeline.cover import _Face, _face_finder

log = logging.getLogger(__name__)

LOOKBACK = 0.5
MAX_LEAD = 0.30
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
        patch = before[y-radius:y+radius, x-radius:x+radius]
        area = after[y-2*radius:y+2*radius, x-2*radius:x+2*radius]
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
    return _Pose(t, center / (width, height), distance / np.array([width, height]), patch)


def _offset(before: _Pose, after: _Pose) -> tuple[float, float]:
    """Уточняем положение по глазам и носу: сами ориентиры дрожат при наклоне."""
    delta = before.center - after.center
    corrections = []
    for x, y in ((16, 13), (48, 13), (32, 31)):
        template = before.patch[y-7:y+7, x-9:x+9]
        region = after.patch[y-13:y+13, x-15:x+15]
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
    src: Path, gaps: list[tuple[float, float]], fillers: set[float] | None = None,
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
            while index < len(gaps) and t > gaps[index][1] + 0.18:
                index += 1
                history.clear()
            if index == len(gaps):
                break
            edge, resume = gaps[index]
            outgoing = edge - LOOKBACK <= t < edge and edge not in departures
            # Только на подтверждённых заминках просматриваем и середину паузы.
            inside = fillers and edge in fillers and edge - LOOKBACK <= t <= resume
            if not inside and not outgoing and t < resume - MAX_LEAD:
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
            if t - first >= 0.045 and reference.shape == gray.shape and _eye_change(reference, gray, face):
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
        mouth = cv2.matchTemplate(after.patch[33:59, 17:47], before.patch[39:53, 23:41],
                                  cv2.TM_CCOEFF_NORMED)
        score = (diff.mean() + diff[6:21].mean() + 28 * (1 - mouth.max()) + 70 * size_change
                 + 180 * np.linalg.norm(delta) + 40 * abs(after.time - target))
        if score < best:
            best = score
            chosen = after
    if chosen is None:
        return target, None
    return chosen.time, _offset(before, chosen)


def _pose_distance(a: _Pose, b: _Pose) -> float:
    diff = cv2.absdiff(a.patch, b.patch)
    return float(
        0.6 * diff.mean() + 0.4 * diff[5:21].mean()
        + 120 * np.linalg.norm(a.center - b.center)
        + 45 * abs(math.log(a.scale[0] / b.scale[0]))
    )


def _match_filler(gap: Cut, poses: list[_Pose], room: float) -> None:
    """Звук уже проверен на второй расшифровке. Меняем только картинку."""
    near = [p for p in poses if gap.src_in - LOOKBACK <= p.time <= gap.src_out + 0.08]
    before = [p for p in near if p.time < gap.src_in - 0.015]
    after = next((p for p in near if p.time >= gap.src_out - 0.015), None)
    if not before or not after or gap.src_in - before[-1].time > 0.08:
        return
    left = before[-1]
    direct = _pose_distance(left, after)
    if direct < 38:
        gap.match_offset = _offset(left, after)
        return
    # Поворот из удалённой паузы имеет смысл только при заметной смене позы.
    # Не залезаем в предыдущее слово больше чем на пару кадров.
    lead = min(MAX_LEAD, room + 0.10)
    if lead < 0.26 or np.linalg.norm(left.center - after.center) < 0.08:
        return
    exit_pose = next((p for p in reversed(before) if p.time < gap.src_in - lead - 0.015), None)
    if exit_pose is None or gap.src_in - lead - exit_pose.time > 0.08:
        return
    middle = [p for p in near if gap.src_in + 0.12 < p.time < gap.src_out - 0.12]
    best = min(44.0, direct * 0.8)
    for i, first in enumerate(middle):
        # Проверяем непрерывность трека: не подставляем смену сцены или лица.
        window = [p for p in middle[i:] if p.time < first.time + lead - 0.005]
        if not window or window[-1].time - first.time < lead - 0.065:
            continue
        if any(b.time - a.time > 0.07 or _pose_distance(a, b) > 38
               for a, b in zip(window, window[1:])):
            continue
        a, b = _pose_distance(exit_pose, first), _pose_distance(window[-1], after)
        score = max(a, b) + 0.4 * min(a, b)
        if score < best:
            best = score
            gap.picture_lead = round(lead, 3)
            gap.bridge_start = first.time


def refine_gaze_cuts(
    edl: EDL, src: Path, speech_edges: Sequence[tuple[float, float]], min_segment: float
) -> None:
    """Убираем только хвост паузы. Если взгляд ушёл раньше слова, звук продолжается."""
    if not speech_edges:
        return
    speech_tails = [end for _, end in speech_edges]
    edges = [(c.src_in, c.src_out) for c in edl.cuts
             if not c.kept and c.duration >= LOOKBACK and c.src_in > 0]
    if not edges:
        return
    try:
        fillers = {
            c.src_in for c in edl.cuts if c.reason == "drop_filler"
            and not any(c.src_in <= w.mid < c.src_out for w in edl.words)
        }
        departures, poses = _scan(src, edges, fillers) if fillers else _scan(src, edges)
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
                tail = max((w.end for w in edl.words if w.end <= gap.src_in), default=previous.src_in)
                _match_filler(gap, poses, min(previous.duration - min_segment - 0.1, gap.src_in - tail))
            continue
        last_sound = max((t for t in speech_tails if previous.src_in < t <= gap.src_in), default=None)
        if last_sound is None or gap.src_in - last_sound > LOOKBACK:
            continue
        last = next((w for w in reversed(edl.words) if previous.src_in <= w.mid < gap.src_in), None)
        last_word = last.end if last else previous.src_in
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
            # При ранней смене картинки лишний запас перед следующим словом
            # может вернуть моргание из паузы. Двигаемся только по тихому краю.
            earliest = gap.src_out
            onset = next((a for a, b in speech_edges if b > gap.src_out), gap.src_out)
            word = next((w.start for w in edl.words if w.mid >= gap.src_out), gap.src_out)
            start = min(onset - TAIL_PAD, word - TAIL_PAD, following.src_out - min_segment)
            if gap.src_in in departures and gap.src_out < start <= gap.src_out + 0.15:
                following.src_in = gap.src_out = round(start, 3)
            occupied = max((w.end for w in edl.words if gap.src_in <= w.mid < gap.src_out),
                           default=gap.src_in)
            occupied = max(occupied, max((t for t in speech_tails if gap.src_in < t < gap.src_out),
                                         default=gap.src_in))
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
                gap.match_offset = offset
        previous.src_out = gap.src_in = round(audio, 3)
