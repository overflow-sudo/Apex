"""
Küçük RFC 6455 WebSocket katmanı — sadece stdlib, Python 3.8 uyumlu.

- Sunucu: server_handshake(handler) → Connection (BaseHTTPRequestHandler'ın soketini devralır)
- İstemci: connect(host, port, path, ssl_context, server_hostname, headers) → Connection
- Sadece metin mesajları (JSON). Parçalı (continuation) çerçeveler birleştirilir. Mesaj sınırı protocol.MAX_MESSAGE.
- Gönderme thread-safe; okuma tek bir iş parçacığından yapılmalı. TLS G/Ç'si tek kilitle sıralanır (Connection).
"""
import base64, hashlib, json, os, select, socket, struct, threading, time

from merkez.protocol import MAX_MESSAGE

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONT, OP_TEXT, OP_BIN, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


class Closed(Exception):
    pass


def _mask(data, mask):
    """XOR maskesi (büyük tamsayı ile hızlı; 1 MB ~ ms)."""
    n = len(data)
    if not n:
        return data
    m = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(n, "big")


def _drain(rfile, sock):
    """Tamponlu okuyucuda bekleyen baytları bloklamadan alır; okuyucu bundan sonra kullanılmaz."""
    old = sock.gettimeout()
    try:
        sock.settimeout(0.0)
        return bytes(rfile.peek(1))         # tampon doluysa soketi hiç okumaz
    except Exception:
        return b""                          # tampon boş (soket okunacak veri yok)
    finally:
        try:
            sock.settimeout(old)
        except OSError:
            pass


def accept_key(key):
    return base64.b64encode(hashlib.sha1((key + GUID).encode("ascii")).digest()).decode("ascii")


class Connection:
    """Bir WebSocket bağlantısı.

    OpenSSL'de aynı SSL nesnesi üzerinde eşzamanlı SSL_read/SSL_write güvenli değil (zaman aşımlı soketlerde
    'bad record mac' / 'EOF in violation of protocol' ile bağlantı kopar). Bu yüzden soketteki BÜTÜN işlemler
    tek kilitle sıralanır: okuyucu veri gelene kadar kilitsiz select() ile bekler, sonra kilit altında kısa
    zaman aşımıyla okur; gönderenler en fazla bu kısa okuma kadar bekler.
    """
    READ_SLICE = 0.05          # kilit altında tek okuma denemesinin üst sınırı (sn)
    SEND_TIMEOUT = 30.0

    def __init__(self, sock, rfile=None, client_side=False, prefix=b""):
        self.sock = sock
        self.client_side = client_side          # istemci çerçeveleri maskeler
        self._io = threading.Lock()
        self._buf = bytearray(prefix)
        self.timeout = None                     # okumada izin verilen en uzun sessizlik (sn); None = sınırsız
        self.closed = False
        if rfile is not None:
            self._buf += _drain(rfile, sock)    # el sıkışma sırasında tampona alınmış baytlar

    def set_timeout(self, seconds):
        self.timeout = seconds

    # ---------- gönderme ----------
    def _frame(self, opcode, payload):
        head = bytearray([0x80 | opcode])
        mask_bit = 0x80 if self.client_side else 0
        n = len(payload)
        if n < 126:
            head.append(mask_bit | n)
        elif n < 65536:
            head.append(mask_bit | 126)
            head += struct.pack("!H", n)
        else:
            head.append(mask_bit | 127)
            head += struct.pack("!Q", n)
        if self.client_side:
            mask = os.urandom(4)
            head += mask
            payload = _mask(payload, mask)
        return bytes(head) + payload

    def _send(self, opcode, payload):
        if self.closed:
            raise Closed("bağlantı kapalı")
        data = self._frame(opcode, payload)
        with self._io:
            try:
                self.sock.settimeout(self.SEND_TIMEOUT)
                self.sock.sendall(data)
            except (OSError, ValueError) as e:
                self.closed = True
                raise Closed(str(e))

    def send_json(self, obj):
        data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(data) > MAX_MESSAGE:
            raise ValueError("mesaj çok büyük")
        self._send(OP_TEXT, data)

    def ping(self):
        self._send(OP_PING, b"")

    def close(self, code=1000, reason=""):
        if not self.closed:
            try:
                self._send(OP_CLOSE, struct.pack("!H", code) + reason.encode("utf-8")[:120])
            except Closed:
                pass
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)    # select'te bekleyen okuyucuyu uyandırır
        except (OSError, ValueError):
            pass
        got = self._io.acquire(timeout=2)
        try:
            self.sock.close()
        except OSError:
            pass
        finally:
            if got:
                self._io.release()

    # ---------- okuma ----------
    def _fill(self):
        """Sokete en az bir bayt daha okur (self._buf'a ekler)."""
        last = time.time()
        while True:
            if self.closed:
                raise Closed("bağlantı kapalı")
            with self._io:
                ready = getattr(self.sock, "pending", lambda: 0)() > 0
            if not ready:
                try:
                    ready = bool(select.select([self.sock], [], [], 0.5)[0])
                except (OSError, ValueError) as e:
                    raise Closed(str(e))
            chunk = None
            if ready:
                with self._io:
                    if self.closed:
                        raise Closed("bağlantı kapalı")
                    try:
                        self.sock.settimeout(self.READ_SLICE)
                        chunk = self.sock.recv(65536)
                    except socket.timeout:
                        chunk = None                    # yarım TLS kaydı ya da veri dışı kayıt; tekrar bekle
                    except (OSError, ValueError) as e:
                        raise Closed(str(e))
                if chunk == b"":
                    raise Closed("karşı taraf kapattı")
                if chunk:
                    self._buf += chunk
                    return
            if self.timeout and time.time() - last > self.timeout:
                raise Closed("zaman aşımı: %d sn veri gelmedi" % self.timeout)

    def _read_exact(self, n):
        while len(self._buf) < n:
            self._fill()
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _read_frame(self):
        b1, b2 = self._read_exact(2)
        fin, opcode = b1 & 0x80, b1 & 0x0F
        masked, n = b2 & 0x80, b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self._read_exact(2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self._read_exact(8))[0]
        if n > MAX_MESSAGE:
            raise Closed("çerçeve çok büyük")
        if not self.client_side and not masked:
            raise Closed("istemci çerçevesi maskesiz")       # RFC 6455 5.1
        mask = self._read_exact(4) if masked else None
        payload = self._read_exact(n) if n else b""
        if mask:
            payload = _mask(payload, mask)
        return fin, opcode, payload

    def recv_json(self):
        """Bir sonraki metin mesajını döndürür (ping'lere cevap verir). Bağlantı kapanınca Closed."""
        parts, total = [], 0
        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == OP_PING:
                self._send(OP_PONG, payload)
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                self.close()
                raise Closed("kapatıldı")
            if opcode in (OP_TEXT, OP_BIN, OP_CONT):
                parts.append(payload)
                total += len(payload)
                if total > MAX_MESSAGE:
                    raise Closed("mesaj çok büyük")
                if fin:
                    try:
                        return json.loads(b"".join(parts).decode("utf-8"))
                    except ValueError:
                        raise Closed("geçersiz JSON")
                continue
            raise Closed("bilinmeyen opcode %d" % opcode)


