"""Bound simultaneous inference in the single-worker local API process."""

from threading import BoundedSemaphore

from fastapi import HTTPException

# Compose intentionally starts one Uvicorn process. Multi-replica deployments need a shared limiter.
_slots = BoundedSemaphore(2)


def generate_bounded(provider, messages, settings):
    if not _slots.acquire(blocking=False):
        raise HTTPException(
            status_code=503, detail="Language model busy; retry later", headers={"Retry-After": "5"}
        )
    try:
        return provider.generate(messages, settings)
    finally:
        _slots.release()
