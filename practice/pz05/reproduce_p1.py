import asyncio

from src.core.bus import InMemoryBus
from src.core.deadband import DeadbandFilter
from src.core.models import Tag
from src.storage.database import Database
from src.storage.service import StorageService


async def run():
    async with Database(":memory:") as database:
        service = StorageService(InMemoryBus(), DeadbandFilter(5), database)
        for timestamp, value in enumerate((float("nan"), 750, 800), start=1):
            tag = Tag("temperature", value, timestamp, "GOOD")
            stored = await service.process_tag(tag)
            print(f"input={value!r} stored={stored}")

        history = await service.get_history("temperature")
        actual = [(tag.value, tag.quality.value) for tag in reversed(history)]
        expected = [(0.0, "BAD"), (750.0, "GOOD"), (800.0, "GOOD")]
        print(f"expected={expected}")
        print(f"actual={actual}")
        return 0 if actual == expected else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
