"""Рез раньше отведения глаз не должен откусывать слог или сдвигать звук."""

from __future__ import annotations

import numpy as np
import pytest

from src.core.edl import EDL, Word, validate_edl
from src.core.framing import framing_spans
from src.core.transitions import cut_times
from src.pipeline import gaze
from src.pipeline.cover import _Face
from src.pipeline.director import deterministic_edl


def test_eye_motion_is_relative_to_the_face():
    # Всё лицо сдвигается вправо на 4 пикселя. Затем зрачки движутся отдельно.
    rng = np.random.default_rng(0)
    before = rng.integers(0, 256, (200, 300), dtype=np.uint8)
    face = _Face(150, 100, 200, 190, 0.95, ((100, 70), (200, 70)), (150, 130))
    moved = np.roll(before, 4, axis=1)
    assert not gaze._eye_change(before, moved, face)
    for x in (100, 200):
        moved[45:95, x-18:x+36] = before[45:95, x-27:x+27]
    assert gaze._eye_change(before, moved, face)


def test_the_picture_can_cut_before_the_last_syllable(monkeypatch, tmp_path):
    words = [
        Word(idx=0, text="первое", start=0, end=1.8),
        Word(idx=1, text="второе", start=4, end=5),
    ]
    edl = deterministic_edl(words, 5.0)
    monkeypatch.setattr(gaze, "_scan", lambda src, gaps: ({gaps[0][0]: 1.72}, []))
    gaze.refine_gaze_cuts(edl, tmp_path / "input.mp4", [(0, 1.85), (3.98, 5)], 0.3)
    assert validate_edl(edl) == []
    left, gap, right = EDL.model_validate_json(edl.model_dump_json()).cuts
    assert left.src_out == gap.src_in == 1.89
    assert gap.src_in - gap.picture_lead == pytest.approx(1.72)
    assert gap.src_out == right.src_in == 3.94
    edl.kept_cuts[-1].framing = "tight"
    at = 1.72
    assert framing_spans(edl)[0][1] == pytest.approx(at)
    assert cut_times(edl, apply_cuts=True, duration=edl.out_duration) == pytest.approx([at])


def test_without_reliable_eyes_or_sound_the_edit_is_unchanged(monkeypatch, tmp_path):
    words = [Word(idx=0, text="фраза", start=0, end=1.3)]
    edl = deterministic_edl(words, 4.0)
    original = edl.model_dump_json()
    monkeypatch.setattr(gaze, "_scan", lambda src, gaps: ({}, []))
    gaze.refine_gaze_cuts(edl, tmp_path / "input.mp4", [(0, 1.4)], 0.3)
    assert edl.model_dump_json() == original
    monkeypatch.setattr(gaze, "_scan", lambda src, gaps: ({gaps[0][0]: 1.2}, []))
    gaze.refine_gaze_cuts(edl, tmp_path / "input.mp4", [], 0.3)
    assert edl.model_dump_json() == original


def test_match_prefers_similar_expression_and_stays_in_the_quiet_window():
    patch = np.random.default_rng(4).integers(20, 210, size=(60, 64), dtype=np.uint8)
    eyes_shut = patch.copy()
    eyes_shut[6:21] = 115
    scale = np.array([0.2, 0.11])
    poses = [
        gaze._Pose(1.96, np.array([0.5, 0.4]), scale, patch),
        gaze._Pose(3.86, np.array([0.5, 0.4]), scale, eyes_shut),
        gaze._Pose(3.91, np.array([0.43, 0.41]), scale, patch),
        gaze._Pose(3.96, np.array([0.5, 0.4]), scale, patch),
    ]
    chosen, offset = gaze._match(poses, 2, 3.8, 3.94, 3.86)
    assert chosen == 3.91
    assert offset == pytest.approx((0.025, -0.0048))
    assert gaze._match(poses, 2, 3.5, 3.75, 3.7) == (3.7, None)


def test_filler_does_not_replay_a_head_turn_from_discarded_footage():
    from src.core.edl import Cut

    def pose(time, x):
        return gaze._Pose(time, np.array([x, .4]), np.array([.23, .12]), np.zeros((60, 64), np.uint8))

    gap = Cut(src_in=2, src_out=4, reason="drop_filler")
    edges = [pose(1.66, .32), pose(1.96, .32), pose(4, .68)]
    turn = [pose(3 + i / 30, .32 + .045 * i) for i in range(9)]
    gaze._real_join(gap, [*edges[:2], *turn, edges[-1]], early=0., late=0.)
    assert (gap.src_in, gap.src_out) == (2, 4)
    assert gap.bridge_start is None and gap.picture_lead == 0
    assert gap.match_offset is None and gap.shot_offset is None


