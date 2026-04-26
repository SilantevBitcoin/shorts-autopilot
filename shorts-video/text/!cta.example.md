# CTA pool (call-to-action lines)

A pre-written pool of CTA lines pointing only to YouTube — either the
channel itself or a parent long-form video. For each short pick **one**
line and rotate them so the same CTA doesn't appear twice in a row.
Record which one you used in `text/NNN.md`.

URLs are inserted via placeholders. Replace these placeholders with
your actual URLs in `text/NNN.md`:

- `{YT}` — your YouTube channel URL, e.g. `https://youtube.com/@your_handle`
- `{PARENT_YT}` — link to the parent long-form video with a timecode,
  e.g. `https://youtu.be/<video_id>?t=<seconds>`

Style: write naturally, no AI clichés. Avoid stock phrases like
"smash that subscribe button", "leave a like" — those read as 2010s
template. Drive curiosity and concrete promise instead.

**Selection priority:**
1. If the short has a `parent` entry in `state.json` with `privacy="public"` —
   use one of the "Parent long-form" lines (17–20), substitute `{PARENT_YT}`.
2. Otherwise use one of the "Channel" lines (1–5), substitute `{YT}`.
3. The "Save / subscribe" lines (14–16) are supplementary — the main CTA
   above is still required.

## Channel CTAs (when there is no parent or it's private)

1. Full breakdown on YouTube — same tools and examples there. {YT}
2. The channel has the full version with no cuts. {YT}
3. I show the whole process in detail on YouTube. {YT}
4. Walked through this thoroughly, video on the channel. {YT}
5. Spent a month on this — the full path is on YouTube. {YT}

## Save / subscribe (supplementary)

14. Save it before you forget — you'll need it.
15. Subscribe if you haven't — only AI here, no fluff.
16. Save the video for when you try it yourself — step-by-step guide.

## Parent long-form (with timecode)

Use these when the short has a `parent` in `state.json` with
`privacy="public"`. The placeholder `{PARENT_YT}` is replaced with
`https://youtu.be/<video_id>?t=<seconds>`.

17. This piece is from the full breakdown, complete here: {PARENT_YT}
18. Full version of this moment on YouTube: {PARENT_YT}
19. Full episode on the channel, jump to timecode: {PARENT_YT}
20. Talked about this in more detail in the main video: {PARENT_YT}

---

**Usage rules:**
1. Pick a line at random, but check the previous 3–5 `text/NNN.md`
   files — don't repeat back-to-back.
2. CTA length in the description should be at most one short sentence.
3. Don't push multiple destinations in one short — pick one and go.
