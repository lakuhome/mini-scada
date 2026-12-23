"""Replay one FC03 response in memory against the source tree on PYTHONPATH."""
import argparse
import asyncio
import logging
import struct
from unittest.mock import AsyncMock, Mock

from src.da.polling_engine import PollingEngine


async def replay(reply_tx):
    engine = PollingEngine()
    reader = asyncio.StreamReader()
    writer = Mock(drain=AsyncMock())
    registers = (750, 120, 1, 0, 800)
    packet = struct.pack(">HHHBBB5H", reply_tx, 0, 13, 1, 3, 10, *registers)
    reader.feed_data(packet)
    reader.feed_eof()
    before = engine.bus.get_all()
    try:
        await engine._read_registers(writer, reader)
        outcome = "accept"
    except ValueError as exc:
        if type(exc).__name__ != "ModbusResponseError":
            raise
        outcome = "reject"
    request, = writer.write.call_args.args
    tx, proto, length, unit, fc, start, count = struct.unpack(">HHHBBHH", request)
    assert (tx, proto, length, unit, fc, start, count) == (1, 0, 6, 1, 3, 0, 5)
    after = engine.bus.get_all()
    tag = after["Boiler_Temp_01"]
    print(f"FC03 request={tx} reply={reply_tx} result={outcome}")
    print(f"Boiler_Temp_01={tag.value} quality={tag.quality.value}")
    if reply_tx == tx:
        return outcome == "accept" and all(
            after[name].value == registers[address] and after[name].quality == "GOOD"
            for address, name in engine.tag_map.items()
        )
    return outcome == "reject" and before == after


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reply_tx", type=int)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(format="%(levelname)s %(message)s", force=True)
    if args.debug:
        logging.getLogger("PollingEngine").setLevel(logging.DEBUG)
    ok = asyncio.run(replay(args.reply_tx))
    print("PASS" if ok else "FAIL")
    raise SystemExit(0 if ok else 1)
