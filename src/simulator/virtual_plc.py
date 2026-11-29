import asyncio
import struct
import logging

import math

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s"
)
logger = logging.getLogger("VirtualPLC")

class VirtualPLC:
    def __init__(self, host: str = "127.0.0.1", port: int = 5020,
                 response_delay: float = 0, disconnect_every: int = 0,
                 fragment_delay: float = 0):
        if response_delay < 0 or disconnect_every < 0 or fragment_delay < 0:
            raise ValueError("Fault parameters must be non-negative")
        self.host = host
        self.port = port
        self.registers = [0] * 100
        self._running = False
        self._server = None
        self.response_delay = response_delay
        self.disconnect_every = disconnect_every
        self.fragment_delay = fragment_delay
        self._clients = set()

        # Начальные значения технологических параметров:
        # Регистр 0: Температура котла (масштаб x10, 750 = 75.0 °C)
        self.registers[0] = 750
        # Регистр 1: Давление в контуре (масштаб x100, 210 = 2.10 бар)
        self.registers[1] = 210
        # Регистр 2: Состояние насоса №1 (1 = ВКЛ, 0 = ВЫКЛ)
        self.registers[2] = 1
        # Регистр 3: Код аварии (0 = норма)
        self.registers[3] = 0
        # Регистр 4: Уставка температуры (800 = 80.0 °C)
        self.registers[4] = 800

    def stop(self):
        """Остановка симулятора"""
        self._running = False
        if self._server:
            self._server.close()
        for writer in tuple(self._clients):
            writer.close()

    def _step_physics(self, step: int):
        target = self.registers[4]
        delta = target - self.registers[0]
        if delta:
            self.registers[0] += (1 if delta > 0 else -1) * max(1, round(abs(delta) * 0.15))
        self.registers[1] = 210 + int(5 * math.cos(step * 0.08))

    async def _simulate_physics(self):
        """
        Изолированный цикл имитации физического процесса.
        Моделирует приближение температуры к уставке и колебания давления.
        """
        logger.info("Physics engine started...")
        step = 0
        while self._running:
            step += 1
            self._step_physics(step)

            await asyncio.sleep(1.0)

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """
        Низкоуровневая работа с сетью: двухступенчатое чтение фрейма Modbus TCP.
        """
        addr = writer.get_extra_info('peername')
        logger.info(f"Connection established from {addr}")
        self._clients.add(writer)
        requests = 0

        try:
            while self._running:
                try:
                    mbap_bytes = await reader.readexactly(7)
                except asyncio.IncompleteReadError as error:
                    if error.partial:
                        logger.warning("Client closed during the Modbus header after %s bytes", len(error.partial))
                    break

                transaction_id, protocol_id, length, unit_id = struct.unpack('>HHHB', mbap_bytes)
                if protocol_id != 0 or not 2 <= length <= 254:
                    break

                logger.debug(f"MBAP Header -> TX: {transaction_id}, Proto: {protocol_id}, Len: {length}, Unit: {unit_id}")

                pdu_length = length - 1

                if pdu_length > 0:
                    pdu_bytes = await reader.readexactly(pdu_length)
                else:
                    logger.warning("Empty PDU received")
                    continue

                function_code = pdu_bytes[0]
                requests += 1
                if self.disconnect_every and requests % self.disconnect_every == 0:
                    break
                if self.response_delay:
                    await asyncio.sleep(self.response_delay)

                logger.info(f"Received Function Code: {function_code}")

                if function_code == 3:
                    start_address, register_count = struct.unpack('>HH', pdu_bytes[1:5])
                    logger.info(f"Client wants to read {register_count} registers starting from {start_address}")

                    if start_address + register_count > len(self.registers):
                        logger.error(f"Memory access violation: Address {start_address} is out of bounds")
                        continue

                    requested_values = self.registers[start_address : start_address + register_count]

                    data_format = f'>{register_count}H'
                    packed_data = struct.pack(data_format, *requested_values)

                    byte_count = register_count * 2
                    response_length = 1 + 1 + 1 + byte_count

                    header_format = '>HHHBBB'
                    header_bytes = struct.pack(
                        header_format,
                        transaction_id,
                        protocol_id,
                        response_length,
                        unit_id,
                        function_code,
                        byte_count
                    )

                    full_response = header_bytes + packed_data
                    if self.fragment_delay:
                        writer.write(full_response[:4])
                        await writer.drain()
                        await asyncio.sleep(self.fragment_delay)
                        full_response = full_response[4:]

                    writer.write(full_response)
                    await writer.drain()

                    logger.info(
                        "Replied with %s registers (%s bytes)",
                        register_count, len(header_bytes) + len(packed_data),
                    )

                elif function_code == 6:
                    start_address, write_value = struct.unpack('>HH', pdu_bytes[1:5])
                    logger.info(f"Client wants to write value {write_value} to register {start_address}")

                    if start_address >= len(self.registers):
                        logger.error(f"Memory access violation: Address {start_address} is out of bounds")
                        continue

                    self.registers[start_address] = write_value
                    logger.info(f"Register {start_address} successfully updated to {write_value}")

                    response_length = 6

                    header_format = '>HHHBB'
                    header_bytes = struct.pack(
                        header_format,
                        transaction_id,
                        protocol_id,
                        response_length,
                        unit_id,
                        function_code
                    )

                    data_bytes = struct.pack('>HH', start_address, write_value)

                    full_response = header_bytes + data_bytes

                    writer.write(full_response)
                    await writer.drain()

                    logger.info(f"Successfully replied to write command. Total bytes sent: {len(full_response)}")

                else:
                    logger.warning(f"Unsupported function code: {function_code}")

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error handling client {addr}: {e}")
        finally:
            self._clients.discard(writer)
            logger.info("Connection closed for %s", addr)
            writer.close()

            try:
                await writer.wait_closed()
            except (ConnectionResetError, BrokenPipeError, OSError) as exc:
                logger.debug(
                    "Connection already closed for %s: %s",
                    addr,
                    exc,
                )

    async def run(self):
        """Запуск сервера и физического движка"""
        self._running = True
        server = await asyncio.start_server(
            self._handle_client, self.host, self.port
        )
        self._server = server

        addr = server.sockets[0].getsockname()
        logger.info(f"Virtual PLC listening on {addr}")

        async with server:
            await asyncio.gather(
                server.serve_forever(),
                self._simulate_physics()
            )

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Mini-SCADA Virtual PLC"
    )

    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="PLC host",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=5020,
        help="PLC Modbus TCP port",
    )
    parser.add_argument("--response-delay", type=float, default=0, help="Delay each response, seconds")
    parser.add_argument("--disconnect-every", type=int, default=0, help="Drop every Nth request per connection (0 disables)")
    parser.add_argument("--fragment-delay", type=float, default=0, help="Delay between two parts of an FC03 response")

    args = parser.parse_args()

    print("Mini-SCADA Virtual PLC")
    print("Version: 0.1.0")
    print(f"Listening: {args.host}:{args.port}")
    print("Status: READY")

    plc = VirtualPLC(
        host=args.host,
        port=args.port,
        response_delay=args.response_delay,
        disconnect_every=args.disconnect_every,
        fragment_delay=args.fragment_delay,
    )

    try:
        asyncio.run(plc.run())
    except KeyboardInterrupt:
        logger.info("PLC stopped by user.")
