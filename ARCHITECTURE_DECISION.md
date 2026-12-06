# Architecture Decision Record: Cloud-first YouTube Autopilot

Date: 2026-12-06
Status: Accepted; implementation is incremental and not yet production-complete.

## Decision

Use a cloud-first, browser-managed architecture. Keep this repository as the independent deployment target. Do not make JARVIS or CONTENT-FACTORY runtime dependencies.

The implementation is composed from three inspected public projects, but their code is not assumed to be interchangeable:

- `Jakeschincariol/youtube-agent-skill` (MIT): adopt the hook scoring, title/thumbnail pairing lint, transcript edit-decision, Shorts extraction, retention analysis, chapter validation and channel-audit techniques. These are analysis skills/tools, not a publishing or rendering platform.
- `gyuv/youtube-ai-agent` (`cloud/` Lumen Cloud): adopt the cloud control-plane pattern: mobile browser studio, durable database and media storage, GitHub Actions render workers, scheduled autopilot, resumable scene pipeline and OAuth-token encryption. Its cloud implementation is a useful architectural reference, not a drop-in dependency.
- `darkzOGx/youtube-automation-agent` (MIT): adopt the production-domain model: multi-channel isolation, autonomous operator, scene repair, evidence/rights desk, production readiness, real MP4-only approval, resumable stages, FFmpeg/Remotion rendering, publishing gates and analytics learning loop.

## Why this combination

The skill pack is strong at creator-facing editorial analysis but explicitly does not publish or render complete videos. The darkzOGx project has the broadest production and safety feature set, but its documented primary deployment is a self-hosted Node service and local SQLite/media store. The gyuv fork adds the cloud split required for a phone-only operator: Next.js control plane, PostgreSQL, object storage and GitHub Actions rendering. Therefore the target architecture takes cloud operations from Lumen Cloud and production/review semantics from AgentTube, while porting the six dependency-free analysis tools and the eleven editorial workflows.

## Target architecture

1. Mobile-first web control plane and authenticated API.
2. PostgreSQL for channels, projects, scene manifests, schedules, jobs, costs, approvals and analytics snapshots.
3. Object storage for source assets, generated assets, captions and final MP4s.
4. Durable job state machine with checkpoints, bounded retries, idempotency keys and a visible activity log.
5. Separate render worker using FFmpeg/Remotion; 9:16 Shorts and 16:9 long-form.
6. Provider adapters for text, image/video, Turkish TTS, licensed stock media and YouTube Data/Analytics APIs.
7. Per-channel OAuth token isolation and encrypted-at-rest credentials.
8. Autopilot scheduler that can research and prepare content autonomously but cannot bypass readiness, factual-evidence, media-rights, quality or configured publishing policy.
9. Learning loop based on actual YouTube Analytics observations; no invented metrics or engagement manipulation.

## Non-negotiable release gates

- A simulated, placeholder, incomplete or undecodable video is never eligible for approval or upload.
- Every third-party asset has source and rights/provenance metadata; ambiguous rights block publishing.
- Every generated factual claim requiring evidence is linked to a source or explicitly marked unverified and blocked from publication.
- OAuth is per channel, encrypted at rest, refreshable, revocable and never logged.
- Upload retries reconcile channel state before retrying an uncertain upload.
- Default mode is approval-required. Auto-publish is an explicit per-channel setting with cadence, budget and content boundaries.
- Tests must include a real FFmpeg smoke render and provider contract tests with mocked network calls. Live credential checks are reported separately from unit tests.
- A deployment is not "working" until health checks, database persistence, object storage, render callback, real MP4 decode and YouTube OAuth/channel verification have been independently observed.

## Current repository reality

The current target repository is a small Python/FastAPI prototype. It has script generation, ElevenLabs narration, text-card MP4 rendering and approval-gated YouTube upload scaffolding. It does not yet implement the full target architecture, genuine stock/AI visual acquisition, mobile studio, durable cloud job orchestration, multi-channel isolation, analytics learning loop or verified end-to-end YouTube publishing. Existing CI previously failed before test execution; test success is not claimed.

## Migration sequence

1. Establish this decision and keep the prototype's working endpoints explicit.
2. Stabilize CI and add deterministic render/decode smoke tests.
3. Move to a cloud control plane with durable database and object storage.
4. Implement channel isolation, OAuth lifecycle and readiness checks.
5. Implement evidence-aware research, script, scene and asset workflows.
6. Implement real Turkish TTS, licensed visuals, captions and both render formats.
7. Implement review, scheduling, publishing reconciliation and Analytics learning.
8. Enable unattended publishing only after per-channel readiness and explicit policy activation.

## Sources inspected

- https://github.com/Jakeschincariol/youtube-agent-skill
- https://github.com/gyuv/youtube-ai-agent
- https://github.com/darkzOGx/youtube-automation-agent
