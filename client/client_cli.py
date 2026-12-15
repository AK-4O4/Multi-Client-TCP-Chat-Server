import argparse
import socket
import sys
import threading

HOST = '127.0.0.1'
PORT = 5555


def receive_messages(client_socket, stop_event, quit_requested):
    """Receive newline-delimited messages from the server and print them."""
    buffer = ""
    while not stop_event.is_set():
        try:
            chunk = client_socket.recv(4096)
            if not chunk:
                if not quit_requested.is_set() and not stop_event.is_set():
                    print("\n[!] Server closed the connection.", flush=True)
                stop_event.set()
                break

            buffer += chunk.decode('utf-8', errors='replace')
            while '\n' in buffer:
                line, buffer = buffer.split('\n', 1)
                line = line.rstrip('\r')
                if quit_requested.is_set():
                    print(f"\r{line}", flush=True)
                else:
                    print(f"\r{line}\n> ", end="", flush=True)
        except OSError:
            if not quit_requested.is_set() and not stop_event.is_set():
                print("\n[!] Lost connection to server.", flush=True)
            stop_event.set()
            break

    try:
        client_socket.close()
    except OSError:
        pass


def start_client(host=HOST, port=PORT):
    """Connect to the chat server and run send/receive threads."""
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client_socket.connect((host, port))
    except (ConnectionRefusedError, OSError) as exc:
        print(f"[!] Could not connect to {host}:{port} ({exc})", file=sys.stderr)
        sys.exit(1)

    print(f"[*] Connected to {host}:{port}")
    stop_event = threading.Event()
    quit_requested = threading.Event()

    recv_thread = threading.Thread(
        target=receive_messages,
        args=(client_socket, stop_event, quit_requested),
        daemon=True,
    )
    recv_thread.start()

    try:
        while not stop_event.is_set():
            try:
                message = input("")
            except EOFError:
                message = "/quit"

            if stop_event.is_set():
                break

            stripped = message.strip()
            if not stripped:
                print("> ", end="", flush=True)
                continue

            if stripped.lower() == '/quit':
                quit_requested.set()
                try:
                    client_socket.sendall(b"/quit\n")
                except OSError:
                    stop_event.set()
                recv_thread.join(timeout=1.0)
                stop_event.set()
                break

            try:
                client_socket.sendall(f"{stripped}\n".encode('utf-8'))
            except OSError:
                if not stop_event.is_set():
                    print("[!] Failed to send message: disconnected from server.")
                    stop_event.set()
                break
    except KeyboardInterrupt:
        quit_requested.set()
        try:
            client_socket.sendall(b"/quit\n")
        except OSError:
            pass
        recv_thread.join(timeout=1.0)
    finally:
        stop_event.set()
        try:
            client_socket.close()
        except OSError:
            pass
        recv_thread.join(timeout=0.5)


def parse_args():
    parser = argparse.ArgumentParser(description="Multi-Client TCP Chat CLI Client")
    parser.add_argument("--host", default=HOST, help=f"Server IP/hostname (default: {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"Server TCP port (default: {PORT})")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    start_client(host=args.host, port=args.port)
