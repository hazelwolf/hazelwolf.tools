# video.md template

Copy this structure into `video.md` and fill in every field. Replace the
guidance in angle brackets with concrete values. Use `n/a` only when a field
truly doesn't apply, and say why. The brief must let a new session start
building without asking anything.

```markdown
# <Video title>: video brief

Status: <draft | approved> · <YYYY-MM-DD> · Depth: <Detailed | Quick direction | Your call>
Approved style frame: <frames/style-b.png | none>

> Build from this file. Every decision is recorded here. If something is
> missing, check "Open questions" before asking the user.

## 1. Purpose
- **One-line takeaway:** <the single sentence a viewer should repeat afterwards>
- **Goal / call to action:** <what the viewer does or decides next>
- **Why now:** <the trigger or occasion>

## 2. Audience and viewing context
- **Who:** <role, seniority, what they already know and believe>
- **Where it plays:** <live on a big screen | email link | social, sound off | web>
- **Sound:** <on by default | designed to work with the sound off>
- **What they must not feel:** <e.g. sold to, lectured, talked down to>

## 3. Deliverables
| Version | Length | Aspect | Resolution / fps | Captions | Notes |
|---|---|---|---|---|---|
| Master | <mm:ss> | 16:9 | 1920x1080 / 30 | <burned-in / SRT / none> | |

- **Encode:** <e.g. H.264 CRF 18, AAC 192k, −16 LUFS; a preview copy under 30 MB>
- **File names / output folder:** <path>

## 4. Narrative
- **Arc:** <Context → Problem → Evidence → Insight → Ask>
- **Supporting messages (max 3):** <1, 2, 3>

| # | Beat | Time (s) | What the viewer learns | Key visual |
|---|---|---|---|---|
| 1 | Hook | 0-8 | | |

- **Voice-over:** <script attached at path | to be written in this tone | none>
- **Word budget:** <≈150 words per minute × spoken minutes>

## 5. Visual direction
- **Style in one line:** <e.g. data-led motion graphics on deep navy, one warm accent>
- **Style frame:** <path and what it fixes: palette, type, layout>
- **References and what to take from each:** <link or path → the quality to take, not a look to copy>

### Palette
| Role | Hex | Use |
|---|---|---|
| Background | | |
| Surface | | |
| Text primary | | |
| Text secondary | | |
| Accent | | <only for emphasis: the hero number, the key line> |
| Warning / contrast | | |

### Typography
| Role | Family / weight | Size at 1080p | Case / tracking |
|---|---|---|---|
| Display | | | |
| Headline | | | |
| Body / labels | | | |
| Caption / source | | | |

### Layout
- **Grid / safe areas:** <e.g. 12 columns, 96 px margins, captions band in the bottom 160 px>
- **Text density:** <max words on screen per beat>

### Imagery
- **Use:** <real UI, diagrams, specific people in specific situations, 3D model at path>
- **Never:** <the bans from banned-slop.md that apply to this video>
- **Data visualisation:** <chart types, direct labels, source line on every chart>

## 6. Motion language
- **Pace:** <seconds per beat, hold time on key frames ≥1.5 s>
- **Easing and durations:** <e.g. entrances ease-out cubic 0.5 s, exits 0.3 s>
- **Transitions:** <one or two types, with duration>
- **Signature moves:** <the 1-2 moves this film is remembered for>

## 7. Sound
- **Voice:** <gender, age, accent, pace in words per minute, tone; voice or tool settings>
- **Music:** <mood, tempo, instrumentation, arc (where it swells, where it drops)>
- **SFX:** <where they're used; none by default>
- **Mix:** <ducking under the voice-over, loudness target>

## 8. Brand and compliance
- **Logo usage:** <file, clear space, when it appears>
- **Naming:** <exact product and company names and spellings>
- **Claims rules:** <what may be said, what needs a source, what is banned>
- **Mandatory items:** <legal lines, disclaimers, "concept art" labels>

## 9. Assets
| Asset | Path / source | Status |
|---|---|---|
| | | <provided / to generate / to license> |

## 10. Facts and figures
| Figure | Value | Source | Verified? |
|---|---|---|---|

## 11. Do / Don't for this video
- **Do:** <specific>
- **Don't:** <the slop bans most likely to creep in here, plus the user's dislikes>

## 12. Build pipeline
| Step | Tool | Output |
|---|---|---|
| Voice-over | voicestudio (<voice settings>) | <path> |
| Stills / concept art | imagegen (Z-Image / Boogu) | <path> |
| Motion | <HTML capture / ltx / wan / Blender / comfyflow> | <path> |
| Mix and encode | numpy / ffmpeg | <path> |

## 13. Acceptance criteria
- [ ] The takeaway can be stated in one sentence after one viewing.
- [ ] Length is within ±5 % of the target; every beat fits its time budget.
- [ ] Every figure has a source on screen or in the notes.
- [ ] No banned slop pattern appears (checked frame by frame).
- [ ] The narration transcript matches the script; it is audible over the music.
- [ ] <video-specific checks>

## 14. Decision log
| Decision | Value | Source (User / Assumed / Studio decision) | Why |
|---|---|---|---|

## 15. Open questions
| Question | Blocking? | Default if unanswered |
|---|---|---|
```
