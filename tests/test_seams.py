"""Склейка не должна двигать неподвижный фон вслед за говорящим."""

import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from src.core.edl import EDL, Cut
from src.pipeline import seams
from src.pipeline.cut import apply_cuts
from src.pipeline.seams import _motion, _warp, _windows


@pytest.mark.parametrize("color_range", ["tv", "pc"])
def test_seam_layer_does_not_recolor_constant_skin_tone(monkeypatch, tmp_path, color_range):
    src = tmp_path / "tone.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0xde9674:s=160x128:r=30:d=3",
        "-f", "lavfi", "-i", "anullsrc=r=48000:d=3", "-c:v", "libx264", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", color_range,
        "-c:a", "aac", str(src),
    ], check=True)
    # Принудительно включаем слой, не завися от распознавания лица и движения.
    monkeypatch.setattr(seams, "_motion", lambda a, b: np.zeros((*a.shape, 2), np.float32))
    edl = EDL.model_construct(cuts=[
        Cut(src_in=0, src_out=1, reason="keep"),
        Cut(src_in=1, src_out=2, reason="drop_silence", match_offset=(0.01, 0)),
        Cut(src_in=2, src_out=3, reason="keep"),
    ])
    dst = apply_cuts(edl, src, tmp_path / "result.mp4", normalize_audio=False)
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(dst), "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1",
    ])
    frames = np.frombuffer(raw, np.uint8).reshape(60, -1)
    assert np.max(np.abs(frames[30].astype(int) - frames[10])) <= 1


def test_curls_move_together_without_moving_the_background(monkeypatch):
    face = SimpleNamespace(eyes=((80, 120), (140, 120)), score=0.99)
    monkeypatch.setattr(seams, "_face_finder", lambda: SimpleNamespace(find=lambda _: [face]))
    gray = np.zeros((260, 220), np.uint8)
    grid = seams._grid(*gray.shape)
    field = np.zeros_like(grid)
    field[32:225, 42:178, 0] = 9
    field[55:80:2, 80:140, 0] += 3
    seams._steady_head(gray, gray, grid, field)
    hair = field[56:78, 90:130, 0]
    assert np.ptp(hair) < 0.7 and abs(hair.mean() - 9) < 0.5
    assert np.max(abs(field[:, :10])) == 0


def test_head_stabilization_yields_to_visible_mouth_motion(monkeypatch):
    face = SimpleNamespace(eyes=((80, 120), (140, 120)), score=0.99)
    monkeypatch.setattr(seams, "_face_finder", lambda: SimpleNamespace(find=lambda _: [face]))
    left = np.full((260, 220), 100, np.uint8)
    right = left.copy()
    mouth = np.random.default_rng(17).integers(30, 190, (30, 50), dtype=np.uint8)
    left[160:190, 80:130] = mouth
    right[160:190, 88:138] = mouth
    grid = seams._grid(*left.shape)
    flow = np.zeros_like(grid)
    flow[154:196, 75:145, 0] = 8
    steady = flow.copy()
    seams._steady_head(left, left, grid, steady)
    seams._steady_head(left, right, grid, flow)
    # Без подтверждения в кадре сильнее привязываемся к общему движению головы.
    assert steady[175, 110, 0] < flow[175, 110, 0] < 8
    error = seams._alignment_error(left, right, grid, flow)
    assert error.mean() < seams._alignment_error(left, right, grid, steady).mean()


def test_motion_stays_local_and_closes_the_gap():
    rng = np.random.default_rng(27)
    left = np.full((240, 320), 85, np.uint8)
    left[:50] = rng.integers(20, 230, (50, 320), dtype=np.uint8)
    right = left.copy()
    subject = rng.integers(70, 220, (100, 100), dtype=np.uint8)
    left[100:200, 90:190] = subject
    right[100:200, 102:202] = subject
    flow = _motion(left, right)
    assert flow is not None

    def apply(frame, amount):
        chroma = np.full((120, 320), 128, np.uint8)
        return _warp(np.vstack([frame, chroma]), flow, amount)[:240]

    a, b = apply(left, -0.48), apply(right, 0.48)
    assert np.array_equal(left[:50], a[:50])
    assert np.array_equal(right[:50], b[:50])
    before = np.abs(left.astype(float) - right).mean()
    after = np.abs(a.astype(float) - b).mean()
    assert after < before * 0.75


def test_static_recording_and_scene_change_do_not_warp():
    black = np.zeros((180, 320), np.uint8)
    assert _motion(black, black) is None
    assert _motion(black, 255 - black) is None


def test_two_short_joins_cannot_overlay_the_same_frame():
    windows = list(_windows([(0, 40), (65, 77), (110, 160)], [True, True], 30))
    assert windows == [(40, 40, 65, 5), (52, 77, 110, 5)]


def test_static_framing_aligns_two_joins_without_moving_the_middle_shot():
    rng = np.random.default_rng(100)
    left, right = rng.integers(0, 256, (2, 320, 180), dtype=np.uint8)
    samples = np.stack([left, np.roll(left, 4, axis=1), right, np.roll(right, -4, axis=1)])
    positions = np.array(seams._fixed_positions(samples)) * (180, 320)
    assert positions.shape == (3, 2)
    assert np.allclose(np.diff(positions[:, 0]), [4, -4])
    assert np.all(positions[:, 1] == 0)
    # Static frames need no drift or zoom, even with a lot of texture.
    assert seams._fixed_positions(np.stack([left, left])) == [(0, 0), (0, 0)]


def test_articulation_only_moves_the_lower_face(monkeypatch):
    face = SimpleNamespace(eyes=((88, 80), (152, 80)), score=.98)
    monkeypatch.setattr(seams, "_face_finder", lambda: SimpleNamespace(find=lambda _: [face]))
    left = np.full((240, 240), 100, np.uint8)
    left[125:157, 98:142] = np.random.default_rng(13).integers(30, 200, (32, 44), np.uint8)
    right = np.roll(left, 2, axis=1)
    frames = np.stack([left, left, right, right])
    field = seams._articulation(frames)
    assert field is not None
    assert not field[:100].any() and not field[:, :60].any()
    assert np.linalg.norm(field, axis=2).max() <= 64 * .15 + .01
    # Continuous motion, scene changes and multiple faces must retain the original frames.
    assert seams._articulation(np.stack([right, left, right, left])) is None
    assert seams._articulation(np.stack([left, left, 255 - left, 255 - left])) is None
    monkeypatch.setattr(seams, "_face_finder", lambda: SimpleNamespace(find=lambda _: [face, face]))
    assert seams._articulation(frames) is None


def test_correct_only_matched_pairs_on_the_actual_rolled_frame_grid():
    from src.pipeline.motion import Shot, View

    flat = [0., 0., 1., 0., 0., 1., 1., 1.]
    view = View(flat, flat)
    # Extra shot boundary from a camera move, then a 2-frame roll, then an unmatched cut.
    moves = [Shot(a, b, 0, 0, view) for a, b in [(0, 9), (9, 32), (62, 90), (120, 150)]]
    ranges = [(0, 30), (60, 90), (120, 150)]
    windows, _ = seams._camera_windows(moves, ranges, [True, False], 30)
    assert windows == [(32, 32, 62, 2)]
    assert not seams._camera_windows(moves, ranges, [False, False], 30)[0]
