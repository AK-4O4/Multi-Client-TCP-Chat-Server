"""Single-threaded lock-step chat client (no threading).

Loop: input() -> sendall() -> recv() one reply batch. While blocked in input()
we cannot recv(), so messages from others pile up in the socket buffer and only
appear after we next press Enter. While blocked in recv() we cannot type.
"""
import argparse
import socket
import sys

HOST = '127.0.0.1'
PORT = 5556


def recv_batch(sock, drain=0.3):
    """Block for the first chunk (lock-step), then briefly drain the rest."""
    data = sock.recv(4096)  # BLOCKS: cannot type or do anything else meanwhile
    if not data:
        return None
    sock.settimeout(drain)
    try:
        while True:
            more = sock.recv(4096)
            if not more:
                break
            data += more
    except socket.timeout:
        pass
    finally:
        sock.settimeout(None)
    return data.decode('utf-8', errors='replace')


def start_client(host=HOST, port=PORT):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((host, port))
    except OSError as exc:
        print(f"[!] Could not connect to {host}:{port} ({exc})", file=sys.stderr)
        sys.exit(1)
    print(f"[*] Connected to {host}:{port} (waiting for server reply...)")
    try:
        while True:
            reply = recv_batch(sock)  # if the server is busy with another client, we hang here
            if reply is None:
                print("[!] Server closed the connection.")
                break
            print(reply, end="")
            if "Goodbye!" in reply:
                break
            msg = ""
            while not msg:  # empty lines are not sent (server would not reply)
                try:
                    msg = input("> ").strip()  # incoming messages can't be shown while we wait here
                except EOFError:
                    msg = "/quit"
            sock.sendall((msg + "\n").encode('utf-8'))
    except (KeyboardInterrupt, OSError):
        print("\n[!] Disconnected.")
    finally:
        sock.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Single-threaded lock-step chat client")
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args()
    start_client(a.host, a.port)
