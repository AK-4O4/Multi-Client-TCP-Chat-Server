"""Single-threaded, blocking chat server: the deliberate SERIAL BASELINE.

Same protocol as server.py (newline-framed UTF-8; /nick, /msg, /quit, else
broadcast), but ONE loop does accept() and then serves that one client with
blocking recv() until it disconnects. Only then does it accept() the next one.

Why it cannot be parallel: recv() blocks the only thread there is. While it
waits for client 1 to type, it cannot accept() or read client 2. Client 2's
TCP connect succeeds (the OS queues it in the listen backlog) but it gets no
prompt or reply until client 1 leaves: head-of-line blocking.
Consequently there is never more than one registered user, so broadcasts only
echo to the sender and /msg always says "not found".
"""
import argparse
import socket

HOST = '0.0.0.0'
PORT = 5556


def send_line(sock, text):
    try:
        sock.sendall((text.rstrip('\n') + '\n').encode('utf-8'))
        return True
    except OSError:
        return False


def recv_lines(conn):
    """Yield complete lines; each recv() BLOCKS the whole server."""
    buf = ""
    while True:
        chunk = conn.recv(4096)
        if not chunk:
            if buf:
                yield buf.rstrip('\r')
            return
        buf += chunk.decode('utf-8', errors='replace')
        while '\n' in buf:
            line, buf = buf.split('\n', 1)
            yield line.rstrip('\r')


def validate_nickname(name):
    if not name:
        return "Error: Nickname cannot be empty."
    if name.startswith('/'):
        return "Error: Nickname cannot start with '/'."
    if any(ch.isspace() for ch in name):
        return "Error: Nickname cannot contain spaces."
    if len(name) > 32:
        return "Error: Nickname must be 32 characters or fewer."
    return None


def serve_client(conn, n):
    """Serve ONE client to completion. Nothing else runs meanwhile."""
    lines = recv_lines(conn)
    nick = None
    if not send_line(conn, "Enter your nickname:"):
        return
    for raw in lines:  # registration
        cand = raw.strip()
        if cand.lower() == '/quit':
            send_line(conn, "[Server] Goodbye!")
            return
        if cand.lower().startswith('/nick '):
            cand = cand.split(None, 1)[1].strip()
        err = validate_nickname(cand)
        if err:
            send_line(conn, f"{err} Enter your nickname:")
            continue
        nick = cand
        break
    if nick is None:
        return

    send_line(conn, f"[Server] Welcome {nick}! Commands: /nick <name>, /msg <name> <text>, /quit")
    send_line(conn, f"[Server] * {nick} has joined the chat.")
    print(f"[SINGLE] client {n} registered as {nick}")

    for raw in lines:
        text = raw.strip()
        if not text:
            continue
        low = text.lower()
        if low == '/quit':
            send_line(conn, "[Server] Goodbye!")
            break
        if low == '/nick' or low.startswith('/nick '):
            parts = text.split(None, 1)
            new = parts[1].strip() if len(parts) == 2 else ""
            if validate_nickname(new):
                send_line(conn, "Error: Usage: /nick <name> (1-32 chars, single word, no spaces).")
            elif new == nick:
                send_line(conn, f"Error: You are already known as '{new}'.")
            else:
                old, nick = nick, new
                send_line(conn, f"[Server] * {old} is now known as {new}.")
        elif low == '/msg' or low.startswith('/msg '):
            parts = text.split(None, 2)
            if len(parts) < 3:
                send_line(conn, "Error: Usage: /msg <name> <text>")
            elif parts[1].lower() == nick.lower():
                send_line(conn, "Error: Cannot send a private message to yourself.")
            else:  # nobody else is registered: the others are still waiting
                send_line(conn, f"Error: User '{parts[1]}' not found.")
        else:
            send_line(conn, f"[{nick}] {text}")  # "broadcast" to the only user
    print(f"[SINGLE] client {n} ({nick}) left")


def start_server(host=HOST, port=PORT):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(32)  # backlog: later clients queue here, unserved
    print(f"[SINGLE] listening on {host}:{port} (single-threaded, serial)")
    n = 0
    try:
        while True:
            conn, addr = srv.accept()  # blocks; only reached when previous client is done
            n += 1
            print(f"[SINGLE] serving client {n} {addr[0]}:{addr[1]} ... others are WAITING")
            try:
                serve_client(conn, n)
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
                print(f"[SINGLE] client {n} connection reset")
            finally:
                conn.close()
            print(f"[SINGLE] client {n} done; accepting next waiting client")
    except KeyboardInterrupt:
        print("\n[SINGLE] shutting down")
    finally:
        srv.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Single-threaded TCP Chat Server (serial baseline)")
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args()
    start_server(a.host, a.port)
