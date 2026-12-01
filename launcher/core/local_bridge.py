"""Localhost-only (127.0.0.1:28540) HTTP + WebSocket IPC bridge for MCVoice."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import struct
import threading
from urllib.parse import urlsplit

from PyQt6.QtCore import QObject, pyqtSignal

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 28540
_WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _origin_allowed(origin: str) -> str:
    """Allow localhost/127.0.0.1 and ngrok MCV origins."""
    if not origin:
        return "http://127.0.0.1:8000"
    try:
        host = (urlsplit(origin).hostname or "").lower()
    except ValueError:
        return "http://127.0.0.1:8000"
    if host in ("127.0.0.1", "localhost") or host.endswith(".ngrok-free.dev") or host.endswith(".ngrok.io"):
        return origin
    return "http://127.0.0.1:8000"


def _ws_encode_text(text: str) -> bytes:
    payload = text.encode("utf-8")
    n = len(payload)
    header = bytearray([0x81])
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    return bytes(header) + payload


async def _ws_read_frame(reader: asyncio.StreamReader) -> tuple[int, bytes] | None:
    try:
        head = await reader.readexactly(2)
    except (asyncio.IncompleteReadError, ConnectionError):
        return None
    opcode = head[0] & 0x0F
    masked = bool(head[1] & 0x80)
    length = head[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    mask_key = await reader.readexactly(4) if masked else b""
    data = await reader.readexactly(length) if length else b""
    if masked and mask_key:
        data = bytes(b ^ mask_key[i % 4] for i, b in enumerate(data))
    return opcode, data


class LocalBridge(QObject):
    """Two-way 127.0.0.1:28540 HTTP + WebSocket bridge between MCVoice Web and MiniLauncher."""

    room_synced = pyqtSignal(dict)
    launch_requested = pyqtSignal(str)
    key_synced = pyqtSignal(str, str)

    def __init__(self, host: str = BRIDGE_HOST, port: int = BRIDGE_PORT, parent=None) -> None:
        super().__init__(parent)
        self.host = host
        self.port = port
        self.mc_running = False
        self.active_room: dict | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._server: asyncio.base_events.Server | None = None
        self._ws_clients: set[asyncio.StreamWriter] = set()
        self._bound_port = port

    @property
    def bound_port(self) -> int:
        return self._bound_port

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        loop = self._loop
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(self._shutdown_async)
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _shutdown_async(self) -> None:
        for w in list(self._ws_clients):
            try:
                w.close()
            except Exception:
                pass
        self._ws_clients.clear()
        if self._server is not None:
            self._server.close()
        if self._loop is not None:
            self._loop.stop()

    def send_action(self, action: dict) -> None:
        """Broadcast a JSON action from MiniLauncher to all connected MCV web clients."""
        loop = self._loop
        if loop is None or not loop.is_running() or not self._ws_clients:
            return
        frame = _ws_encode_text(json.dumps(action))
        loop.call_soon_threadsafe(self._broadcast_frame, frame)

    def _broadcast_frame(self, frame: bytes) -> None:
        dead = []
        for w in list(self._ws_clients):
            try:
                w.write(frame)
            except Exception:
                dead.append(w)
        for w in dead:
            self._ws_clients.discard(w)

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            self._server = loop.run_until_complete(
                asyncio.start_server(self._handle_client, self.host, self.port)
            )
            sock = self._server.sockets[0] if self._server.sockets else None
            if sock is not None:
                self._bound_port = sock.getsockname()[1]
            loop.run_forever()
        except OSError:
            pass
        finally:
            try:
                loop.close()
            except Exception:
                pass

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5.0)
        except Exception:
            writer.close()
            return

        lines = raw_head.decode("utf-8", errors="replace").split("\r\n")
        if not lines:
            writer.close()
            return
        parts = lines[0].split(" ")
        if len(parts) < 2:
            writer.close()
            return
        method, path = parts[0].upper(), parts[1].split("?")[0]
        headers: dict[str, str] = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        origin = _origin_allowed(headers.get("origin", ""))

        if path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
            key = headers.get("sec-websocket-key", "")
            accept = base64.b64encode(
                hashlib.sha1((key + _WS_MAGIC).encode("utf-8")).digest()
            ).decode("ascii")
            handshake = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            )
            writer.write(handshake.encode("utf-8"))
            await writer.drain()
            self._ws_clients.add(writer)
            try:
                while True:
                    frame = await _ws_read_frame(reader)
                    if frame is None:
                        break
                    opcode, data = frame
                    if opcode == 0x8:  # close
                        break
                    if opcode == 0x9:  # ping
                        writer.write(b"\x8a" + bytes([len(data)]) + data)
                        await writer.drain()
                    elif opcode == 0x1:  # text
                        self._dispatch_payload(data.decode("utf-8", errors="replace"))
            finally:
                self._ws_clients.discard(writer)
                writer.close()
            return

        if method == "OPTIONS":
            self._write_http(writer, 204, b"", origin)
            await writer.drain()
            writer.close()
            return

        content_len = int(headers.get("content-length") or 0)
        body = await reader.readexactly(content_len) if content_len > 0 else b""

        if method == "GET" and path == "/health":
            payload = {
                "status": "ready",
                "version": "1.0.0",
                "mc_running": self.mc_running,
                "active_room": self.active_room,
            }
            self._write_http(writer, 200, json.dumps(payload).encode("utf-8"), origin)
        elif method == "POST" and path == "/sync-room":
            self._dispatch_payload(body.decode("utf-8", errors="replace"))
            self._write_http(writer, 200, b'{"status":"synced"}', origin)
        elif method == "POST" and path == "/launch":
            try:
                obj = json.loads(body.decode("utf-8", errors="replace") or "{}")
                deep_link = str(obj.get("deep_link") or "")
                if deep_link:
                    self.launch_requested.emit(deep_link)
            except ValueError:
                pass
            self._write_http(writer, 200, b'{"status":"accepted"}', origin)
        else:
            self._write_http(writer, 404, b'{"detail":"NOT_FOUND"}', origin)
        await writer.drain()
        writer.close()

    def _dispatch_payload(self, text: str) -> None:
        try:
            data = json.loads(text or "{}")
        except ValueError:
            return
        if data.get("public_key") and data.get("kid"):
            self.key_synced.emit(str(data["public_key"]), str(data["kid"]))
        msg_type = data.get("type", "sync_room")
        if msg_type in ("sync_room", "speaking") or "room_name" in data or "room_id" in data:
            if "room_name" in data or "room_id" in data:
                self.active_room = data
            self.room_synced.emit(data)

    @staticmethod
    def _write_http(
        writer: asyncio.StreamWriter, status: int, body: bytes, origin: str
    ) -> None:
        reason = {200: "OK", 204: "No Content", 404: "Not Found"}.get(status, "OK")
        head = (
            f"HTTP/1.1 {status} {reason}\r\n"
            f"Access-Control-Allow-Origin: {origin}\r\n"
            "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
            "Access-Control-Allow-Headers: Content-Type\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("utf-8")
        writer.write(head + body)
