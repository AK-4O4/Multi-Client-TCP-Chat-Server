# Multi-Client TCP Chat Server

**Course:** Parallel and Distributed Computing  
**Project Target:** TCP sockets, client–server with one thread per client.  
**Data Task:** Receives, routes, and broadcasts message data among many clients on different lab PCs.

## 📌 Project Overview
This project is a concurrent chat application built from scratch using Python's `socket` and `threading` standard libraries. It uses newline-framed TCP messaging to demonstrate parallel I/O, thread coordination, and lock-protected shared state in a distributed lab environment.

### Key Features
*   **Concurrent Connections:** Supports multiple clients simultaneously using a Thread-per-Client architecture.
*   **Thread Safety:** Utilizes `threading.Lock()` to protect the shared `{socket: nickname}` dictionary while performing network I/O outside the lock to prevent deadlocks.
*   **Command Routing:**
    *   `/nick <name>`: Change display name (case-insensitive duplicate prevention, no spaces).
    *   `/msg <name> <text>`: Send private messages directly to a specific user.
    *   `/quit`: Gracefully disconnect from the server.
    *   Any standard text is broadcast to all connected users.
*   **Fault Tolerance:** Handles sudden client disconnects (e.g., closing the window or network drop) without crashing the server, cleans up the socket, and notifies remaining users.

---

## 🏗️ Architecture

1.  **Framework (TCP Sockets):** The server uses `socket.socket(socket.AF_INET, socket.SOCK_STREAM)` with newline-delimited UTF-8 framing (`\n`) for reliable message boundaries.
2.  **Data Task (Routing & Broadcasting):** Worker threads parse incoming lines into commands (`/nick`, `/msg`, `/quit`) or public broadcasts using the shared `{socket: nickname}` map.
3.  **Work Split (Thread-per-Client):** The main server thread loops on `accept()` and spawns a dedicated daemon worker thread (`threading.Thread(target=handle_client)`) for each client.
4.  **Coordination (Shared Data & Locks):** All reads/writes to `clients` occur inside `with lock:`. Recipients are snapshotted under the lock and sent outside the lock so slow or disconnected sockets never block or deadlock other threads.

---

## 🖥️ To Run

#### **1. Start the Server**
*   **Server GUI with Live Thread Visualizer (Recommended for Demo):**
    ```bash
    python server/server_gui.py
    # or:
    python server/server.py --gui
    ```
    Shows the `Main Accept Thread`, live `threading.Lock()` pulses on `clients{}`, each spawned `Worker-N` thread (with OS `TID`, user, and current action), and plain-English explanations.
*   **Headless CLI Server:**
    ```bash
    python server/server.py
    ```
Optional flags: `--host 0.0.0.0 --port 5555`. At startup, the server prints both `127.0.0.1` and the machine's LAN IPv4 address for lab PC demos.

#### **2. Start the Client(s)**
*   **GUI Client with 2-Thread Visualizer (CustomTkinter):**
    ```bash
    python client/client_gui.py
    # optional auto-login flag:
    python client/client_gui.py --nick Alice
    ```
    Displays a live collapsible diagram (`Hide Threads` / `Show Threads`) of `Thread 1: Main / UI Thread` (drawing UI & calling `sendall()`) and `Thread 2: Receiver Thread` (listening on `recv()` and handing updates back safely via `root.after(0)`).
*   **CLI Client:**
    ```bash
    python client/client_cli.py
    ```

#### **3. Connecting Across Multiple Lab PCs (Distributed Setup)**
1. Start `python server/server_gui.py` (or `python server/server.py`) on the Server PC and note the LAN IPv4 address shown at startup (or via `ipconfig`, e.g. `192.168.1.15`).
2. Ensure Windows Firewall on the Server PC allows incoming TCP connections on port `5555`.
3. On each Client PC, pass `--host` on the command line (or update `SERVER_IP` in `client/client_gui.py` / `HOST` in `client/client_cli.py`):
    ```bash
    python client/client_gui.py --host 192.168.1.15 --port 5555
    ```

#### **4. Run Automated Multi-Client Tests & Latency Benchmark**
```bash
python tests/benchmark.py --auto-server --port 5556 --clients 8 --messages 20
```
Pass `--host <SERVER_IP> --port 5555` without `--auto-server` to benchmark against an already-running server.

