"""Local HTTPS proxy for the archive download smoke test.

Usage: stall_proxy.py <stalled-attempts> <log-file> <port>

Every connection is forwarded, except those made by the first <stalled-attempts>
download-artifact processes: their CONNECT requests get no answer, so the
download step hangs until its timeout-minutes stops it.
"""
import os
import socket
import sys
import threading
import time

STALLED_ATTEMPTS = int(sys.argv[1])
LOG = sys.argv[2]
PORT = int(sys.argv[3])
STALLED_PIDS = []
LOCK = threading.Lock()


def log(message):
    with LOCK:
        with open(LOG, 'a', encoding='utf-8') as out:
            out.write(f'{time.strftime("%H:%M:%S")} {message}\n')


def owner(peer_port):
    """The pid and command line of the local process that holds the client end."""
    want = f'0100007F:{peer_port:04X}'
    inode = None
    with open('/proc/net/tcp', encoding='ascii') as table:
        next(table)
        for line in table:
            fields = line.split()
            if fields[1] == want and fields[2] == f'0100007F:{PORT:04X}':
                inode = fields[9]
                break
    if inode is None:
        return None, ''
    target = f'socket:[{inode}]'
    for pid in filter(str.isdigit, os.listdir('/proc')):
        try:
            for fd in os.listdir(f'/proc/{pid}/fd'):
                if os.readlink(f'/proc/{pid}/fd/{fd}') == target:
                    with open(f'/proc/{pid}/cmdline', 'rb') as cmd:
                        return int(pid), cmd.read().replace(b'\0', b' ').decode(errors='replace')
        except OSError:
            continue
    return None, ''


def pipe(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def handle(client, address):
    head = b''
    while b'\r\n\r\n' not in head:
        data = client.recv(4096)
        if not data:
            client.close()
            return
        head += data
    request = head.split(b'\r\n', 1)[0].decode(errors='replace')
    pid, cmdline = owner(address[1])
    stall = False
    if 'download-artifact' in cmdline:
        with LOCK:
            if pid in STALLED_PIDS:
                stall = True
            elif len(STALLED_PIDS) < STALLED_ATTEMPTS:
                STALLED_PIDS.append(pid)
                stall = True
    if stall:
        log(f'stall pid={pid} {request}')
        try:
            while client.recv(65536):
                pass
        except OSError:
            pass
        log(f'closed by client pid={pid} {request}')
        client.close()
        return
    log(f'forward pid={pid} {request}')
    method, target = request.split(' ')[:2]
    if method != 'CONNECT':
        client.sendall(b'HTTP/1.1 501 Not Implemented\r\nContent-Length: 0\r\n\r\n')
        client.close()
        return
    host, port = target.rsplit(':', 1)
    upstream = socket.create_connection((host, int(port)), timeout=30)
    upstream.settimeout(None)
    client.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
    rest = head.split(b'\r\n\r\n', 1)[1]
    if rest:
        upstream.sendall(rest)
    threading.Thread(target=pipe, args=(upstream, client), daemon=True).start()
    pipe(client, upstream)


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('127.0.0.1', PORT))
    server.listen(64)
    log(f'listening on {PORT}, stalling the first {STALLED_ATTEMPTS} download-artifact processes')
    while True:
        client, address = server.accept()
        threading.Thread(target=guarded, args=(client, address), daemon=True).start()


def guarded(client, address):
    try:
        handle(client, address)
    except Exception as error:  # noqa: BLE001
        log(f'error {address}: {error!r}')
        client.close()


if __name__ == '__main__':
    main()
