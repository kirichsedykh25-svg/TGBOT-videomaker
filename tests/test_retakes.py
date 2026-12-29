"""Повторные старты, в том числе схлопнутые распознавателем в одну фразу."""

from __future__ import annotations

import numpy as np
import pytest

from src.core.edl import Word, validate_edl
from src.pipeline import retakes
from src.pipeline.director import deterministic_edl, edl_from_plan
from src.pipeline.retakes import Boundary


def phrase(text, start, stop, offset=0):
    tokens = text.split()
    dt = (stop - start) / len(tokens)
    return [
        Word(idx=i + offset, start=start + i * dt, end=start + (i + 1) * dt, text=t)
        for i, t in enumerate(tokens)
    ]


def test_restarts_inside_continuous_speech_are_one_edit_in_both_directors():
    text = "сегодня мы летим домой"
    words = (
        phrase("привет всем", 0, 1)
        + phrase(text, 1.3, 2.5, 2)
        + phrase(text, 3, 4, 6)
        + phrase(text + " после обеда", 7, 9, 10)
    )
    breaks = [Boundary(1, 1.3, 2), Boundary(2.5, 3, 6), Boundary(4, 7, 10)]
    cuts = retakes._spans(words, breaks)
    assert cuts == [(1.12, 6.9)]
    kwargs = {"speech_spans": [(0, 4.1), (6.9, 9)], "verified_retakes": cuts}
    plan = {"blocks": [{"words": [i, i + 1]} for i in range(0, 16, 2)]}
    for edl in (deterministic_edl(words, 9, **kwargs), edl_from_plan(words, 9, plan, **kwargs)):
        assert not validate_edl(edl)
        assert [(c.src_in, c.src_out) for c in edl.cuts if not c.kept] == cuts
        assert [c.word_idx for b in edl.captions for c in b.words] == [0, 1, *range(10, 16)]
    assert all(
        deterministic_edl(words, 9, stumbles=False, **kwargs).timeline().keeps(w.mid) for w in words
    )
    assert edl_from_plan(words, 9, dict(plan, hook_end_word=3), **kwargs).timeline().keeps(1.7)
    assert deterministic_edl(words, 9, cut_pauses=False, **kwargs).out_duration == 9


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("мы сегодня не работаем", "мы сегодня работаем до ночи"),
        ("мы отдали ему 20 рублей", "мы отдали ему 30 рублей"),
        ("мы сегодня летим в Сочи", "мы сегодня летим в Омск"),
        ("это очень очень важно", "это очень важно"),
        ("дом", "дом появляется"),
        ("я иду", "я иду домой"),
    ],
)
def test_different_statements_and_emphasis_are_not_retakes(first, second):
    assert not retakes._repeat(first.lower().split(), second.lower().split(), 1)


def test_no_deletion_across_untranscribed_voice():
    text = "прежде чем открыть дверь"
    words = phrase(text, 0, 1) + phrase(text, 3, 4, 4)
    assert retakes._spans(words, [Boundary(1, 1.4, 4), Boundary(2, 3, 4)]) == []


def test_recover_merged_attempts_only_after_exact_independent_confirmation(monkeypatch):
    words = (
        phrase("вступление", 0, 1)
        + phrase("сегодня расскажу", 1.3, 2, 1)
        + [Word(idx=3, text="историю", start=2, end=5)]
        + phrase("дальше", 5.5, 6, 4)
    )
    breaks = [Boundary(1, 1.3, 1), Boundary(2.4, 3.5, 3), Boundary(5, 5.5, 4)]
    monkeypatch.setattr(retakes, "boundaries", lambda *_: breaks)
    audio = np.zeros(6 * 16000)

    def listen(start, end):
        return phrase("сегодня расскажу историю" if start > 3 else "сегодня расскажу", start, end)

    adjusted, cuts = retakes.analyze(audio, words, listen)
    assert cuts == [(1.12, 3.4)]
    assert adjusted[1].start == 3.4
    assert [(w.text, w.idx) for w in adjusted] == [(w.text, w.idx) for w in words]
    assert words[1].start == 1.3
    for other in ("сегодня не расскажу", "сегодня расскажу 20", "салам ба ҳама", ""):

        def altered(start, end, other=other):
            if start > 3:
                return listen(start, end)
            return phrase(other, start, end) if other else []

        assert retakes.analyze(audio, words, altered) == (words, [])
    assert retakes.analyze(audio, words) == (words, [])


