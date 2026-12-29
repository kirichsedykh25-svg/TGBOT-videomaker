"""M2: words.json → edl.json.

Разделение ответственности жёсткое:

- Python считает время: паузы, границы кусков, пересчёт таймлайна. Всё
  детерминированно и тестируемо.
- LLM решает смысл: где хук, что паразит, как разбить на блоки, что выделить.
  Возвращает только индексы слов (§0.1).
- Если LLM недоступна или дважды соврала — детерминированный режиссёр собирает
  EDL без акцентов и b-roll. Ролик всё равно соберётся (§3).
"""

from __future__ import annotations

import itertools
import logging
import math
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from src.core.config import Settings, settings as default_settings
from src.core.edl import (
    ANCHOR_TRACK_MAX,
    PANEL_MAX,
    BLOCK_MAX_WORDS,
    BLOCK_POSTER_MAX_WORDS,
    BLOCK_QUIET_MIN_WORDS,
    EDL,
    Brief,
    Focus,
    LIST_ITEM_MAX_WORDS,
    LIST_MAX,
    LIST_MAX_ITEMS,
    LIST_MIN_ITEMS,
    AnchorTrack,
    CaptionBlock,
    CaptionWord,
    Cut,
    Emphasis,
    Word,
    list_runs,
    validate_edl,
)
from src.core.geometry import single_emoji
from src.core.proc import ProcError, ffmpeg
from src.core.text import is_hesitation, strip_punctuation
from src.llm.client import LLMBadOutput, LLMBudgetExceeded, LLMClient, LLMUnavailable
from src.llm.schemas import DIRECT_SCHEMA

log = logging.getLogger(__name__)

EPS = 1e-3
SENTENCE_END = re.compile(r"[.!?…]+[\"»)]*$")

# Крупность (Ф6). Смена происходит на резе и только на нём, поэтому единственное,
# что здесь нужно решить, — на каком именно резе.
#
# FRAMING_MIN_HOLD: сколько секунд крупность обязана простоять, прежде чем её
# можно менять. Русская речь даёт рез каждые 2-4 секунды; без выдержки крупность
# скакала бы почти на каждом, и монтаж превратился бы в мигание.
#
# Величина связана с `crop.MIN_SECONDS_PER_FRAMING` и раньше ей противоречила.
# Выдержка 2.2 с давала смену почти на каждом резе: замер на смоделированной
# нарезке — 4 смены на 20 секундах, 13 на шестидесяти, 41 на трёх минутах. Всё,
# что длиннее полуминуты, упиралось в потолок кусков и МОЛЧА схлопывалось в одно
# окно на весь ролик, то есть Ф6 выключалась ровно там, где ролик длинный.
# 4.5 с — это не вкус, а согласование: кроп считает мельтешением чаще одной смены
# на 4 секунды, и план режиссёра обязан в это влезать по построению. Считается это
# по ИНТЕРВАЛАМ, а не по кускам: n крупностей занимают n−1 интервал, поэтому
# потолок в кропе и написан как `covered / 4.0 + 1`. Раньше «+1» там не было, и на
# роликах 10-20 секунд план режиссёра пробивал собственный потолок кропа.
FRAMING_MIN_HOLD = 4.5
# FRAMING_MIN_SEGMENT: короткому куску своя крупность не достаётся — зритель
# успеет заметить только скачок, но не сам план. Это касается и хука: хук,
# который короче, чем нужно, чтобы его прочитали, даёт не крупный план, а рывок.
FRAMING_MIN_SEGMENT = 0.8

# --------------------------------------------------------------------------- нарезка

FILLER_JOIN = 0.08  # почти слитные «э-э, эм» — одна заминка и один рез
MIN_PAUSE_REMOVAL = 0.20  # короткая тишина на краю файла
MIN_INTERNAL_PAUSE_REMOVAL = 0.27  # внутри фразы не делать скачок ради нескольких кадров
SENTENCE_BREATH_PAD = 0.15  # законченная мысль: сохранить естественный ритм
CLAUSE_BREATH_PAD = 0.07
UNCLEAR_EDGE_PAD = 0.10  # пограничная метка ASR не должна съесть тихий слог
SPEECH_GUARD = 0.05  # поверх уже добавленного Silero запаса в 100 мс
FILLER_VAD_MARGIN = 0.20  # короткий запас VAD вокруг самой заминки, а не отдельная реплика


def hesitation_indices(words: Sequence[Word], cfg: Settings | None = None) -> set[int]:
    """Одиночные долгие заминки и серии коротких, вместе ставшие долгими."""
    cfg = cfg or default_settings
    out: set[int] = set()
    for filler, group in itertools.groupby(words, key=lambda w: is_hesitation(w.text)):
        if not filler:
            continue
        run: list[int] = []
        end, voiced = 0.0, 0.0
        for w in group:
            if run and w.start - end > FILLER_JOIN:
                if voiced + EPS >= cfg.cut_min_filler:
                    out.update(run)
                run, voiced = [], 0.0
            voiced += max(0.0, w.end - (max(w.start, end) if run else w.start))
            run.append(w.idx)
            end = max(end, w.end)
        if voiced + EPS >= cfg.cut_min_filler:
            out.update(run)
    return out


# Запинки: куски, которые режиссёр назвал сбивчивыми. Модель здесь судит о
# смысле («начал фразу, бросил, сказал заново»), а мера — наша: каждый вырез —
# видимый скачок кадра, и без потолков ролик снова стал бы рваным (см.
# `edl_from_plan`: ровно из-за этого выброс слов у модели когда-то отобрали).
STUMBLE_MAX_WORDS = 8  # длиннее — это уже не запинка, а мысль
STUMBLE_MAX_S = 5.0
STUMBLE_WINDOW = 6.0  # не больше одного выреза на столько секунд ролика
STUMBLE_MAX = 8
STUMBLE_KEEP_S = 1.2  # между двумя вырезами остаётся хотя бы столько речи
STUMBLE_SHARE = 0.2  # всего вырезается не больше этой доли речи
# Слово, в котором распознавание не уверено, помечается в транскрипте: модель
# не слышит звук, и «невнятно» для неё — только эта пометка.
UNCLEAR_PROB = 0.4


def stumble_cap(source_duration: float, cfg: Settings | None = None) -> int:
    cfg = cfg or default_settings
    if not getattr(cfg, "cut_stumbles", True):
        return 0
    return min(STUMBLE_MAX, max(1, math.ceil(source_duration / STUMBLE_WINDOW)))


