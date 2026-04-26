# My channel — required setup

**This file is the source of truth for your channel info.** The skill
reads it whenever it generates a per-short caption for you.

> **Setup:** copy this file to `!channel.md` (drop the `.example`)
> and fill in the two sections below. The real `!channel.md` is
> gitignored — your personal info won't leak into a fork.

---

## YouTube channel URL — REQUIRED

Without this, every CTA in your shorts will end with a broken
placeholder `{YT}` instead of a real link to your channel.

```
URL: https://youtube.com/@your_handle
```

Replace `@your_handle` with your actual handle. Don't include a
trailing slash. The skill substitutes the `{YT}` placeholder in
`!cta.example.md` with this URL.

---

## Channel niche — OPTIONAL but strongly recommended

A 2–3 sentence description of what your channel is about.

The skill uses it to pick **2–3 base hashtags** that fit your channel
plus **3–4 topical hashtags** extracted from each short's transcript.
Without this section, hashtags are picked **purely from the
transcript** of the specific short — which often misses the broader
channel theme.

```
Niche: <fill in 2-3 sentences>
```

### Examples

> Niche: AI / machine learning tutorials. Reviews of new models
> (Claude, GPT, Gemini). Practical guides for AI coding tools like
> Cursor and automation platforms like n8n.

> Niche: Indie game development. Devlogs of my Unity projects,
> shader tutorials, dev-stream highlights.

> Niche: Personal finance for software engineers. Tax optimization,
> RSU strategies, FIRE-track planning.

---

## Long-form parent video for individual shorts — OPTIONAL

If a particular short was cut from a longer video on your channel and
you want its CTA to point to that long-form video at a specific
timecode (instead of the channel home), record it in `state.json`:

```json
"NNN": {
  "parent": {
    "video_id":  "abc123XYZ",
    "timecode_s": 142,
    "privacy":   "public"
  }
}
```

The skill will then build a CTA URL like
`https://youtu.be/abc123XYZ?t=142`. Skip this entirely if your short
is standalone — the CTA will fall back to your channel URL.

`privacy` must be `"public"` for the link to be usable; the skill
won't generate a parent-video CTA if `privacy` is `"private"` or
`"unlisted"`.
