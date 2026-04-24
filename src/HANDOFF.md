# Handoff

Keep this file short. The next agent will read the code directly — write only what cannot be derived from `git log` or the files themselves.

## Current Goal

App is live at `http://localhost:30080` (k8s namespace: `quidfi`). Last session: completed quidly→quidfi namespace migration, background auto-categorization with Redis payee cache, and a full README with automated screenshots.

## In Progress

- Nothing. Clean state.

## Next 3 Steps

1. **UI redesign** — user asked about a visual redesign but deferred it. All pages are in `frontend/src/features/`.
2. **Cloudflare tunnel** — `cloudflared-credentials` secret needs creating in `quidfi` namespace before external access works. See `k8s/cloudflared/secret.yaml` for instructions.
3. **Phase 4 import trust** — per-row source linking and duplicate-import warning before confirm.

## Important Files

- `k8s/quidfi/` — all live k8s manifests (namespace: quidfi)
- `backend/src/quidfi/services/categorization.py` — Redis payee cache + categorization pipeline
- `backend/src/quidfi/api/import_.py` — import commit + background categorization trigger
- `backend/src/quidfi/api/subscriptions.py` — recurring bill detection + dismiss logic
- `scripts/screenshot.mjs` — regenerates `docs/screenshots/` (run: `node scripts/screenshot.mjs`)

## Blockers

- `quidfi-worker` pod is CrashLoopBackOff — references old `quidly.workers.celery_app` module. Not blocking anything.
- Cloudflared deployment removed — needs credentials secret before it can be re-applied.
