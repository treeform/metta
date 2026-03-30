# AGENTS.md

This folder contains the importer that turns talks from the Softmax media page
into Recyclopedia notes with cached ElevenLabs transcripts.

## Entrypoint

- Run the importer directly with `tsx`.
- From `web/softmax.com`, use:
  - `node_modules/.bin/tsx src/scripts/import-media-page-talks-into-recyclopedia-notes/script.ts --all --force`
  - `node_modules/.bin/tsx src/scripts/import-media-page-talks-into-recyclopedia-notes/script.ts UgKx0jNOnr8 --force`

## Behavior

- The source list of talks comes from `src/app/(main)/media/videos.ts`.
- Notes are written into `src/app/(main)/recyclopedia/notes/`.
- The importer prefers cached transcript artifacts over re-downloading or
  retranscribing.
- If `elevenlabs-transcript.json` already exists for a talk and
  `--refresh-cache` is not passed, the importer will reuse that cache.

## Cache Layout

- Cache lives in `talks-cache/` next to `script.ts`.
- Each talk gets its own folder named by YouTube ID.
- Typical files:
  - `elevenlabs-transcript.json`
  - `speaker-mappings.json`
  - ignored local artifacts: `video.mp4`, `audio.mp3`

## Speaker Mappings

- Speaker labels are configured per talk in that talk's
  `speaker-mappings.json`.
- If there is no explicit mapping, the note falls back to generic labels like
  `Speaker 1`.
- After changing a mapping file, rerun the importer for that talk with
  `--force --skip-index` to rewrite the note from cache.

## Notes

- Do not add a package script just for this importer unless there is a strong
  reason; the preferred workflow here is direct `tsx` invocation.
- Keep this file local to this importer rather than adding broad repo-level
  instructions for a one-off script workflow.
