from __future__ import annotations

from celery import Celery

from quidfi.core.config import settings

celery_app = Celery(
    "quidfi",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["quidfi.workers.tasks"],
)

celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_ignore_result=False,
)
