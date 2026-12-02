"""Local HTTP CONNECT proxy that forwards each tunnel through one upstream SOCKS5 proxy.

Elephant CLI 2 `prepare` honours HTTPS_PROXY for http:// proxies but has no working SOCKS5
support (socks5:// is ignored and goes direct; socks5h:// fails to connect). So each Mullvad
SOCKS5 exit gets one bridge on 127.0.0.1:<port>, and `prepare` runs with
HTTPS_PROXY=http://127.0.0.1:<port>. The bridge sends the target host name to the SOCKS5
proxy (ATYP domain), so DNS resolves on the exit, not locally. TLS stays end to end; the
bridge only pipes bytes.

Usage: socks_bridge.py <listen-port> <socks-host> [<socks-port>=1080]
Counters (tunnels, failures) print to stdout every 60 s.
"""
import asyncio, socket, struct, sys, time

LISTEN, UPSTREAM, UPORT = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1080
stats = {"tunnels": 0, "open": 0, "socks_fail": 0, "bad_request": 0}


async def pipe(r, w):
    try:
        while True:
            b = await r.read(65536)
            if not b:
                break
            w.write(b)
            await w.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass


async def socks_connect(host, port):
    r, w = await asyncio.wait_for(asyncio.open_connection(UPSTREAM, UPORT), 20)
    w.write(b"\x05\x01\x00")  # version 5, one method: no auth
    await w.drain()
    if await asyncio.wait_for(r.readexactly(2), 20) != b"\x05\x00":
        raise ConnectionError("socks5: no-auth refused")
    hb = host.encode("idna")
    w.write(b"\x05\x01\x00\x03" + bytes([len(hb)]) + hb + struct.pack(">H", port))  # CONNECT, domain
    await w.drain()
    head = await asyncio.wait_for(r.readexactly(4), 30)
    if head[1] != 0:
        raise ConnectionError(f"socks5: connect failed code {head[1]}")
    atyp = head[3]
    n = 4 if atyp == 1 else 16 if atyp == 4 else (await r.readexactly(1))[0]
    await r.readexactly(n + 2)
    return r, w


async def handle(cr, cw):
    try:
        line = await asyncio.wait_for(cr.readline(), 30)
        while (await cr.readline()) not in (b"\r\n", b"\n", b""):
            pass
        parts = line.decode("latin-1").split()
        if len(parts) < 2 or parts[0].upper() != "CONNECT":
            stats["bad_request"] += 1
            cw.write(b"HTTP/1.1 405 CONNECT only\r\n\r\n")
            await cw.drain()
            cw.close()
            return
        host, _, port = parts[1].rpartition(":")
        try:
            ur, uw = await socks_connect(host.strip("[]"), int(port))
        except Exception as e:
            stats["socks_fail"] += 1
            cw.write(f"HTTP/1.1 502 {type(e).__name__}\r\n\r\n".encode())
            await cw.drain()
            cw.close()
            return
        stats["tunnels"] += 1
        stats["open"] += 1
        cw.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await cw.drain()
        await asyncio.gather(pipe(cr, uw), pipe(ur, cw))
        stats["open"] -= 1
    except Exception:
        try:
            cw.close()
        except Exception:
            pass


async def report():
    while True:
        await asyncio.sleep(60)
        print(time.strftime("%H:%M:%S"), UPSTREAM, stats, flush=True)


async def main():
    srv = await asyncio.start_server(handle, "127.0.0.1", LISTEN, family=socket.AF_INET)
    print(f"bridge 127.0.0.1:{LISTEN} -> socks5 {UPSTREAM}:{UPORT}", flush=True)
    asyncio.create_task(report())
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
