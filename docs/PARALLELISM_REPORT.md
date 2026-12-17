# How Parallelism Is Achieved (Project 7: Thread-per-Client Chat Server)

All snippets below are copied from the real code; line numbers refer to the current files.

## 1. Big picture

```mermaid
flowchart LR
    subgraph Server["server/server.py (one process)"]
        A["Main thread: accept() loop"] -->|"threading.Thread per client"| W1["Worker-1: recv() loop"]
        A --> W2["Worker-2: recv() loop"]
        A --> W3["Worker-N: recv() loop"]
        W1 & W2 & W3 <-->|"with lock:"| D[("clients{} socket -> nick")]
    end
    C1["Client 1<br/>UI/input thread + receiver thread"] <-->|TCP| W1
    C2["Client 2"] <-->|TCP| W2
    C3["Client N"] <-->|TCP| W3
```

| Where | Threads | Job of each |
|---|---|---|
| Server | 1 accept thread + 1 `Worker-N` per client | accept only / talk to exactly one client |
| `client_cli.py` | main input thread + receiver thread | `input()`+`sendall()` / blocking `recv()`+print |
| `client_gui.py` | Tk UI thread + `Client-Receiver` thread | draw UI + `sendall()` / blocking `recv()` |

## 2. Server (`server/server.py`)

### 2.1 Accept loop spawns one thread per client (lines 396-421)

```python
    try:
        while True:
            ...
            try:
                conn, addr = server_socket.accept()
            ...
            _worker_seq += 1
            worker_name = f"Worker-{_worker_seq}"
            thread = threading.Thread(
                target=handle_client,
                name=worker_name,
                args=(conn, addr, emit),
                daemon=True,
            )
            thread.start()
```

The main thread does nothing but `accept()`; as soon as a client arrives, it hands the socket to a new thread and returns to `accept()`. A slow client therefore never delays new connections. Each worker runs `handle_client` (line 157), whose inner `for raw_line in lines:` loop (line 203) blocks on `recv()` for that client only.

### 2.2 Shared state + lock (lines 9-11)

```python
# Shared state: maps connected socket objects to active nicknames
clients = {}
lock = threading.Lock()
```

Every read/write of `clients` happens inside `with lock:` (e.g. nickname registration, lines 126-130; `/msg` lookup, line 273; removal, line 329). The lock is held only for dictionary operations, never for network I/O.

### 2.3 `broadcast()`: copy under lock, send outside lock (lines 55-74)

```python
def broadcast(message, exclude_sock=None, emit=None, sender_thread="Server"):
    """Send a message to all registered clients without holding the lock during I/O."""
    with lock:
        recipients = [sock for sock in clients if sock is not exclude_sock]
        client_count = len(clients)
    ...
    for sock in recipients:
        send_line(sock, message)
```

Why: if `sendall()` were done under the lock, one stalled client would freeze every other thread (they would all wait on `lock`). Snapshotting recipients keeps the critical section tiny and avoids a deadlock/convoy. `send_line` (line 45) swallows `OSError`, so a dead recipient cannot crash the sender's thread.

### 2.4 Fault tolerance in the worker (lines 326-336)

```python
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
```

A client that crashes (RST) only kills its own worker thread; `finally` always removes it from `clients`, closes the socket and (lines 347-353) broadcasts "has left the chat". Other workers are unaffected.

## 3. Clients

### 3.1 CLI client (`client/client_cli.py`)

Receiver thread (lines 55-60) and main thread blocked on `input()` (line 65):

```python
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
```

The receiver (lines 10-15) loops on `chunk = client_socket.recv(4096)` and prints. Without the second thread, incoming messages could not be shown while the user is typing, because both `input()` and `recv()` block.

### 3.2 GUI client (`client/client_gui.py`)

Receiver thread started at lines 105-110:

```python
        recv_thread = threading.Thread(
            target=self.receive_messages,
            name="Client-Receiver",
            daemon=True,
        )
        recv_thread.start()
```

Inside the receiver (lines 419-427), Tk widgets are **never** touched directly. Tk is not thread-safe, so the result is handed to the UI thread with `root.after`:

```python
            while not self._closing:
                line = self._recv_line()
                if line is None:
                    break
                try:
                    self.root.after(0, self._on_message_received, line)
```

The UI thread keeps running Tk's mainloop and calls `sock.sendall(...)` on Send (line 448), so the window never freezes while waiting for the network.

## 4. A note on the GIL

CPython's Global Interpreter Lock lets only one thread execute Python bytecode at a time, so threads give **no speed-up for CPU-bound code**. A chat server is **I/O-bound**: nearly all the time is spent blocked in `accept()`, `recv()` and `sendall()`. Those socket calls **release the GIL** while waiting in the OS, so while Worker-1 is blocked on its client, Worker-2 and Worker-3 run (or also wait) independently. The concurrency we need (many clients being served at once, none blocking the others) is therefore real; only pure-Python CPU work (parsing a short line) is serialised, and it takes microseconds.

