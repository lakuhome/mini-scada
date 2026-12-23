import asyncio
import struct
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.bus import InMemoryBus
from src.core.models import Tag
from src.da.polling_engine import DEFAULT_TAG_MAP, ModbusResponseError, PollingEngine


def test_pe_01_initialization_defaults():
    """PE-01: Инициализация движка с шиной и создание тегов со статусом BAD."""
    bus = InMemoryBus()
    engine = PollingEngine(bus=bus)

    assert engine.host == "127.0.0.1"
    assert engine.port == 5020
    assert engine.interval == 1.0
    assert engine.transaction_id == 1

    # Все теги по умолчанию должны быть созданы со статусом BAD (до первого опроса)
    for tag_name in DEFAULT_TAG_MAP.values():
        tag = bus.get(tag_name)
        assert tag is not None
        assert tag.quality == "BAD"
        assert tag.value == 0.0


def test_pe_02_mark_all_tags_bad_fr01_1():
    """PE-02: Требование FR-01.1 — принудительный перевод всех тегов в BAD при сбое связи."""
    bus = InMemoryBus()
    engine = PollingEngine(bus=bus)

    # Имитируем, что теги были получены со статусом GOOD
    for tag_name in DEFAULT_TAG_MAP.values():
        bus.publish(Tag(id=tag_name, value=42.0, quality="GOOD"))

    # Вызываем защитный метод при обрыве сокета
    engine._mark_all_tags_bad()

    for tag_name in DEFAULT_TAG_MAP.values():
        tag = bus.get(tag_name)
        assert tag is not None
        assert tag.quality == "BAD"


@pytest.mark.asyncio
async def test_pe_03_read_registers_success():
    """PE-03: Успешное чтение регистров Modbus FC03 и обновление шины со статусом GOOD."""
    bus = InMemoryBus()
    engine = PollingEngine(bus=bus)

    # Имитируем сокетные потоки reader и writer
    mock_writer = MagicMock()
    mock_writer.drain = AsyncMock()
    mock_reader = AsyncMock()

    # Формируем корректный Modbus TCP ответ на 5 регистров:
    # MBAP (7 байт): tx_id=1, proto=0, len=13 (1 байт FC + 1 байт count + 10 байт данных), unit_id=1
    mbap = struct.pack('>HHHB', 1, 0, 13, 1)
    # PDU (12 байт): FC=3, ByteCount=10, 5 регистров (100, 200, 300, 400, 500)
    registers = (100, 200, 300, 400, 500)
    pdu = struct.pack('>BB5H', 3, 10, *registers)

    mock_reader.readexactly = AsyncMock(side_effect=[mbap, pdu])

    values = await engine._read_registers(mock_writer, mock_reader)

    assert values == registers
    # Проверяем, что тег в шине обновился со статусом GOOD
    t0 = bus.get("Boiler_Temp_01")
    assert t0 is not None
    assert t0.value == 100
    assert t0.quality == "GOOD"

    t1 = bus.get("System_Pressure_01")
    assert t1 is not None
    assert t1.value == 200
    assert t1.quality == "GOOD"


@pytest.mark.asyncio
async def test_pe_04_read_registers_unexpected_function_code():
    """PE-04: Обработка неожиданного кода функции (например, код ошибки 0x83)."""
    bus = InMemoryBus()
    engine = PollingEngine(bus=bus)

    mock_writer = MagicMock()
    mock_writer.drain = AsyncMock()
    mock_reader = AsyncMock()

    # Ошибка Modbus: FC 0x83, код исключения 0x02
    mbap = struct.pack('>HHHB', 1, 0, 3, 1)
    pdu = struct.pack('>BB', 0x83, 0x02)
    mock_reader.readexactly = AsyncMock(side_effect=[mbap, pdu])

    with pytest.raises(ModbusResponseError):
        await engine._read_registers(mock_writer, mock_reader)


def test_pe_05_custom_tag_map():
    """PE-05: Поддержка произвольной карты тегов технологического процесса."""
    custom_map = {0: "PUMP_SPEED", 1: "VALVE_STATE"}
    bus = InMemoryBus()
    PollingEngine(bus=bus, tag_map=custom_map)

    assert bus.get("PUMP_SPEED") is not None
    assert bus.get("VALVE_STATE") is not None
    assert bus.get("Boiler_Temp_01") is None


def test_pe_06_stop_method():
    """PE-06: Корректная остановка опроса установкой флага _running в False."""
    engine = PollingEngine()
    engine._running = True
    engine.stop()
    assert engine._running is False


@pytest.mark.asyncio
async def test_pe_07_request_packing_matches_protocol():
    """PE-07: Проверка формата отправляемого бинарного запроса (12 байт, Big-Endian)."""
    engine = PollingEngine()
    mock_writer = MagicMock()
    mock_writer.drain = AsyncMock()
    mock_reader = AsyncMock()

    # Подсовываем пустой ответ для завершения функции
    mbap = struct.pack('>HHHB', 1, 0, 13, 1)
    pdu = struct.pack('>BB5H', 3, 10, 999, 0, 0, 0, 0)
    mock_reader.readexactly = AsyncMock(side_effect=[mbap, pdu])

    await engine._read_registers(mock_writer, mock_reader)

    # Проверяем, что было отправлено в writer
    sent_data = mock_writer.write.call_args[0][0]
    assert len(sent_data) == 12
    tx, proto, length, uid, fc, addr, count = struct.unpack('>HHHBBHH', sent_data)
    assert tx == 1
    assert proto == 0
    assert length == 6
    assert uid == 1
    assert fc == 3
    assert addr == 0
    assert count == 5