def test_turn_to_screen_is_covered_without_cutting_the_spoken_tail(monkeypatch, tmp_path):
    words = [
        Word(idx=0, text="начало", start=.1, end=1.82),
        Word(idx=1, text="продолжение", start=4.1, end=5),
    ]
    edl = deterministic_edl(words, 5)
    patch = np.random.default_rng(4).integers(10, 223, (60, 64), dtype=np.uint8)

    def pose(time, yaw):
        return gaze._Pose(time, np.array([.5, .4]), np.array([.18, .1]), patch, yaw)

    faces = [pose(i / 30, 0 if i < 64 or i >= 125 else .26)
             for i in [*range(39, 66), *range(117, 135)]]
    monkeypatch.setattr(gaze, "_scan", lambda src, gaps: ({}, faces))
    gaze.refine_gaze_cuts(edl, tmp_path / "test.mp4", [(0, 1.88), (4.05, 5)], .3)
    assert not validate_edl(edl)
    left, gap, right = EDL.model_validate_json(edl.model_dump_json()).cuts
    assert left.src_out == gap.src_in >= 1.88
    assert right.src_in == gap.src_out <= 4.05
    # Фронтальный кадр появляется после начала реплики. Звук уже играет,
    # предыдущий план длится ещё несколько кадров. Время речи не изменилось.
    assert -.18 <= gap.picture_lead < 0
    assert gap.match_offset is None and gap.bridge_start is None
    assert framing_spans(edl)[-1][1] == pytest.approx(edl.out_duration)
    assert cut_times(edl, apply_cuts=True, duration=edl.out_duration) == pytest.approx(
        [left.duration - gap.picture_lead])


def test_retake_can_use_quiet_preroll_but_never_replay_a_spoken_fragment():
    from src.core.edl import Cut

    patch = np.full((60, 64), 110, np.uint8)

    def face(time, x):
        return gaze._Pose(time, np.array([x, .4]), np.array([.22, .12]), patch, .01)

    poses = [face(1.82, .5), face(1.98, .44), face(3.85, .5), face(4, .52)]
    gap = Cut(src_in=2, src_out=4, reason="drop_filler")
    gaze._match_retake(gap, poses, .16)
    assert gap.picture_lead == pytest.approx(.15)
    assert (gap.src_in, gap.src_out) == (2, 4)
    gap = Cut(src_in=2, src_out=4, reason="drop_filler")
    gaze._match_retake(gap, poses, .05)
    assert gap.picture_lead == 0


def test_filler_uses_continuous_head_turn_without_changing_audio_boundaries():
    from src.core.edl import Cut

    def pose(time, x):
        return gaze._Pose(time, np.array([x, .4]), np.array([.23, .12]), np.zeros((60, 64), np.uint8))

    gap = Cut(src_in=2, src_out=4, reason="drop_filler")
    edges = [pose(1.66, .32), pose(1.96, .32), pose(4, .68)]
    turn = [pose(3 + i / 30, .32 + .045 * i) for i in range(9)]
    gaze._match_filler(gap, [*edges[:2], *turn, edges[-1]], .04)
    assert gap.bridge_start is None
    gaze._match_filler(gap, [*edges[:2], *turn[:3], *turn[6:], edges[-1]], .3)
    assert gap.bridge_start is None
    gaze._match_filler(gap, [*edges[:2], *turn, edges[-1]], .3)
    assert (gap.src_in, gap.src_out) == (2, 4)
    assert gap.bridge_start == 3 and gap.picture_lead == .3