def stumble_indices(
    words: Sequence[Word],
    raw: Any,
    source_duration: float,
    *,
    protect: Iterable[int] = (),
    cfg: Settings | None = None,
) -> set[int]:
    """Слова запинок, которые режем: заявки модели, прошедшие меру.

    Заявка — `{"from": i, "to": j}`, кусок подряд идущих слов. Отклоняется
    длинная, задевающая защищённое слово (конец хука), стоящая вплотную к
    предыдущему вырезу и всё, что сверх потолков числа и доли. Идём по порядку
    ролика: первые запинки зритель видит раньше, им и место.
    """
    cap = stumble_cap(source_duration, cfg)
    if cap <= 0 or not isinstance(raw, list) or not words:
        return set()
    order = {w.idx: n for n, w in enumerate(words)}
    guarded = set(protect)
    asked: list[tuple[int, int]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        a, b = item.get("from"), item.get("to")
        if isinstance(a, int) and isinstance(b, int) and a in order and b in order and a <= b:
            asked.append((order[a], order[b]))
    speech = max(0.0, words[-1].end - words[0].start)
    budget = speech * STUMBLE_SHARE
    out: set[int] = set()
    taken, spent, last_end = 0, 0.0, None
    for a, b in sorted(set(asked)):
        if taken >= cap:
            break
        piece = words[a : b + 1]
        length = piece[-1].end - piece[0].start
        if len(piece) > STUMBLE_MAX_WORDS or length > STUMBLE_MAX_S:
            continue
        if len(piece) == len(words) or any(w.idx in guarded for w in piece):
            continue
        if last_end is not None and piece[0].start - last_end < STUMBLE_KEEP_S:
            continue
        if spent + length > budget:
            continue
        out.update(w.idx for w in piece)
        taken, spent, last_end = taken + 1, spent + length, piece[-1].end
    if asked:
        log.info("режиссёр: запинок названо %d, вырезано %d (%.1f с)", len(asked), taken, spent)
    return out


def _retakes(words: Sequence[Word], speech: Sequence[Sequence[float]]) -> list[dict[str, int]]:
    """Без режиссёра узнаём только явный перезапуск на соседних репликах VAD."""
    phrases = [[w for w in words if start <= w.mid < end] for start, end in speech]
    requests = []
    for first, second in zip(phrases, phrases[1:]):
        if not first or not second or second[0].start - first[-1].end > 2.5:
            continue
        a = [_norm(w.text) for w in first]
        b = [_norm(w.text) for w in second]
        # Незаконченная условная конструкция: «если вам… если X вам …».
        restart = (
            len(a) == 2 and len(b) >= 4 and a[0] == b[0] == "если"
            and a[1] in {"я", "мы", "вы", "ты", "вам", "нам", "мне", "тебе"}
            and a[1] in b[1:3] and not SENTENCE_END.search(first[-1].text)
        )
        # Полный повтор с теми же словами. Допускается перестановка
        # нейтральной частицы, но не отрицания, числа или имени.
        if len(a) == len(b) and 5 <= len(a) <= STUMBLE_MAX_WORDS and a[:2] == b[:2]:
            restart = a == b or (
                a.count("просто") == b.count("просто") == 1
                and [w for w in a if w != "просто"] == [w for w in b if w != "просто"]
            )
        if restart:
            requests.append({"from": first[0].idx, "to": first[-1].idx})
    return requests


def assign_framing(cuts: Sequence[Cut]) -> None:
    """Проставляет крупность оставленным кускам. На месте, по готовым резам.

    LLM здесь не участвует и в схему `framing` не входит: чередование планов —
    это ремесло монтажёра, полностью выводимое из уже принятых решений о резах.
    Модели тут нечего добавить, а возможность ошибиться — есть.

    Правило: хук снимаем крупно (это единственный кусок, который обязан удержать
    зрителя), дальше крупность чередуется, но не чаще FRAMING_MIN_HOLD секунд и
    только на кусках длиннее FRAMING_MIN_SEGMENT. Выброшенные куски остаются со
    своим значением по умолчанию: их никто не увидит.

    Порог длины действует и на хук. Хук в полсекунды — это не крупный план, а
    вспышка: зритель увидит только скачок кадра, а сам план прочитать не успеет,
    и лучше отдать такой кусок общей крупности.

    Выдержка действует и на ПЕРВУЮ крупность. Хук не обязан быть первым kept-куском
    (его выбирает `hook_end_word`), и тогда всё, что было до него, оставалось со
    значением по умолчанию: ролик открывался планом на 0.4 секунды и сразу менял
    крупность — та же вспышка, только в начале. Заодно это единственный случай,
    когда план режиссёра нарушал арифметику потолка кропа
    (`crop.MIN_SECONDS_PER_FRAMING`): все интервалы, кроме первого, по построению
    не короче FRAMING_MIN_HOLD.
    """
    current = "wide"
    hold = 0.0
    kept = sorted((c for c in cuts if c.kept), key=lambda c: c.src_in)
    for cut in kept:
        if cut.reason == "hook" and cut.duration >= FRAMING_MIN_SEGMENT:
            current, hold = "tight", 0.0
        elif hold >= FRAMING_MIN_HOLD and cut.duration >= FRAMING_MIN_SEGMENT:
            current, hold = ("wide" if current == "tight" else "tight"), 0.0
        cut.framing = current  # type: ignore[assignment]
        hold += cut.duration

    # Первая крупность короче выдержки — отдаём эти куски следующей: короткий
    # «разгон» перед хуком не читается как план, только как рывок.
    head = list(itertools.takewhile(lambda c: c.framing == kept[0].framing, kept)) if kept else []
    if 0 < len(head) < len(kept) and sum(c.duration for c in head) < FRAMING_MIN_HOLD:
        nxt = kept[len(head)].framing
        for cut in head:
            cut.framing = nxt


# Сколько ролик длится после НАЧАЛА последнего слова: столько нужно, чтобы слово
# в субтитрах успело появиться и прочитаться. Дальше конца исходника не уходит.
LAST_WORD_SHOW = 0.6


def _pauses_in_gap(
    start: float, end: float, speech: Sequence[tuple[float, float]], *, minimum: float = MIN_PAUSE_REMOVAL
) -> Iterable[Cut]:
    """Из зазора между словами берём только достаточно длинные тихие участки."""
    cursor = start
    for voiced_in, voiced_out in speech:
        if voiced_out <= cursor:
            continue
        if voiced_in >= end:
            break
        if voiced_in - cursor + EPS >= minimum:
            yield Cut(src_in=cursor, src_out=voiced_in, reason="drop_silence")
        cursor = voiced_out
    if end - cursor + EPS >= minimum:
        yield Cut(src_in=cursor, src_out=end, reason="drop_silence")


def build_cuts(
    words: Sequence[Word],
    source_duration: float,
    *,
    drop: Iterable[int] = (),
    hook_end_word: int | None = None,
    speech_spans: Sequence[Sequence[float]] | None = None,
    verified_fillers: Sequence[tuple[float, float]] = (),
    verified_retakes: Sequence[tuple[float, float]] = (),
    cfg: Settings | None = None,
) -> list[Cut]:
    """Планируем вырезы, затем оставляем всё, что лежит между ними.

    Паузы не задевают слова или голос по VAD. Заминка вырезается целиком
    либо остаётся целиком, если её тайминг пересекается с соседней речью.
    """
    cfg = cfg or default_settings
    whole = [Cut(src_in=0.0, src_out=source_duration, reason="keep")]
    drop_set = set(drop)
    if not words or all(w.idx in drop_set for w in words):
        return whole

    # Времена Silero уже включают 100 мс запаса с каждой стороны.
    speech = sorted((a - SPEECH_GUARD, b + SPEECH_GUARD) for a, b in speech_spans or () if a < b)
    candidates: list[Cut] = []
    left = 0.0
    previous: Word | None = None
    pending: list[Word] = []

    def quiet_gap(prev: Word | None, following: Word | None, left_edge: float, right_edge: float) -> None:
        start = left_edge + cfg.cut_pad_after if prev is not None else 0.0
        end = right_edge - cfg.cut_pad_before if following is not None else right_edge
        internal = prev is not None and following is not None
        if internal:
            if right_edge - left_edge <= cfg.cut_max_gap:
                return
            # Между предложениями оставляем немного больше воздуха, а короткий
            # вдох внутри речи и неуверенные края не превращаем в jump-cut.
            if SENTENCE_END.search(prev.text.rstrip()):
                start += SENTENCE_BREATH_PAD
            elif prev.text.rstrip('»" )').endswith((",", ";", ":")):
                start += CLAUSE_BREATH_PAD
        if prev is not None and prev.prob < UNCLEAR_PROB:
            start += UNCLEAR_EDGE_PAD
        if following is not None and following.prob < UNCLEAR_PROB:
            end -= UNCLEAR_EDGE_PAD
        if following is None and prev is not None:
            start = max(start, prev.start + LAST_WORD_SHOW)
        candidates.extend(_pauses_in_gap(
            start, end, speech, minimum=MIN_INTERNAL_PAUSE_REMOVAL if internal else MIN_PAUSE_REMOVAL,
        ))

    def keep_pending(following: Word | None, right: float) -> None:
        # Сомнительная заминка остаётся речью. Это не повод оставлять длинную
        # подтверждённую тишину до и после неё: режем каждый зазор независимо.
        edge, prev = left, previous
        for item in pending:
            quiet_gap(prev, item, edge, item.start)
            edge, prev = max(edge, item.end), item
        quiet_gap(prev, following, edge, right)

    def add_gap(following: Word | None) -> None:
        right = following.start if following is not None else source_duration
        start = left + cfg.cut_pad_after if previous is not None else 0.0
        end = right - cfg.cut_pad_before if following is not None else right
        if following is None and previous is not None:
            start = max(start, previous.start + LAST_WORD_SHOW)

        if pending:
            first = pending[0].start
            last = max(w.end for w in pending)
            if not left <= first < last <= right:
                keep_pending(following, right)
                return
            # Несколько предложенных на выброс слов могут обрамлять
            # реплику, которую ASR не распознал. Не удаляем такой кусок.
            for p, q in zip(pending, pending[1:]):
                if any(
                    min(q.start - FILLER_VAD_MARGIN, b) > max(p.end + FILLER_VAD_MARGIN, a)
                    for a, b in speech
                ):
                    keep_pending(following, right)
                    return
            # Низкая уверенность ASR сама по себе не доказывает заминку.
            # Без отдельного голосового островка рискуем вырезать тихое слово.
            if any(w.prob < UNCLEAR_PROB for w in pending) and not any(
                first - FILLER_VAD_MARGIN <= a <= first and last <= b <= last + FILLER_VAD_MARGIN + SPEECH_GUARD + 0.1
                and left <= a and b <= right for a, b in speech
            ):
                keep_pending(following, right)
                return
            # Паддинг не оставляет слышимый хвост заминки. Голос далеко
            # за границами заминки — не она: не захватываем его с паузой.
            a, b = min(start, first), max(end, last)
            for voiced_in, voiced_out in speech:
                # Весь голосовой отрезок — отклонённый дубль. Конец VAD
                # включает затухание слога и запас, а не начало новой речи.
                if (first - FILLER_VAD_MARGIN <= voiced_in <= first
                        and last <= voiced_out <= last + FILLER_VAD_MARGIN + SPEECH_GUARD + 0.1
                        and left <= voiced_in and voiced_out <= right):
                    continue
                if voiced_in < first - FILLER_VAD_MARGIN and voiced_out > a:
                    a = min(first, voiced_out)
                if voiced_out > last + FILLER_VAD_MARGIN and voiced_in < b:
                    b = max(last, voiced_in)
            candidates.append(Cut(src_in=a, src_out=b, reason="drop_filler"))
            return

        # Только между сохранёнными словами. Метка VAD на самой заминке
        # закономерна: это голос. Границы уже проверены на пробном звуке.
        confirmed = [(a, b) for a, b in verified_fillers if left <= a < b <= right]
        if confirmed:
            candidates.extend(Cut(src_in=a, src_out=b, reason="drop_filler") for a, b in confirmed)
            return
        quiet_gap(previous, following, left, right)

    for w in words:
        if w.idx in drop_set:
            pending.append(w)
            continue
        add_gap(w)
        # Если вырез заминки отклонён, её целиком защищает тот же предел.
        left = max(left, w.end, max((p.end for p in pending), default=0.0))
        previous = w
        pending.clear()
    add_gap(None)

    # Отдельно подтверждённый дубль заменяет внутренние резы и заявки
    # модели. Не даём второй заявке вырезать начало оставленного дубля.
    if cfg.cut_stumbles and verified_retakes:
        for a, b in verified_retakes:
            if not 0 <= a < b <= source_duration or (0 < a < cfg.cut_min_segment
                                                      or source_duration - b < cfg.cut_min_segment):
                continue
            if any(w.idx == hook_end_word and a <= w.mid < b for w in words):
                continue
            candidates = [c for c in candidates if c.src_out <= a or c.src_in >= b + cfg.cut_min_segment]
            candidates.append(Cut(src_in=a, src_out=b, reason="drop_filler"))
        candidates.sort(key=lambda c: c.src_in)

    # Два реза не должны образовывать вспышку короткого кадра. При конфликте
    # удаление явной заминки важнее тишины, а из равных берём более длинный рез.
    removals: list[Cut] = []
    for cut in candidates:
        cut.src_in = round(max(0.0, cut.src_in), 3)
        cut.src_out = min(source_duration, round(cut.src_out, 3))
        # A fractional last millisecond isn't a retained shot. Without
        # snapping, min_segment vetoes the entire trailing silence cut.
        if source_duration - cut.src_out < EPS:
            cut.src_out = source_duration
        if cut.duration <= EPS:
            continue
        before, after = cut.src_in, source_duration - cut.src_out
        if 0 < before < cfg.cut_min_segment or 0 < after < cfg.cut_min_segment:
            continue
        if removals and cut.src_in - removals[-1].src_out < cfg.cut_min_segment:
            prev = removals[-1]
            priority = (cut.reason == "drop_filler", cut.duration)
            if priority <= (prev.reason == "drop_filler", prev.duration):
                continue
            removals.pop()
        removals.append(cut)

    remaining = source_duration - sum(c.duration for c in removals)
    if not removals or remaining <= EPS or remaining < source_duration * cfg.min_speech_ratio:
        return whole

    hook_word = next((w for w in words if w.idx == hook_end_word), None)
    cuts: list[Cut] = []
    cursor = 0.0
    for removal in removals:
        if removal.src_in > cursor:
            cuts.append(Cut(src_in=cursor, src_out=removal.src_in, reason="keep"))
        cuts.append(removal)
        cursor = removal.src_out
    if cursor < source_duration:
        cuts.append(Cut(src_in=cursor, src_out=source_duration, reason="keep"))
    if hook_word is not None:
        kept = [c for c in cuts if c.kept]
        hook = next((c for c in kept if c.src_in <= hook_word.mid <= c.src_out), kept[0])
        hook.reason = "hook"
    assign_framing(cuts)
    return cuts


# 46 с узбекской речи перед русской — выходил без первых 38.6 с. Такой кусок
# возвращается в монтаж целиком, без субтитров: вырезать человека на полуслове
# хуже, чем показать его без подписи.
UNHEARD_SNAP = 0.4  # край куска ближе этого к краю реза — рез не дробится


def keep_unheard_speech(edl: EDL, spans: Iterable[Sequence[float]] | None) -> float:
    """Вернуть в монтаж вырезанные куски с речью без слов. Отдаёт, сколько секунд."""
    speech = sorted((float(a), float(b)) for a, b in spans or () if float(b) > float(a))
    if not speech:
        return 0.0
    # Слово, выброшенное нарочно (заминка, запинка), остаётся вырезанным: кусок
    # возвращается только там, где слов нет вовсе.
    mids = [w.mid for w in edl.words]
    cuts: list[Cut] = []
    back = 0.0
    for cut in edl.cuts:
        if cut.kept:
            cuts.append(cut)
            continue
        cursor = cut.src_in
        for a, b in speech:
            a, b = max(a, cut.src_in), min(b, cut.src_out)
            if a - cut.src_in < UNHEARD_SNAP:
                a = cut.src_in
            if cut.src_out - b < UNHEARD_SNAP:
                b = cut.src_out
            a = max(a, cursor)
            if b - a < EPS or any(a <= m <= b for m in mids):
                continue
            if a - cursor > EPS:
                cuts.append(Cut(src_in=round(cursor, 3), src_out=round(a, 3), reason=cut.reason))
            cuts.append(Cut(src_in=round(a, 3), src_out=round(b, 3), reason="keep"))
            back += b - a
            cursor = b
        if cut.src_out - cursor > EPS:
            cuts.append(Cut(src_in=round(cursor, 3), src_out=round(cut.src_out, 3), reason=cut.reason))
    if back:
        edl.cuts = cuts
        assign_framing(edl.cuts)
        log.info("речь без слов возвращена в монтаж: %.1f с", back)
    return back


# --------------------------------------------------------------------------- блоки


def split_blocks(
    words: Sequence[Word],
    kept_idx: Sequence[int],
    *,
    cfg: Settings | None = None,
) -> list[list[int]]:
    """Детерминированная разбивка на ПЛАКАТЫ — нижний регистр субтитра.

    Рвём по: концу предложения, заметной паузе, лимиту слов, лимиту символов.
    Тихий регистр здесь не появляется: он не следствие лимитов, а решение, и
    принимает его `compose_blocks`.
    """
    cfg = cfg or default_settings
    by_idx = {w.idx: w for w in words}
    blocks: list[list[int]] = []
    current: list[int] = []
    chars = 0
    # Почему блок был закрыт: склеивать обратно можно только счётный разрыв.
    hard_break: list[bool] = []

    def close(hard: bool) -> None:
        nonlocal current, chars
        blocks.append(current)
        hard_break.append(hard)
        current, chars = [], 0

    for idx in kept_idx:
        w = by_idx[idx]
        wlen = len(w.text)
        if current:
            prev = by_idx[current[-1]]
            gap_break = (w.start - prev.end) > cfg.sub_gap_split
            char_break = chars + wlen + 1 > cfg.sub_max_chars
            count_break = len(current) >= cfg.sub_max_words
            if gap_break or char_break or count_break:
                close(hard=gap_break or char_break)

        current.append(idx)
        chars += wlen + 1

        if SENTENCE_END.search(w.text) and len(current) >= 2:
            close(hard=True)

    if current:
        blocks.append(current)
        hard_break.append(False)

    # Одинокое слово в хвосте выглядит как обрубок — приклеиваем к предыдущему
    # блоку, но только если разрыв был счётным и склейка не ломает лимиты.
    if len(blocks) >= 2 and len(blocks[-1]) == 1 and not hard_break[-2]:
        prev_block, tail = blocks[-2], blocks[-1]
        limit = min(cfg.sub_max_words + 1, BLOCK_POSTER_MAX_WORDS)
        joined_chars = sum(len(by_idx[i].text) + 1 for i in (*prev_block, *tail))
        if len(prev_block) + 1 <= limit and joined_chars <= cfg.sub_max_chars * 1.35:
            blocks[-2].extend(blocks.pop())
    return blocks


# Сколько секунд речи приходится на один тихий блок. В эталоне тихий блок один
# на 23.6 с (§1.4.1), и 12 с — это та же плотность, записанная так, чтобы на
# ролике эталонной длины выходил ровно один (`int(23.6/12) == 1`), а на минуте —
# пять. Приём редкий: когда субтитры уезжают наверх часто, это читается не как
# смена регистра, а как то, что они там и живут.
QUIET_EVERY_SECONDS = 12.0
# Сколько слов обязано остаться прогону после тихого блока. Точка стоит в конце
# прогона, и этот конец — пик: набрать его мелким кеглем значит выбросить
# единственный кадр, ради которого блок был коротким.
QUIET_POSTER_TAIL = 2


def _breath_runs(
    words: Sequence[Word], kept_idx: Sequence[int], cfg: Settings
) -> list[list[int]]:
    """Речь, разрезанная там, где говорящий дышит: конец предложения и пауза.

    Это те же два «жёстких» разрыва, что и в `split_blocks`. Всё, что внутри
    прогона, — связный ход мысли: разрывы по счёту слов и по длине строки
    расставлены версткой, а не речью, и выбирать по ним регистр нельзя.
    """
    by_idx = {w.idx: w for w in words}
    runs: list[list[int]] = []
    current: list[int] = []
    for idx in kept_idx:
        w = by_idx[idx]
        if current and (w.start - by_idx[current[-1]].end) > cfg.sub_gap_split:
            runs.append(current)
            current = []
        current.append(idx)
        if SENTENCE_END.search(w.text):
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def compose_blocks(
    words: Sequence[Word],
    kept_idx: Sequence[int],
    *,
    cfg: Settings | None = None,
) -> list[tuple[list[int], str, bool]]:
    """Раскадровка субтитров в ДВА регистра: (слова, позиция, тихий ли) на блок.

    Регистр возвращается ТРЕТЬИМ значением, а не выводится потом из позиции:
    регистр и позиция независимы (§1.4.1 — наверху стоят оба регистра), и
    фолбэк-режиссёр объявляет свой выбор так же явно, как LLM-режиссёр.

    Фолбэк обязан держать не только текст, но и облик. Замер золотой маски: у
    эталона размер главного слова гуляет 2.7-7.5 % высоты кадра (медиана 4.5 %),
    у нас 4.0-6.2 % (медиана 6.0 %) — потому что все блоки выходили одной длины
    и после подгонки строки под ширину получались одного кегля. Разброс даёт
    разная ДЛИНА блока, и в фолбэке её тоже надо выбирать, а не получать.

    Тихий блок (§1.4.1) забирает ГОЛОВУ прогона, который открывает новое
    предложение, а плакаты достаются хвосту. Это дешёвый заменитель смысла —
    тот же приём, что у `lead_word`: начало фразы ставит условие и объясняет
    («то есть если ты думаешь о том, что»), а точка стоит в конце, и конец
    поэтому и есть пик, который мелким кеглем набирать нельзя. Первый прогон
    ролика в кандидаты не входит: это хук, единственный блок, обязанный
    удержать зрителя, и он плакат по определению.

    Бюджет считается по длительности речи (QUIET_EVERY_SECONDS) и тратится на
    самые ранние кандидаты — так же, как потолки привязки и плашки оставляют
    ПЕРВЫЕ блоки.
    """
    cfg = cfg or default_settings
    by_idx = {w.idx: w for w in words}
    runs = _breath_runs(words, kept_idx, cfg)
    span = (
        by_idx[kept_idx[-1]].end - by_idx[kept_idx[0]].start if kept_idx else 0.0
    )
    budget = max(1, int(span / QUIET_EVERY_SECONDS))

    out: list[tuple[list[int], str, bool]] = []
    for n, run in enumerate(runs):
        rest = run
        take = min(BLOCK_MAX_WORDS, len(rest) - QUIET_POSTER_TAIL)
        opens_sentence = n > 0 and bool(SENTENCE_END.search(by_idx[runs[n - 1][-1]].text))
        if budget > 0 and opens_sentence and take >= BLOCK_QUIET_MIN_WORDS:
            out.append((list(rest[:take]), "top", True))
            rest = rest[take:]
            budget -= 1
        for group in split_blocks(words, rest, cfg=cfg):
            out.append((group, "auto", False))
    return out


# --------------------------------------------------------------------------- сборка EDL


def deterministic_edl(
    words: Sequence[Word],
    source_duration: float,
    *,
    preset: str | None = None,
    cut_pauses: bool = True,
    stumbles: bool = True,
    speech_spans: Sequence[Sequence[float]] | None = None,
    verified_fillers: Sequence[tuple[float, float]] = (),
    verified_retakes: Sequence[tuple[float, float]] = (),
    cfg: Settings | None = None,
) -> EDL:
    """Фолбэк-режиссёр: без b-roll и без разбора смысла, но ролик собирается всегда (§3).

    Выделение здесь всё же расставляется — детерминированно (`lead_word`). Это
    не разбор смысла, а защита от стены ровного крупного текста: после С1 кегль
    внутри блока стал иерархией, и блок без выделенного слова читается хуже,
    чем блок с приблизительно выбранным.

    Регистров два, как и у LLM-пути (`compose_blocks`): иначе ролик, упавший в
    фолбэк, терял не b-roll, а сам облик — все блоки одной длины и одного кегля.
    В тихом блоке выделения нет по определению, и `lead_word` в него не лезет.
    """
    cfg = cfg or default_settings
    drop = hesitation_indices(words, cfg) if cut_pauses else set()
    if cut_pauses and stumbles and speech_spans and cfg.cut_stumbles:
        drop.update(stumble_indices(words, _retakes(words, speech_spans), source_duration, cfg=cfg))
    cuts = (
        build_cuts(words, source_duration, drop=drop, speech_spans=speech_spans,
                   verified_fillers=verified_fillers, cfg=cfg,
                   verified_retakes=verified_retakes if stumbles else ())
        if cut_pauses
        else [Cut(src_in=0.0, src_out=source_duration, reason="keep")]
    )
    edl = EDL(
        source_duration=source_duration,
        words=list(words),
        cuts=cuts,
        captions=[],
        preset=preset or cfg.default_preset,
    )
    kept = [w.idx for w in words if _is_kept(w, cuts)]
    by_idx = {w.idx: w for w in words}
    blocks: list[CaptionBlock] = []
    for group, position, quiet in compose_blocks(words, kept, cfg=cfg):
        # Иерархию кегля держим и здесь: без неё запасной режиссёр отдаёт стену
        # ровного крупного текста, а это заметнее, чем отсутствие b-roll.
        # Исключение — тихий блок: в эталоне у него нет ни одного золотого
        # слова (§1.4.1), и выделение в мелком кегле наверху это не иерархия, а
        # пятно.
        lead = None if quiet else lead_word(group, by_idx)
        blocks.append(
            CaptionBlock(
                words=[
                    CaptionWord(
                        word_idx=i,
                        emphasis=Emphasis.ACCENT if i == lead else Emphasis.NONE,
                    )
                    for i in group
                ],
                position=position,  # type: ignore[arg-type]
                # Регистр объявляем, а не оставляем на догадку: иначе плакат,
                # который уклонение подняло наверх, потерял бы золото у pulse.
                quiet=quiet,
            )
        )
    edl.captions = blocks
    return edl


def cover_missing(
    blocks: list[CaptionBlock], kept: Sequence[int], by_idx: Mapping[int, Word]
) -> list[CaptionBlock]:
    """Досыпать в субтитры слова, которые модель исключила, а мы оставили.

    Модель строит блоки и список на выброс ВМЕСТЕ: раз слово выброшено, в блок
    она его не кладёт. Её выброс мы больше не принимаем (режем только затяжные
    заминки), и такое слово осталось бы звучать без субтитра — валидатор ловит
    это как «слова не попали ни в один блок».

    Слово подсаживается к соседу по индексу: после `i-1`, иначе перед `i+1`,
    иначе отдельным блоком. Переполненный блок режется на куски, и каждому
    куску, оставшемуся без выделения, `lead_word` возвращает главное слово —
    иначе после разреза половина блока вышла бы стеной ровного текста (С3).
    """
    present = {cw.word_idx for b in blocks for cw in b.words}
    for i in [i for i in kept if i not in present]:
        placed = False
        for b in blocks:
            idxs = [cw.word_idx for cw in b.words]
            if i - 1 in idxs:
                b.words.insert(idxs.index(i - 1) + 1, CaptionWord(word_idx=i))
                placed = True
                break
            if i + 1 in idxs:
                b.words.insert(idxs.index(i + 1), CaptionWord(word_idx=i))
                placed = True
                break
        if not placed:
            blocks.append(CaptionBlock(words=[CaptionWord(word_idx=i)]))

    blocks.sort(key=lambda b: b.words[0].word_idx if b.words else 0)

    out: list[CaptionBlock] = []
    for b in blocks:
        # Потолок у регистров разный: плакату больше BLOCK_POSTER_MAX_WORDS
        # слов нельзя (строка уедет за кадр), тихий блок держит BLOCK_MAX_WORDS.
        # Резать тихий блок по плакатному потолку значило бы разменять его на
        # два плаката и потерять регистр из-за одного досыпанного слова.
        # Спрашиваем РЕГИСТР, а не позицию: наверху стоят оба (§1.4.1).
        limit = BLOCK_MAX_WORDS if b.quiet_register() else BLOCK_POSTER_MAX_WORDS
        if len(b.words) <= limit:
            out.append(b)
            continue
        for k in range(0, len(b.words), limit):
            out.append(
                CaptionBlock(
                    words=b.words[k : k + limit],
                    position=b.position,
                    quiet=b.quiet,
                    anchor_track=b.anchor_track,
                    panel=b.panel,
                )
            )
    for b in out:
        # Золото досыпаем только плакату: у тихого регистра выделенного слова
        # нет вовсе. Регистр спрашиваем у блока — у куска, отрезанного от
        # длинного тихого блока, длина уже плакатная, а регистр остался тихим.
        if any(cw.emphasis != Emphasis.NONE for cw in b.words) or b.quiet_register():
            continue
        lead = lead_word([cw.word_idx for cw in b.words], by_idx)
        for cw in b.words:
            if cw.word_idx == lead:
                cw.emphasis = Emphasis.ACCENT
    return out


def lead_word(idxs: Sequence[int], by_idx: Mapping[int, Word]) -> int | None:
    """Какое слово поднять, если режиссёр не назвал ни одного (С3).

    После С1 кегль внутри блока — это иерархия: выделенное слово набирается в
    2.3 раза крупнее соседей. Блок, в котором не выделено НИЧЕГО, выходит ровной
    стеной крупного текста — замерено на эталонном плане, где таких блоков 17 %
    (2 из 12), и на кадре это «Я думаю что» тремя словами по 185 px.

    Выбор — самое длинное слово, при равенстве самое раннее. Это не разбор
    смысла, а его дешёвый заменитель: служебные слова русского языка коротки
    («я», «что», «в», «и»), а смысловое обычно длиннее. На эталонном плане
    правило даёт «думаю» из «я думаю что» и «истину» из «одну истину».

    Выбор кладётся В EDL, а не считается при рендере: EDL остаётся единственным
    источником правды (§0), сохранённый EDL пересобирается кадр в кадр
    (инвариант 4), и режиссёр волен его переписать.
    """
    best: tuple[int, int] | None = None
    for i in idxs:
        w = by_idx.get(i)
        if w is None:
            continue
        n = len(w.text.strip())
        if best is None or n > best[0]:
            best = (n, i)
    return best[1] if best else None


def _is_kept(w: Word, cuts: Sequence[Cut]) -> bool:
    kept = [c for c in cuts if c.kept]
    if not kept:
        return True
    return any(c.src_in <= w.mid <= c.src_out for c in kept)


def edl_from_plan(
    words: Sequence[Word],
    source_duration: float,
    plan: dict[str, Any],
    *,
    preset: str | None = None,
    cut_pauses: bool = True,
    speech_spans: Sequence[Sequence[float]] | None = None,
    verified_fillers: Sequence[tuple[float, float]] = (),
    verified_retakes: Sequence[tuple[float, float]] = (),
    cfg: Settings | None = None,
) -> EDL:
    """Собирает EDL из ответа LLM. Всё, что связано со временем, считаем тут."""
    cfg = cfg or default_settings
    known = {w.idx for w in words}
    by_idx = {w.idx: w for w in words}

    # Что вырезать — решает НЕ модель. Раньше ей было позволено выбросить до
    # четверти слов (паразиты, повторы, самоисправления), а каждое выброшенное
    # слово даёт отдельный рез: спаны через выброс не склеиваются, и ролик
    # выходил рваным до неразборчивости. Теперь режутся только затяжные
    # заминки, а список модели сужается до них же.
    drop = hesitation_indices(words, cfg)
    asked = {int(i) for i in plan.get("drop_words") or [] if int(i) in known}
    if asked - drop:
        log.info(
            "режиссёр: %d слов на выброс не приняты — режем только затяжные заминки",
            len(asked - drop),
        )

    hook_end = plan.get("hook_end_word")
    hook_end = int(hook_end) if isinstance(hook_end, int) and hook_end in known else None

    # Запинки — второе, что режется, и тоже не на слово модели: её заявки
    # проходят меру (`stumble_indices`). Слова отклонённой заявки остаются в
    # кадре и возвращаются в субтитры ниже, как и непринятый `drop_words`.
    named = {
        w.idx
        for item in plan.get("stumbles") or []
        if isinstance(item, dict) and isinstance(item.get("from"), int) and isinstance(item.get("to"), int)
        for w in words
        if item["from"] <= w.idx <= item["to"]
    }
    stumbles = (
        stumble_indices(words, plan.get("stumbles"), source_duration,
                        protect=() if hook_end is None else (hook_end,), cfg=cfg)
        if cut_pauses else set()
    )
    proposed = drop | stumbles
    cuts = (
        build_cuts(words, source_duration, drop=proposed, hook_end_word=hook_end,
                   speech_spans=speech_spans, verified_fillers=verified_fillers,
                   verified_retakes=verified_retakes, cfg=cfg)
        if cut_pauses else [Cut(src_in=0.0, src_out=source_duration, reason="keep")]
    )
    drop = {w.idx for w in words if not _is_kept(w, cuts)}
    ignored = (asked | named | proposed) - drop

    captions: list[CaptionBlock] = []
    for raw in plan.get("blocks") or []:
        idxs = [int(i) for i in raw.get("words") or [] if int(i) in known and int(i) not in drop]
        if not idxs:
            continue
        accent_word = raw.get("accent_word")
        accent_kind = raw.get("accent")
        position = raw.get("position") or "auto"
        # Регистр — заявка режиссёра (§1.4.1), а не догадка по длине или позиции:
        # наверху стоят ОБА регистра, и плакат, поднятый наверх поверх вставки,
        # обязан сохранить золото (эталон, 9.2-12.0 с). Схема `direct` поле
        # требует, но план может приехать и мимо неё (ручная правка, чужой
        # инструмент) — тогда заявки нет и регистр остаётся неразрешённым, как у
        # листа, сохранённого до появления поля.
        declared = raw.get("register")
        quiet = declared == "quiet" if declared in ("poster", "quiet") else None
        # Пункт перечисления — третий класс блока. Слишком длинный пункт в
        # плашку не влезет: он остаётся в ролике обычным блоком (и рвёт
        # цепочку пунктов, см. `settle_lists`), а не роняет ответ.
        is_item = declared == "item" and len(idxs) <= LIST_ITEM_MAX_WORDS
        if declared == "item" and not is_item:
            log.info("пункт списка из %d слов: стал обычным блоком", len(idxs))
        if is_item:
            quiet = False
        if len(idxs) > BLOCK_POSTER_MAX_WORDS and quiet is not True:
            # Длиннее плаката — тихий регистр по построению: столько слов кеглем
            # плаката дают строку за краем кадра. Заявку правим молча — это
            # перебор с длиной, а не непонятый регистр, и ретрай тут ничего не
            # добавит.
            if quiet is False:
                log.info("плакат из %d слов: регистр поправлен на тихий", len(idxs))
            quiet = True
        emphasis_map: dict[int, Emphasis] = {}
        if is_item:
            # В плашке выделенного слова нет: пункт — это название целиком.
            pass
        elif quiet:
            # У тихого регистра золота нет ни одного слова. Акцент, если модель
            # его всё же назвала, снимаем молча — это перебор с приёмом, а не
            # ошибка формы, и он дешевле ретрая (так же устроены `anchor_track`
            # и `panel`). `lead_word` сюда тем более не лезет: С3 защищает плакат
            # от стены ровного крупного текста, а в мелком кегле выделять нечего.
            if accent_kind:
                log.info("тихий блок из %d слов: акцент снят (§1.4.1)", len(idxs))
        elif isinstance(accent_word, int) and accent_word in idxs and accent_kind in ("accent", "shout"):
            emphasis_map[accent_word] = Emphasis(accent_kind)
        else:
            # Режиссёр не назвал слово — поднимаем сами (С3, см. `lead_word`).
            fallback = lead_word(idxs, by_idx)
            if fallback is not None:
                emphasis_map[fallback] = Emphasis.ACCENT
        captions.append(
            CaptionBlock(
                words=[
                    CaptionWord(word_idx=i, emphasis=emphasis_map.get(i, Emphasis.NONE))
                    for i in idxs
                ],
                position=position,
                quiet=quiet,
                # Модель отвечает булевым флагом, а не структурой: НУЖЕН ли приём
                # здесь — вопрос смысла и её работа, а насколько выше головы
                # висит текст — ремесло, и оно живёт в значениях по умолчанию
                # (§0). Заодно модели нечего сломать: диапазонов, которые она
                # может нарушить, у неё просто нет.
                #
                # На тихом блоке привязки не бывает: он стоит у левого края
                # кадра (§1.4.1), а привязка водит блок за головой — две
                # раскладки на один блок, и побеждает та, что приехала позже.
                anchor_track=(
                    AnchorTrack()
                    if raw.get("follow_face") and not quiet and not is_item
                    else None
                ),
                # Плашку у тихого блока снимаем по тому же праву, что и акцент:
                # в эталоне тихий регистр её не носит ни разу (§1.4.1), а
                # противоречивая заявка дешевле в правке, чем в ретрае.
                panel=bool(raw.get("panel")) and not quiet and not is_item,
                item=is_item,
                # Значок — один цветной эмодзи; всё остальное («звук», два
                # эмодзи) в окошко значка не годится и молча отбрасывается.
                # Носят его только пункт списка и блок со стеклом: у простого
                # плаката значку не на чём стоять.
                emoji=(
                    single_emoji(raw.get("emoji"))
                    if is_item or (bool(raw.get("panel")) and not quiet)
                    else None
                ),
            )
        )

    # Слова, которые модель исключила из блоков ради СВОЕГО выброса, а мы
    # оставили в кадре. Без этого они звучали бы без субтитра.
    #
    # Именно эти, а не все пропущенные: слово, которое модель просто забыла, —
    # это битый ответ, и его чинит ретрай (`direct`), а не мы. Молча дописав
    # забытое, мы бы выключили единственную проверку, которая ловит модель на
    # потере текста.
    placed = {cw.word_idx for b in captions for cw in b.words}
    restored = sorted(i for i in ignored if i not in placed and _is_kept(by_idx[i], cuts))
    if restored:
        captions = cover_missing(captions, restored, by_idx)

    settle_lists(captions, by_idx)

    # Потолок держим здесь, а не ретраем валидатора: лишняя привязка — не
    # ошибка формы, а перебор с приёмом, и снять её дешевле, чем гонять модель
    # по кругу. Остаются ПЕРВЫЕ: у ролика один смысловой пик, и он в начале
    # чаще, чем в конце.
    anchored = [b for b in captions if b.anchor_track is not None]
    for extra in anchored[ANCHOR_TRACK_MAX:]:
        extra.anchor_track = None
    if len(anchored) > ANCHOR_TRACK_MAX:
        log.info(
            "привязка к голове: модель попросила %d блоков, оставлено %d",
            len(anchored), ANCHOR_TRACK_MAX,
        )

    # Два особых приёма подряд не ставим — до потолка, чтобы он считал уцелевшие.
    space_out_tricks(captions)

    # Плашка — по тому же принципу: перебор с приёмом, а не ошибка формы.
    # Поставить фон всем блокам значит вернуть ту самую подложку, от которой мы
    # уходили; в эталоне её носят два блока из тринадцати.
    panelled = [b for b in captions if b.panel]
    for extra in panelled[PANEL_MAX:]:
        extra.panel = False
        extra.emoji = None  # значок жил на стекле
    if len(panelled) > PANEL_MAX:
        log.info(
            "плашка: модель попросила %d блоков, оставлено %d",
            len(panelled), PANEL_MAX,
        )

    return EDL(
        source_duration=source_duration,
        words=list(words),
        cuts=cuts,
        captions=captions,
        preset=preset or cfg.default_preset,
        brief=brief_from_plan(plan.get("brief"), known),
    )


# Замысел — подсказка, а не данные ролика: длинное режется, лишнее выпадает.
BRIEF_TOPIC_MAX = 200
BRIEF_NAME_MAX = 60
BRIEF_FOCUS_MAX = 3
BRIEF_WORDS_MAX = 12


def brief_from_plan(raw: Any, known: set[int]) -> Brief | None:
    """Замысел из ответа модели. Кривой замысел лист не роняет — его просто нет."""
    if not isinstance(raw, dict):
        return None
    topic = " ".join(str(raw.get("topic") or "").split())[:BRIEF_TOPIC_MAX]
    focus: list[Focus] = []
    for item in raw.get("focus") or []:
        if not isinstance(item, dict):
            continue
        name = " ".join(str(item.get("name") or "").split())[:BRIEF_NAME_MAX]
        if not name:
            continue
        idxs = sorted({
            i for i in item.get("words") or []
            if isinstance(i, int) and not isinstance(i, bool) and i in known
        })
        focus.append(Focus(name=name, words=idxs[:BRIEF_WORDS_MAX]))
        if len(focus) == BRIEF_FOCUS_MAX:
            break
    if not topic and not focus:
        return None
    return Brief(topic=topic, focus=focus)


def space_out_tricks(captions: list[CaptionBlock]) -> None:
    """Снимает стекло с блока, который стоит вплотную к другому особому приёму.

    Особых приёмов два: карточка (блок со стеклом) и список плашками. Работают
    они, пока стоят среди обычных блоков; два подряд читаются как сбой стиля —
    кадр, где всё на подложках. Список остаётся (он — содержание: человек
    действительно перечисляет), карточка рядом с ним или с другой карточкой
    становится обычным плакатом. Правит блоки на месте.
    """
    dropped = 0
    for i, block in enumerate(captions):
        if not block.panel:
            continue
        before = captions[i - 1] if i > 0 else None
        after = captions[i + 1] if i + 1 < len(captions) else None
        crowded = (before is not None and (before.panel or before.item)) or (
            after is not None and after.item
        )
        if crowded:
            block.panel = False
            block.emoji = None
            dropped += 1
    if dropped:
        log.info("приёмы подряд: стекло снято с %d блоков", dropped)


def settle_lists(captions: list[CaptionBlock], by_idx: dict[int, Word]) -> None:
    """Приводит пункты перечисления к правилам списка. Правит блоки на месте.

    Перебор с приёмом — не ошибка формы (как лишняя плашка или привязка к
    голове): одиночный пункт, пункты сверх четырёх в одном списке и списки сверх
    двух на ролик становятся обычными блоками, а не поводом для ретрая.
    Остаются ПЕРВЫЕ. Пункт, разросшийся после `cover_missing`, тоже уходит в
    обычные блоки — и рвёт цепочку, потому что стопка плашек с плакатом
    посередине списком уже не читается.
    """

    def demote(block: CaptionBlock) -> None:
        block.item = False
        block.emoji = None
        # Обычному плакату нужно главное слово (С3) — берём его так же, как у
        # любого блока, где режиссёр слово не назвал.
        lead = lead_word([w.word_idx for w in block.words], by_idx)
        for w in block.words:
            w.emphasis = Emphasis.ACCENT if w.word_idx == lead else Emphasis.NONE

    for block in captions:
        if block.item and len(block.words) > LIST_ITEM_MAX_WORDS:
            demote(block)

    kept = 0
    dropped = 0
    for run in list_runs(captions):
        stays = run[:LIST_MAX_ITEMS] if len(run) >= LIST_MIN_ITEMS and kept < LIST_MAX else []
        kept += bool(stays)
        for i in run[len(stays):]:
            demote(captions[i])
            dropped += 1
    if dropped:
        log.info("списки: %d пунктов стали обычными блоками (осталось списков: %d)", dropped, kept)


# --------------------------------------------------------------------------- спокойные субтитры

# Сколько слов в блоке. Просьба пользователя (03.12.2026, вторая правка в тот
# же день): «сделай 6-7 слов в блоке и уменьши кегль». До неё блоки были по 3-5
# слов и стояли на экране около секунды — субтитры «мелькали».
#
# Третья правка того же дня: пользователь прислал монтаж-образец и попросил
# «скопировать прям 1в1». В образце блок — одна строка фразы, 2-5 слов: мелкая
# строка, крупное выделенное слово, мелкая строка, кеглем темы. Поэтому потолок
# снова 5 слов и размер сцены обычный; место (низ) и пересборка по фразам
# остались.
STEADY_MAX_WORDS = 5
# Потолок длины блока в знаках: длиннее — строка ужимается до нечитаемой.
STEADY_MAX_CHARS = 40
# Размер сцены из редактора (`render_plan.BLOCK_SIZE_SCALE`): обычный, кегль темы.
STEADY_SIZE = "m"
# Пауза, которую блок переживает, не разрываясь. `sub_gap_split` (0.6 с) для
# этого мал: у говорящего с частыми паузами блоки выходили по 1-3 слова (12 %
# блоков на живых листах; с порогом 1 с — 4 %). Паузы длиннее `cut_max_gap`
# вырезаются из ролика вовсе.
STEADY_GAP = 1.0
# Цена нарезки связной речи на блоки (`steady_captions`): чем меньше сумма, тем
# лучше читается ролик без звука. Блок обязан быть фразой: точка посреди блока
# («с нами. Это только начало,») склеивает две мысли в одну строку, а блок,
# оборванный на предлоге («и дальше уже будем с»), оставляет читателя без слова,
# к которому предлог относится (ролик владельца 06.12.2026).
STEADY_COST_BLOCK = 1.0  # каждый блок: меньше блоков — меньше мельканий
STEADY_COST_SENTENCE_INSIDE = 6.0  # конец предложения не на краю блока
STEADY_COST_CUT_COMMA = 0.5  # рез после запятой
STEADY_COST_CUT_MID = 2.5  # рез посреди оборота
STEADY_COST_CUT_LINK = 1.2  # рез перед союзом: «…стричь | и просто двигаться»
STEADY_LINKS = frozenset(
    "и а но или что чтобы который которая которые которое потому поэтому если когда где".split()
)
STEADY_COST_HANGING = 3.0  # блок кончается предлогом или союзом
STEADY_COST_ORPHAN = 3.0  # блок из одного слова посреди фразы
STEADY_COST_SHORT = 0.4  # блок из двух слов: читается, но мелькает
STEADY_COST_TAIL = 1.5  # блок начинается хвостом прошлой фразы: «будет, только газ…»
STEADY_COST_PAUSE_INSIDE = 2.0  # заметная пауза посреди блока
# Блок, которому до следующего блока осталось меньше `STEADY_MIN_SHOW`, не
# успевает проявиться: на ролике с таджикской речью (08.12.2026) «брате.» длиной
# 0.28 с простоял 0.1 с — уход блока занимает четверть секунды. Дешевле отдать
# такому блоку слово соседа («измекнем, брате.»), чем показать вспышку.
STEADY_COST_FLASH = 4.0
STEADY_MIN_SHOW = 0.7
# Пауза, после которой рез естествен и без запятой: человек сам сделал остановку.
STEADY_BREATH = 0.3
# Служебные слова, на которых блок не обрывают: они относятся к следующему.
STEADY_HANGING = frozenset(
    "в во с со к ко у о об и а на по за от из до не ни но да для при про над под без "
    "что чтобы как если или то же ли бы".split()
)
# Запятая и её родня: рез после них лучше, чем посреди оборота.
STEADY_SOFT_MARKS = (",", ";", ":", "—", "–")


def steady_captions(edl: EDL, *, cfg: Settings | None = None) -> EDL:
    """Субтитры стоят на одном месте и не мелькают. Правит лист на месте.

    Просьба пользователя (03.12.2026): субтитры слишком быстро появляются и
    пропадают и постоянно меняют положение — оставить стандартно, снизу, по
    6-7 слов в блоке и кеглем поменьше. Поэтому у листа, который отдаёт
    режиссёр (`direct`), все блоки — плакаты внизу кадра: тихий регистр
    наверху, привязка к голове и стопка плашек списка разжалованы в обычные
    блоки, а слова пересобраны в блоки подлиннее.

    Пересборка идёт внутри связной речи (до паузы `STEADY_GAP`): кусок
    делится на равные блоки не длиннее `STEADY_MAX_WORDS`, а рез сдвигается на
    слово-два, если рядом начало предложения, запятая или граница блока режиссёра.

    Позиция ставится ЯВНО (`bottom`, а не `auto`): явную позицию план не
    двигает ни ритмом, ни уклонением от картинки (`render_plan`), а человек в
    редакторе по-прежнему волен переставить любой блок.
    """
    cfg = cfg or default_settings
    by_idx = {w.idx: w for w in edl.words}
    flat = [(cw.model_copy(), bi) for bi, b in enumerate(edl.captions) for cw in b.words]

    runs: list[list[tuple[CaptionWord, int]]] = []
    for item in flat:
        word = by_idx[item[0].word_idx]
        if runs and word.start - by_idx[runs[-1][-1][0].word_idx].end <= STEADY_GAP:
            runs[-1].append(item)
        else:
            runs.append([item])

    punctuated = any(SENTENCE_END.search(w.text.rstrip()) for w in edl.words)

    def rank(run: list[tuple[CaptionWord, int]], c: int) -> int:
        """Насколько хорош рез перед словом `c`: 0 — после конца предложения."""
        before = by_idx[run[c - 1][0].word_idx].text.rstrip()
        if SENTENCE_END.search(before):
            return 0
        # Whisper API отдаёт слова без знаков: конец предложения там виден
        # только по заглавной букве следующего слова. В транскрипте со знаками
        # заглавная посреди фразы — имя («у нас с Магой»), а не начало.
        if not punctuated and by_idx[run[c][0].word_idx].text.lstrip()[:1].isupper():
            return 0
        if before.endswith(STEADY_SOFT_MARKS):
            return 1
        return 2

    def chars(chunk: list[tuple[CaptionWord, int]]) -> int:
        return sum(len(by_idx[cw.word_idx].text) + 1 for cw, _ in chunk) - 1

    def chunks(run: list[tuple[CaptionWord, int]]) -> list[list[tuple[CaptionWord, int]]]:
        """Самая дешёвая нарезка куска речи на блоки (цены — `STEADY_COST_*`)."""
        n = len(run)
        ranks = [0] + [rank(run, c) for c in range(1, n)] + [0]

        def bare(i: int) -> str:
            return by_idx[run[i][0].word_idx].text.strip().strip(".,!?…:;—–\"«»()").lower()

        def pause(c: int) -> float:
            """Пауза перед словом `c` куска, с."""
            return by_idx[run[c][0].word_idx].start - by_idx[run[c - 1][0].word_idx].end

        def start(c: int) -> float:
            return by_idx[run[c][0].word_idx].start

        def block_cost(a: int, b: int) -> float | None:
            size = b - a
            if size > STEADY_MAX_WORDS or (size > 1 and chars(run[a:b]) > STEADY_MAX_CHARS):
                return None
            cost = STEADY_COST_BLOCK
            cost += STEADY_COST_SENTENCE_INSIDE * sum(1 for c in range(a + 1, b) if ranks[c] == 0)
            if b < n:
                mid = STEADY_COST_CUT_LINK if bare(b) in STEADY_LINKS else STEADY_COST_CUT_MID
                if pause(b) >= STEADY_BREATH:
                    mid = STEADY_COST_CUT_COMMA
                cost += (0.0, STEADY_COST_CUT_COMMA, mid)[ranks[b]]
                if ranks[b] and bare(b - 1) in STEADY_HANGING:
                    cost += STEADY_COST_HANGING
            if size > 1 and ranks[a] == 2 and ranks[a + 1] < 2 and pause(a) < STEADY_BREATH:
                cost += STEADY_COST_TAIL
            cost += STEADY_COST_PAUSE_INSIDE * sum(
                1 for c in range(a + 1, b) if pause(c) >= STEADY_BREATH
            )
            if size == 1 and n > 1:
                # Слово-фраза («дружелюбных,») — полцены: оно читается само.
                whole = ranks[a] < 2 and ranks[b] < 2
                cost += STEADY_COST_ORPHAN / 3 if whole else STEADY_COST_ORPHAN
            elif size == 2 and n > 2:
                cost += STEADY_COST_SHORT
            if b < n and start(b) - start(a) < STEADY_MIN_SHOW:
                cost += STEADY_COST_FLASH
            return cost

        best: list[tuple[float, int]] = [(0.0, 0)] + [(math.inf, 0)] * n
        for b in range(1, n + 1):
            for a in range(max(0, b - STEADY_MAX_WORDS), b):
                cost = block_cost(a, b)
                if cost is not None and best[a][0] + cost < best[b][0]:
                    best[b] = (best[a][0] + cost, a)
        cuts = [n]
        while cuts[-1] > 0:
            cuts.append(best[cuts[-1]][1])
        cuts.reverse()
        return [run[a:b] for a, b in zip(cuts, cuts[1:])]

    out: list[CaptionBlock] = []
    panelled: set[int] = set()
    for run in runs:
        for chunk in chunks(run):
            owners = [bi for _, bi in chunk]
            src_i = max(dict.fromkeys(owners), key=owners.count)
            src = edl.captions[src_i]
            # Стекло остаётся у одного блока на каждый блок режиссёра: потолок
            # `PANEL_MAX` уже выдержан, и размножать плашку нельзя.
            glass = (
                src.panel and not src.quiet_register() and not src.item and src_i not in panelled
            )
            if glass:
                panelled.add(src_i)
            block = CaptionBlock(
                words=[cw for cw, _ in chunk],
                position="bottom",
                quiet=False,
                layout=src.layout,
                panel=glass,
                emoji=src.emoji if glass else None,
                size=STEADY_SIZE,
            )
            # Ровно одно главное слово: сильнейшее из названных, иначе `lead_word`.
            named = [cw for cw in block.words if cw.emphasis != Emphasis.NONE]
            keep = next((cw for cw in named if cw.emphasis == Emphasis.SHOUT), None) or (
                named[0] if named else None
            )
            lead = (
                keep.word_idx
                if keep
                else lead_word([cw.word_idx for cw in block.words], by_idx)
            )
            for cw in block.words:
                if cw.word_idx != lead:
                    cw.emphasis = Emphasis.NONE
                elif cw.emphasis == Emphasis.NONE:
                    cw.emphasis = Emphasis.ACCENT
            out.append(block)

    edl.captions = out
    return edl


# --------------------------------------------------------------------------- вход


def words_table(
    words: Sequence[Word], *, gap_threshold: float = 0.35, unclear: float | None = None
) -> str:
    """Транскрипт для промпта: индекс, слово, заметная пауза после него.

    `unclear` — порог уверенности распознавания: слово ниже него помечается
    «невнятно» (режиссёру, для запинок). Без порога пометок нет.
    """
    lines: list[str] = []
    for i, w in enumerate(words):
        gap = ""
        if i + 1 < len(words):
            d = words[i + 1].start - w.end
            if d >= gap_threshold:
                gap = f"   ‹пауза {d:.1f}с›"
        if unclear is not None and w.prob < unclear:
            gap = f"   ‹невнятно›{gap}"
        lines.append(f"{w.idx:4d} {w.text}{gap}")
    return "\n".join(lines)


# Сколько слов может быть в одной правке. Больше одного — только название
# («Coffee Boom» на месте «Coffee-bon»): ASR склеивает его в одно слово, и
# разложить обратно по индексам нечем.
MAX_FIX_WORDS = 3
# Крайний срок на извлечение голоса: это один проход по звуку ролика длиной до
# получаса, то есть десятки секунд работы. Запас десятикратный — срок стоит
# против зависания, а не против медленного диска.
VOICE_CLIP_TIMEOUT = 600
# Неразрывный пробел: название остаётся одним словом субтитра и не рвётся
# между строками, а в метриках шрифта он той же ширины, что обычный.
NBSP = " "


def _norm(text: str) -> str:
    # «ё» модель ставит, а Whisper нет: «плёнку» и «пленку» — одно слово.
    return strip_punctuation(text).lower().replace("ё", "е")


def voice_clip(src: Path, *, skip: Sequence[tuple[float, float]] = ()) -> tuple[bytes, str] | None:
    """Голос ролика для корректора: моно, 16 кГц, mp3 48 кбит/с.

    Минута речи — около 360 КБ: в запрос это помещается целиком, а модели
    разборчивой речи больше не нужно. Не вышло — правим по одному тексту.
    """
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "voice.mp3"
        try:
            filters = []
            if skip:
                # The proofreader must hear the same take as the captions.
                # This is a reference MP3, not the actual render audio.
                omitted = "+".join(f"between(t,{a:.4f},{b:.4f})" for a, b in skip)
                filters = ["-af", f"aselect='not({omitted})',asetpts=N/SR/TB"]
            ffmpeg(
                ["-i", str(src), "-vn", *filters, "-ac", "1", "-ar", "16000", "-b:a", "48k", str(out)],
                timeout=VOICE_CLIP_TIMEOUT,
            )
            return out.read_bytes(), "audio/mp3"
        except (ProcError, OSError, subprocess.TimeoutExpired) as e:
            # Тайм-аут здесь — такой же «не вышло», как и ошибка: шаг
            # необязательный, и ронять из-за него оплаченный ролик нельзя.
            log.warning("голос для корректора не извлечён: %s", e)
            return None


async def clean_transcript(
    words: Sequence[Word],
    *,
    llm: LLMClient | None,
    language: str = "",
    cfg: Settings | None = None,
    audio: tuple[bytes, str] | None = None,
) -> tuple[list[Word], int]:
    """Точечные правки распознавания по индексу (§4, тир `cheap`).

    Меняется ТОЛЬКО текст слова. Тайминги трогать нельзя: они из ASR, и это
    единственный источник правды о времени.

    `audio` — запись голоса (`voice_clip`). По одному тексту корректор чинит
    только то, о чём можно догадаться («реакт» → «React»); «Родине» на месте
    «Зенит» или латиницу, которую Whisper записал кириллицей, исправить можно
    лишь услышав. Замерено на тестовом ролике (42 с, Whisper small):
    flash-lite со звуком исправил «Coffee-bon», «Родине», «будет» и
    «проверяя» одинаково в трёх прогонах из трёх; без звука — ни одно из них.
    """
    cfg = cfg or default_settings
    out = [w.model_copy() for w in words]
    if llm is None or not llm.ready or not out:
        return out, 0

    from src.llm.schemas import CLEAN_SCHEMA

    try:
        result = await llm.complete(
            "clean_transcript",
            {"language": language or cfg.whisper_language or "auto", "words_table": words_table(words)},
            CLEAN_SCHEMA,
            "cheap",
            audio=audio,
            max_tokens=8000,
        )
    except (LLMUnavailable, LLMBadOutput) as e:
        log.warning("правка транскрипта пропущена: %s", e)
        return out, 0

    applied = 0
    for fix in result.data.get("fixes") or []:
        i = fix.get("i")
        text = (fix.get("fix") or "").strip()
        if not isinstance(i, int) or not (0 <= i < len(out)) or not text:
            continue
        # Правка заменяет одно слово, а не вставляет новые: лишнее слово
        # сдвинуло бы субтитр относительно звука. Несколько слов разрешены только
        # названию, и они склеиваются неразрывным пробелом — для EDL это одно
        # слово с одним таймингом.
        parts = text.split()
        if len(parts) > MAX_FIX_WORDS:
            continue
        if len(parts) > 1:
            if not all(p[:1].isupper() or p[:1].isdigit() for p in parts):
                continue
            text = NBSP.join(parts)
        if text == out[i].text:
            continue
        # Модель, которая потеряла счёт, «правит» слово на соседнее: так
        # выглядит съехавший на одно место текст. Такую правку не берём.
        if any(
            0 <= j < len(out) and _norm(out[j].text) == _norm(text) != _norm(out[i].text)
            for j in (i - 1, i + 1)
        ):
            continue
        log.debug("правка %d: %r → %r", i, out[i].text, text)
        out[i] = out[i].model_copy(update={"text": text})
        applied += 1

    if applied:
        log.info("транскрипт: применено правок %d", applied)
    return out, applied


async def make_metadata(
    text: str,
    duration: float,
    *,
    llm: LLMClient | None,
    language: str = "",
    cfg: Settings | None = None,
) -> dict[str, Any] | None:
    """Заголовок, описание, хештеги (§4, тир `cheap`). Необязательный шаг."""
    cfg = cfg or default_settings
    if llm is None or not llm.ready or not text.strip():
        return None

    from src.llm.schemas import METADATA_SCHEMA

    try:
        result = await llm.complete(
            "metadata",
            {
                "language": language or cfg.whisper_language or "auto",
                "duration": f"{duration:.0f}",
                "transcript": text,
            },
            METADATA_SCHEMA,
            "cheap",
            max_tokens=6000,
        )
    except (LLMUnavailable, LLMBadOutput) as e:
        log.warning("метаданные не сгенерированы: %s", e)
        return None
    return result.data


async def direct(
    words: Sequence[Word],
    source_duration: float,
    *,
    llm: LLMClient | None = None,
    language: str = "",
    preset: str | None = None,
    cfg: Settings | None = None,
    report: dict[str, Any] | None = None,
    wish: str = "",
    stumbles: bool = True,
    cut_pauses: bool = True,
    speech_spans: Sequence[Sequence[float]] | None = None,
    verified_fillers: Sequence[tuple[float, float]] = (),
    verified_retakes: Sequence[tuple[float, float]] = (),
) -> EDL:
    """Главный вход M2: транскрипт → EDL.

    `stumbles` — можно ли вырезать запинки (галочка нарезки ролика): без неё
    модель их не называет, а названные не режутся.

    `wish` — пожелание автора своими словами (`JobOptions.wish`): модель
    выполняет его в пределах правил листа. Фолбэк его не читает.

    Порядок: вызов LLM → валидация → один ретрай с текстом ошибки → фолбэк (§3).

    `report` — куда записать, чей это лист: `report["from_llm"]` истинно только
    когда принят лист модели. По одному факту вызова этого не узнать: вызов мог
    состояться, а лист всё равно собран фолбэком.
    """
    cfg = cfg or default_settings
    if not words:
        raise ValueError("пустой транскрипт: нечего монтировать")
    if report is not None:
        report["from_llm"] = False

    def fallback() -> EDL:
        edl = steady_captions(deterministic_edl(
            words, source_duration, preset=preset, cfg=cfg, cut_pauses=cut_pauses,
            speech_spans=speech_spans, verified_fillers=verified_fillers, stumbles=stumbles,
            verified_retakes=verified_retakes,
        ), cfg=cfg)
        _assert_or_die(edl)
        return edl

    if llm is None or not llm.ready:
        log.info("режиссёр: LLM недоступна, детерминированный монтаж")
        return fallback()

    stumbles = stumbles and cut_pauses
    variables = {
        "language": language or cfg.whisper_language or "auto",
        "duration": f"{source_duration:.1f}",
        "word_count": str(len(words)),
        # Потолок плаката — из конфига, но не выше жёсткого: валидатор режет по
        # BLOCK_POSTER_MAX_WORDS, и обещать модели больше значит заказывать себе
        # ретрай. Границы тихого регистра — константы: они не настройка, а форма
        # четырёх строк мелким кеглем (§1.4.1).
        "max_words_per_block": str(min(cfg.sub_max_words + 1, BLOCK_POSTER_MAX_WORDS)),
        "quiet_min_words": str(BLOCK_QUIET_MIN_WORDS),
        "quiet_max_words": str(BLOCK_MAX_WORDS),
        "words_table": words_table(words, unclear=UNCLEAR_PROB if stumbles else None),
        "max_stumbles": str(stumble_cap(source_duration, cfg) if stumbles else 0),
        "wish": wish.strip() or "нет",
    }

    correction: str | None = None
    for attempt in (1, 2):
        try:
            result = await llm.complete(
                "direct",
                variables,
                DIRECT_SCHEMA,
                "smart",
                correction=correction,
                effort="high",
            )
        except LLMUnavailable as e:
            # Провайдер недоступен — повторять нечего, сразу фолбэк.
            log.warning("режиссёр: LLM недоступна (%s), фолбэк", e)
            break
        except LLMBudgetExceeded as e:
            # Повтор с теми же настройками даст тот же обрыв и вторую оплату.
            log.warning("режиссёр: %s — фолбэк без повтора", e)
            break
        except LLMBadOutput as e:
            # Ответ не той формы. Это ровно тот случай, ради которого §4
            # разрешает один ретрай — тратим его так же, как на семантику.
            log.warning("режиссёр: ответ не по схеме (попытка %d): %s", attempt, e)
            if attempt == 2:
                break
            correction = str(e)
            continue

        plan = {**result.data, "stumbles": []} if cut_pauses and not stumbles else result.data
        edl = edl_from_plan(words, source_duration, plan, preset=preset, cfg=cfg,
                            cut_pauses=cut_pauses, speech_spans=speech_spans,
                            verified_fillers=verified_fillers,
                            verified_retakes=verified_retakes if stumbles else ())
        errors = validate_edl(edl)
        if not errors:
            log.info(
                "режиссёр: EDL от LLM принят с попытки %d (блоков=%d, вырезано кусков=%d)",
                attempt,
                len(edl.captions),
                sum(1 for c in edl.cuts if not c.kept),
            )
            if edl.brief is not None:
                log.info("режиссёр: замысел — %s", edl.brief.as_prompt().replace("\n", "; "))
            if report is not None:
                report["from_llm"] = True
            # Валидируется лист модели как есть (ошибки уходят ей на ретрай), а
            # уже принятый приводится к спокойным субтитрам.
            return steady_captions(edl, cfg=cfg)

        log.warning("режиссёр: EDL не прошёл валидацию (попытка %d): %s", attempt, "; ".join(errors))
        if attempt == 2:
            break
        correction = "\n".join(f"- {e}" for e in errors[:10])

    log.info("режиссёр: фолбэк на детерминированный EDL")
    return fallback()


def _assert_or_die(edl: EDL) -> None:
    errors = validate_edl(edl)
    if errors:
        # Детерминированный путь обязан быть валидным — это баг в нас, не в модели.
        raise AssertionError("детерминированный EDL невалиден: " + "; ".join(errors))


def broll_cap(out_duration: float) -> int:
    return max(0, math.ceil(out_duration / 8.0))


if __name__ == "__main__":  # python -m src.pipeline.director words.json > edl.json
    import asyncio
    import json
    import sys

    from src.core.logging import setup_logging
    from src.pipeline.asr import words_from_json

    setup_logging(default_settings.log_level)
    payload = json.load(open(sys.argv[1], encoding="utf-8"))
    ws = words_from_json(payload)
    dur = float(payload.get("duration") or (ws[-1].end if ws else 0.0))
    client = LLMClient()
    out = asyncio.run(direct(ws, dur, llm=client, language=payload.get("language", "")))
    print(out.model_dump_json(indent=2))
