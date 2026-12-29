"""Регрессии рывков: общий масштаб и поворот, а не изменение формы глаз."""

import cv2
import numpy as np

from src.pipeline import motion


def texture():
    return cv2.GaussianBlur(
        np.random.default_rng(45).integers(0, 256, (480, 270), np.uint8), (5, 5), 1
    )


def moved(frame, dx, dy, angle, scale):
    m = cv2.getRotationMatrix2D((135.0, 182.0), angle, scale)
    m[:, 2] += (dx, dy)
    return cv2.warpAffine(frame, m, (270, 480), borderMode=cv2.BORDER_REFLECT)


def test_two_frame_zoom_reverts_but_a_real_new_shot_stays():
    src = texture()
    zoom = moved(src, 9, -6, 0, 1.16)
    assert motion.flash_ranges([src] * 10 + [zoom] * 2 + [src] * 10) == [(10, 12)]
    assert not motion.flash_ranges([src] * 10 + [zoom] * 10)
    assert not motion.flash_ranges([src] * 10 + [255 - src] * 2 + [src] * 10)


def test_rotation_and_translation_at_a_join_are_corrected_together():
    a = texture()
    b = moved(a, 10, -5, 4, 1.04)
    views = motion.plan_frames([[a] * 24, [b] * 24], 30)
    assert len(views) == 2

    def sample(frame, corners):
        xy = np.array(corners).reshape(4, 2)
        assert np.all(xy >= 0) and np.all(xy <= 1)
        pts = (xy * [270, 480]).astype("float32")
        mat = cv2.getAffineTransform(pts[:3], np.array([[0, 0], [270, 0], [0, 480]], np.float32))
        assert np.allclose(
            mat[:, :2].T @ mat[:, :2], np.eye(2) * np.linalg.det(mat[:, :2]), atol=0.001
        )
        return cv2.warpAffine(frame, mat, (270, 480))

    l = sample(a, views[0].end)
    r = sample(b, views[1].start)
    diff = cv2.absdiff(l, r)[95:265, 50:220].mean()
    assert diff < cv2.absdiff(a, b)[95:265, 50:220].mean() * 0.6


def test_embedded_jump_splits_the_view_not_the_audio_timeline():
    from io import BytesIO

    a = texture()
    b = moved(a, 15, -9, 1, 1)
    frames = [a] * 19 + [b] * 20
    shots = motion._inspect(BytesIO(b"".join(f.tobytes() for f in frames)), [(0, 39)], 30, 270, 480)
    assert [(s.first, s.stop, s.before, s.after) for s in shots] == [(0, 19, 0, 0), (19, 39, 0, 0)]


def test_flash_repair_has_exact_frame_count_and_never_replays_the_zoom():
    from io import BytesIO

    a = texture()
    b = moved(a, 9, -6, 0, 1.16)
    frames = [a] * 22 + [b] * 2 + [a] * 24
    shots = motion._inspect(BytesIO(b"".join(f.tobytes() for f in frames)), [(0, 48)], 30, 270, 480)
    assert [(s.first, s.stop) for s in shots] == [(0, 22), (24, 48)]
    assert sum(s.stop - s.first + s.before + s.after for s in shots) == 48


def test_roll_does_not_land_on_a_duplicate_at_a_vfr_boundary():
    a = texture()
    b = moved(a, -9, 4, 0, 1)
    assert motion._roll([a] * 4, [b, b, a, moved(a, 1, 0, 0, 1)]) == 2


def test_small_shakes_do_not_trigger_a_large_crop():
    a = texture()
    b = moved(a, 1, 0, 0, 1)
    view = motion.plan_frames([[a] * 15, [b] * 15], 30)[0]
    assert view.start[0] < 0.02
    assert view.start[2] > 0.98


def test_motion_does_not_cut_a_normal_turn_or_change_its_frame_count():
    from io import BytesIO

    a = texture()
    frames = [a] * 16 + [moved(a, i * 5, 0, i * 2, 1) for i in range(1, 10)]
    frames.extend([frames[-1]] * 16)
    shots = motion._inspect(
        BytesIO(b"".join(t.tobytes() for t in frames)), [(0, len(frames))], 30, 270, 480
    )
    assert len(shots) == 3
    assert sum(s.stop - s.first for s in shots) == len(frames)
    assert shots[0].view.end == shots[1].view.start
    assert shots[1].view.end == shots[2].view.start


def test_disagreeing_landmarks_veto_a_roll(monkeypatch):
    a = texture()
    b = moved(a, -12, 3, 0, 1)
    c = moved(a, 3, 0, 0, 1)
    monkeypatch.setattr(motion, "_check_anchor", lambda l, r, delta: -delta)
    assert motion._roll([a, a], [b, c]) == 0


def test_settling_head_does_not_go_from_rest_to_full_speed_at_cut(monkeypatch):
    frames = [np.full((480, 270), i, np.uint8) for i in range(7)]
    monkeypatch.setattr(
        motion,
        "_face_center",
        lambda frame: np.array(
            [[130, 190], [130, 192], [125, 192], [120, 192], [116, 192], [113, 192], [111, 192]][
                int(frame[0, 0])
            ]
        ),
    )
    change = motion._entry(frames[0], frames[1:])
    assert change is not None and change < -12
    assert motion._entry(frames[0], [frames[1]] * 6) is None
    assert motion._entry(frames[0], frames[1:3] + frames[1:3] * 2) is None
