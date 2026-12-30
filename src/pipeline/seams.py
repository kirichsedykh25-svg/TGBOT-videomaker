"""Локальная компенсация движения на склейках без панорамирования всего кадра.

В разреженном слое только короткие края планов. В середине планов слой
прозрачен, картинка идёт из исходника. Обычный и отложенный рендер читают
один и тот же слой; звук и длительности от него не зависят.
"""

from __future__ import annotations

import logging
import math
import subprocess
from collections.abc import Iterator, Sequence
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

import av
import cv2
import numpy as np

from src.core.proc import _ffmpeg_cmd, deadline
from src.pipeline.cover import _face_finder
from src.pipeline.motion import Shot

log = logging.getLogger(__name__)

# Максимальный сдвиг по обе стороны стыка: тот же для замера и рендера.
JOIN_PULL = 0.48
LIP_PULL = 0.30  # two frames only, leaving most of the original expression


def frame_ranges(segments: Sequence[tuple[float, float]], fps: int) -> list[tuple[int, int]]:
    """Та же сетка для отбора проб и рендера: округляем накопленное время."""
    elapsed = 0.0
    ranges = []
    for start, end in segments:
        first = round(elapsed * fps)
        elapsed += end - start
        count = max(1, round(elapsed * fps) - first)
        stop = round(end * fps)
        ranges.append((max(0, stop - count), stop))
    return ranges


def _grid(height: int, width: int) -> np.ndarray:
    y, x = np.indices((height, width), dtype=np.float32)
    return np.dstack((x, y))


