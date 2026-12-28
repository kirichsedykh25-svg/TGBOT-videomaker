"""Actual H.264 render of Focus/fallback using only synthetic inputs.

The regular renderer runs in the isolated PR CI, not as a mocked subprocess.
No user video, ASR model, image generation, network AI or production credentials.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from src.core.config import Settings
from src.core.edl import Word
from src.core.overlays import dressed_plan
from src.core.render_plan import build_plan
from src.pipeline.director import direct
from src.pipeline.render import arender_remotion
from src.pipeline.visuals import focus_visuals, fallback_visuals
from tests.test_overlays_core import head

W,H,FPS=360,640,12
TEXT=("Welcome to our project this is the latest report for everyone. "
      "We welcomed over 4,000 participants. During the programme and collected feedback "
      "from many different communities in the process. Thank you for listening today.")


async def synthetic_plans(clip: Path):
    tokens=TEXT.split()
    duration=len(tokens)*.41
    words=[Word(idx=i,text=t,start=round(i*.41,3),end=round(i*.41+.34,3),prob=.99)
           for i,t in enumerate(tokens)]
    cfg=Settings(_env_file=None,render_backend='remotion',render_mode='browser',
                 render_width=W,render_height=H,render_fps=FPS,render_concurrency=2,
                 render_x264_preset='veryfast',render_crf=24,progress_bar=False,
                 visuals_llm=False,openai_api_key='',anthropic_api_key='',gemini_api_key='',
                 deepseek_api_key='',fal_api_key='',wavespeed_api_key='',voice_ai='off')
    focus=await direct(words,duration,preset='focus',cfg=cfg,cut_pauses=False,language='en')
    focus.visuals=focus_visuals(focus)
    # This deliberately supplies a known synthetic track. The fixture is a
    # colored patch with a face-shaped rectangle, not a real person's media.
    track=head(duration,FPS,h=.16,cx=.5,cy=.35,sway=.005)
    styled=dressed_plan(build_plan,focus,str(clip),cfg=cfg,track=track,apply_cuts=False)
    fallback=dressed_plan(build_plan,focus,str(clip),cfg=cfg,track=None,apply_cuts=False)
    plain=await direct(words,duration,preset='spotlight',cfg=cfg,cut_pauses=False,language='en')
    plain.visuals=fallback_visuals(plain)
    spotlight=dressed_plan(build_plan,plain,str(clip),cfg=cfg,track=None,apply_cuts=False)
    return cfg,styled,fallback,spotlight


def scenes(plan):
    return plan.meta.get('visuals',{}).get('scenes',[])


@pytest.mark.asyncio
async def test_focus_renderer_fixture_plans_have_a_real_hero_and_safe_fallback(tmp_path):
    cfg,focus,fallback,spotlight=await synthetic_plans(tmp_path/'synthetic.mp4')
    assert focus.fps==FPS and (focus.width,focus.height)==(W,H)
    fact=next(s for s in scenes(focus) if s['layout']=='focus_fact')
    assert fact['items'][0]['words']==['over','4,000','participants']
    assert not scenes(fallback) and not scenes(spotlight)
    assert fallback.blocks, 'fallback must retain captions'
    assert focus.preset['name']=='focus' and spotlight.preset['name']=='spotlight'


def probe(path):
    raw=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-count_frames',
                        '-show_entries','stream=codec_name,width,height,nb_read_frames',
                        '-of','json',str(path)],check=True,capture_output=True).stdout
    return json.loads(raw)['streams'][0]


def frame_at(path,seconds):
    raw=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(seconds),'-i',str(path),
                        '-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'],
                       check=True,capture_output=True).stdout
    return np.frombuffer(raw,np.uint8).reshape(H,W,3)


@pytest.mark.slow
@pytest.mark.asyncio
async def test_actual_focus_and_default_fallback_render_h264(tmp_path):
    clip=tmp_path/'synthetic.mp4'
    cfg,focus,fallback,spotlight=await synthetic_plans(clip)
    fact=next(s for s in scenes(focus) if s['layout']=='focus_fact')
    card=fact['items'][0]
    # Choose a frame after the entrance but before exit, inside the actual
    # planned numeric card's rest rather than hardcoding a visual timestamp.
    at=card['start']+card['in_frames']/FPS+.08
    assert at<card['end']-card['out_frames']/FPS
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','lavfi',
                    '-i',f'color=c=0xBF674A:s={W}x{H}:r={FPS}:d={focus.duration+1/FPS}',
                    '-vf','drawbox=x=130:y=171:w=100:h=118:color=0xD5A76D:t=fill',
                    '-c:v','libx264','-pix_fmt','yuv420p',str(clip)],check=True)
    colors={}
    for name,plan in [('focus',focus),('fallback',fallback),('spotlight',spotlight)]:
        out=await arender_remotion(plan,tmp_path/f'{name}.mp4',
                                   assets_dir=tmp_path/f'{name}-assets',job_key=f'focus-smoke-{name}',cfg=cfg)
        v=probe(out)
        assert v['codec_name']=='h264' and (v['width'],v['height'])==(W,H)
        assert abs(int(v['nb_read_frames'])-round(plan.duration*FPS))<=1
        color=frame_at(out,at)
        colors[name]=color
        print(f'{name}: H.264 {W}x{H}, {v["nb_read_frames"]} frames, {out.stat().st_size} bytes')
    # Background outside the board/window is dark during the Focus hero;
    # the identical synthetic source fills the fallback and default frame.
    assert colors['focus'][:12,:12].mean()<75
    assert colors['fallback'][:12,:12,0].mean()>145
    assert colors['spotlight'][:12,:12,0].mean()>145
    # The actual fact card's lime visual pixels are present in the rendered
    # frame, not merely in its JSON EDL. Restrict to its measured rectangle.
    r=card['rect']
    area=colors['focus'][int(r['y']):int(r['y']+r['height']),
                         int(r['x']):int(r['x']+r['width'])]
    lime=(area[:,:,0]>130)&(area[:,:,1]>170)&(area[:,:,2]<160)
    assert int(lime.sum())>=12, 'exact numeric highlight not present in the H.264 frame'
