from src.core.bus import InMemoryBus
from src.core.models import Quality, Tag
from src.core.deadband import DeadbandFilter
from src.storage.database import Database
import asyncio
import logging
import math
from dataclasses import replace

logger = logging.getLogger(__name__)


class StorageService:
    def __init__(
        self,
        bus: InMemoryBus,
        deadband: DeadbandFilter,
        database: Database,
    ):
        self.bus = bus
        self.deadband = deadband
        self.database = database
        self._queue: asyncio.Queue[Tag] | None = None

        self.filter = deadband
        self._process_lock = asyncio.Lock()

    async def process_tag(self, tag: Tag) -> bool:
        # Use the same BAD snapshot for the archive and the deadband baseline.
        if isinstance(tag.value, float) and not math.isfinite(tag.value):
            tag = replace(tag, value=0.0, quality=Quality.BAD)

        # A concurrent caller must check against the last committed sample.
        async with self._process_lock:
            if not self.filter.would_store(tag):
                return False

            await self.database.save_tag(tag)
            self.filter.mark_stored(tag)
            return True

    async def run(self) -> None:
        queue = self.bus.subscribe(replay_current=True)
        self._queue = queue

        try:
            while True:
                tag = await queue.get()

                try:
                    await self.process_tag(tag)

                except asyncio.CancelledError:
                    raise

                except Exception:
                    logger.exception(
                        "Failed to process tag %s",
                        tag.id,
                    )

                finally:
                    queue.task_done()

        finally:
            self.bus.unsubscribe(queue)
            self._queue = None

    async def get_history(
        self,
        tag_id: str,
        limit: int = 100,
        start: float | None = None,
        end: float | None = None,
    ) -> list[Tag]:
        return await self.database.get_history(
            tag_id=tag_id,
            limit=limit,
            start=start,
            end=end,
        )

    async def drain(self) -> None:
        if self._queue is not None:
            await self._queue.join()
