"""A missing filler is not permission to delete an unrecognised phrase."""

import numpy as np
import pytest

from src.core.edl import Word, validate_edl
from src.pipeline.director import deterministic_edl, edl_from_plan
from src.pipeline.hesitations import candidates, verify, without_tones


def words(*items):
    return [Word(idx=i, text=text, start=a, end=b) for i, (text, a, b) in enumerate(items)]


def test_stable_vowel_between_bursts_is_only_a_candidate():
    rng = np.random.default_rng(10)
    audio = np.zeros(3 * 16000, dtype=np.float32)
    audio[:12000] = rng.normal(0, 0.15, 12000)
    audio[-12000:] = rng.normal(0, 0.15, 12000)
    speech = [(0, .75), (1, 2), (2.25, 3)]
    assert not candidates(audio, .35, speech)
    time = np.arange(16000) / 16000
    audio[16000:32000] = sum(.09 * np.sin(2 * np.pi * f * time) for f in (120, 360, 600, 960))
    cuts = candidates(audio, .35, speech)
    (a, b), = cuts
    assert .75 < a <= 1 and 2 <= b < 2.25
    assert len(without_tones(audio, cuts)) == len(audio) - round((b - a) * 16000)
    assert not candidates(audio, 1.5, speech)


def test_word_mistimed_on_a_hum_is_moved_only_when_heard_after_the_cut():
    src = words(("бота", 0, .8), ("который", 1.2, 2.1), ("работает", 3.2, 4.5))
    heard = words(("бота,", 0, .8), ("который", .9, 1.4), ("работает", 1.4, 2.5))
    cuts = [(1, 3)]
    adjusted, verified = verify(src, heard, cuts)
    assert verified == cuts
    assert src[1].start == 1.2 and adjusted[1].start == 3
    assert adjusted[1].end == adjusted[2].start == 3.4
    options = dict(speech_spans=[(0, 4.5)], verified_fillers=verified)
    plan = {"blocks": [{"words": [0, 1, 2], "register": "poster"}]}
    for edl in (deterministic_edl(adjusted, 4.5, **options),
                edl_from_plan(adjusted, 4.5, plan, **options)):
        assert not validate_edl(edl)
        assert edl.out_duration == pytest.approx(2.5)
        assert [c.reason for c in edl.cuts] == ["keep", "drop_filler", "keep"]
    assert deterministic_edl(adjusted, 4.5, cut_pauses=False, **options).out_duration == 4.5
    assert verify(src, heard[:-1], cuts) == (src, [])


def test_omitted_negation_does_not_shift_the_check_for_later_cuts():
    src = words(("он", 0, .7), ("не", 1, 1.3), ("готов", 2, 2.8), ("сейчас", 5, 6))
    heard = words(("он", 0, .7), ("готов", 1, 1.8), ("сейчас", 2, 3))
    assert verify(src, heard, [(1, 2), (3, 5)])[1] == [(3, 5)]
    assert verify(src, [], [(1, 2)]) == (src, [])
