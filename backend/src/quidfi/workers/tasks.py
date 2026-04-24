from __future__ import annotations

from quidfi.workers.celery_app import celery_app


@celery_app.task(name="quidfi.workers.ping")
def ping() -> str:
    return "pong"
