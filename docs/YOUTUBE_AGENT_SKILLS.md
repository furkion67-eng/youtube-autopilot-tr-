# YouTube Agent Skill integration

This project-local Claude Code skill pack adapts the eleven workflows from
[Jakeschincariol/youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill)
(MIT; see upstream repository for the original license and executable helper scripts).

## Installed workflows

- `/yt-audit` — `yt-audit`
- `/yt-chapters` — `yt-chapters`
- `/yt-comment` — `yt-comment`
- `/yt-edit` — `yt-edit`
- `/yt-package` — `yt-package`
- `/yt-plan` — `yt-plan`
- `/yt-retention` — `yt-retention`
- `/yt-script` — `yt-script`
- `/yt-seo` — `yt-seo`
- `/yt-shorts` — `yt-shorts`
- `/yt-viral` — `yt-viral`

These are prompt/workflow definitions under `.claude/skills/`. They are available to Claude Code
when opened in this repository. They are not automatically executable by the FastAPI service.

## Important boundary

The upstream project explicitly does not publish videos. This integration also does not yet
generate audio/video or upload to YouTube. Those capabilities are separate pipeline modules planned
for this application. Do not represent a draft or job record as a rendered or published video.

## Creator voice

Create `config/voice.md` from the template in `config/voice.example.md`. Do not invent the
creator's speaking style; fill it from actual examples.
