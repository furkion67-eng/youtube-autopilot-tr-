# Production readiness — 2026-12-08

This file records deployment prerequisites without storing credential values.

## Verified Railway state

- Project: YouTube Autopilot TR
- Environment: production
- Service: youtube-autopilot-api
- Source: furkion67-eng/youtube-autopilot-tr- (main)
- Latest deployment: SUCCESS (2026-12-08T10:15:46Z)
- Healthcheck: `/health` succeeded during deployment
- Persistent volume: `youtube-autopilot-data`, 500 MB, mounted at `/app/data`
- Current Railway variable names: DATABASE_PATH, OUTPUT_DIR, PORT and Railway-provided runtime variables only.
- No sealed variables are configured.

## Release gate

Do not mark production media generation or publishing as complete until all of the following have been exercised against real providers:

1. Configure the model provider API key as a Railway service variable (never put it in source control).
2. Configure ElevenLabs API key and a Turkish voice identifier as Railway service variables.
3. Place the Google OAuth client configuration and authorized token material on the persistent volume with restrictive file permissions; complete the browser OAuth consent flow for each channel.
4. Run an actual Turkish TTS job and retain its non-secret job ID and output metadata.
5. Render both 1080x1920 and 1920x1080 MP4 files with FFmpeg, then verify codecs, dimensions, duration and audio stream with ffprobe.
6. Record asset source/license/provenance for every visual and reject assets without documented usage rights.
7. Upload a test video as private or unlisted, verify the returned YouTube video ID, then verify metadata and analytics retrieval.
8. Require a per-video human approval record before upload. Public publishing remains disabled unless the owner explicitly enables it.

Never log credential values, OAuth tokens, authorization headers, or full provider responses that may contain secrets. Healthcheck success proves only that the process passed its configured health endpoint; it is not evidence of provider credentials, rendering, OAuth, or publication.
