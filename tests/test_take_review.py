"""Independent acoustic evidence, not script-specific timestamps."""

from src.core.edl import Word
from src.pipeline.retakes import Boundary
from src.pipeline.take_review import detect


def fixture(*attempts):
    gaps, witness, words = [], [], []
    for i, text in enumerate(attempts):
        start = 4.0 * i
        if i:
            gaps.append(Boundary(start - 1.0, start, len(words)))
        split = text.split()
        for j, token in enumerate(split):
            a = start + j * 3 / len(split)
            b = start + (j + 1) * 3 / len(split)
            witness.append((a, b, token.lower()))
            words.append(Word(idx=len(words), text=token, start=a, end=b))
    return gaps, witness, words


def test_failed_start_missing_from_caption_transcript():
    gaps, witness, words = fixture("Мы начинаем рассказ", "Мы начинаем расказ заново")
    assert detect(gaps, witness, words[3:]) == [(0, 3.9)]


def test_multiple_attempts_form_one_cut_even_if_asr_shows_only_last():
    gaps, witness, words = fixture(
        "Вступление",
        "Сегодня мы идем гулять",
        "Сегодня мы идем",
        "Сегодня мы идем гулять с друзьями",
    )
    assert detect(gaps, witness, words[:1] + words[8:]) == [(3.12, 11.9)]


def test_keep_contrast_negation_numbers_and_missing_audio():
    for left, right in [
        ("у нас есть двадцать домов", "у нас есть тридцать домов"),
        ("на встрече сегодня был Саша", "на встрече сегодня был Паша"),
        ("завтра мы поедем в Омск", "завтра мы поедем в Томск"),
        ("сегодня я не работаю", "сегодня я работаю до пяти"),
        ("стоило это 50 рублей", "стоило это 500 рублей"),
        ("дом", "дом появляется на экране"),
        ("вы этого правда хотите?", "вы этого правда хотите?"),
    ]:
        assert not detect(*fixture(left, right))
    gaps, witness, words = fixture(
        "вот что мы решили", "уникальная фраза", "вот что мы решили делать"
    )
    assert not detect(gaps, [w for w in witness if not 4 <= w[0] < 8], words)


def test_repeated_disputed_verb_follows_two_timed_readings_not_polished_text():
    from src.pipeline.take_review import consensus

    _, _, words = fixture("ты искал книгу ты искал машину")
    raw = [(w.text.replace("искал", "сказал"), w.start, w.end) for w in words]
    assert [w.text for w in consensus(words, raw, raw)] == [
        "ты",
        "сказал",
        "книгу",
        "ты",
        "сказал",
        "машину",
    ]
    assert consensus(words, raw[:3], raw) == words
    assert consensus(words, raw, []) == words
    assert words[1].text == "искал"


def test_fractional_duration_does_not_cancel_multi_second_tail_cut():
    from src.pipeline.director import build_cuts

    cuts = build_cuts(
        [Word(idx=0, text="конец", start=0, end=1)], 4.7100067, speech_spans=[(0, 1.12)]
    )
    assert cuts[-1].reason == "drop_silence"
    assert cuts[-1].src_out == 4.7100067


def test_ctc_repeats_and_word_boundaries_survive_without_forced_transcript():
    from src.pipeline.align_worker import acoustic_words

    vocab = {"<pad>": 0, "|": 1, "а": 2, "б": 3}
    path = [2, 2, 0, 2, 1, 3] + [0] * 20 + [3, 2]
    assert acoustic_words(path, vocab, 0, 0.02) == [
        (0, 0.08, "аа"),
        (0.10, 0.12, "б"),
        (0.52, 0.56, "ба"),
    ]


def test_restore_clock_clips_at_seams_instead_of_stretching_captions():
    from src.pipeline.take_review import restore_clock

    words = [
        Word(idx=i, text="слово", start=a, end=b)
        for i, (a, b) in enumerate([(0, 1.1), (1.1, 1.45), (1.9, 2.4)])
    ]
    restored = restore_clock(words, [(0, 2), (3, 7), (8, 10)], 11)
    assert [(w.start, w.end) for w in restored] == [(2, 3), (7.1, 7.45), (10, 10.4)]
    assert words[0].end == 1.1