---

## 📂 Directory Structure

```text
PDC_Chat_Server/
│
├── client/
│   ├── client_cli.py       # Dual-thread command-line client (input thread + receiver thread)
│   ├── client_gui.py       # Thread-safe GUI client + live 2-thread visualizer
│   └── client_single.py    # Single-threaded lock-step baseline client (for comparison)
│
├── server/
│   ├── server.py           # Multi-threaded TCP chat server (supports --gui)
│   ├── server_gui.py       # Live server thread & lock visualizer UI
│   └── server_single.py    # Single-threaded serial baseline server (for comparison)
│
├── tests/
│   ├── benchmark.py          # 8-client functional test suite & latency benchmark
│   └── compare_benchmark.py  # Multithreaded vs single-threaded comparison (N = 1..10)
│
├── docs/
│   ├── commands.md             # Week 10 command specification
│   ├── test_log.md             # Week 13 architecture diagram, test log & latency table
│   ├── PARALLELISM_REPORT.md   # How parallelism is achieved + multithreaded vs single comparison
│   ├── presentation_script.md  # Presentation script
│   ├── results/                # results.md / results.json / charts from compare_benchmark.py
│   └── screenshots/            # Output screenshots used in the report
│
├── .gitignore
├── requirements.txt        # Python dependencies
└── README.md               # Project documentation
```

---

## 📘 Parallelism Report

See [docs/PARALLELISM_REPORT.md](docs/PARALLELISM_REPORT.md) for a separate write-up of how parallelism is achieved (accept loop + thread per client, `clients{}` + `threading.Lock`, copy-under-lock broadcast, receiver threads in the clients, the GIL note) with code references, and a measured comparison against a single-threaded server.

---

## 🧪 Dependencies & Testing

**Requirements:** Python 3.8+ (developed on 3.14). The server, CLI client and benchmarks use only the standard library. Only the GUI client / server visualizer need `customtkinter`:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (use: source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
```

Charts in `docs/results/` are drawn by `tests/compare_benchmark.py` only if `matplotlib` is installed (optional); otherwise it prints text tables.

### Manual test with several clients (5-10)
1. `python server/server.py --port 5555`
2. Open 5-10 terminals and run `python client/client_cli.py --port 5555` in each; give each a unique nickname.
3. Type a message in one terminal; it must appear in all others. Try `/msg <nick> text`, `/nick newname`, a duplicate nickname (rejected), and close one terminal abruptly: the server keeps running and others see "has left the chat".

### Automated multi-client test + latency
```bash
# 8 clients x 20 messages against a self-started server; prints pass/fail checks and latency
python tests/benchmark.py --auto-server --port 5556 --clients 8 --messages 20

# Multithreaded vs single-threaded for N = 1, 2, 5, 8, 10 clients (writes docs/results/)
python tests/compare_benchmark.py
```
Latency here is the time from a sender's `sendall()` until each receiver has read the line, measured on localhost. Results are in [docs/test_log.md](docs/test_log.md) (8 clients) and [docs/results/results.md](docs/results/results.md) (N = 1..10; multithreaded broadcast median grows from 0.096 ms at N=1 to 0.218 ms at N=10).

### Seeing the single-threaded baseline fail
```bash
python server/server_single.py --port 5556
python client/client_single.py --port 5556     # client 1: works
python client/client_single.py --port 5556     # client 2: hangs until client 1 quits
```

---

## 🏁 Conclusion

The thread-per-client design lets every client be served concurrently: in the benchmark all 10 of 10 simultaneous clients were welcomed on the multithreaded server, versus 1 of 10 on the serial baseline, and a silent client did not stop others from chatting. Shared state is protected by one `threading.Lock` held only for dictionary operations, and network sends happen outside the lock to avoid blocking and deadlock. Threads are appropriate here because the work is I/O-bound (`recv()`/`sendall()` release the GIL). Limits: one OS thread per client does not scale to very large client counts, broadcast cost is O(N) sequential sends (latency rose from 0.096 ms to 0.218 ms from 1 to 10 clients), and CPU-bound work would need `multiprocessing` or an async design.