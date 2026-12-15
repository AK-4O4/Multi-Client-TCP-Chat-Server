import argparse
import socket
import threading
import time

HOST = '0.0.0.0'
PORT = 5555

# Shared state: maps connected socket objects to active nicknames
clients = {}
lock = threading.Lock()
_worker_seq = 0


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


def _make_emitter(event_callback):
    """Wrap an optional UI event callback so callback errors never break networking."""
    def emit(event_type, **payload):
        if event_callback is None:
            return
        event = {
            "type": event_type,
            "time": time.strftime("%H:%M:%S"),
            **payload,
        }
        try:
            event_callback(event)
        except Exception:
            pass

    return emit


def send_line(sock, text):
    """Send a single newline-delimited UTF-8 line over a socket."""
    payload = text if text.endswith('\n') else f"{text}\n"
    try:
        sock.sendall(payload.encode('utf-8'))
        return True
    except OSError:
        return False


def broadcast(message, exclude_sock=None, emit=None, sender_thread="Server"):
    """Send a message to all registered clients without holding the lock during I/O."""
    with lock:
        recipients = [sock for sock in clients if sock is not exclude_sock]
        client_count = len(clients)

    if emit is not None:
        emit(
            "lock_pulse",
            thread_name=sender_thread,
            action="copy recipients for broadcast",
            client_count=client_count,
            summary=(
                f"{sender_thread} locked clients{{}} ({client_count} users) to copy sockets, "
                "then unlocked before sending."
            ),
        )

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


def register_nickname(conn, lines, emit=None, thread_name="Worker"):
    """Handle the initial nickname prompt and uniqueness check for a new client."""
    if not send_line(conn, "Enter your nickname:"):
        return None, 0

    for raw_line in lines:
        candidate = raw_line.strip()
        if candidate.lower() == '/quit':
            send_line(conn, "[Server] Goodbye!")
            return None, 0

        if candidate.lower().startswith('/nick '):
            candidate = candidate.split(None, 1)[1].strip()

        format_err = validate_nickname(candidate)
        if format_err:
            if not send_line(conn, f"{format_err} Enter your nickname:"):
                return None, 0
            continue

        with lock:
            taken = any(existing.lower() == candidate.lower() for existing in clients.values())
            if not taken:
                clients[conn] = candidate
            client_count = len(clients)

        if emit is not None:
            emit(
                "lock_pulse",
                thread_name=thread_name,
                action=f"check & register '{candidate}'",
                client_count=client_count,
                summary=(
                    f"{thread_name} locked clients{{}} to verify '{candidate}' is unique "
                    f"({client_count} active)."
                ),
            )

        if taken:
            if not send_line(
                conn,
                f"Error: Nickname '{candidate}' is already in use. Enter another nickname:",
            ):
                return None, 0
            continue

        return candidate, client_count

    return None, 0