def test_matching_a_repeated_word_can_wait_for_blink_without_moving_sound(monkeypatch, tmp_path):
    words = [Word(idx=0, text="пробуйте", start=.2, end=.85),
             Word(idx=1, text="пробуйте", start=1.23, end=1.9),
             Word(idx=2, text="и", start=2.14, end=2.24),
             Word(idx=3, text="смотрите", start=2.25, end=3)]
    edl = deterministic_edl(words, 3, speech_spans=[(0,3)], verified_retakes=[(1,2)])
    def pose(t, tone):
        return gaze._Pose(t, np.array([.5,.5]),np.array([.18,.1]),np.full((60,64),tone,np.uint8),.0)
    poses = [pose(.97,80),pose(1.10,100),pose(2.,125),pose(2.12,100)]
    monkeypatch.setattr(gaze, "_scan", lambda *_: ({1:.97},poses))
    gaze.refine_gaze_cuts(edl,tmp_path/"clip.mp4",[(0,3)],.3)
    gap=next(c for c in edl.cuts if not c.kept)
    assert gap.picture_lead == pytest.approx(-.12)
    assert (gap.src_in,gap.src_out)==(1.,2.)


def test_sentence_padding_does_not_hide_the_turn_after_the_last_sound(monkeypatch, tmp_path):
    """The padded edge is 540ms past speech, only 400ms past the ASR end."""
    from src.core.edl import Cut

    cuts = [
        Cut(src_in=0, src_out=2.54, reason="keep"),
        Cut(src_in=2.54, src_out=4.9, reason="drop_silence"),
        Cut(src_in=4.9, src_out=6, reason="keep"),
    ]
    words = [Word(idx=0, text="рассказ.", start=1.5, end=2.14),
             Word(idx=1, text="Продолжение", start=5.08, end=5.9)]
    edl = EDL(source_duration=6, words=words, cuts=cuts, captions=[])
    patch = np.random.default_rng(4).integers(10, 223, (60, 64), dtype=np.uint8)
    faces = [
        gaze._Pose(i / 30, np.array([.5, .4]), np.array([.18, .1]), patch,
                   .24 if 60 <= i < 78 else .01)
        for i in [*range(53, 79), *range(142, 158)]
    ]
    monkeypatch.setattr(gaze, "_scan", lambda *_: ({}, faces))
    gaze.refine_gaze_cuts(edl, tmp_path / "clip.mp4", [(0, 2), (5.05, 6)], .3)
    left, gap, right = edl.cuts
    assert left.src_out == gap.src_in >= 2.14
    assert right.src_in == gap.src_out <= 5.05
    assert gap.src_in - gap.picture_lead <= 2.01
    assert gap.shot_offset is not None


@pytest.mark.parametrize(
    "unsafe",
    [
        None,
        "camera",
        "speech",
        "missing",
        "blink",
        "turn",
        "word",
        "noise",
        "appearance",
        "landmarks",
        "hidden_word",
        "incoming_flash",
        "incoming_jump",
    ],
)
def test_quiet_padding_matches_a_stable_run_not_a_single_frame(monkeypatch, tmp_path, unsafe):
    """A blink/turn starts during punctuation padding, before the actual splice."""
    from src.core.edl import Cut

    edl = EDL(
        source_duration=6,
        captions=[],
        camera=unsafe != "camera",
        cuts=[
            Cut(src_in=0, src_out=2.4, reason="keep"),
            Cut(src_in=2.4, src_out=4.9, reason="drop_silence"),
            Cut(src_in=4.9, src_out=6, reason="keep"),
        ],
        words=[
            Word(idx=0, text="Закончено.", start=1, end=2.36 if unsafe == "word" else 2),
            Word(idx=1, text="Дальше", start=5, end=5.9),
        ],
    )
    patch = np.random.default_rng(42).integers(20, 180, size=(60, 64), dtype=np.uint8)
    poses = []
    for i in [*range(59, 73), *range(135, 153)]:
        if unsafe == "missing" and 136 <= i <= 146:
            continue
        away = i < 73 and (i >= 69 or (unsafe == "blink" and i != 66))
        yaw = 0.074 if away else 0.0
        if unsafe == "turn" and i == 146:
            yaw = 0.20
        if unsafe == "noise":
            yaw *= 0.2
        if unsafe == "landmarks" and i == 146:
            yaw = None
        image = patch + 6 if unsafe == "appearance" and i <= 68 else patch
        # A single bad frame inside the newly revealed run, well past the
        # best splice and its two neighbours.
        if unsafe == "incoming_flash" and i == 146:
            image = patch + 75
        x = 0.58 if unsafe == "incoming_jump" and i == 146 else 0.5
        poses.append(gaze._Pose(i / 30, np.array([x, 0.4]), np.array([0.2, 0.11]), image, yaw))
    edl.captions = deterministic_edl(edl.words, 6).captions
    if unsafe == "hidden_word":
        # ASR found speech in the gap even though VAD called it silence.
        edl.words[-1].idx = 2
        edl.captions[-1].words[-1].word_idx = 2
        edl.words.insert(1, Word(idx=1, text="нет", start=4.5, end=4.63))
    monkeypatch.setattr(gaze, "_scan", lambda *_: ({}, poses))
    speech = [(0, 2.05), (4.99, 6)]
    if unsafe == "speech":
        speech.insert(1, (3.6, 4.86))
    gaze.refine_gaze_cuts(edl, tmp_path / "test.mp4", speech, 0.3)
    left, gap, right = edl.cuts
    assert not validate_edl(edl)
    assert left.src_out == gap.src_in == 2.4
    assert right.src_in == gap.src_out == 4.9
    if unsafe:
        assert gap.picture_lead == 0
    else:
        assert 0.1 <= gap.picture_lead <= 0.30
        assert gap.shot_offset is not None