def test_two_short_decodes_do_not_lose_first_syllable_or_duplicate_credit(monkeypatch):
    import wave

    import numpy as np

    from src.core.config import settings
    from src.pipeline import asr, take_review
    from src.pipeline.director import deterministic_edl

    gaps, witness, words = fixture(
        "я хочу показать", "я хочу показать пример", "ты сможешь увидеть", "ты сможешь увидеть всё"
    )
    result = asr.ASRResult(
        words,
        "ru",
        "openai",
        "whisper-1",
        duration=16,
        meta={
            "acoustic_words": witness,
            "speech_spans": [[0, 3], [4, 7], [8, 11], [12, 15]],
            "cost_usd": 0.02,
        },
    )
    calls = []

    def transcribe(wav, **kw):
        with wave.open(str(wav)) as f:
            calls.append(f.getnframes() / 16000)
        assert "check_fillers" not in kw
        chosen = words[3:7] + words[10:]
        clean = []
        for i, w in enumerate(chosen):
            offset = 3.9 if i < 4 else 8.68
            clean.append(
                w.model_copy(update={"idx": i, "start": w.start - offset, "end": w.end - offset})
            )
        return asr.ASRResult(clean, "ru", "openai", "whisper-1", meta={"cost_usd": 0.01})

    monkeypatch.setattr(asr, "transcribe", transcribe)
    takes = take_review.review_recording(np.zeros(16000 * 16), gaps, result, None, settings)
    assert takes == [(0, 3.9), (7.12, 11.9)]
    assert calls == [7.32]
    assert result.meta["cost_usd"] == 0.03
    assert [w.start for w in result.words] == [w.start for w in words[3:7] + words[10:]]
    edl = deterministic_edl(
        result.words, 16, verified_retakes=takes, speech_spans=result.meta["speech_spans"]
    )
    assert not edl.timeline().keeps(9)
    assert all(edl.timeline().keeps(w.mid) for w in result.words)


def test_acoustic_review_rejects_changed_meaning_behind_similar_prefix():
    for first, last in [
        ("у нас сегодня двадцать мест", "у нас сегодня тридцать мест на выбор"),
        ("встречаемся в среду в семь", "встречаемся в среду в шесть на остановке"),
        ("мы хотим купить квартиру", "мы хотим купить квартиру не сейчас"),
        ("заказ доставит Михаил", "заказ доставит Николай к обеду"),
    ]:
        assert not detect(*fixture(first, last))


def test_unrelated_decode_fails_closed(monkeypatch):
    import numpy as np

    from src.core.config import settings
    from src.pipeline import asr, take_review

    gaps, witness, words = fixture(
        "я хочу показать", "я хочу показать пример", "ты сможешь увидеть", "ты сможешь увидеть всё"
    )
    result = asr.ASRResult(
        words,
        "ru",
        "openai",
        "whisper-1",
        duration=16,
        meta={"acoustic_words": witness, "speech_spans": [[0, 3], [4, 7], [8, 11], [12, 15]]},
    )
    monkeypatch.setattr(
        asr,
        "transcribe",
        lambda *a, **kw: asr.ASRResult(
            fixture("такого здесь не говорили")[2], "ru", "openai", "whisper-1"
        ),
    )
    assert take_review.review_recording(np.zeros(16000 * 16), gaps, result, None, settings) is None
    assert result.words is words


def test_long_silence_inside_forced_word_does_not_survive_a_failed_review():
    from src.pipeline.take_review import trim_false_holds

    words = [
        Word(idx=0, text="сегодня", start=0, end=3.18),
        Word(idx=1, text="завтра", start=3.2, end=4),
    ]
    gaps = [Boundary(0.85, 3, 1)]
    fixed = trim_false_holds(words, gaps, [(0, 1), (2.9, 4)])
    assert 0.85 <= fixed[0].end < 1.1
    assert fixed[1] == words[1] and words[0].end == 3.18
    assert trim_false_holds(words, gaps, [(0, 4)]) == words
    assert trim_false_holds(words, gaps, [(0, 1), (1.5, 1.9), (2.9, 4)]) == words


def test_speech_unrecognized_on_short_attempt_is_not_used_as_a_bridge():
    from unittest.mock import patch

    from src.pipeline import gaze
    from src.pipeline.director import deterministic_edl

    words = [
        Word(idx=0, text="начало", start=0, end=0.9),
        Word(idx=1, text="конец", start=4.2, end=5),
    ]
    takes = [(1, 4)]
    edl = deterministic_edl(words, 5, verified_retakes=takes)
    with (
        patch.object(gaze, "_scan", return_value=({}, [])),
        patch.object(gaze, "_match_filler") as bridge,
    ):
        gaze.refine_gaze_cuts(edl, None, [(0, 0.95), (2, 3), (4.1, 5)], 0.3, retakes=takes)
    bridge.assert_not_called()


def test_staggered_greeting_is_not_a_request_to_delete_arbitrary_address():
    for address, expected in [("коллеги", [(0, 7.9)]), ("не", [])]:
        gaps, heard, words = fixture(
            "привет", "расскажу вам новость", f"привет {address} расскажу вам новость дня"
        )
        assert detect(gaps, heard, words) == expected


def test_mic_check_is_not_a_unique_interjection():
    # Short attempts, a count-in, then the complete take.
    for middle, expected in [("раз раз раз", [(0, 5.9)]), ("я забыл ключ", [])]:
        gaps, heard, words = fixture(
            "показываем монтаж", "показываем монтаж сегодня", middle,
            "показываем монтаж сегодня в прямом эфире",
        )
        short = [Boundary(g.tail / 2, g.head / 2, g.index) for g in gaps]
        slowed = [(a / 2, b / 2, t) for a, b, t in heard]
        for w in words:
            w.start /= 2
            w.end /= 2
        cuts = detect(short, slowed, words)
        if expected:
            assert cuts == expected
        else:
            assert not any(a <= 4.5 < b for a, b in cuts)
