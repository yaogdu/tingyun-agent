from __future__ import annotations

import asyncio
import logging

from temporalio.client import Client
from temporalio.worker import Worker

from src.config import get_settings
from src.workflows.activities import run_indexing_activity
from src.workflows.indexing import IndexingWorkflow

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    client = await _connect_with_retries(settings.temporal.target_host, settings.temporal.namespace)
    worker = Worker(
        client,
        task_queue=settings.temporal.task_queue,
        workflows=[IndexingWorkflow],
        activities=[run_indexing_activity],
    )
    logger.info("Temporal worker started on task queue %s", settings.temporal.task_queue)
    await worker.run()


async def _connect_with_retries(target_host: str, namespace: str) -> Client:
    last_error: Exception | None = None
    for attempt in range(30):
        try:
            return await Client.connect(target_host, namespace=namespace)
        except Exception as exc:
            last_error = exc
            logger.info("waiting for Temporal at %s (%s/30): %s", target_host, attempt + 1, exc)
            await asyncio.sleep(2)
    raise RuntimeError(f"failed to connect Temporal: {last_error}")


if __name__ == "__main__":
    asyncio.run(main())