def server_handshake(handler):
    """http.server handler'ı içinden çağrılır. Başlıklar zaten okunmuş olmalı."""
    key = handler.headers.get("Sec-WebSocket-Key", "")
    if handler.headers.get("Upgrade", "").lower() != "websocket" or not key or \
            handler.headers.get("Sec-WebSocket-Version") != "13":
        return None
    handler.send_response(101, "Switching Protocols")
    handler.send_header("Upgrade", "websocket")
    handler.send_header("Connection", "Upgrade")
    handler.send_header("Sec-WebSocket-Accept", accept_key(key))
    handler.end_headers()
    handler.wfile.flush()
    handler.close_connection = True
    return Connection(handler.connection, handler.rfile, client_side=False)


def connect(host, port, path="/", ssl_context=None, server_hostname=None, headers=None, timeout=15):
    """İstemci bağlantısı. ssl_context verilirse TLS (sabitlenmiş CA ile)."""
    raw = socket.create_connection((host, port), timeout=timeout)
    try:
        sock = ssl_context.wrap_socket(raw, server_hostname=server_hostname or host) if ssl_context else raw
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        lines = ["GET %s HTTP/1.1" % path, "Host: %s:%d" % (host, port), "Upgrade: websocket", "Connection: Upgrade",
                 "Sec-WebSocket-Key: " + key, "Sec-WebSocket-Version: 13"]
        for k, v in (headers or {}).items():
            lines.append("%s: %s" % (k, v))
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))
        rfile = sock.makefile("rb")
        status = rfile.readline(4096).decode("latin-1")
        hdrs = {}
        while True:
            line = rfile.readline(8192).decode("latin-1").strip()
            if not line:
                break
            if ":" in line:
                k, v = line.split(":", 1)
                hdrs[k.strip().lower()] = v.strip()
        if " 101 " not in status + " " or hdrs.get("sec-websocket-accept") != accept_key(key):
            raise Closed("el sıkışma reddedildi: %s" % status.strip())
        sock.settimeout(None)
        return Connection(sock, rfile, client_side=True)
    except Exception:
        raw.close()
        raise
