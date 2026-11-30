"""Observe traced Python allocations and warnings on repeated polling failure paths."""

import asyncio
import gc
import logging
import tracemalloc

from src.core.bus import InMemoryBus
from src.da.polling_engine import PollingEngine


async def exercise(rounds):
    server = await asyncio.start_server(lambda reader, writer: writer.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    engine = PollingEngine(port=port, bus=InMemoryBus(), timeout=0.1, retry_interval=0.001)
    task = asyncio.create_task(engine.run())
    try:
        for _ in range(rounds):
            await asyncio.sleep(0.005)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        server.close()
        await server.wait_closed()


async def main():
    logging.disable(logging.CRITICAL)
    tracemalloc.start()
    gc.collect()
    print("tracemalloc after idle:", tracemalloc.get_traced_memory())
    for run in range(3):
        await exercise(100)
        gc.collect()
        print(f"after failed connections and shutdown #{run + 1}:", tracemalloc.get_traced_memory())
    print("tracemalloc reports Python allocations, not native sockets or all process memory.")


if __name__ == "__main__":
    asyncio.run(main(), debug=True)
