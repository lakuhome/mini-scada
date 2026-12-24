import asyncio

from src.core.bus import InMemoryBus
from src.core.deadband import DeadbandFilter
from src.core.models import Tag
from src.storage.database import Database
from src.storage.service import StorageService


async def run():
    async with Database(":memory:") as database:
        service = StorageService(InMemoryBus(), DeadbandFilter(5), database)
        first = Tag("temperature", 750, 1, "GOOD")
        second = Tag("temperature", 750, 2, "GOOD")
        decisions = await asyncio.gather(
            service.process_tag(first), service.process_tag(second)
        )
        history = await service.get_history("temperature")
        expected = 1
        actual = len(history)
        print(f"decisions={decisions}, expected_rows={expected}, actual_rows={actual}")
        return 0 if actual == expected else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
