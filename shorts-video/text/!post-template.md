# Per-short text template

This file describes the format of `text/NNN.md`, which holds the
caption, hashtags, and CTA for one specific short across all three
platforms. The three uploader scripts each parse out their own
section and push title / description / hashtags accordingly.

## How `text/NNN.md` gets created

**With Claude Code:** the `shorts-publish` skill generates it
automatically at Stage 2 of the publish pipeline. It reads the
transcript, reads `!channel.md` for your YouTube URL and niche,
picks a CTA from `!cta.example.md`, picks hashtags from
`!hashtags.example.md` (and the transcript), and writes the file
in the format below. You confirm before it publishes.

**Without Claude Code:** copy this file to `text/NNN.md` (e.g.
`text/001.md`) by hand, then fill in the sections below using:

- `!channel.md` for your YouTube URL (substitute `{YT}` with it)
- `!cta.example.md` for a CTA line (rotate so you don't reuse the
  same one back-to-back)
- `!hashtags.example.md` for base hashtags + extract topical
  hashtags from the transcript at `trans/NNN.txt`

The publish scripts will not publish without a populated
`text/NNN.md` — they fall back to the file name as the caption,
which you almost certainly do not want.

```markdown
# NNN

## TikTok

### Description
<up to 2200 chars; usually 80-200>
<hook line + 1-2 sentences + CTA>

#tag1 #tag2 #tag3 #tag4 #tag5

## Instagram Reels

### Description
<up to 2200 chars; usually 100-250>
<same hook reworded for IG audience + CTA>

#tag1 #tag2 #tag3 #tag4 #tag5

## YouTube Shorts

### Title
<up to 60 chars, clickbaity but not screaming>

### Description
<up to 5000 chars>
<full hook + value + CTA>
<#Shorts is enforced automatically — but you can include it manually too>

#Shorts #tag1 #tag2 #tag3 #tag4 #tag5

## CTA used
<which line from !cta.example.md you picked, so the next short doesn't repeat it>
```

## Notes per platform

- **TikTok / Instagram Reels**: 5-7 hashtags at the end of the description.
  Keep them on the same line so the upload script's hashtag-detection regex
  finds them.
- **YouTube Shorts**: the first 3 hashtags in the description become a
  clickable badge above the title — put your most relevant tags there.
  `#Shorts` MUST appear in the description (the upload script will inject
  it if missing, but adding it manually keeps things explicit).

## Why one file for all three platforms

Avoids drift: if you re-edit the hook to be punchier, you do it in one
place and all three platforms get the new version. The TikTok / IG /
YT scripts each parse out their own section so platform-specific
copy is fine — but a single source means you actually compare them
side by side instead of writing three half-baked variants.
