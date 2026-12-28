from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from src.core.edl import EDL, Word, Cut
from src.core.options import JobOptions
from src.core.looks import LOOKS
from src.core.overlay_models import FOCUS_LAYOUTS, Scene, SceneItem, Visuals
from src.core.overlay_rules import SCENE_MIN_GAP, check_visuals, scene_window, window_of_edl
from src.core.overlays import face_at, measure_chip
from src.core.preset import load_preset
from src.pipeline.visuals import focus_visuals, fallback_visuals, plan_visuals, RETIRED_LAYOUTS
from tests.test_overlays_core import cfg, talk, head, dress, visuals_of, rect_of


def speech(text: str, *, step: float = .43, preset: str = 'focus') -> EDL:
    words=[Word(idx=i,text=w,start=round(i*step,3),end=round(i*step+.36,3),prob=.96)
           for i,w in enumerate(text.split())]
    n=len(words)
    return EDL(source_duration=n*step,words=words,
               cuts=[Cut(src_in=0,src_out=n*step,reason='keep')],captions=[],preset=preset)


SPEECH=('Welcome back today I am introducing a collaborative project. '
        'Our main work focuses on making information available in many languages to local communities. '
        'We have been meeting every week to listen to people and learn about what they really need. '
        'This year alone we welcomed over 4 ,000 participants from different cities and heard their stories. '
        'There is a lot of work still to do but we can build a future together through local partnerships. '
        'Thank you for listening and following this project over the last few years.')


def test_focus_is_optional_and_no_paid_visual_model():
    assert LOOKS['dynamic'].preset=='spotlight'
    assert JobOptions().look == ''
    assert not LOOKS['focus'].switches['broll'] and not LOOKS['focus'].switches['backdrop']
    assert FOCUS_LAYOUTS <= RETIRED_LAYOUTS
    llm=AsyncMock()
    edl=speech(SPEECH)
    report={}
    sheet=asyncio.run(plan_visuals(edl,llm=llm,cfg=cfg(visuals_llm=True),report=report))
    assert llm.mock_calls == []
    assert not report['from_llm']
    assert len(sheet.scenes) in (2,3)
    assert {'focus_example','focus_fact'} <= {s.layout for s in sheet.scenes}
    assert [i.text for s in sheet.scenes if s.layout=='focus_fact' for i in s.items]==['over 4,000 participants']
    window=window_of_edl(edl)
    spans=[scene_window(s,window,edl.timeline().duration) for s in sheet.scenes]
    assert all(b[0]>=a[1]+SCENE_MIN_GAP-1e-6 for a,b in zip(spans,spans[1:]))
    assert not check_visuals(edl,sheet)


def test_unsupported_numbers_not_joined_and_split_falls_back():
    edl=speech(SPEECH.replace('4 ,000 participants','4 000 participants'))
    sheet=focus_visuals(edl)
    # Whitespace thousands can be genuine; absent comma fragment cannot
    # produce the exact English comma representation used in the other test.
    assert not any(i.text=='over 4,000 participants' for s in sheet.scenes for i in s.items)
    split=speech(SPEECH)
    split.split_until=5
    assert not focus_visuals(split).scenes
    plain=speech('ordinary speech ' * 14)
    assert not any(s.layout in FOCUS_LAYOUTS for s in focus_visuals(plain).scenes)
    spotlight=speech(SPEECH,preset='spotlight')
    assert all(s.layout not in FOCUS_LAYOUTS for s in fallback_visuals(spotlight).scenes)


def test_numeric_geometry_and_safe_face_fallback():
    edl=talk(95,preset='focus')
    edl.words[12].text='4,000'
    edl.words[13].text='participants'
    sheet=Visuals(scenes=[Scene(layout='focus_fact',word_from=10,word_to=22,heading='Key figure',
        items=[SceneItem(kind='chip',word_idx=12,text='4,000 participants')])])
    good=head(edl.source_duration,h=.23)
    plan=dress(edl,sheet,track=good)
    scenes=visuals_of(plan)['scenes']
    assert len(scenes)==1
    scene=scenes[0]
    assert scene['heading']['style']=='focus_label'
    assert scene['items'][0]['style']=='focus_fact'
    assert scene['items'][0]['start'] >= edl.words[12].start-1/30
    fact_caption_end=max(b.end for b in plan.blocks
                         if any(w.word_idx in (12,13) for line in b.lines for w in line))
    assert scene['items'][0]['start'] >= fact_caption_end
    f=face_at(good,scene['start'],scene['end'],(plan.width,plan.height))
    window=rect_of({'rect':scene['window']})
    scale,tx,ty=scene['scale'],scene['tx'],scene['ty']
    assert 0<tx+f.box.x*scale<tx+f.box.right*scale<window.width
    assert 0<ty+f.box.y*scale<ty+f.box.bottom*scale<window.height
    for bad in [None,good.model_copy(update={'group':True}),head(edl.source_duration,h=.95)]:
        dropped=dress(edl,sheet,track=bad)
        plain=dress(edl,Visuals(),track=bad)
        assert not visuals_of(dropped)['scenes']
        assert dropped.blocks == plain.blocks


@pytest.mark.parametrize('text',['более 1 200 000 участников','около 350 тысяч рублей','over 4,000 participants','nearly 22,000 articles'])
def test_fact_chip_preserves_value_and_fits_long_ru_and_en(text):
    p=load_preset('focus').scaled(960)
    result=measure_chip(text,'focus_fact',p,960,max_width=436,max_height=165)
    assert result is not None
    assert ' '.join(result.look['words']) == text
    assert result.width<=436 and result.height<=165