def test_count_in_does_not_remove_unique_speech_or_numbers():
    words = phrase("сейчас", 0, 1) + phrase("показываю настройки", 5.4, 6.6, 1)
    breaks = [Boundary(t, t + 0.3, 1) for t in (1, 2.2, 3.7, 5.1)]

    def check(text):
        return retakes._mic_check(words, breaks, lambda a, b: phrase(text, a, b))

    assert check("показываю наст показываю настройки раз раз раз") == [(1.12, 5.3)]
    assert not check("показываю наст показываю настройки 1 2 3")
    assert not check("используйте сначала другую модель раз раз раз")


def test_energy_must_confirm_speech_boundaries(monkeypatch):
    from faster_whisper import vad

    monkeypatch.setattr(
        vad,
        "get_speech_timestamps",
        lambda *_: [
            {"start": 0, "end": 16000},
            {"start": 32000, "end": 48000},
        ],
    )
    words = phrase("первая", 0, 1) + phrase("вторая", 2, 3, 1)
    audio = np.full(48000, 0.2, dtype=np.float32)
    assert not retakes.boundaries(audio, words)
    audio[16000:32000] = 0
    assert retakes.boundaries(audio, words) == [Boundary(1, 2, 1)]
    audio[22000:27000] = 0.12
    assert not retakes.boundaries(audio, words)


@pytest.mark.parametrize("text", ["имрӯз мо ба хона меравем", "today we are going home"])
def test_exact_restarts_do_not_require_russian_vocabulary(text):
    words = phrase(text, 0, 2) + phrase(text, 3, 5, 5)
    assert retakes._spans(words, [Boundary(2, 3, 5)]) == [(0, 2.9)]


def test_dont_delete_an_emphatic_repetition_or_change_of_meaning():
    text = "вы правда этого хотите?"
    words = phrase(text, 0, 2) + phrase(text, 3, 5, 4)
    assert not retakes._spans(words, [Boundary(2, 3, 4)])
    original = phrase("мы все уже видели дом на соседней улице", 0, 3)
    longer = phrase("мы все уже видели дом который вы построили на соседней улице", 4, 8)
    assert retakes._expanded_take(original, longer)
    longer[6].text = "не"
    assert not retakes._expanded_take(original, longer)
    assert not retakes._fragment(phrase("мы тоже не", 0, 1), "мытожепридем")


def test_one_word_repeated_in_audio_but_missing_in_transcript():
    words = phrase("потом", 0, 0.9) + [
        Word(idx=1, text="покажу", start=1.2, end=1.9),
        Word(idx=2, text="пример", start=1.9, end=3.2),
        Word(idx=3, text="сразу", start=3.2, end=3.6),
    ]
    breaks = [Boundary(0.9, 1.2, 1), Boundary(1.9, 2.06, 2)]
    heard = [
        Word(idx=0, text="Покажу,", start=1.17, end=1.9),
        Word(idx=1, text="покажу", start=2.05, end=2.69),
        Word(idx=2, text="пример", start=2.69, end=3.2),
        Word(idx=3, text="сразу", start=3.2, end=3.6),
    ]
    for ix in range(4):
        other = heard.copy()
        other[ix] = heard[ix].model_copy(update={"text": "другое"})
        assert not retakes._single_restarts(words, breaks, lambda *_args, other=other: other)
        assert words[1].start == 1.2
    assert retakes._single_restarts(words, breaks, lambda *_: heard) == [(1.02, 1.98)]
    assert words[1].start == 2.06 and words[1].end == words[2].start == 2.69


def test_identical_isolated_retake_keeps_first_when_second_has_clean_exit():
    # The second word's ASR start reaches into the inter-take pause.
    words = (
        phrase("запустите", 0.2, 0.9)
        + phrase("запустите", 0.9, 2.1, 1)
        + phrase("и проверьте", 2.4, 3, 2)
    )
    breaks = [Boundary(0.92, 1.3, 1), Boundary(2.15, 2.4, 2)]
    assert retakes._spans(words, breaks) == [(1.04, 2.3)]
    assert retakes._spans(words, breaks[:1]) == [(0, 1.2)]


def test_weak_vowel_at_broken_ending_does_not_hide_retake():
    attempt = phrase("так же он убирает лишные по...", 0, 1.6)
    attempt[-1].prob = 0.55
    attempt[-2].prob = 0.72
    assert retakes._fragment(attempt, "такжеонубираетлишниепаузы")
    assert not retakes._fragment(attempt, "такжеонубираетлишнююпаузу")
