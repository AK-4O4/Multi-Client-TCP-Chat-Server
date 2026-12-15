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
```bash
python server/server.py
```
Optional flags: `--host 0.0.0.0 --port 5555`. At startup, the server prints both `127.0.0.1` and the machine's LAN IPv4 address for lab PC demos.

#### **2. Start the Client(s)**
*   **GUI Client (CustomTkinter):**
    ```bash
    python client/client_gui.py
    ```
*   **CLI Client:**
    ```bash
    python client/client_cli.py
    ```

#### **3. Connecting Across Multiple Lab PCs (Distributed Setup)**
1. Start `python server/server.py` on the Server PC and note the LAN IPv4 address printed at startup (or run `ipconfig`, e.g. `192.168.1.15`).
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
│   ├── client_cli.py       # Dual-thread command-line client
│   └── client_gui.py       # Thread-safe CustomTkinter GUI client
│
├── server/
│   └── server.py           # Multi-threaded TCP chat server
│
├── tests/
│   └── benchmark.py        # 8-client functional test suite & latency benchmark
│
├── docs/
│   ├── commands.md         # Week 10 command specification
│   └── test_log.md         # Week 13 architecture diagram, test log & latency table
│
├── .gitignore
├── requirements.txt        # Python dependencies
└── README.md               # Project documentation
```