def handle_client(conn, addr, emit=None):
    """Run in a dedicated worker thread for each connected client."""
    thread_name = threading.current_thread().name
    tid = threading.get_ident()
    peer = f"{addr[0]}:{addr[1]}"
    nick = None

    if emit is not None:
        emit(
            "thread_created",
            thread_name=thread_name,
            tid=tid,
            addr=peer,
            summary=(
                f"{thread_name} (TID {tid}) created for {peer}. "
                "Handles this client independently while Main Thread goes back to accept()."
            ),
        )

    try:
        lines = recv_lines(conn)
        nick, client_count = register_nickname(conn, lines, emit=emit, thread_name=thread_name)
        if not nick:
            return

        if emit is not None:
            emit(
                "client_registered",
                thread_name=thread_name,
                tid=tid,
                nick=nick,
                addr=peer,
                client_count=client_count,
                summary=(
                    f"{thread_name} registered '{nick}' ({peer}). "
                    "Now listening on recv() for incoming messages."
                ),
            )

        send_line(
            conn,
            f"[Server] Welcome {nick}! Commands: /nick <name>, /msg <name> <text>, /quit",
        )
        broadcast(f"[Server] * {nick} has joined the chat.", emit=emit, sender_thread=thread_name)
        print(f"[+] {nick} connected from {peer}")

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
                    client_count = len(clients)

                if emit is not None:
                    emit(
                        "lock_pulse",
                        thread_name=thread_name,
                        action=f"rename '{old_nick}' -> '{new_nick}'",
                        client_count=client_count,
                        summary=f"{thread_name} locked clients{{}} to update nickname safely, then unlocked.",
                    )

                if error_msg:
                    send_line(conn, error_msg)
                else:
                    if emit is not None:
                        emit(
                            "client_renamed",
                            thread_name=thread_name,
                            old_nick=old_nick,
                            new_nick=new_nick,
                            summary=f"{thread_name} changed '{old_nick}' -> '{new_nick}' and broadcast update.",
                        )
                    broadcast(
                        f"[Server] * {old_nick} is now known as {new_nick}.",
                        emit=emit,
                        sender_thread=thread_name,
                    )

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
                    client_count = len(clients)

                if emit is not None:
                    emit(
                        "lock_pulse",
                        thread_name=thread_name,
                        action=f"lookup /msg target '{target_query}'",
                        client_count=client_count,
                        summary=f"{thread_name} locked clients{{}} briefly to find socket for '{target_query}'.",
                    )

                if target_sock is None:
                    send_line(conn, f"Error: User '{target_query}' not found.")
                elif target_sock is conn:
                    send_line(conn, "Error: Cannot send a private message to yourself.")
                elif send_line(target_sock, f"[PM from {nick}] {msg_text}"):
                    send_line(conn, f"[PM to {matched_nick}] {msg_text}")
                    if emit is not None:
                        preview = msg_text if len(msg_text) <= 40 else f"{msg_text[:37]}..."
                        emit(
                            "message_routed",
                            thread_name=thread_name,
                            kind="pm",
                            sender=nick,
                            target=matched_nick,
                            preview=preview,
                            summary=f"{thread_name} sent private /msg from {nick} -> {matched_nick}: \"{preview}\"",
                        )
                else:
                    send_line(conn, f"Error: Could not deliver message to '{matched_nick}'.")

            else:
                with lock:
                    client_count = len(clients)
                broadcast(f"[{nick}] {text}", emit=emit, sender_thread=thread_name)
                if emit is not None:
                    preview = text if len(text) <= 40 else f"{text[:37]}..."
                    emit(
                        "message_routed",
                        thread_name=thread_name,
                        kind="broadcast",
                        sender=nick,
                        target=f"ALL ({client_count})",
                        preview=preview,
                        summary=f"{thread_name} broadcast from {nick} to all ({client_count}): \"{preview}\"",
                    )

    except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError):
        pass
    finally:
        with lock:
            removed_nick = clients.pop(conn, None)
            client_count = len(clients)

        try:
            conn.close()
        except OSError:
            pass

        if emit is not None:
            emit(
                "lock_pulse",
                thread_name=thread_name,
                action="remove disconnected client",
                client_count=client_count,
                summary=f"{thread_name} locked clients{{}} to remove disconnected client ({client_count} left).",
            )

        if removed_nick is not None:
            broadcast(
                f"[Server] * {removed_nick} has left the chat.",
                emit=emit,
                sender_thread=thread_name,
            )
            print(f"[-] {removed_nick} disconnected.")

        if emit is not None:
            emit(
                "thread_ended",
                thread_name=thread_name,
                tid=tid,
                nick=removed_nick,
                client_count=client_count,
                summary=f"{thread_name} (TID {tid}) finished for {removed_nick or peer} and exited.",
            )


def start_server(host=HOST, port=PORT, event_callback=None, stop_event=None):
    """Start the multi-threaded TCP chat server."""
    global _worker_seq

    with lock:
        clients.clear()
        _worker_seq = 0

    emit = _make_emitter(event_callback)
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((host, port))
    server_socket.listen(32)
    server_socket.settimeout(1.0)

    lan_ip = get_lan_ip()
    main_tid = threading.get_ident()
    print(f"[*] Server listening on {host}:{port}")
    print(f"[*] Connect local clients via 127.0.0.1:{port} or LAN clients via {lan_ip}:{port}")
    emit(
        "server_started",
        host=host,
        port=port,
        lan_ip=lan_ip,
        thread_name="Main Accept Thread",
        tid=main_tid,
        summary=f"Main Accept Thread (TID {main_tid}) listening on {host}:{port} (LAN {lan_ip}).",
    )

    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                break
            try:
                conn, addr = server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            if stop_event is not None and stop_event.is_set():
                try:
                    conn.close()
                except OSError:
                    pass
                break

            _worker_seq += 1
            worker_name = f"Worker-{_worker_seq}"
            thread = threading.Thread(
                target=handle_client,
                name=worker_name,
                args=(conn, addr, emit),
                daemon=True,
            )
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

        emit(
            "server_stopped",
            thread_name="Main Accept Thread",
            summary="Server stopped and closed all client sockets.",
        )


def parse_args():
    parser = argparse.ArgumentParser(description="Multi-Client TCP Chat Server")
    parser.add_argument("--host", default=HOST, help=f"Bind address (default: {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"TCP port (default: {PORT})")
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the live Server Thread Visualizer UI",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.gui:
        try:
            from server import server_gui
        except ImportError:
            import server_gui
        server_gui.run_server_gui(host=args.host, port=args.port)
    else:
        start_server(host=args.host, port=args.port)