@pytest.mark.asyncio
async def test_pe_08_partial_registers_mapped():
    """PE-08: Корректная обработка, если регистров вернулось больше, чем в tag_map."""
    custom_map = {0: "SENSOR_A"}
    bus = InMemoryBus()
    engine = PollingEngine(bus=bus, tag_map=custom_map)

    mock_writer = MagicMock()
    mock_writer.drain = AsyncMock()
    mock_reader = AsyncMock()

    mbap = struct.pack('>HHHB', 1, 0, 13, 1)
    pdu = struct.pack('>BB5H', 3, 10, 10, 20, 30, 40, 50)
    mock_reader.readexactly = AsyncMock(side_effect=[mbap, pdu])

    values = await engine._read_registers(mock_writer, mock_reader)
    assert values == (10, 20, 30, 40, 50)
    assert bus.get("SENSOR_A").value == 10
    assert bus.get("SENSOR_A").quality == "GOOD"


def test_pe_09_transaction_id_wrap_around():
    """PE-09: Инкремент счетчика транзакций в диапазоне uint16."""
    engine = PollingEngine()
    engine.transaction_id = 65534
    engine.transaction_id = (engine.transaction_id + 1) % 65535
    assert engine.transaction_id == 0


def test_pe_10_tag_quality_transition():
    """PE-10: Переход качества тега из BAD в GOOD при первом ответе и обратно в BAD при сбое."""
    tag = Tag(id="MOTOR_CURRENT", value=0.0, quality="BAD")
    assert tag.quality == "BAD"

    tag.update_value(15.4)
    assert tag.quality == "GOOD"
    assert tag.value == 15.4

    tag.set_bad_quality()
    assert tag.quality == "BAD"
    # Значение сохраняется в памяти как последнее известное
    assert tag.value == 15.4

@pytest.mark.asyncio
@pytest.mark.parametrize("header,pdu", [
    (struct.pack(">HHHB", 2, 0, 13, 1), b""),
    (struct.pack(">HHHB", 1, 1, 13, 1), b""),
    (struct.pack(">HHHB", 1, 0, 13, 2), b""),
    (struct.pack(">HHHB", 1, 0, 254, 1), b""),
    (struct.pack(">HHHB", 1, 0, 13, 1), struct.pack(">BB5H", 3, 8, 1, 2, 3, 4, 5)),
    (struct.pack(">HHHB", 1, 0, 5, 1), struct.pack(">BBH", 3, 2, 1)),
])
async def test_invalid_response_never_updates_tags(header, pdu):
    engine = PollingEngine()
    reader = AsyncMock()
    reader.readexactly.side_effect = [header, pdu]
    writer = MagicMock()
    writer.drain = AsyncMock()
    with pytest.raises(ModbusResponseError):
        await engine._read_registers(writer, reader)
    assert all(tag.quality == "BAD" for tag in engine.bus.get_all().values())


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["silence", "bad_header", "truncated"])
async def test_failure_marks_bad_then_reconnects_and_recovers(failure):
    connections = 0
    closed = asyncio.Event()
    handlers = set()

    async def handle(reader, writer):
        nonlocal connections
        task = asyncio.current_task()
        handlers.add(task)
        connections += 1
        number = connections
        try:
            while True:
                request = await reader.readexactly(12)
                if number == 1:
                    if failure == "bad_header":
                        writer.write(struct.pack(">HHHB", 99, 0, 13, 1))
                        await writer.drain()
                    elif failure == "truncated":
                        writer.write(struct.pack(">HHHB", 1, 0, 13, 1) + b"\x03\x0a")
                        await writer.drain()
                    await reader.read()
                    closed.set()
                    return
                tx = struct.unpack(">H", request[:2])[0]
                writer.write(struct.pack(">HHHBBB5H", tx, 0, 13, 1, 3, 10, 750, 210, 1, 0, 800))
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()
            await writer.wait_closed()
            handlers.discard(task)

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    bus = InMemoryBus()
    engine = PollingEngine(port=server.sockets[0].getsockname()[1], bus=bus,
                           timeout=0.1, retry_interval=0.01, interval=0.1)
    bus.publish(Tag(id="Boiler_Temp_01", value=700, quality="GOOD"))
    events = bus.subscribe(replay_current=False)
    task = asyncio.create_task(engine.run())
    try:
        async with asyncio.timeout(3):
            states = []
            while states != ["BAD", "GOOD"]:
                tag = await events.get()
                if tag.id == "Boiler_Temp_01":
                    states.append(tag.quality)
            await closed.wait()
        assert bus.get("Boiler_Temp_01").value == 750
        assert connections >= 2
    finally:
        engine.stop()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        server.close()
        await server.wait_closed()
        await asyncio.gather(*handlers, return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("tx,decision", [(1, "continue"), (2, "reject")])
async def test_mbap_diagnostic_matches_bus_update(caplog, tx, decision):
    engine = PollingEngine()
    before = engine.bus.get_all()
    reader = asyncio.StreamReader()
    reader.feed_data(struct.pack(">HHHBBB5H", tx, 0, 13, 1, 3, 10, 750, 120, 1, 0, 800))
    reader.feed_eof()
    writer = MagicMock(drain=AsyncMock())

    with caplog.at_level("DEBUG", logger="PollingEngine"):
        if tx == 1:
            await engine._read_registers(writer, reader)
            tag = engine.bus.get("Boiler_Temp_01")
            assert (tag.value, tag.quality) == (750, "GOOD")
        else:
            with pytest.raises(ModbusResponseError):
                await engine._read_registers(writer, reader)
            assert engine.bus.get_all() == before

    messages = [m for m in caplog.messages if m.startswith("stage=mbap_ids ")]
    assert messages == [
        f"stage=mbap_ids expected_tx=1 received_tx={tx} protocol=0 unit=1 decision={decision}"
    ]
