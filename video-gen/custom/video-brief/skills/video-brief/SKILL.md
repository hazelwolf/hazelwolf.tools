---
name: video-brief
description: >-
  Write a video brief: a single video.md direction file that fixes everything
  about a video before it is built (purpose, audience, format, narrative,
  visual style, palette, type, motion, sound, brand rules, assets, claims and
  acceptance criteria), so any later session can start building straight away.
  Offers three depths (detailed interview, quick direction, or Claude's own
  style), screens the direction against banned slop patterns, and can make 2-3
  style frames for approval. Use when the user wants to plan, brief, scope or
  direct a video, define a video's look and feel, or start a new video project
  before any script or motion work.
---

# Video brief

Produces `video.md`, a direction file complete enough that a fresh session,
with no access to this conversation, can build the video without asking a
single question. It is the source of truth for the script, the storyboard and
the motion work that follow.

## Before anything else

Read `references/banned-slop.md`. Every choice you suggest, guess or decide
(styles in your options, gaps you fill, style frames, the brief itself) must
pass it. Then skim `references/brief-template.md` so you know what the brief
has to contain.

## Workflow

### 1. Pick the depth

Use the AskUserQuestion tool with one question (header `Brief depth`) and
exactly these three options:

| Option | Description to show |
|---|---|
| Detailed | I ask about everything: purpose, audience, brand, colours, type, style, motion, sound, assets and claims. Nothing is guessed. |
| Quick direction | You give the style and anything you particularly expect; I fill in the rest and mark it as assumed. |
| Your call | Tell me only what the video is about. I decide the style, structure and sound. |

If the user already chose a depth in their message, skip this question.

### 2. Gather input for that depth

Question sets are in `references/question-bank.md`. AskUserQuestion takes at most
4 questions per call and 2-4 options per question. The user can always type their
own answer with "Other", which is how hex codes, names, links and file paths come in.

- **Detailed:** run the rounds in the question bank in order, up to 5 calls.
  Skip any question the request, the attached files or the earlier answers
  already settle. Read every asset the user points to, such as brand guides,
  logos, reference images, scripts and 3D models, before you ask about it.
- **Quick direction:** one call with the quick-direction questions. Then fill
  every remaining field with your best guess and record it as `Assumed` in the
  brief's decision log.
- **Your call:** if the subject and audience are not already clear, ask about
  them in one question. Decide everything else yourself and record it as
  `Studio decision`. Pick a style that suits the subject and audience, not
  the one you used last time.

Never invent facts, figures, customer names or claims to fill a gap. In those
places write `[NEEDS INPUT: ...]` and list them under Open questions.

### 3. Style frames (when needed)

Make style frames when the look is not already pinned down. That is always the
case for Your call, usually for Quick direction, and for Detailed only when the
user's answers leave the look open. Skip them when the user supplied a complete
brand system and a reference video, or when they say no.

- Make **2-3 distinct directions** (not three shades of one idea). Each is one
  frame of a representative moment, such as a key data beat or a title, plus a
  short name and a one-line rationale. Render it at the master format's aspect
  ratio and resolution (1920x1080 for 16:9, 1080x1920 for 9:16, 1080x1080 for
  1:1), so layout, type and safe areas are approved in the shape they ship in.
- Prefer an HTML frame rendered to PNG when the direction depends on exact colours,
  type and layout. Use Playwright for the render: the browser pane, or
  `NODE_PATH=$(npm root -g) node` with chromium. Use the `imagegen` skill for
  photographic, 3D or illustrative looks: Z-Image for scenes, and Boogu when the
  frame needs legible text. Do not use generated text in a frame that is meant
  to show the typography.
- Check each frame against `banned-slop.md` before showing it.
- Save the frames next to the brief in `frames/style-a.png` etc. Show them all
  together, with SendUserFile and `display: render`, or as one contact-sheet
  image. Then ask with AskUserQuestion which direction to take, with one
  option per frame plus "Mix / revise".
- Iterate until one direction is approved. Record the approved frame's path in
  the brief; the rejected frames stay in `frames/` for reference.

### 4. Write video.md

Fill `references/brief-template.md` completely:

- Every field holds a concrete value an editor can act on: hex codes, font
  names and sizes, durations in seconds, easing curves, file paths. Never
  write "modern", "clean" or "engaging" without the specifics that make them so.
- Draft the narrative arc with the `narrative-storytelling` skill: one takeaway,
  then context, problem, evidence and insight, with a time budget for each beat.
- Mark each decision's source in the decision log: `User`, `Assumed` or
  `Studio decision`.
- Name the build pipeline: which local tools (imagegen, ltx, wan, voicestudio,
  comfyflow, Blender, HTML motion capture, ffmpeg) make which parts, and where
  the outputs go.

Save to the path the user names. If they name none, use `./<video-slug>/video.md`
with the frames in `./<video-slug>/frames/`.

### 5. Check before delivering

1. **Slop pass:** reread the brief against `banned-slop.md` and fix every hit.
   Then add the bans that matter most for this video to its Don'ts section.
2. **Cold-start test:** read the brief as a new session would. If any question
   you'd have to ask the user remains, answer it or move it to Open questions
   and mark it blocking. The brief is ready only when no blocking question is
   open.
3. **Consistency:** check that the length, the beat timings and the word count
   of the voice-over agree (about 150 words per minute). Check that every
   figure has a source or is labelled illustrative.

Tell the user where the brief and the frames are, and list anything still
open or assumed that they should confirm. Offer to start the script
(`/marketing-video-script` or `narrative-storytelling`) or the storyboard as the
next step.

## Hard rules

- Do not start the script, the storyboard or any motion work inside this
  skill. The brief is the deliverable.
- Do not fill a factual gap with a guess. Guess only matters of taste, and only
  in Quick direction and Your call.
- Never imitate a specific existing film, ad, game or brand look, or use
  another brand's identity, logos or characters without authorisation. A client
  brand the user is authorised to use (supplied brand kit, logo and usage rules)
  is fine: follow its rules exactly. A user's reference describes a quality to
  aim for, never something to copy.
