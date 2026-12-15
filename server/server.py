import argparse
import socket
import threading

HOST = '0.0.0.0'
PORT = 5555

# Shared state: maps connected socket objects to active nicknames
clients = {}
lock = threading.Lock()


def get_lan_ip():
    """Return the local LAN IPv4 address for multi-PC demos, falling back to 127.0.0.1."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(('8.8.8.8', 80))
        return probe.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        probe.close()


def send_line(sock, text):
    """Send a single newline-delimited UTF-8 line over a socket."""
    payload = text if text.endswith('\n') else f"{text}\n"
    try:
        sock.sendall(payload.encode('utf-8'))
        return True
    except OSError:
        return False


def broadcast(message, exclude_sock=None):
    """Send a message to all registered clients without holding the lock during I/O."""
    with lock:
        recipients = [sock for sock in clients if sock is not exclude_sock]

    for sock in recipients:
        send_line(sock, message)


def recv_lines(conn):
    """Yield complete newline-delimited UTF-8 lines from a TCP socket."""
    buffer = ""
    while True:
        chunk = conn.recv(4096)
        if not chunk:
            if buffer:
                yield buffer.rstrip('\r')
            return

        buffer += chunk.decode('utf-8', errors='replace')
        while '\n' in buffer:
            line, buffer = buffer.split('\n', 1)
            yield line.rstrip('\r')


def validate_nickname(name):
    """Validate nickname format and return an error message or None."""
    if not name:
        return "Error: Nickname cannot be empty."
    if name.startswith('/'):
        return "Error: Nickname cannot start with '/'."
    if any(ch.isspace() for ch in name):
        return "Error: Nickname cannot contain spaces."
    if len(name) > 32:
        return "Error: Nickname must be 32 characters or fewer."
    return None


def register_nickname(conn, lines):
    """Handle the initial nickname prompt and uniqueness check for a new client."""
    if not send_line(conn, "Enter your nickname:"):
        return None

    for raw_line in lines:
        candidate = raw_line.strip()
        if candidate.lower() == '/quit':
            send_line(conn, "[Server] Goodbye!")
            return None

        if candidate.lower().startswith('/nick '):
            candidate = candidate.split(None, 1)[1].strip()

        format_err = validate_nickname(candidate)
        if format_err:
            if not send_line(conn, f"{format_err} Enter your nickname:"):
                return None
            continue

        with lock:
            taken = any(existing.lower() == candidate.lower() for existing in clients.values())
            if not taken:
                clients[conn] = candidate

        if taken:
            if not send_line(
                conn,
                f"Error: Nickname '{candidate}' is already in use. Enter another nickname:",
            ):
                return None
            continue

        return candidate

    return None


def handle_client(conn, addr):
    """Run in a dedicated worker thread for each connected client."""
    nick = None
    try:
        lines = recv_lines(conn)
        nick = register_nickname(conn, lines)
        if not nick:
            return

        send_line(
            conn,
            f"[Server] Welcome {nick}! Commands: /nick <name>, /msg <name> <text>, /quit",
        )
        broadcast(f"[Server] * {nick} has joined the chat.")
        print(f"[+] {nick} connected from {addr[0]}:{addr[1]}")

        for raw_line in lines:
            text = raw_line.strip()
            if not text:
                continue

            lowered = text.lower()

            if lowered == '/quit':
                send_line(conn, "[Server] Goodbye!")
                break

            if lowered == '/nick' or lowered.startswith('/nick '):
                parts = text.split(None, 1)
                new_nick = parts[1].strip() if len(parts) == 2 else ""
                format_err = validate_nickname(new_nick)
                if format_err:
                    send_line(conn, "Error: Usage: /nick <name> (1-32 chars, single word, no spaces).")
                    continue

                error_msg = None
                old_nick = nick
                with lock:
                    old_nick = clients.get(conn, nick)
                    if new_nick == old_nick:
                        error_msg = f"Error: You are already known as '{new_nick}'."
                    elif any(
                        sock is not conn and existing.lower() == new_nick.lower()
                        for sock, existing in clients.items()
                    ):
                        error_msg = f"Error: Nickname '{new_nick}' is already in use."
                    else:
                        clients[conn] = new_nick
                        nick = new_nick

                if error_msg:
                    send_line(conn, error_msg)
                else:
                    broadcast(f"[Server] * {old_nick} is now known as {new_nick}.")

            elif lowered == '/msg' or lowered.startswith('/msg '):
                parts = text.split(None, 2)
                if len(parts) < 3 or not parts[1] or not parts[2]:
                    send_line(conn, "Error: Usage: /msg <name> <text>")
                    continue

                target_query, msg_text = parts[1], parts[2]
                target_sock = None
                matched_nick = None
                with lock:
                    for sock, existing in clients.items():
                        if existing.lower() == target_query.lower():
                            target_sock = sock
                            matched_nick = existing
                            break

                if target_sock is None:
                    send_line(conn, f"Error: User '{target_query}' not found.")
                elif target_sock is conn:
                    send_line(conn, "Error: Cannot send a private message to yourself.")
                elif send_line(target_sock, f"[PM from {nick}] {msg_text}"):
                    send_line(conn, f"[PM to {matched_nick}] {msg_text}")
                else:
                    send_line(conn, f"Error: Could not deliver message to '{matched_nick}'.")

            else:
                broadcast(f"[{nick}] {text}")

    except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
        pass
    finally:
        with lock:
            removed_nick = clients.pop(conn, None)

        try:
            conn.close()
        except OSError:
            pass

        if removed_nick is not None:
            broadcast(f"[Server] * {removed_nick} has left the chat.")
            print(f"[-] {removed_nick} disconnected.")


def start_server(host=HOST, port=PORT):
    """Start the multi-threaded TCP chat server."""
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((host, port))
    server_socket.listen(32)
    server_socket.settimeout(1.0)

    lan_ip = get_lan_ip()
    print(f"[*] Server listening on {host}:{port}")
    print(f"[*] Connect local clients via 127.0.0.1:{port} or LAN clients via {lan_ip}:{port}")

    try:
        while True:
            try:
                conn, addr = server_socket.accept()
            except socket.timeout:
                continue

            thread = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
            thread.start()
    except KeyboardInterrupt:
        print("\n[*] Shutting down server...")
    finally:
        with lock:
            active_sockets = list(clients.keys())
            clients.clear()

        for sock in active_sockets:
            try:
                sock.close()
            except OSError:
                pass

        try:
            server_socket.close()
        except OSError:
            pass


def parse_args():
    parser = argparse.ArgumentParser(description="Multi-Client TCP Chat Server")
    parser.add_argument("--host", default=HOST, help=f"Bind address (default: {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"TCP port (default: {PORT})")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    start_server(host=args.host, port=args.port)
