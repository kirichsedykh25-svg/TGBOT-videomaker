"""Отложенная нарезка: картинку режет кроп, одним проходом по исходнику.

Смысл режима — скорость (`pipeline/cut.py`, докстринг), а обещание — что ролик
выходит тем же: те же кадры, та же длина, тот же звук, что у нарезки с
последующим кропом.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from array import array
from pathlib import Path

import pytest

from src.core.edl import EDL, Cut
from src.pipeline.crop import Detection, Segment, autocrop, build_crop_filter
from src.pipeline.cut import DeferredCut, apply_cuts, build_filter, deferred_path, load_deferred
from src.pipeline.probe import probe


@pytest.fixture(autouse=True)
def _deferred_on(monkeypatch):
    """Режим выключен по умолчанию (`cut.defer_enabled`); здесь проверяется он сам."""
    monkeypatch.setenv("CUT_DEFER", "1")


def test_the_deferred_cut_is_off_unless_asked_for(tmp_path, monkeypatch):
    """03.12.2026 режим уронил живой ролик на проде: пока не починен — выключен."""
    monkeypatch.delenv("CUT_DEFER", raising=False)
    src = clip(tmp_path)
    cut = apply_cuts(edl_of(*CUTS), src, tmp_path / "cut.mp4", defer_video=True)
    assert load_deferred(cut) is None
    assert (probe(cut).width, probe(cut).height) == (320, 180)


def clip(tmp_path: Path, *, size: str = "320x180", rate: int = 30, seconds: int = 4) -> Path:
    src = tmp_path / "clip.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-v", "error", "-y",
         "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}:duration={seconds}",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(src)],
        check=True,
    )
    return src


def edl_of(*cuts: tuple[float, float]) -> EDL:
    return EDL.model_construct(cuts=[Cut(src_in=a, src_out=b, reason="keep") for a, b in cuts])


def test_audio_join_removes_the_discontinuity_without_changing_duration():
    graph, (_, audio) = build_filter(edl_of((0, 1), (2, 3)).cuts, has_audio=True, fps=25)
    graph = graph.replace("[0:a]", "[1:a]") + ";[vc]nullsink"
    rate = 48000
    pcm = subprocess.check_output([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=25:d=3",
        "-f", "lavfi", "-i", rf"aevalsrc=if(lt(t\,1.5)\,0.5\,-0.5):s={rate}:d=3",
        "-filter_complex", graph, "-map", audio, "-f", "f32le", "pipe:1",
    ])
    samples = array("f", pcm)
    assert len(samples) == rate * 2
    assert samples[rate - 500] == pytest.approx(0.5)
    assert samples[rate + 500] == pytest.approx(-0.5)
    assert abs(samples[rate] - samples[rate - 1]) < 0.005


def frames_of(path: Path) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return int(out.strip().strip(","))


def audio_md5(path: Path) -> str:
    raw = subprocess.run(
        ["ffmpeg", "-hide_banner", "-v", "error", "-i", str(path), "-vn",
         "-f", "s16le", "-"],
        check=True, capture_output=True,
    ).stdout
    return hashlib.md5(raw).hexdigest()


CUTS = ((0.2, 1.137), (1.4, 2.25), (2.6, 3.731))


def test_the_deferred_cut_leaves_sound_probes_and_a_note(tmp_path):
    src = clip(tmp_path)
    plain = apply_cuts(edl_of(*CUTS), src, tmp_path / "plain.mp4")
    assert load_deferred(plain) is None

    cut = apply_cuts(edl_of(*CUTS), src, tmp_path / "cut.mp4", defer_video=True)
    note = load_deferred(cut)
    assert note is not None and note.src == str(src)
    assert note.segments == [tuple(c) for c in CUTS] and note.fps == 30
    assert (note.width, note.height) == (320, 180)
    # Кадров столько же, сколько дала бы обычная нарезка, а звук — тот же самый:
    # по нему сводится дорожка ролика (`audio_post.build_audio`).
    assert note.frames == frames_of(plain)
    info = probe(cut)
    assert info.has_audio and abs(info.duration - probe(plain).duration) < 0.05
    assert audio_md5(cut) == audio_md5(plain)
    # В файле — пробы для детектора: каждый пятый кадр в его растре.
    assert note.step == 5 and frames_of(cut) == -(-note.frames // note.step)
    assert (info.width, info.height) == (note.proxy_w, note.proxy_h)
    assert Path(note.thumbs).stat().st_size == note.frames * note.thumb_w * note.thumb_h


def test_an_ordinary_cut_drops_a_stale_note(tmp_path):
    """Та же папка, второй вызов без флага: кроп не должен принять настоящую
    нарезку за отложенную и полезть в исходник."""
    src = clip(tmp_path)
    cut = apply_cuts(edl_of(*CUTS), src, tmp_path / "cut.mp4", defer_video=True)
    assert deferred_path(cut).is_file()
    apply_cuts(edl_of(*CUTS), src, cut)
    assert load_deferred(cut) is None and (probe(cut).width, probe(cut).height) == (320, 180)


def test_early_picture_cut_keeps_the_same_sound_and_frame_count(tmp_path):
    src = clip(tmp_path)
    edl = edl_of((0.0, 1.5), (2.5, 4.0))
    plain = apply_cuts(edl, src, tmp_path / "plain.mp4", normalize_audio=False)
    edl.cuts.insert(1, Cut(src_in=1.5, src_out=2.5, reason="drop_silence", picture_lead=0.2))
    early = apply_cuts(edl, src, tmp_path / "early.mp4", normalize_audio=False)
    deferred = apply_cuts(edl, src, tmp_path / "deferred.mp4", normalize_audio=False, defer_video=True)
    note = load_deferred(deferred)
    assert note.picture == [[0.0, 1.3], [2.3, 4.0]]
    assert "trim=start_frame=0:end_frame=39" in note.graph()
    assert frames_of(early) == note.frames == frames_of(plain) == 90
    assert audio_md5(early) == audio_md5(deferred) == audio_md5(plain)


def test_match_cut_uses_moving_frames_and_survives_deferred_render(tmp_path):
    src = clip(tmp_path)
    edl = edl_of((0, 1.5), (2.5, 4))
    gap = Cut(src_in=1.5, src_out=2.5, reason="drop_silence",
              picture_lead=0.2, match_offset=(0.02, -0.01))
    edl.cuts.insert(1, gap)
    plain = apply_cuts(edl, src, tmp_path / "matched.mp4", normalize_audio=False)
    assert not list(tmp_path.glob("*.joins.mkv"))
    proxy = apply_cuts(edl, src, tmp_path / "тест 'стык'" / "proxy.mp4",
                       normalize_audio=False, defer_video=True)
    note = load_deferred(proxy)
    assert note.join_layer and Path(note.join_layer).is_file()
    assert "perspective=" not in note.graph()
    rendered = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(src), "-filter_complex", note.graph(),
        "-map", "[vcut]", "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1",
    ])
    assert len(rendered) == 90 * 320 * 180
    assert frames_of(plain) == note.frames == 90
    assert audio_md5(plain) == audio_md5(proxy)
    # В старом графе последние кадры перед L-склейкой были стоп-кадром.
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(plain),
        "-vf", "trim=start_frame=35:end_frame=40,setpts=PTS-STARTPTS",
        "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1",
    ])
    pixels = 320 * 180
    assert len(raw) == 5 * pixels
    for i in range(1, 5):
        a, b = raw[(i-1)*pixels:i*pixels], raw[i*pixels:(i+1)*pixels]
        assert sum(abs(x - y) for x, y in zip(a, b)) / pixels > 0.6
    edl.camera = False
    fixed = apply_cuts(edl, src, tmp_path / "fixed.mp4", normalize_audio=False, defer_video=True)
    assert load_deferred(fixed).join_layer is None
    assert audio_md5(fixed) == audio_md5(plain)


def test_a_note_without_its_files_is_an_error_not_a_silent_fallback(tmp_path):
    src = clip(tmp_path)
    cut = apply_cuts(edl_of(*CUTS), src, tmp_path / "cut.mp4", defer_video=True)
    Path(load_deferred(cut).thumbs).unlink()
    with pytest.raises(RuntimeError):
        load_deferred(cut)


def test_the_cut_graph_feeds_the_crop_filter():
    note = DeferredCut(
        src="s.mp4", segments=[(0.0, 1.0), (2.0, 3.5)], fps=30, width=1920, height=1080,
        frames=75, step=5, proxy_w=1138, proxy_h=640, thumbs="t", thumb_w=32, thumb_h=18,
    )
    graph = note.graph(video="[vcut]")
    # Звук участвует в склейке (сетка кусков), но наружу не выходит.
    assert "concat=n=2:v=1:a=1[vc][ac]" in graph and "[ac]anullsink" in graph
    assert graph.endswith("[vc]fps=30,format=yuv420p[vcut]")
    seg = Segment(0.0, 2.5, "wide", 608, 1080, [0.0], [100], [0])
    vf = build_crop_filter(
        [seg], frame_w=1920, frame_h=1080, out_w=1080, out_h=1920, source="[vcut]"
    )
    assert vf.startswith("[vcut]crop@c0=") and "[0:v]" not in vf


@pytest.mark.parametrize("size", ["320x180", "180x320"])
def test_cut_and_crop_in_one_pass_give_the_same_clip(tmp_path, monkeypatch, size):
    """Горизонтальный вход — окно кропа уже кадра; вертикальный — застывшее окно."""

    class Centered:
        """Лицо в одной и той же точке кадра, какого бы размера он ни пришёл."""

        name = "test"
        seen: list[tuple[int, int]] = []

        def detect(self, frame):
            h, w = frame.shape[:2]
            self.seen.append((w, h))
            return [Detection(x=0.4 * w, y=0.45 * h, score=0.9, area=0.01 * w * h,
                              w=0.1 * w, h=0.1 * h)]

    monkeypatch.setattr("src.pipeline.crop.make_detector", Centered)
    src = clip(tmp_path, size=size)
    made = {}
    for name, defer in (("old", False), ("new", True)):
        work = tmp_path / name
        work.mkdir()
        cut = apply_cuts(edl_of(*CUTS), src, work / "cut.mp4", defer_video=defer)
        out = autocrop(
            cut, work / "vertical.mp4", work_dir=work, out_width=270, out_height=480,
            preset="bold", framing=[(0.0, 10.0, "wide")], track_out=work / "track.json",
        )
        made[name] = out
    old, new = probe(made["old"]), probe(made["new"])
    assert (new.width, new.height, round(new.fps)) == (270, 480, 30)
    assert frames_of(made["new"]) == frames_of(made["old"])
    assert abs(new.duration - old.duration) < 0.05
    assert new.has_audio and audio_md5(made["new"]) == audio_md5(made["old"])
    # Лицо найдено там же: трек в координатах кадра совпадает до долей процента,
    # хотя детектор смотрел уже ужатые пробы, а не кадры нарезки.
    old_pts = json.loads((tmp_path / "old" / "track.json").read_text(encoding="utf-8"))["points"]
    new_pts = json.loads((tmp_path / "new" / "track.json").read_text(encoding="utf-8"))["points"]
    assert abs(len(old_pts) - len(new_pts)) <= 1
    for a, b in zip(old_pts, new_pts):
        assert abs(a["cx"] - b["cx"]) < 0.01 and abs(a["cy"] - b["cy"]) < 0.01
    assert len(set(Centered.seen)) == 1, "растр детектора один на обоих путях"


def test_turn_inside_a_filler_replaces_picture_only(monkeypatch, tmp_path):
    import numpy as np
    from src.pipeline import seams

    src = clip(tmp_path)
    edl = edl_of((0, 1.5), (2.5, 4))
    baseline = apply_cuts(edl, src, tmp_path / "base.mp4", normalize_audio=False)
    gap = Cut(src_in=1.5, src_out=2.5, reason="drop_filler", picture_lead=.3, bridge_start=1.8)
    edl.cuts.insert(1, gap)
    monkeypatch.setattr(seams, "_motion", lambda a, b: np.zeros((*a.shape, 2), np.float32))
    result = apply_cuts(edl, src, tmp_path / "turn.mp4", normalize_audio=False)
    proxy = apply_cuts(edl, src, tmp_path / "proxy.mp4", normalize_audio=False, defer_video=True)
    note = load_deferred(proxy)
    assert note.picture == [[0, 1.2], [1.8, 2.1], [2.5, 4]]
    assert note.frames == frames_of(result) == frames_of(baseline)
    assert audio_md5(baseline) == audio_md5(result) == audio_md5(proxy)
    assert "concat=n=3:v=1:a=0" in note.graph()
    assert "concat=n=2:v=0:a=1" in note.graph()
    monkeypatch.setattr(seams, "_motion", lambda a, b: None)
    fallback = apply_cuts(edl, src, tmp_path / "plain.mp4", normalize_audio=False, defer_video=True)
    assert len(load_deferred(fallback).picture) == 2
    assert audio_md5(fallback) == audio_md5(result)


@pytest.mark.parametrize("lead", [-.15, .18])
def test_real_shots_keep_audio_frame_grid_and_one_fixed_crop(tmp_path, lead, monkeypatch):
    monkeypatch.setattr("src.pipeline.cut.fit_positions", lambda *_: [(.02,-.01),(-.02,.01)])
    src = clip(tmp_path)
    edl = edl_of((0, 1.5), (2.5, 4))
    original = apply_cuts(edl, src, tmp_path / "base.mp4", normalize_audio=False)
    edl.cuts.insert(1, Cut(src_in=1.5, src_out=2.5, reason="drop_silence",
                           picture_lead=lead, shot_offset=(.02, -.01)))
    result = apply_cuts(edl, src, tmp_path / "turn.mp4", normalize_audio=False)
    proxy = apply_cuts(edl, src, tmp_path / "proxy.mp4", normalize_audio=False, defer_video=True)
    note = load_deferred(proxy)
    assert note.picture == [[0, 1.5 - lead], [2.5 - lead, 4]]
    assert not note.join_layer and "overlay" not in note.graph()
    assert note.graph().count("crop=") == 2
    left, right = note.shot_crops
    assert left[:2] == right[:2] and left[2] > right[2] and left[3] < right[3]
    assert note.frames == frames_of(result) == frames_of(original)
    assert audio_md5(proxy) == audio_md5(result) == audio_md5(original)
    edl.camera = False
    unchanged = apply_cuts(edl, src, tmp_path / "still.mp4", normalize_audio=False, defer_video=True)
    assert load_deferred(unchanged).shot_crops is None


def test_continuous_turn_uses_real_frames_without_optical_overlay(tmp_path, monkeypatch):
    monkeypatch.setattr("src.pipeline.cut.fit_positions", lambda *_: [(.02,0),(0,0),(-.02,0)])
    src = clip(tmp_path)
    edl = edl_of((0, 1.5), (2.5, 4))
    gap = Cut(src_in=1.5, src_out=2.5, reason="drop_filler",
              picture_lead=.3, bridge_start=1.8, shot_offset=(.015, 0))
    edl.cuts.insert(1, gap)
    proxy = apply_cuts(edl, src, tmp_path / "turn.mp4", normalize_audio=False, defer_video=True)
    note = load_deferred(proxy)
    assert note.picture == [[0, 1.2], [1.8, 2.1], [2.5, 4]]
    assert not note.join_layer and "overlay" not in note.graph()
    assert note.frames == 90 and len(note.shot_crops) == 3


def test_camera_path_is_identical_in_deferred_and_direct_video(tmp_path, monkeypatch):
    from src.pipeline import motion
    src = clip(tmp_path, size="180x320")
    edl = edl_of((0, 1.5), (2.5, 4))
    edl.cuts.insert(1, Cut(src_in=1.5, src_out=2.5, reason="drop_silence",
                           shot_offset=(.01, .01)))
    flat = [.04,.04,.96,.04,.04,.96,.96,.96]
    tilted = [.03,.05,.95,.03,.05,.97,.97,.95]
    views = [motion.Shot(0, 21, 0, 1, motion.View(flat, tilted)),
             motion.Shot(23, 45, 1, 0, motion.View(tilted, flat)),
             motion.Shot(75, 120, 0, 0, motion.View(flat, tilted))]
    monkeypatch.setattr(motion, "track", lambda *_: views)
    one = apply_cuts(edl,src,tmp_path/"plain.mp4",normalize_audio=False)
    two = apply_cuts(edl,src,tmp_path/"later.mp4",normalize_audio=False,defer_video=True)
    note = load_deferred(two)
    assert note.moves == views
    assert note.frames == frames_of(one) == 90
    assert audio_md5(one) == audio_md5(two)
    assert "overlay" not in note.graph() and note.graph().count("perspective=") == 3
    rendered = subprocess.check_output([
        "ffmpeg","-v","error","-i",str(src),"-filter_complex",note.graph(),"-map","[vcut]",
        "-fps_mode","passthrough","-pix_fmt","gray","-f","rawvideo","pipe:1",
    ])
    assert len(rendered) == 180 * 320 * 90


def test_camera_samples_match_rendered_endpoints_and_preserve_colour(tmp_path, monkeypatch):
    """Four samples per join; FFmpeg perspective counts from one, not zero."""
    import numpy as np

    from src.pipeline import motion, seams

    src = clip(tmp_path, size="180x320")
    edl = edl_of((0, .3), (1, 1.3), (2, 2.3))
    for i, (a, b) in enumerate([(.3, 1), (1.3, 2)]):
        edl.cuts.insert(2 * i + 1, Cut(src_in=a, src_out=b, reason="drop_silence",
                                      shot_offset=(.01, .01)))

    def view(x):
        return [x, .04, x + .86, .04, x, .90, x + .86, .90]

    shots = [motion.Shot(a, a + 9, 0, 0, motion.View(view(x), view(y)))
             for a, x, y in [(0, .02, .12), (30, .01, .08), (60, .13, .01)]]
    monkeypatch.setattr(motion, "track", lambda *_: shots)
    monkeypatch.setattr(seams, "_articulation", lambda _: None)
    plain = apply_cuts(edl, src, tmp_path / "plain.mp4", normalize_audio=False, defer_video=True)
    samples = []

    def identity(frames):
        samples.extend(frames[1:3])
        return np.zeros((*frames.shape[1:], 2), np.float32)

    monkeypatch.setattr(seams, "_articulation", identity)
    later = apply_cuts(edl, src, tmp_path / "later.mp4", normalize_audio=False, defer_video=True)
    note = load_deferred(later)
    assert note.join_layer and note.frames == 27
    assert audio_md5(later) == audio_md5(plain)

    def decode(path):
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(src), "-filter_complex", load_deferred(path).graph(),
            "-map", "[vcut]", "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", "-f", "rawvideo", "-",
        ])
        return np.frombuffer(raw, np.uint8).reshape(27, 480, 180)

    original = decode(plain)
    assert np.array_equal(samples, original[[8, 9, 17, 18], :320])
    assert np.array_equal(decode(later), original)