def _alignment_error(
    left: np.ndarray, right: np.ndarray, grid: np.ndarray, field: np.ndarray
) -> np.ndarray:
    """Разница яркости между последним и первым кадром после выравнивания."""
    shift = JOIN_PULL * field
    a = cv2.remap(left, grid - shift, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    b = cv2.remap(right, grid + shift, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return cv2.absdiff(a, b)


def _steady_head(left: np.ndarray, right: np.ndarray, grid: np.ndarray, field: np.ndarray) -> None:
    """Ограничиваем локальное растяжение волос и лица одним движением головы."""
    finder = _face_finder()
    landmarks = []
    for image in (left, right):
        faces = finder.find(cv2.cvtColor(image, cv2.COLOR_GRAY2BGR))
        if len(faces) != 1 or not faces[0].eyes or faces[0].score < 0.85:
            return
        landmarks.append(faces[0].eyes)

    eyes = np.mean(landmarks, axis=0, dtype=np.float32)
    distance = float(np.linalg.norm(eyes[1] - eyes[0]))
    if distance < 30:
        return
    relative = grid - eyes.mean(axis=0)
    x, y = relative[:, :, 0] / distance, relative[:, :, 1] / distance
    radius = np.hypot(x / 1.23, y / 1.76)
    # Подгоняем перенос, небольшой поворот и единый масштаб по потоку внутри
    # головы. Раздельный масштаб по осям менял бы пропорции лица.
    inside = radius < 0.85
    points = relative[inside][::10]
    flow = field[inside][::10]
    shift = np.median(flow, axis=0)
    residual = flow - shift
    spread = np.sum(points * points)
    scale = np.clip(np.sum(residual * points) / spread, -0.055, 0.055)
    turn = np.sum(residual[:, 1] * points[:, 0] - residual[:, 0] * points[:, 1])
    rotation = np.clip(turn / spread, -0.08, 0.08)
    perpendicular = np.stack((-relative[:, :, 1], relative[:, :, 0]), axis=2)
    common = shift + scale * relative + rotation * perpendicular
    # В волосах важнее сохранить пряди, у рта — артикуляцию. За контуром
    # головы плавно возвращаемся к исходному потоку, не тянем за собой фон.
    blend = np.clip((1.25 - radius) / 0.36, 0, 1)
    blend = blend * blend * (3 - 2 * blend)
    blend *= 0.4 + 0.45 * np.clip(-y * 1.65, 0, 1)
    correction = (common - field) * blend[:, :, None]

    # Общий поворот бережёт кудри, но может разнести губы по разные стороны
    # склейки. Ослабляем его только там, где он ухудшил совпадение кадров.
    # Сравниваем области, а не отдельные пиксели: иначе потянет за собой пряди.
    local_error = _alignment_error(left, right, grid, field)
    steady_error = _alignment_error(left, right, grid, field + correction)
    loss = steady_error.astype(np.float32) - local_error
    loss = cv2.GaussianBlur(loss, (0, 0), min(left.shape) / 32)
    # Вверху оставляем минимум 55% стабилизации, у рта — минимум 20%.
    max_relief = 0.45 + 0.35 * np.clip(y + 0.5, 0, 1)
    relief = np.clip(loss / 5.0, 0, max_relief)
    field += correction * (1 - relief[:, :, None])


def _motion(left: np.ndarray, right: np.ndarray) -> np.ndarray | None:
    """Поле смещений в середине между кадрами, в масштабе пробы."""
    height, width = left.shape
    scale = min(1.0, 864 / max(height, width))
    if scale < 1:
        left, right = (cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                       for frame in (left, right))
    if min(left.shape) < 64:
        return None
    grid = _grid(*left.shape)
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    forward = flow.calc(left, right, None)
    backward = flow.calc(right, left, None)
    # У прямого и обратного потоков разные начала. Сводим их к одной
    # системе координат, чтобы брови и края губ не растягивались на стыке.
    sigma = max(2.0, min(left.shape) / 66)
    field = cv2.GaussianBlur((forward - backward) * 0.5, (0, 0), sigma)
    for _ in range(2):
        a = cv2.remap(forward, grid - field * 0.5, None, cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)
        b = cv2.remap(backward, grid + field * 0.5, None, cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)
        field = cv2.GaussianBlur((a - b) * 0.5, (0, 0), sigma)

    distance = np.linalg.norm(field, axis=2)
    limit = min(left.shape) * 0.13
    if not np.isfinite(distance).all() or np.percentile(distance, 95) > limit:
        return None
    # Убираем шум на неподвижном фоне и ограничиваем выбросы потока.
    weight = np.minimum(np.clip(distance / (sigma * 0.45), 0, 1), limit / np.maximum(distance, 1))
    # На однотонной стене поток унаследовал бы движение головы. Там, где
    # исходные кадры уже совпадают, оставляем пиксели на своих местах.
    difference = cv2.absdiff(left, right).astype(np.float32)
    activity = cv2.GaussianBlur(difference, (0, 0), 2 * sigma)
    weight *= np.clip((activity - 1.0) / 4.0, 0, 1)
    field *= weight[:, :, None]
    _steady_head(left, right, grid, field)
    # При смене сцены или перекрытии лица лучше прямой рез, чем деформация.
    before = difference.mean()
    if before < 1 or _alignment_error(left, right, grid, field).mean() > 0.85 * before:
        return None
    return field


def _warp(yuv: np.ndarray, field: np.ndarray, strength: float) -> np.ndarray:
    """Двигаем пиксели только внутри своего кадра, не подмешивая второй дубль."""
    height, width = yuv.shape[0] * 2 // 3, yuv.shape[1]
    result = np.empty_like(yuv)
    for divisor in (1, 2):
        h, w = height // divisor, width // divisor
        offset = cv2.resize(field, (w, h), interpolation=cv2.INTER_LINEAR)
        offset *= (strength * w / field.shape[1], strength * h / field.shape[0])
        coords = _grid(h, w) + offset
        if divisor == 1:
            planes = [(yuv[:h], result[:h])]
        else:
            planes = zip(yuv[height:].reshape(2, h, w), result[height:].reshape(2, h, w))
        for source, dest in planes:
            cv2.remap(source, coords, None, cv2.INTER_CUBIC, dst=dest, borderMode=cv2.BORDER_REPLICATE)
    return result


def _windows(ranges: list[tuple[int, int]], active: Sequence[bool], fps: int) -> Iterator[tuple[int, int, int, int]]:
    """Центр в результате, края в исходнике и радиус без пересечения с соседями."""
    cursor = 0
    for i, (start, stop) in enumerate(ranges[:-1]):
        cursor += stop - start
        resume, end = ranges[i + 1]
        radius = min(round(fps * 0.26), (stop - start - 1) // 2, (end - resume - 1) // 2)
        if active[i] and radius >= 3 and resume > stop:
            yield cursor, stop, resume, radius


def _camera_windows(
    shots: Sequence[Shot], ranges: list[tuple[int, int]], active: Sequence[bool], fps: int,
) -> tuple[list[tuple[int, int, int, int]], str]:
    """Sample the actual camera cuts, not extra knots, flash repairs or stale EDL times."""
    matched = [
        (left[1], right[0])
        for (left, right), enabled in zip(pairwise(ranges), active)
        if enabled and right[0] - left[1] >= fps * .4
    ]
    cursor = 0
    windows = []
    views = []
    for a, b in pairwise(shots):
        cursor += a.stop - a.first + a.before + a.after
        if a.after or b.before or min(a.stop - a.first, b.stop - b.first) < 6:
            continue
        if not any(0 <= a.stop - stop == b.first - start <= round(.1 * fps)
                   for stop, start in matched):
            continue
        windows.append((cursor, a.stop, b.first, 2))
        views.extend((a.view.end, b.view.start))
    if not windows:
        return [], ""

    # Same FFmpeg sampling as Shot.filter (one-based "on"). Two frames per
    # side: endpoint plus a motion reference. A single filter avoids a
    # full-size map per cut.
    def coordinate(col: int, lo: int, hi: int) -> str:
        if hi - lo == 1:
            return f"{views[lo][col]:.8f}"
        mid = (lo + hi) // 2
        return f"if(lte(on,{2 * mid}),{coordinate(col, lo, mid)},{coordinate(col, mid, hi)})"

    args = [f"'{axis}*({coordinate(i, 0, len(views))})'" for i, axis in enumerate("WH" * 4)]
    return windows, ",perspective=" + ":".join(args) + ":eval=frame:interpolation=cubic"


def _articulation(frames: np.ndarray) -> np.ndarray | None:
    """Soften a residual lip jump only if it exceeds motion on BOTH sides."""
    h, w = frames.shape[1:]
    factor = min(1.0, 768 / max(h, w))
    if factor < 1:
        frames = np.stack([cv2.resize(f, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
                           for f in frames])
    prev, left, right, following = frames
    finder = _face_finder()
    eyes = []
    for gray in (left, right):
        faces = finder.find(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
        if len(faces) != 1 or not faces[0].eyes or faces[0].score < .9:
            return None
        eyes.append(np.asarray(faces[0].eyes, dtype=np.float32))
    anchors = np.mean(eyes, axis=0)
    width = float(np.linalg.norm(anchors[1] - anchors[0]))
    if (not np.isfinite(anchors).all() or width < 44
            or np.max(np.linalg.norm(eyes[0] - eyes[1], axis=1)) > width * .18):
        return None
    # Coordinates in eye distances, including head roll. Keep eyes, hair
    # and the background untouched. Do not blend colours from different takes.
    grid = _grid(*left.shape)
    axis = (anchors[1] - anchors[0]) / width
    rel = (grid - anchors.mean(axis=0)) / width
    x = rel @ axis
    y = rel @ np.array([-axis[1], axis[0]], np.float32)
    radius = np.hypot(x / .86, (y - .94) / .62)
    mouth = radius < .55
    difference = cv2.absdiff(left, right)
    if mouth.sum() < .38 * width**2 or difference.mean() > 18:
        return None
    change = difference[mouth].mean()
    natural = max(cv2.absdiff(prev, left)[mouth].mean(), cv2.absdiff(right, following)[mouth].mean())
    if change < max(12, 1.25 * natural):
        return None
    field = _motion(left, right)
    if field is None or _alignment_error(left, right, grid, field)[mouth].mean() > .68 * change:
        return None
    mask = np.clip((1 - radius) / .43, 0, 1)
    mask *= mask * (3 - 2 * mask)
    length = np.linalg.norm(field, axis=2)
    if np.percentile(length[mouth], 99) > width * .22:
        return None
    field *= (mask * np.minimum(1, .15 * width / np.maximum(length, 1)))[:, :, None]
    # Check all three steps, not just the join. Otherwise the same pop
    # can move out by a frame when the speaker is already in motion.
    a = cv2.remap(left, grid - LIP_PULL * field, None, cv2.INTER_CUBIC)
    b = cv2.remap(right, grid + LIP_PULL * field, None, cv2.INTER_CUBIC)
    if any(cv2.absdiff(u, v)[mouth].mean() > .88 * change
           for u, v in pairwise((prev, a, b, following))):
        return None
    return field


def make_join_layer(
    src: Path, path: Path, segments: list[tuple[float, float]], active: Sequence[bool],
    fps: int, width: int, height: int, *, required: set[int] | None = None,
    moves: Sequence[Shot] | None = None,
) -> bool:
    """Один проход ffmpeg по исходнику, в памяти только один стык."""
    ranges = frame_ranges(segments, fps)
    projection = ""
    if moves:
        windows, projection = _camera_windows(moves, ranges, active, fps)
    else:
        windows = list(_windows(ranges, active, fps))
    # Если хотя бы один край вставки не сошёлся, нужен обычный рез.
    pending = {ranges[i][1] for i in required or ()}
    if not windows or min(width, height) < 64 or width % 2 or height % 2:
        return False
    select = "+".join(f"between(n,{stop-r},{stop-1})+between(n,{resume},{resume+r-1})"
                      for _, stop, resume, r in windows)
    written = 0
    try:
        # Через rawvideo проходят только пиксели. Без матрицы исходника
        # overlay мог повторно преобразовать BT.709 только на краях склеек.
        with av.open(str(src)) as source:
            color = source.streams.video[0].codec_context
            # Never take an 8-bit detour on just two frames of HDR or
            # high-bit-depth footage. Keep the rigid camera match instead.
            if moves and (color.pix_fmt not in {"yuv420p", "yuvj420p"} or width * height > 3840 * 2160):
                return False
            matrix, primaries, transfer = color.colorspace, color.color_primaries, color.color_trc
            color_range = color.color_range
        filters = f"fps={fps},select='{select}'" + projection
        if color_range == 2:  # AVCOL_RANGE_JPEG: не сужать полный диапазон при переходе на yuv420p
            filters += ",scale=out_range=full"
        cmd = _ffmpeg_cmd([
            "-v", "error", "-i", str(src), "-an", "-vf", filters, "-fps_mode", "passthrough",
            "-frames:v", str(sum(2 * radius for _, _, _, radius in windows)),
            "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1",
        ])
        with av.open(str(path), "w", format="matroska") as output:
            stream = output.add_stream("ffv1", rate=fps)
            stream.width, stream.height = width, height
            stream.pix_fmt = "yuva420p"
            stream.codec_context.colorspace = matrix
            stream.codec_context.color_primaries = primaries
            stream.codec_context.color_trc = transfer
            stream.codec_context.color_range = color_range
            stream.thread_count = 2
            blank = av.VideoFrame(width, height, "yuva420p")
            for plane in blank.planes:
                plane.update(bytes(plane.buffer_size))

            def emit(frame: av.VideoFrame, index: int) -> None:
                frame.time_base = Fraction(1, fps)
                frame.pts = index
                output.mux(stream.encode(frame))

            emit(blank, 0)
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc, deadline(proc, 600):
                assert proc.stdout is not None
                try:
                    for at, stop, _, radius in windows:
                        raw = proc.stdout.read(3 * radius * width * height)
                        frames = np.frombuffer(raw, np.uint8).reshape(2 * radius, height * 3 // 2, width)
                        if moves:
                            field = _articulation(frames[:, :height])
                            frames = frames[1:3]
                            radius = 1
                        else:
                            field = _motion(frames[radius - 1, :height], frames[radius, :height])
                        if field is None:
                            continue
                        pending.discard(stop)
                        for i, frame in enumerate(frames):
                            j = i - radius
                            step = j if j >= 0 else -j - 1
                            fade = (1 + math.cos(math.pi * step / radius)) / 2
                            strength = math.copysign((LIP_PULL if moves else JOIN_PULL) * fade, j)
                            pixels = _warp(frame, field, strength)
                            image = av.VideoFrame.from_ndarray(pixels, format="yuv420p")
                            emit(image.reformat(format="yuva420p"), at + j)
                        emit(blank, at + radius)
                        written += 1
                    if proc.wait() != 0:
                        raise RuntimeError("не удалось декодировать края склеек")
                finally:
                    if proc.poll() is None:
                        proc.kill()
            output.mux(stream.encode())
    except Exception as exc:  # noqa: BLE001 — при сбое оставляем прямые резы
        log.warning("компенсация движения пропущена: %s", exc)
        return False
    log.info("локальное выравнивание: %d из %d стыков", written, len(windows))
    return written > 0 and not pending


def _fixed_positions(samples: np.ndarray) -> list[tuple[float, float]]:
    """One translation per shot, jointly fitted to its two actual boundary frames.

    A middle shot cannot pan to satisfy its neighbours. Dynamic programming
    trades off the two joins and always includes a no-crop solution. Coordinates
    are fractions of the input frame, not changes to facial landmarks.
    """
    h, w = samples.shape[1:]
    mx, my = max(1, round(w * .025)), max(1, round(h * .025))
    x, y = np.meshgrid(np.arange(-mx, mx+1), np.arange(-my, my+1))
    x, y = x.ravel(), y.ravel()
    dx = x[:, None] - x[None, :]
    dy = y[:, None] - y[None, :]
    center = .85 * ((x/mx)**2 + (y/my)**2)
    distance = center
    back = []
    # Exclude the frame borders and the subtitle area below the speaker.
    top, bottom = h//5, h*3//5
    x0, x1 = w // 7, w - w // 7
    for left, right in samples.reshape(-1, 2, h, w):
        template = right[top:bottom, x0:x1]
        area = left[top - 2 * my : bottom + 2 * my, x0 - 2 * mx : x1 + 2 * mx]
        error = cv2.matchTemplate(area, template, cv2.TM_SQDIFF)
        rms = np.sqrt(np.maximum(error, 0) / template.size)
        costs = rms[dy + 2 * my, dx + 2 * mx]
        # Do not spoil an already good join to compensate for another.
        costs[costs > rms[2 * my, 2 * mx] + 0.6] = np.inf
        total = distance[:, None] + costs + 0.08 * np.hypot(dx, dy)
        back.append(total.argmin(axis=0))
        distance = center + total.min(axis=0)
    best = [int(distance.argmin())]
    for states in reversed(back):
        best.append(int(states[best[-1]]))
    return [(float(x[i]) / w, float(y[i]) / h) for i in reversed(best)]


def fit_positions(
    src: Path, picture: list[tuple[float, float]], fps: int
) -> list[tuple[float, float]] | None:
    """Read the exact last/first frames on the renderer's CFR grid, including VFR inputs."""
    if not 2 <= len(picture) <= 80:
        return None
    ranges = frame_ranges(picture, fps)
    indices = [k for (_, stop), (start, _) in pairwise(ranges) for k in (stop - 1, start)]
    select = "+".join(f"eq(n,{i})" for i in indices)
    cmd = _ffmpeg_cmd(
        [
            "-v",
            "error",
            "-i",
            str(src),
            "-an",
            "-vf",
            f"fps={fps},select='{select}',scale=180:320:flags=area,format=gray",
            "-fps_mode",
            "passthrough",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    try:
        raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=180)
        frames = np.frombuffer(raw, np.uint8).reshape(len(indices), 320, 180)
        return _fixed_positions(frames)
    except (subprocess.SubprocessError, OSError, ValueError, cv2.error) as exc:
        log.warning("точное сопоставление стыков пропущено: %s", type(exc).__name__)
        return None