Honest limit: this design would not scale CPU-heavy work across cores (that needs `multiprocessing`), and one OS thread per client costs memory, so it suits tens or hundreds of clients, not tens of thousands.

---

## 5. Multithreaded vs single-threaded

To show *why* the threads matter, two deliberately serial baselines were added:
[server/server_single.py](../server/server_single.py) (one loop: `accept()` then serve that one client with blocking `recv()` until it leaves, line 121-122) and [client/client_single.py](../client/client_single.py) (lock-step `input()` -> `sendall()` -> `recv()`, lines 54-57 / 17).

| Aspect | Multithreaded (`server.py`, `client_cli.py`) | Single-threaded (`server_single.py`, `client_single.py`) |
|---|---|---|
| Clients served at once | All connected clients, 1 `Worker-N` thread each | Exactly one; others wait in the TCP backlog |
| `accept()` | Dedicated main thread, always free | Only reached after the current client disconnects |
| Client 2 while client 1 is connected | Welcomed in ~1-3 ms | Connects at TCP level but gets **no prompt** until client 1 quits |
| Silent / slow client | Affects only its own thread | Blocks everybody (head-of-line blocking) |
| Shared state | `clients{}` + `threading.Lock` needed | None, so no lock (and no concurrency) |
| Client side | Receiver thread + input thread: incoming messages appear while typing | One thread: cannot show incoming messages while waiting at `input()` |
| Complexity / risk | Races and deadlocks must be avoided (copy-under-lock) | Trivial, but unusable for chat |

### 5.1 Measured results (`tests/compare_benchmark.py`, localhost, 3 s per-client timeout)

Full tables: [docs/results/results.md](results/results.md). Headline numbers copied from that file:

| Simultaneous clients N | Multithreaded welcomed | Single-threaded welcomed |
|---|---|---|
| 1 | 1/1 | 1/1 |
| 2 | 2/2 | 1/2 (1 timed out) |
| 5 | 5/5 | 1/5 (4 timed out) |
| 8 | 8/8 | 1/8 (7 timed out) |
| 10 | 10/10 | 1/10 (9 timed out) |

| Broadcast latency (median / p95 / max, ms) | N=1 | N=5 | N=10 |
|---|---|---|---|
| Multithreaded | 0.096 / 0.150 / 0.231 | 0.130 / 0.217 / 0.365 | 0.218 / 0.404 / 0.522 |
| Single-threaded | 0.077 / 0.117 / 0.193 | N/A (clients could not connect) | N/A |

Stalled-client test: with one silent client connected, a second client could chat on the multithreaded server (24.08 ms) but **timed out** on the single-threaded one.

Reading the numbers honestly: with a single client the serial server is slightly faster (no thread/lock overhead: 0.077 vs 0.096 ms median). The win of threads is not raw speed but **availability**: 10/10 vs 1/10 clients served. Multithreaded latency grows with N (0.096 -> 0.218 ms) because a broadcast does N sequential `sendall()` calls.

![Connect success](results/connect_success.png)
![Broadcast latency](results/broadcast_latency.png)

### 5.2 Screenshots

> **How these were made (honest note):** automated capture of real terminal windows was not reliable on this machine (Windows Terminal windows came out blank and also captured unrelated desktop content). Instead, `server.py`, `server_single.py` and the clients were launched as **real processes** with piped input, their **real stdout was captured** and rendered into PNGs with PIL. Nothing is mocked; the text is the programs' actual output. Yellow lines are the text that was typed (echoed by the renderer because stdin was piped). The lone `>` is the client's own prompt.

**Multithreaded server, three clients chatting simultaneously** (broadcasts and `/msg` private messages reach everyone while all three stay connected):

![Multithreaded, 3 clients](screenshots/multithreaded_server_3_clients.png)

**Single-threaded server, client 2 hangs while client 1 is connected**: Alice is served; Bob's client prints "waiting for server reply..." and never receives the nickname prompt. The server log shows `serving client 1 ... others are WAITING`:

![Single-threaded, client 2 hangs](screenshots/single_threaded_client2_hangs.png)

The live thread visualizers (`server/server_gui.py`, Worker-N threads, and the GUI client's 2-thread diagram) are Tk windows and were not screenshotted here; run them as described in the README to see them.

## 6. Conclusion

Thread-per-client gives each connection an independent blocking `recv()` loop, so a slow or dead client cannot stall the others, while a small `threading.Lock` around `clients{}` (held only for dict operations) keeps the shared state consistent. Because the workload is I/O-bound, the GIL is not a bottleneck. The measurements back this up: 10/10 clients served versus 1/10 for the serial baseline.
