"""Rigid camera matching. A view maps the entire frame, never individual facial features."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

import cv2
import numpy as np


@dataclass
class View:
    start: list[float]
    end: list[float]


def _transform(a: np.ndarray, b: np.ndarray):
    """Estimate a similarity around the speaker; reject unrelated camera angles."""
    h, w = a.shape
    mask = np.zeros_like(a)
    mask[round(0.21 * h) : round(0.55 * h), round(0.21 * w) : round(0.79 * w)] = 255
    p = cv2.goodFeaturesToTrack(a, 160, 0.008, 5, mask=mask)
    if p is None or len(p) < 12:
        return None
    q, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(21, 21), maxLevel=3)
    good = ok.ravel() > 0
    if good.sum() < 12:
        return None
    m, inliers = cv2.estimateAffinePartial2D(p[good], q[good], ransacReprojThreshold=2.5)
    if m is None or inliers.sum() < max(12, len(p) * 0.15):
        return None
    scale = math.hypot(*m[0, :2])
    angle = math.atan2(m[1, 0], m[0, 0])
    if not 0.72 < scale < 1.35 or abs(angle) > 0.23:
        return None
    center = np.array([w * 0.5, h * 0.38])
    shift = m[:, :2] @ center + m[:, 2] - center
    if np.linalg.norm(shift) > 0.18 * w:
        return None
    return np.array([*shift, math.log(scale), angle])


def flash_ranges(frames: Sequence[np.ndarray]) -> list[tuple[int, int]]:
    """One to three frames of zoom followed immediately by the inverse zoom."""
    spikes = []
    for i in range(1, len(frames) - 3):
        if spikes and i <= spikes[-1][1] + 3:
            continue
        before = frames[i - 1]
        if cv2.absdiff(before, frames[i]).mean() < 10:
            continue
        up = _transform(before, frames[i])
        if up is None or up[2] < 0.085:
            continue
        for end in range(i + 1, i + 4):
            if cv2.absdiff(frames[end - 1], frames[end]).mean() < 10:
                continue
            down = _transform(frames[end - 1], frames[end])
            if down is None or down[2] > -0.075 or abs(down[2] + up[2]) > 0.06:
                continue
            direct = _transform(before, frames[end])
            if direct is not None and abs(direct[2]) < min(0.11, up[2]):
                spikes.append((i, end))
                break
    return spikes


def _corners(shift, w, h, factor):
    """Interpolate in similarity space. Limit adjustment before any edge comes into view."""
    origin = np.array([w * 0.5, h * 0.38])
    extent = np.array([w, h])
    corners = np.array([[0.0, 0.0], [w, 0.0], [0.0, h], [w, h]])
    base = (corners - extent / 2) * factor + extent / 2
    dx, dy, zoom, angle = shift
    c, s = math.exp(zoom) * math.cos(angle), math.exp(zoom) * math.sin(angle)
    target = (base - origin) @ np.array([[c, s], [-s, c]]) + origin + [dx, dy]
    delta = target - base
    room = np.where(delta > 0, extent - base, base)
    fraction = min(1.0, float(np.min(room / np.maximum(abs(delta), 1e-9))))
    return ((base + fraction * delta) / extent).clip(0, 1).ravel().tolist()


def _balance(left: np.ndarray, right: np.ndarray, change: np.ndarray, factor: float) -> np.ndarray:
    """A head tilt isn't necessarily camera roll. Avoid throwing the background
    across the frame just to make the eyes line up.
    """
    h, w = left.shape

    def preview(frame, delta):
        corners = np.array(_corners(delta, w, h, factor)).reshape(4, 2)
        dest = np.array([[0, 0], [w, 0], [0, h]], dtype=np.float32)
        matrix = cv2.getAffineTransform((corners[:3] * [w, h]).astype(np.float32), dest)
        return cv2.warpAffine(frame, matrix, (w, h))

    def error(delta):
        diff = cv2.absdiff(preview(left, -0.46 * delta), preview(right, 0.46 * delta))
        return (
            diff[: h // 5].mean(),
            diff.mean(),
            diff[h // 5 : 11 * h // 20, w // 5 : 4 * w // 5].mean(),
        )

    bg, whole, face = error(change)
    raw_bg, raw_whole, _ = error(change * 0)
    if bg > raw_bg + 7 and whole > raw_whole + 3:
        softer = change * np.array([0.85, 0.85, 0.5, 0])
        top, all_pixels, center = error(softer)
        if top < bg - 4 and all_pixels < whole and center < face + 2:
            return softer
    return change


def _face_center(frame: np.ndarray) -> np.ndarray | None:
    from src.pipeline.cover import _face_finder

    finder = _face_finder()
    if finder.name != "yunet":
        return None
    faces = finder.find(cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR))
    if len(faces) != 1 or faces[0].score < 0.85 or not faces[0].eyes or not faces[0].nose:
        return None
    face = faces[0]
    return 0.7 * np.mean(face.eyes, axis=0) + 0.3 * np.asarray(face.nose)


def _entry(previous, frames):
    """A matched first frame can conceal a fast head return immediately behind it."""
    centers = [_face_center(f) for f in (previous, *frames)]
    if any(c is None for c in centers):
        return None
    width = previous.shape[1]
    movement = centers[-1] - centers[1]
    jump = centers[1] - centers[0]
    if (
        not 0.045 * width < abs(movement[0]) < 0.14 * width
        or abs(movement[1]) > 0.035 * width
        or np.linalg.norm(jump) > 0.04 * width
    ):
        return None
    if any((b - a) @ movement <= 0 for a, b in pairwise(centers[1:])):
        return None
    return float(movement[0])


def _check_anchor(left: np.ndarray, right: np.ndarray, change: np.ndarray) -> np.ndarray:
    """A textured wall can win the feature vote even when the head moves
    the other way. Check the translation against independent landmarks.
    """
    a, b = _face_center(left), _face_center(right)
    if a is None or b is None:
        return change
    travel = b - a
    disagreement = np.abs(travel - change[:2])
    if np.linalg.norm(travel) < left.shape[1] * 0.13 and np.any(
        (disagreement > left.shape[1] * 0.035) & (travel * change[:2] < 0)
    ):
        change = change.copy()
        change[:2] = 0.5 * travel + 0.5 * change[:2]
    return change


def plan_frames(shots: Sequence[Sequence[np.ndarray]], fps: int) -> list[View]:
    h, w = shots[0][0].shape
    changes = [np.zeros(4)]
    for left, right in pairwise(shots):
        d = _transform(left[-1], right[0])
        if d is None:
            d = np.zeros(4)
        elif np.linalg.norm(d) > 1:
            d = _check_anchor(left[-1], right[0], d)
        changes.append(d)
    changes.append(np.zeros(4))
    # Leave room for roll and zoom only when warranted. Flat recordings
    # without a camera move should not be punched in by a fixed 10%.
    strength = max(np.linalg.norm(d * [1, 1, 80, 80]) for d in changes)
    factor = 1.0 - min(0.10, strength * 0.025)
    for k, (a, b) in enumerate(pairwise(shots), 1):
        if abs(changes[k][3]) > 0.03:
            changes[k] = _balance(a[-1], b[0], changes[k], factor)
    return [
        View(_corners(0.46 * left, w, h, factor), _corners(-0.46 * right, w, h, factor))
        for left, right in pairwise(changes)
    ]


@dataclass
class Shot:
    first: int
    stop: int
    before: int
    after: int
    view: View

    def filter(self) -> str:
        count = self.stop - self.first + self.before + self.after
        result = f"trim=start_frame={self.first}:end_frame={self.stop},setpts=PTS-STARTPTS"
        if self.before or self.after:
            result += (
                f",tpad=start={self.before}:start_mode=clone:stop={self.after}:stop_mode=clone"
            )
        # All four corners follow the SAME eased trajectory, so intermediate
        # transforms stay similarities too. No facial or optical-flow morph.
        # perspective's output counter starts at one. Hit both sampled
        # endpoints exactly, including on the short settling shots.
        mix = f"(1-cos(PI*clip((on-1)/{max(1, count - 1)},0,1)))*0.5"
        args = []
        for i, (a, b) in enumerate(zip(self.view.start, self.view.end)):
            size = "WH"[i % 2]
            args.append(f"'{size}*({a:.8f}+({b - a:.8f})*{mix})'")
        return result + ",perspective=" + ":".join(args) + ":eval=frame:interpolation=cubic"


def _roll(left, right):
    """Small video-only roll in a quiet handle. Reject mismatches, held
    frames and expensive changes. The two ranges move by the same amount."""

    def cost(a, b):
        d = _transform(a, b)
        if d is None:
            return 32.0
        h, w = a.shape
        area = cv2.absdiff(a, b)[h // 5 : 3 * h // 5, w // 5 : 4 * w // 5]
        return np.linalg.norm(d * [1, 1, 80, 80]) + 0.45 * area.mean()

    scores = [cost(a, b) + i * 0.9 for i, (a, b) in enumerate(zip(left, right))]
    for i in range(len(scores) - 1):
        if cv2.absdiff(right[i], right[i + 1]).mean() < 0.08:
            scores[i] += 6
    best = int(np.argmin(scores))
    if not best or scores[best] >= scores[0] - 1.5:
        return 0
    # Re-check the winner on the face. The strongest edges in a handheld
    # clip are often a door frame or window moving in the opposite direction.
    delta = _transform(left[best], right[best])
    if delta is None:
        return 0
    face = _check_anchor(left[best], right[best], delta)
    if delta[:2] @ face[:2] < 0.6 * (delta[:2] @ delta[:2]):
        return 0
    return best


def _sweep(window):
    """Follow a fast, sustained movement, not a blink or a scene change."""
    if min(cv2.absdiff(a, b).mean() for a, b in pairwise(window)) < 5.5:
        return None
    steps = [_transform(a, b) for a, b in pairwise(window)]
    if any(step is None for step in steps):
        return None
    move = np.sum(steps, axis=0)
    if abs(move[0]) < 26 or abs(move[3]) < 0.13 or any(d[:2] @ move[:2] < 0 for d in steps):
        return None
    return np.clip(0.18 * move, [-8, -5, -0.02, -0.02], [8, 5, 0.02, 0.02])


def _embedded(window):
    previous, left, right, following = list(window)[-6:-2]
    error = cv2.absdiff(left, right).mean()
    if (
        error < 12
        or cv2.absdiff(previous, left).mean() > error * 0.45
        or cv2.absdiff(right, following).mean() > error * 0.65
    ):
        return False
    delta = _transform(left, right)
    return delta is not None and (np.linalg.norm(delta[:2]) > 12 or abs(delta[2]) > 0.09)


def _inspect(stream, ranges, fps, w, h, rolls=()):
    """One pass. Keep only the boundaries and a short rolling buffer."""
    from collections import deque

    bounds = []
    samples = []
    sweeps = {}
    entries = {}
    cursor = 0
    extra = []
    for index, (first, stop) in enumerate(ranges):
        window = deque(maxlen=10)
        start = first
        prefix = 0
        initial = None
        head = []
        roll = min(round(0.1 * fps), stop - first - 5)
        while cursor < stop:
            raw = stream.read(w * h)
            if len(raw) != w * h:
                return None
            frame = np.frombuffer(raw, np.uint8).reshape(h, w)
            cursor += 1
            if cursor <= first:
                if index in rolls and roll > 0 and len(extra) <= roll:
                    extra.append(frame)
                continue
            if initial is None:
                initial = frame
            if index in rolls and roll > 0 and cursor - first <= roll + 1:
                head.append(frame)
                if len(head) == roll + 1 and len(extra) == len(head):
                    delta = _roll(extra, head)
                    if delta:
                        a, b, c, d = bounds[-1]
                        bounds[-1] = (a, b + delta, c, d)
                        samples[-1] = (samples[-1][0], extra[delta])
                        start += delta
                        initial = head[delta]
            window.append(frame)
            if (
                index
                and cursor - start == 6
                and 24 <= fps <= 36
                and stop - cursor >= fps // 2
                and not prefix
                and start - first <= roll
                and samples
            ) and (move := _entry(samples[-1][-1], list(window)[-6:])):
                entries[len(bounds)] = move
            if len(window) < 10 or cursor - start < max(12, fps // 2) or stop - cursor < fps // 3:
                continue
            if flash := flash_ranges(list(window)[-5:]):
                # A transient zoom inside the INPUT, not an EDL splice. Keep
                # the original PTS: at most two frames of padding per side.
                _, end = flash[0]
                span = end - 1
                left = span // 2
                start_flash = cursor - 4
                bounds.append((start, start_flash, prefix, left))
                samples.append((initial, window[-5]))
                start = start_flash + span
                prefix = span - left
                initial = window[end - 5]
                window.clear()
            elif _embedded(window):
                # An edit baked into the source. Match camera views across
                # it without dropping any of its frames or touching audio.
                split = cursor - 4
                bounds.append((start, split, prefix, 0))
                samples.append((initial, window[-5]))
                start = split
                prefix = 0
                initial = window[-4]
                window.clear()
            elif 24 <= fps <= 60 and (move := _sweep(list(window)[:7])) is not None:
                # Continuous motion: both sides of each knot must use the
                # same view. Favour a gentle follow over a locked head.
                bounds.extend([(start, cursor - 8, prefix, 0), (cursor - 8, cursor, 0, 0)])
                samples.extend([(initial, window[2]), (window[2], window[-1])])
                sweeps[len(bounds) - 1] = move
                start = cursor
                prefix = 0
                initial = None
                window.clear()
            if len(bounds) > 48:
                return None
        if initial is None or not window:
            return None
        bounds.append((start, stop, prefix, 0))
        samples.append((initial, window[-1]))
        extra = [window[-1]]
    if len(bounds) > 48:
        return None
    views = plan_frames(samples, fps)
    for i, move in sweeps.items():
        views[i - 1].end = views[i].start = _corners(-move, w, h, 0.90)
        views[i].end = views[i + 1].start = _corners(move, w, h, 0.90)
    # Match position AND the first few frames of velocity. A single
    # whole-frame pan eases the return without inventing a new head pose.
    for i, travel in sorted(entries.items(), reverse=True):
        a, b, c, d = bounds[i]
        if b - a < 12 or i in sweeps or i - 1 in sweeps:
            continue
        # Keep the alignment already chosen for the cut: translate
        # both views by the same amount, limited by the tighter margin.
        left = np.array(views[i - 1].end).reshape(4, 2)
        right = np.array(views[i].start).reshape(4, 2)
        both = np.concatenate([left[:, 0], right[:, 0]])
        pan = np.clip(-0.24 * travel / w, -both.min(), 1 - both.max())
        left[:, 0] += pan
        right[:, 0] += pan
        views[i - 1].end = left.ravel().tolist()
        start = right.ravel().tolist()
        end = _corners([0.30 * travel, 0, 0, 0], w, h, 0.90)
        views[i].start = end
        views.insert(i, View(start, end))
        bounds[i : i + 1] = [(a, a + 6, c, 0), (a + 6, b, 0, d)]
    if len(bounds) > 48:
        return None
    if not any(c or d for _, _, c, d in bounds) and all(
        v.start == v.end == views[0].start for v in views
    ):
        return None
    result = [Shot(*bound, view) for bound, view in zip(bounds, views)]
    if sum(s.stop - s.first + s.before + s.after for s in result) != sum(b - a for a, b in ranges):
        return None
    return result


def track(src, ranges, fps, width, height, rolls=()):
    import logging
    import subprocess

    from src.core.proc import _ffmpeg_cmd, deadline

    if not 2 <= len(ranges) <= 48 or height < width or ranges[-1][1] > fps * 181:
        return None
    h = 480
    w = 2 * round(width / height * h / 2)
    if w < 160:
        return None
    cmd = _ffmpeg_cmd(
        [
            "-v",
            "error",
            "-i",
            str(src),
            "-an",
            "-vf",
            f"fps={fps},scale={w}:{h}:flags=area,format=gray",
            "-frames:v",
            str(ranges[-1][1]),
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    try:
        with (
            subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc,
            deadline(proc, 180),
        ):
            try:
                plan = _inspect(proc.stdout, ranges, fps, w, h, rolls)
                if plan and proc.wait() == 0:
                    return plan
            finally:
                if proc.poll() is None:
                    proc.kill()
    except (OSError, ValueError, cv2.error, subprocess.SubprocessError) as exc:
        logging.getLogger(__name__).warning("Camera matching unavailable: %s", type(exc).__name__)
    return None
