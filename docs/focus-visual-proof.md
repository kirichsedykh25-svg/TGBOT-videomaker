# Focus / Фокус: optional editorial layout

Focus is a separate look and preset. Spotlight and every prior look remain unchanged.
The default user flow, pricing, trial watermark, trim/editor APIs and authentication
are not altered. B-roll, background generation, transitions, title and SFX are off in
this look by default; the normal toggles remain available.

The deterministic visual planner uses 2–3 appropriately separated semantic beats when
there is enough material. An exact spoken figure retains its approximation/qualifier
and unit, and is displayed **after** its matching live caption. No extrapolation,
decorative fake graph or provider model is needed. Complete short verbatim quotes
are held only after speech ends; explicit rhetorical cues can give a question,
example/goal or contrast a graphic section. Otherwise the existing safe fallback
applies. Layouts are excluded from the LLM schema; face evidence and the whole
window's tracked-face union are checked before the board can be drawn. Group shots,
unknown faces and unsafe crops stay in ordinary full-frame layout, with captions
recomputed rather than stranded in a board-specific seat.

## Offline proof

Comparison source: [WIKITONGUES – McKensie speaking English](https://commons.wikimedia.org/wiki/File:WIKITONGUES-_Mckensie_speaking_English.webm),
Bogreudell / Wikitongues, July 20, 2018, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
The local excerpt is cropped and styled, with a silent sampled motion preview.
The source and adaptations are not in the repository. Any sharing of those preview
images/video must preserve this attribution and CC BY-SA 4.0 license.

On a 41 s licensed excerpt, the same actual offline ASR transcript and YuNet track
were used for Focus, Spotlight, Editorial fallback. Focus planned two scenes (goal
3.542–8.25 s; spoken figure 23.125–27.917 s) at 540×960. Comparison stills used
the actual Remotion Stage, Overlays, and Captions components with Remotion Player,
pinned Chrome 149.0.7790.0, and decoded source frames. The 6 s numeric-scene entry/exit
sample uses 72 sequential decoded 12 fps frames, independently captured from the
actual Player and encoded H.264 (no audio); it is **not** a production render or
end-to-end timing guarantee. Full production MP4 rendering was blocked in the
local execution sandbox by `os.networkInterfaces(): EACCES`; use the regular
renderer on a CI worker or authorized staging environment to validate the full
render path before production promotion. No environment restriction was bypassed.

Tests include exact speech/qualifiers, no extra visual LLM call, opt-in and
existing default, group and close-up fallback, caption-seat restoration,
face-union fit, no live numeric-caption duplication, and RU/EN fact fitting.

The PR-only workflow `focus-render-smoke.yml` is a narrowly scoped real-encoder
gate. It creates a synthetic color clip with a known synthetic track, then runs the
existing browser renderer for Focus, Focus with no track (safe fallback), and the
Spotlight default. It checks H.264 metadata/frame counts and actual decoded
pixels from the fact-card rectangle. It does not publish an image, deploy, read
secrets, use a user's media, or call paid providers.
