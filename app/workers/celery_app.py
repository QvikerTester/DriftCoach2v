from celery import Celery

from app.core.config import settings

celery_app = Celery("driftcoach", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_always_eager = settings.celery_task_always_eager
