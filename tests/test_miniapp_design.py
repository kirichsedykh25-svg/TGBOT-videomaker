"""Шаг оформления: выбор в сетке, навигация и поздняя загрузка шрифтов."""

import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "webapp" / "static"
APP = (STATIC / "app.js").read_text(encoding="utf-8")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")


def function(name: str) -> str:
    start = APP.index(f"function {name}(")
    return APP[start:APP.index("\n}", start) + 2]


def run_js(names: list[str], test: str):
    code = "\n".join(function(name) for name in names)
    subprocess.run(["node", "-e", "const assert = require('node:assert/strict');\n" + code + test], check=True)


def test_choices_update_in_place_without_replacing_or_scrolling_tiles():
    run_js(["markChoice"], """
        const tile = value => ({dataset: {value}, setAttribute(key, val) { this[key] = val; }});
        const group = {children: ['pulse', 'press', 'glass'].map(tile), scrollTop: 130};
        const original = [...group.children];
        markChoice(group, 'glass');
        markChoice(group, 'press');
        assert.deepEqual(group.children.map(t => t['aria-pressed']), ['false', 'true', 'false']);
        assert.equal(group.scrollTop, 130);
        original.forEach((tile, i) => assert.equal(group.children[i], tile));
    """)


def test_delayed_fonts_do_not_scroll_or_recreate_the_style_grid():
    assert 'class="strip__arrow' not in HTML
    assert 'class="caption-grid"' in HTML
    for callback in APP.split("document.fonts.ready.then(")[1:]:
        handler = callback.split(");\n  }", 1)[0]
        assert not any(call in handler for call in ("revealPreset(", "renderPresets(", "scrollTop"))


def test_opening_palette_from_lower_rows_and_returning_to_the_selected_style():
    run_js(["showPalette", "revealPreset"], """
        const state = {mode: 'manual'};
        const area = {scrollTop: 650, getBoundingClientRect: () => ({bottom: 600})};
        const colors = {hidden: true};
        const toggle = {setAttribute(k,v){ this[k] = v; }};
        const tile = {offsetHeight: 80, getBoundingClientRect: () => ({bottom: 1200 - area.scrollTop})};
        const $ = s => ({'#design-scroll':area, '#palette-toggle':toggle, '#accent-chips':colors}[s] || tile);
        showPalette(true);
        assert.equal(area.scrollTop, 0);
        assert.equal(colors.hidden, false);
        assert.equal(toggle['aria-expanded'], 'true');
        showPalette(false);
        assert.equal(colors.hidden, true);
        assert(tile.getBoundingClientRect().bottom <= area.getBoundingClientRect().bottom);
    """)


def test_deselecting_a_template_keeps_manual_edits():
    run_js(["applyLook"], """
        const state = {
          boot: {presets: [{name:'press'}], accents: [{key:'gold'}]},
          options: {look:'', music:true, captions:false},
        };
        const preview = {showStyle() {}}, haptic = () => {}, renderOptions = () => {};
        const expert = {key:'expert', preset:'press', accent:'gold', switches:{music:false,captions:true}};
        applyLook(expert);
        assert.equal(state.options.look, 'expert');
        assert.equal(state.preset, 'press');
        assert.equal(state.accent, 'gold');
        assert.equal(state.options.music, false);
        state.accent = 'mint';
        state.options.captions = false;
        applyLook(null);
        assert.equal(state.options.look, '');
        assert.equal(state.accent, 'mint');
        assert.equal(state.options.captions, false);
    """)
