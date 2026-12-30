"""Проверяем кадр с текстом и без него, а не только данные темы в каталоге."""

from __future__ import annotations

import numpy as np
import pytest

from src.core.options import apply_accent, apply_captions, apply_grade
from src.core.preset import available, load_preset, to_ass_colour
from src.core.render_plan import block_exit_lead, build_plan
from src.pipeline import skia_layer
from src.pipeline.crop import grade_filter
from src.pipeline.subs_ass import build_ass
from tests.test_render_plan import cfg, register_edl


@pytest.mark.parametrize("name", ["rush", "dusk"])
@pytest.mark.parametrize("phrase", ["Поймай этот момент", "Catch this moment"])
def test_caption_treatment_reaches_the_frame(name, phrase, tmp_path):
    assert name in available()
    edl = register_edl("bottom", phrase.split(), accent=2)
    edl.preset = name
    theme = load_preset(name)
    frames = []
    config = cfg()
    for accent in ("theme", "violet"):
        preset = apply_accent(theme, accent)
        plan = build_plan(edl, "in.mp4", preset=preset, cfg=config)
        block, = plan.blocks
        assert block.words[-1].size > block.words[0].size
        # Фраза должна хотя бы ненадолго читаться целиком, до ухода первого слова.
        read_from = block.words[-1].start + preset.animation.word_in_ms / 1000
        read_until = block.end - block_exit_lead(preset)
        assert read_until - read_from >= 0.08
        assert to_ass_colour(preset.colors.accent) in build_ass(plan)
        assert skia_layer.owns_block(plan, block)
        if skia_layer.available():
            layer = skia_layer.make_layer(plan, tmp_path, config, 300, frozenset({0}), frozenset())
            assert layer is not None
            (x, y, tile), = layer.render(round((read_from + read_until) * plan.fps / 2))
            assert x > 0 and x + tile.shape[2] < plan.width
            assert y > 0 and y + tile.shape[1] < plan.height
            assert tile[3].max() > 0.99
            frames.append((x, y, tile))
    if frames:
        # У сглаженных краёв альфа зависит от цвета, а положение и размер — нет.
        (x, y, original), (new_x, new_y, recoloured) = frames
        assert (x, y, original.shape) == (new_x, new_y, recoloured.shape)
        assert np.count_nonzero(np.abs(original[1:3] - recoloured[1:3]) > 0.1) > 100

    apply_captions(edl, False)
    assert not build_plan(edl, "in.mp4", preset=theme, cfg=config).blocks


@pytest.mark.slow
def test_grading_boosts_or_softens_the_same_footage(tmp_path):
    from PIL import Image

    from src.core.proc import ffmpeg

    def chroma(name, enabled):
        preset = apply_grade(load_preset(name), enabled)
        chain = grade_filter(preset.grade)
        path = tmp_path / f"{name}-{enabled}.png"
        ffmpeg([
            "-f", "lavfi", "-i", "color=c=0x5080B0:s=90x160:d=0.1",
            "-vf", chain or "null", "-frames:v", "1", str(path),
        ])
        with Image.open(path) as image:
            pixel = image.getpixel((45, 80))
        return max(pixel) - min(pixel)

    plain = chroma("dusk", False)
    assert chroma("rush", False) == plain
    assert chroma("dusk", True) < plain - 10
    assert chroma("rush", True) > plain + 8


@pytest.mark.skipif(not skia_layer.available(), reason="нужна Skia для замера пикселей")
@pytest.mark.parametrize("name", ["rush", "dusk"])
def test_adjacent_short_blocks_are_still_visible(name, tmp_path):
    from src.core.edl import CaptionBlock

    config = cfg().model_copy(update={"sub_tail": 0.6, "sub_hold": 0.1})
    edl = register_edl("bottom", ["Да", "Нет", "Погоди"])
    for i, word in enumerate(edl.words):
        word.start, word.end = i * 0.15, (i + 1) * 0.15
    edl.captions = [CaptionBlock(position="bottom", words=[w]) for w in edl.captions[0].words]
    plan = build_plan(edl, "in.mp4", preset=load_preset(name), cfg=config)
    # Только среднее слово: соседние блоки не должны подменять его пиксели.
    layer = skia_layer.make_layer(plan, tmp_path, config, 300, frozenset({1}), frozenset())
    assert layer is not None
    alpha = [tile[3].max() for frame in sorted(layer.frames()) for _, _, tile in layer.render(frame)]
    assert sum(a >= 0.7 for a in alpha) >= 2, alpha


@pytest.mark.skipif(not skia_layer.available(), reason="нужна Skia для замера пикселей")
@pytest.mark.parametrize("name", ["rush", "dusk"])
def test_accent_resolves_before_the_last_frame(name, tmp_path):
    config = cfg().model_copy(update={"sub_tail": 0.6})
    edl = register_edl("bottom", ["Всё", "или", "нет"], accent=2)
    edl.words[-1].end = edl.source_duration = edl.cuts[0].src_out = 0.9
    plan = build_plan(edl, "in.mp4", preset=load_preset(name), cfg=config)
    total = round(plan.duration * plan.fps)
    layer = skia_layer.make_layer(plan, tmp_path, config, total, frozenset({0}), frozenset())
    assert layer is not None
    # В конце ролика нет хвоста под выход блока. Цветное «нет» должно успеть
    # появиться: в Y'CbCrA у нейтральных слов Cr близок к половине альфы.
    chroma = [
        np.abs(tile[2] - 0.5 * tile[3]).max()
        for frame in (total - 2, total - 1)
        for _, _, tile in layer.render(frame)
    ]
    assert len(chroma) == 2 and min(chroma) > 0.10, chroma