def test_quiet_join_avoids_a_one_frame_lip_closure():
    from src.core.edl import Cut

    # A still face on both sides of the cut; in the final outgoing frame
    # the speaker has just shut their mouth. Don't reopen it one frame later.
    gap = Cut(src_in=2.4, src_out=4.9, reason="drop_silence")
    patch = np.random.default_rng(42).integers(20, 180, size=(60, 64), dtype=np.uint8)
    poses = []
    for i in [*range(59, 73), *range(135, 151)]:
        image = patch.copy()
        if 69 <= i <= 72:
            image += 5
        if i == 67:
            image[42:46, 26:38] = 70
        yaw = .07 if 69 <= i <= 72 else .0
        poses.append(gaze._Pose(i / 30, np.array([.5, .4]), np.array([.2, .11]), image, yaw))
    gaze._settled_join(gap, poses, .26)
    assert gap.picture_lead == pytest.approx(.167)


@pytest.mark.parametrize("unsafe", [
    None, "speech", "word", "returns", "lost", "disabled", "padding", "flash", "jump", "late",
])
def test_silent_turn_needs_a_sustained_new_pose_and_safe_audio(monkeypatch, tmp_path, unsafe):
    """The raw gap is short but the word padding contains a real turn."""
    from src.core.edl import Cut

    edge = 2.12 if unsafe == "padding" else 2.35
    edl = EDL(
        source_duration=4.5, captions=[], camera=unsafe != "disabled",
        cuts=[
            Cut(src_in=0, src_out=edge, reason="keep"),
            Cut(src_in=edge, src_out=3.05, reason="drop_silence"),
            Cut(src_in=3.05, src_out=4.5, reason="keep"),
        ],
        words=[Word(idx=0, text="слово.", start=1.5, end=1.95),
               Word(idx=1, text="Потом", start=3.25, end=3.8)],
    )
    edl.captions = deterministic_edl(edl.words, 4.5).captions
    if unsafe == "word":
        edl.words[1].idx = 2
        edl.captions[-1].words[-1].word_idx = 2
        edl.words.insert(1, Word(idx=1, text="ещё", start=2.53, end=2.61))
    poses = []
    for i in range(55, 108):
        if unsafe == "lost" and 71 <= i <= 75:
            continue
        turn = min(1., max(0., (i - 70) / 6))
        yaw = .21 * turn if not (unsafe == "returns" and i >= 95) else 0.
        patch = np.full((60, 64), 240 if unsafe == "flash" and i == 73 else 70 + 38*turn, np.uint8)
        x = .52 if unsafe == "jump" and i == 73 else .4 + .09 * turn
        poses.append(gaze._Pose(i / 30, np.array([x, .4]), np.array([.2, .1]), patch, yaw))
    monkeypatch.setattr(gaze, "_scan", lambda *_: ({}, poses))
    speech = [(0, 2.), (3.48 if unsafe == "late" else 3.16, 4.)]
    if unsafe == "speech":
        speech.insert(1, (2.47, 2.62))
    gaze.refine_gaze_cuts(edl, tmp_path/"clip.mp4", speech, .3)
    assert not validate_edl(edl)
    previous, gap, following = edl.cuts
    if unsafe:
        assert gap.bridge_start is None
    else:
        assert gap.bridge_start is not None
        assert 2.01 <= previous.src_out - gap.picture_lead < previous.src_out <= edge
        assert previous.src_out < gap.bridge_start < gap.bridge_start + gap.picture_lead < following.src_in
        assert following.src_in <= 3.16
