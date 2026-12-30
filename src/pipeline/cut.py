"""M6: применение EDL.cuts.

Склейка делается фильтром `concat` с перекодированием, а не `-c copy`.
Без перекодирования джамп-каты поедут по ключевым кадрам: ffmpeg не умеет резать
между кейфреймами без пересжатия, и стык уползёт на десятые доли секунды —
ровно туда, где стоит первое слово следующего блока.

Отложенная нарезка (`defer_video=True`). Нарезка и кроп — два пересжатия одного
и того же видео подряд: первое в разрешении исходника, второе в 1080×1920. На
минутном ролике это было 27 + 37 с (замер 03.12.2026), а одно пересжатие «рез и
кроп сразу» — 37 с. Поэтому, когда следом идёт кроп, картинка здесь НЕ
пересжимается: `cut.mp4` получает готовый звук и маленькое видео для поиска лица
(каждый пятый кадр в растре детектора), рядом ложатся уменьшенные кадры для
поиска склеек и описание реза (`deferred_path`). Кроп (`crop.autocrop`) находит
описание и режет исходник тем же графом сам. Кому нужна настоящая нарезанная
картинка («Два видео», сборка без кропа) — зовёт без флага, как раньше.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from itertools import pairwise
from pathlib import Path

from src.core.config import Settings, settings as default_settings
from src.core.edl import EDL, Cut
from src.core.framing import picture_advances
from src.core.video_limits import LONG_VIDEO_SECONDS
from src.core.proc import INTERMEDIATE_PRESET, ffmpeg
from src.pipeline import motion
from src.pipeline.audio import loudnorm_filter, measure_loudness
from src.pipeline.fps import target_fps
from src.pipeline.lazy import lazy_enabled
from src.pipeline.probe import MediaInfo, probe
from src.pipeline.seams import fit_positions, frame_ranges, make_join_layer

log = logging.getLogger(__name__)


# Сколько кадров в секунду смотрит детектор лица (`crop.autocrop`, sample_fps).
ANALYSIS_SAMPLE_FPS = 6.0
Offset = tuple[float, float]
ShotCrop = tuple[int, int, int, int, int, int]  # crop width/height, x/y, output width/height
JOIN_FADE = 0.006  # короткое сглаживание стыка без сдвига звука или картинки


def defer_enabled() -> bool:
    """Отложенная нарезка включается руками: `CUT_DEFER=1` в окружении.

    ⚠ ВЫКЛЮЧЕНА по умолчанию с 03.12.2026: первый же живой ролик на проде упал
    в проходе кропа — `Assertion best_input >= 0 failed at ffmpeg_filter.c:1923`
    на последних кадрах (ffmpeg, код −6), пользователь получил «не получилось
    смонтировать». Замеры и тесты этого не ловили. Пока причина не найдена и не
    закрыта тестом, ролики режутся по-старому, двумя пересжатиями.
    """
    if lazy_enabled():  # ленивому кропу (`pipeline/lazy.py`) нужна именно такая нарезка
        return True
    return os.environ.get("CUT_DEFER", "0").strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True, slots=True)
class DeferredCut:
    """Нарезка, картинку которой ещё предстоит снять с исходника (докстринг модуля)."""

    src: str  # исходник
    segments: list[tuple[float, float]]  # оставленные куски, секунды исходника
    fps: int  # частота нарезки
    width: int  # кадр исходника после поворота
    height: int
    frames: int  # кадров в нарезке
    step: int  # в `cut.mp4` лежит каждый step-й кадр
    proxy_w: int  # его размер — растр детектора
    proxy_h: int
    thumbs: str  # серые уменьшенные кадры, ВСЕ, сырьём
    thumb_w: int
    thumb_h: int
    picture: list[tuple[float, float]] | None = None
    offsets: list[Offset] | None = None
    join_layer: str | None = None
    shot_crops: list[ShotCrop] | None = None
    moves: list[motion.Shot] | None = None

    @property
    def duration(self) -> float:
        return self.frames / self.fps if self.fps else 0.0

    def graph(self, *, video: str = "[vcut]") -> str:
        """Граф реза до метки `video`. Тот же, каким сняты кадры для анализа.

        Звук в графе есть, хотя наружу не выходит: `concat` выравнивает куски по
        более длинной из дорожек, и без звука картинка легла бы на другую сетку —
        а окна кропа посчитаны по этой.
        """
        fc, _ = _cut_filter(self.segments, has_audio=True, fps=self.fps, picture=self.picture,
                            offsets=self.offsets, join_layer=self.join_layer, shot_crops=self.shot_crops, moves=self.moves)
        fixed = bool(self.picture or self.offsets)
        return f"{fc};[ac]anullsink;[vc]{_grid(self.fps, fixed=fixed)}{video}"


def _grid(fps: int, *, fixed: bool = False) -> str:
    """Хвост графа реза: ровная сетка кадров и 8 бит, как было у `cut.mp4`.

    После `concat` время кадра не обязано лежать на сетке (кусок длится столько,
    сколько его более длинная дорожка), и раньше его выравнивал выход `-r`. Здесь
    это делает фильтр — одинаково в проходе анализа и в проходе кропа, иначе
    номера кадров у них разошлись бы.
    """
    # The frame-indexed concat already has the exact frame count. Applying
    # a second fps filter can drop its last frame at EOF on FFmpeg 6.1.
    return "format=yuv420p" if fixed else f"fps={fps},format=yuv420p"


def deferred_path(cut: str | Path) -> Path:
    cut = Path(cut)
    return cut.with_name(cut.name + ".deferred.json")


def load_deferred(cut: str | Path) -> DeferredCut | None:
    """Описание отложенной нарезки рядом с `cut.mp4`. Нет его — нарезка обычная."""
    path = deferred_path(cut)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["segments"] = [(float(a), float(b)) for a, b in data["segments"]]
        if data.get("moves"):
            data["moves"] = [motion.Shot(**{**m, "view": motion.View(**m["view"])}) for m in data["moves"]]
        found = DeferredCut(**data)
    except (OSError, ValueError, TypeError, KeyError) as e:
        raise RuntimeError(f"описание нарезки не читается: {path} ({e})") from e
    if (found.frames <= 0 or not Path(found.thumbs).is_file() or not Path(found.src).is_file()
            or (found.join_layer and not Path(found.join_layer).is_file())):
        raise RuntimeError(f"нарезка отложена, но её файлов нет: {path}")
    return found


def segments_of(edl: EDL) -> list[Cut]:
    return sorted(edl.kept_cuts, key=lambda c: c.src_in)


def _picture_segments(edl: EDL, segments: list[Cut]) -> list[tuple[float, float]] | None:
    """Сдвиг картинки в любую сторону, без разрыва хода кадров внутри плана."""
    leads = picture_advances(edl)
    if not leads:
        return None
    picture = [(c.src_in, c.src_out) for c in segments]
    for i, (previous, following) in enumerate(pairwise(segments)):
        lead = leads.get(following.src_in, 0.0)
        if lead:
            picture[i] = (picture[i][0], previous.src_out - lead)
            picture[i + 1] = (following.src_in - lead, following.src_out)
    return picture


def _insert_bridges(
    edl: EDL, segments: list[Cut], picture: list[tuple[float, float]], active: list[bool],
) -> set[int]:
    """Разбиваем только видеоряд. Оба новых стыка требуют удачного выравнивания."""
    bridges = {(c.src_in, c.src_out): c for c in edl.cuts if c.bridge_start is not None}
    required = set()
    inserted = 0
    for i, (left, right) in enumerate(pairwise(segments)):
        gap = bridges.get((left.src_out, right.src_in))
        if gap is None or gap.bridge_start is None or gap.picture_lead <= 0:
            continue
        start, end = gap.bridge_start, gap.bridge_start + gap.picture_lead
        index = i + inserted
        if (not gap.src_in < start < end < gap.src_out
                or picture[index][1] != gap.src_in - gap.picture_lead):
            continue
        picture.insert(index + 1, (start, end))
        picture[index + 2] = (right.src_in, picture[index + 2][1])
        active[index:index + 1] = [True, True]
        required.update((index, index + 1))
        inserted += 1
    return required


def _join_offsets(edl: EDL, segments: list[Cut]) -> list[Offset] | None:
    """Сдвиг на каждом стыке. Не переносим его на новый ручной рез."""
    if not edl.camera:
        return None
    offsets = {(c.src_in, c.src_out): c.match_offset for c in edl.cuts if not c.kept and c.match_offset}
    if not offsets:
        return None
    zero = (0.0, 0.0)
    joins = [offsets.get((a.src_out, b.src_in), zero) for a, b in pairwise(segments)]
    return [zero, *joins, zero] if any(j != zero for j in joins) else None


def _shot_crops(
    edl: EDL, segments: list[Cut], width: int, height: int, src: Path,
    picture: list[tuple[float, float]], fps: int,
) -> list[ShotCrop] | None:
    """Один неподвижный кроп на каждый план. На всех планах один масштаб."""
    if not edl.camera or min(width, height) < 128:
        return None
    offsets = {(c.src_in, c.src_out): c.shot_offset for c in edl.cuts
               if not c.kept and c.shot_offset is not None}
    joins = [offsets.get((a.src_out, b.src_in)) for a, b in pairwise(segments)]
    if not any(joins):
        return None

    shifts = fit_positions(src, picture, fps)
    if shifts is None:
        return None
    margin = max(abs(v) for shift in shifts for v in shift)
    if margin < .003:
        return None
    mx, my = (max(2, 2 * round(d * margin / 2)) for d in (width, height))
    crops = []
    for dx, dy in shifts:
        x = min(2 * mx, max(0, mx + 2 * round(dx * width / 2)))
        y = min(2 * my, max(0, my + 2 * round(dy * height / 2)))
        crops.append((width - 2 * mx, height - 2 * my, x, y, width, height))
    return crops


def _match_filter(start: Offset, end: Offset, margin: float, count: int, fps: int) -> str:
    """Старые отложенные нарезки: кропу нужен тот же граф, что при замере."""
    # В отличие от целочисленного crop, perspective интерполирует пиксели.
    # Только перенос: все стороны обрезаются на одну и ту же долю.
    window = max(1, min(count - 1, fps * 2))

    def axis(size: str, a: float, b: float) -> tuple[str, str]:
        shift = (
            f"({a:.7f}*(1+cos(PI*min(on/{window},1)))"
            f"+{b:.7f}*(1+cos(PI*min(({count-1}-on)/{window},1))))/2"
        )
        return (f"'{size}*({margin:.7f}+{shift})'", f"'{size}*({1-margin:.7f}+{shift})'")

    x0, x1 = axis("W", -start[0], end[0])
    y0, y1 = axis("H", -start[1], end[1])
    return f",perspective={x0}:{y0}:{x1}:{y0}:{x0}:{y1}:{x1}:{y1}:eval=frame:interpolation=cubic"


def build_filter(
    segments: list[Cut],
    *,
    has_audio: bool,
    fps: int,
    audio_filter: str | None = None,
    picture: list[tuple[float, float]] | None = None,
    offsets: list[Offset] | None = None,
    join_layer: str | None = None,
    shot_crops: list[ShotCrop] | None = None,
    moves: list[motion.Shot] | None = None,
) -> tuple[str, list[str]]:
    """filter_complex для нарезки и склейки + имена выходных лейблов."""
    return _cut_filter(
        [(c.src_in, c.src_out) for c in segments],
        has_audio=has_audio, fps=fps, audio_filter=audio_filter, picture=picture, offsets=offsets,
        join_layer=join_layer, shot_crops=shot_crops, moves=moves,
    )


def _cut_filter(
    segments: list[tuple[float, float]],
    *,
    has_audio: bool,
    fps: int,
    audio_filter: str | None = None,
    picture: list[tuple[float, float]] | None = None,
    offsets: list[Offset] | None = None,
    join_layer: str | None = None,
    shot_crops: list[ShotCrop] | None = None,
    moves: list[motion.Shot] | None = None,
) -> tuple[str, list[str]]:
    parts: list[str] = []
    if offsets:
        margin = max(abs(v) for point in offsets for v in point)
        picture = picture or segments
    if moves:
        picture = [(m.first / fps, m.stop / fps) for m in moves]
    if picture:
        # Одна сетка до нарезки. Вместо копий последнего кадра подбираем
        # первый кадр плана так, чтобы округление не накапливалось.
        sources = "".join(f"[src{i}]" for i in range(len(picture)))
        parts.append(f"[0:v]fps={fps},split={len(picture)}{sources}")
        ranges = frame_ranges(picture, fps)
    for i, (src_in, src_out) in enumerate(picture or segments):
        if moves:
            video = f"[src{i}]" + moves[i].filter()
        elif picture:
            start, stop = ranges[i]
            video = f"[src{i}]trim=start_frame={start}:end_frame={stop},setpts=PTS-STARTPTS"
            if shot_crops:
                w, h, x, y, ow, oh = map(int, shot_crops[i])
                video += f",crop={w}:{h}:{x}:{y},scale={ow}:{oh}:flags=bicubic,setsar=1"
            if offsets:
                video += _match_filter(offsets[i], offsets[i + 1], margin, stop - start, fps)
        else:
            video = f"[0:v]trim=start={src_in:.4f}:end={src_out:.4f},setpts=PTS-STARTPTS,fps={fps}"
        parts.append(f"{video}[v{i}]")
    if has_audio:
        for i, (src_in, src_out) in enumerate(segments):
            duration = src_out - src_in
            fade = min(JOIN_FADE, duration / 4)
            audio = f"[0:a]atrim=start={src_in:.4f}:end={src_out:.4f},asetpts=PTS-STARTPTS"
            if fade >= 0.0001:
                if i > 0 and src_in - segments[i - 1][1] > 0.001:
                    audio += f",afade=t=in:st=0:d={fade:.4f}"
                if i + 1 < len(segments) and segments[i + 1][0] - src_out > 0.001:
                    audio += f",afade=t=out:st={duration - fade:.4f}:d={fade:.4f}"
            parts.append(f"{audio}[a{i}]")

    n = len(segments)
    if has_audio:
        if picture:
            # Совместный concat дополнил бы звук тишиной до длины картинки.
            video = "".join(f"[v{i}]" for i in range(len(picture)))
            audio = "".join(f"[a{i}]" for i in range(n))
            output = "[gridcut]" if join_layer else "[vc]"
            parts.extend([
                f"{video}concat=n={len(picture)}:v=1:a=0,settb=1/{fps},setpts=N{output}",
                f"{audio}concat=n={n}:v=0:a=1[ac]",
            ])
            if join_layer:
                # Оба потока на одной сетке: миллисекунды Matroska не должны
                # задерживать короткую вставку на один кадр.
                # Два уровня экранирования: граф и аргументы фильтра movie.
                path = Path(join_layer).as_posix().replace(":", r"\:").replace("'", r"'\\\''")
                parts.extend([
                    f"movie=filename='{path}':dec_threads=1,settb=1/{fps}[joins]",
                    "[gridcut][joins]overlay=eof_action=pass[vc]",
                ])
        else:
            order = "".join(f"[v{i}][a{i}]" for i in range(n))
            parts.append(f"{order}concat=n={n}:v=1:a=1[vc][ac]")
        vout, aout = "[vc]", "[ac]"
        if audio_filter:
            parts.append(f"[ac]{audio_filter}[aout]")
            aout = "[aout]"
        return ";".join(parts), [vout, aout]

    order = "".join(f"[v{i}]" for i in range(n))
    parts.append(f"{order}concat=n={n}:v=1:a=0[vc]")
    return ";".join(parts), ["[vc]"]


def apply_cuts(
    edl: EDL,
    src: str | Path,
    dst: str | Path,
    *,
    info: MediaInfo | None = None,
    normalize_audio: bool = True,
    crf: int = 18,
    preset_speed: str = INTERMEDIATE_PRESET,
    cfg: Settings | None = None,
    defer_video: bool = False,
    on_progress: Callable[[float], None] | None = None,
) -> Path:
    """Исходник + EDL → видео без пауз. Возвращает путь к результату.

    `defer_video` — следом идёт кроп, и картинку пересожмёт он (докстринг модуля).
    """
    cfg = cfg or default_settings
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    info = info or probe(src)
    segments = segments_of(edl)
    # Описание от прошлого вызова в ту же папку: кроп принял бы обычную нарезку
    # за отложенную.
    deferred_path(dst).unlink(missing_ok=True)

    if not segments:
        raise ValueError("в EDL нет kept-кусков: нечего склеивать")

    src_fps = int(round(info.fps)) or cfg.render_fps
    # Частота ПОНИЖАЕТСЯ здесь, а не после кропа (`fps.to_output_fps`): тогда
    # кроп, замеры, маска и рендер сразу работают с меньшим числом кадров, а
    # лишнего прохода ffmpeg нет. Повышение (дорисовка до 60) — по-прежнему
    # после кропа: там кадр уже 1080×1920, а не исходные 4K.
    fps = min(src_fps, target_fps(info.fps, cfg))

    # Резать нечего — весь ролик целиком. Копируем без второго пересжатия.
    if (
        fps == src_fps
        and len(segments) == 1
        and segments[0].src_in <= 0.01
        and segments[0].src_out >= info.duration - 0.01
    ):
        if not normalize_audio or not info.has_audio:
            log.info("нарезка не требуется, копирую поток")
            ffmpeg(["-i", str(src), "-c", "copy", "-movflags", "+faststart", str(dst)],
                   timeout=1800, duration=info.duration, on_progress=on_progress)
            return dst

    audio_filter = None
    if normalize_audio and info.has_audio:
        audio_filter = loudnorm_filter(measure_loudness(src))

    dropped = sum(c.duration for c in edl.cuts if not c.kept)
    picture = _picture_segments(edl, segments) if info.has_audio else None
    offsets = _join_offsets(edl, segments)
    join_layer = None
    bridges = edl.camera and any(c.bridge_start is not None for c in edl.cuts)
    shot_crops = None
    moves = None
    raw_bridges = bridges and all(c.shot_offset is not None for c in edl.cuts if c.bridge_start is not None)
    if not offsets and (not bridges or raw_bridges) and info.has_audio:
        if raw_bridges and picture:
            _insert_bridges(edl, segments, picture, [False] * (len(segments) - 1))
        grid = picture or [(c.src_in, c.src_out) for c in segments]
        if edl.camera and any(c.shot_offset is not None for c in edl.cuts if not c.kept):
            # Only a silent handle or the end of a real turn may slide.
            # A discarded spoken take must never slip back into the picture.
            quiet = {c.src_out - c.picture_lead for c in edl.cuts
                     if c.reason == "drop_silence" and c.picture_lead >= 0}
            turns = {c.src_out for c in edl.cuts if c.bridge_start is not None}
            rolls = {i for i,(a,_) in enumerate(grid) if i and (a in quiet or a in turns)}
            moves = motion.track(src, frame_ranges(grid, fps), fps, info.width, info.height, rolls)
        if not moves:
            shot_crops = _shot_crops(edl, segments, info.width, info.height, src, grid, fps)
        if moves or shot_crops:
            picture = grid
        if moves and not bridges and edl.split_until is None and 24 <= fps <= 60:
            matches = {(c.src_in, c.src_out) for c in edl.cuts if not c.kept and c.shot_offset is not None}
            active = [(a.src_out, b.src_in) in matches for a, b in pairwise(segments)]
            with tempfile.NamedTemporaryFile(dir=dst.parent, suffix=".joins.mkv", delete=False) as f:
                layer = Path(f.name)
            if make_join_layer(src, layer, grid, active, fps, info.width, info.height, moves=moves):
                join_layer = str(layer.resolve())
            else:
                layer.unlink(missing_ok=True)
    elif (offsets or bridges) and info.has_audio:
        # Оценку позы берём как разрешение на выравнивание, а не как
        # команду двигать весь кадр. При отказе оптики остаётся прямой рез.
        picture = picture or [(c.src_in, c.src_out) for c in segments]
        with tempfile.NamedTemporaryFile(dir=dst.parent, suffix=".joins.mkv", delete=False) as f:
            layer = Path(f.name)
        active = [False] * (len(segments) - 1)
        if offsets:
            active = [offset != (0.0, 0.0) for offset in offsets[1:-1]]
        plain = picture.copy()
        matched = active.copy()
        required = _insert_bridges(edl, segments, picture, active) if bridges else set()
        ready = make_join_layer(src, layer, picture, active, fps, info.width, info.height,
                                required=required)
        if required and not ready:
            # Ошибка на повороте не отменяет выравнивание других стыков.
            picture = plain
            ready = make_join_layer(src, layer, picture, matched, fps, info.width, info.height)
        if ready:
            join_layer = str(layer.resolve())
        else:
            layer.unlink(missing_ok=True)

    # Без звука у cut.mp4 не осталось бы дорожки, по которой меряется длина.
    deferred = defer_video and defer_enabled() and info.has_audio and info.width > 0 and info.height > 0
    try:
        if deferred:
            log.info(
                "нарезка (картинку снимет кроп): %d кусков, вырезано %.1f с из %.1f с",
                len(segments), dropped, info.duration,
            )
            _defer(segments, src, dst, info=info, fps=fps, audio_filter=audio_filter,
                   picture=picture, join_layer=join_layer, shot_crops=shot_crops, moves=moves,
                   on_progress=on_progress)
            return dst

        fc, outputs = build_filter(segments, has_audio=info.has_audio, fps=fps,
                                   audio_filter=audio_filter, picture=picture, join_layer=join_layer, shot_crops=shot_crops, moves=moves)

        args = ["-i", str(src), "-filter_complex", fc]
        for label in outputs:
            args += ["-map", label]
        args += [
            "-c:v", "libx264", "-preset", preset_speed, "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-r", str(fps),
        ]
        long_video = info.duration > LONG_VIDEO_SECONDS
        if long_video:
            # Bound disk use before the 720p long render.
            args += ["-maxrate", "1500k", "-bufsize", "3000k"]
        if info.has_audio:
            args += ["-c:a", "aac", "-b:a", "128k" if long_video else "192k", "-ar", "48000"]
        args += ["-movflags", "+faststart", str(dst)]

        log.info(
            "нарезка: %d кусков, вырезано %.1f с из %.1f с",
            len(segments), dropped, info.duration,
        )
        ffmpeg(args, timeout=7200, duration=edl.out_duration, on_progress=on_progress)
    finally:
        if join_layer and not (deferred and deferred_path(dst).is_file()):
            Path(join_layer).unlink(missing_ok=True)
    return dst


def _defer(
    segments: list[Cut],
    src: Path,
    dst: Path,
    *,
    info: MediaInfo,
    fps: int,
    audio_filter: str | None,
    picture: list[tuple[float, float]] | None,
    join_layer: str | None,
    shot_crops: list[ShotCrop] | None = None,
    moves: list[motion.Shot] | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> None:
    """Звук нарезки и кадры для анализа — за один проход по исходнику."""
    # Локально: кроп тянет OpenCV, а обычной нарезке он не нужен.
    from src.pipeline.crop import CUT_THUMB_WIDTH, analyze_scale

    def even(v: float) -> int:
        return max(2, int(round(v / 2)) * 2)

    k = analyze_scale(info.width, info.height)
    proxy_w, proxy_h = even(info.width * k), even(info.height * k)
    thumb_w = CUT_THUMB_WIDTH
    thumb_h = even(thumb_w * info.height / info.width)
    step = max(1, int(round(fps / ANALYSIS_SAMPLE_FPS)))
    thumbs = dst.with_name(dst.name + ".thumbs.gray")

    fc, outputs = build_filter(segments, has_audio=True, fps=fps, audio_filter=audio_filter,
                               picture=picture, join_layer=join_layer, shot_crops=shot_crops, moves=moves)
    resize = "area" if k < 1.0 else "bicubic"
    fc += (
        f";[vc]{_grid(fps, fixed=bool(picture))},split=2[an_t][an_p]"
        f";[an_t]scale={thumb_w}:{thumb_h}:flags=area,format=gray[thumbs]"
        f";[an_p]select='not(mod(n\\,{step}))',scale={proxy_w}:{proxy_h}:flags={resize}[proxy]"
    )
    ffmpeg(
        [
            "-i", str(src), "-filter_complex", fc,
            # Видео для детектора: кадров мало, они маленькие, а качество — с
            # запасом, чтобы лицо не плыло от сжатия.
            "-map", "[proxy]", "-map", outputs[1],
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p",
            "-fps_mode", "passthrough",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", str(dst),
            "-map", "[thumbs]", "-fps_mode", "passthrough", "-f", "rawvideo", str(thumbs),
        ],
        timeout=7200, duration=sum(c.duration for c in segments), on_progress=on_progress,
    )
    frames = thumbs.stat().st_size // (thumb_w * thumb_h)
    if frames <= 0:
        raise RuntimeError("нарезка не дала ни одного кадра")
    meta = DeferredCut(
        picture=picture, join_layer=join_layer, shot_crops=shot_crops, moves=moves,
        src=str(src), segments=[(c.src_in, c.src_out) for c in segments], fps=fps,
        width=info.width, height=info.height, frames=frames, step=step,
        proxy_w=proxy_w, proxy_h=proxy_h,
        thumbs=str(thumbs), thumb_w=thumb_w, thumb_h=thumb_h,
    )
    deferred_path(dst).write_text(json.dumps(asdict(meta), ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":  # python -m src.pipeline.cut in.mp4 edl.json out.mp4
    import json
    import sys

    from src.core.logging import setup_logging

    setup_logging(default_settings.log_level)
    source, edl_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    edl_obj = EDL(**json.loads(Path(edl_path).read_text(encoding="utf-8")))
    print(apply_cuts(edl_obj, source, out))
