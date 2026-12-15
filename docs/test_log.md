# Week 13 Test Log & Latency Measurements

**Project:** Multi-Client TCP Chat Server (Project 7)  
**Environment:** Windows 11, Python 3.14.7 (`.venv`), localhost TCP (`127.0.0.1:5556`)  
**Benchmark Command:**

```bash
.\.venv\Scripts\python.exe tests/benchmark.py --auto-server --port 5556 --clients 8 --messages 20
```

---

## 1. Server & Threading Architecture

```mermaid
flowchart LR
    C1["Client 1 (GUI / CLI)"] <-->|"TCP :5555"| T1["Worker Thread 1: handle_client()"]
    C2["Client 2 (GUI / CLI)"] <-->|"TCP :5555"| T2["Worker Thread 2: handle_client()"]
    CN["Client N (Lab PC)"] <-->|"TCP :5555"| TN["Worker Thread N: handle_client()"]

    MAIN["Main Thread: accept() Loop"] -->|"spawns daemon thread"| T1
    MAIN -->|"spawns daemon thread"| T2
    MAIN -->|"spawns daemon thread"| TN

    T1 <-->|"acquire/release"| LOCK["threading.Lock()"]
    T2 <-->|"acquire/release"| LOCK
    TN <-->|"acquire/release"| LOCK

    LOCK -->|"protects"| MAP["clients Dict: {socket: nickname}"]
    T1 -->|"snapshot + broadcast outside lock"| C2
    T1 -->|"snapshot + /msg route outside lock"| CN
```

---

## 2. Command & Fault-Tolerance Test Results

| Test Case / Command | Action Tested | Observed Output / Behavior | Result |
| :--- | :--- | :--- | :--- |
| Concurrent Connect | 8 clients (`user1`..`user8`) connect and register simultaneously | All 8 clients received `[Server] Welcome <nick>!` concurrently | `PASS` |
| Duplicate Nickname on Login | New client submits `user1` while `user1` is active, then retries `retry_user` | Returned `Error: Nickname 'user1' is already in use. Enter another nickname:`; no false `has left` broadcast; retry succeeded | `PASS` |
| Public Broadcast (`<text>`) | `user1` sends `broadcast_smoke_hello_everyone` | Delivered `[user1] broadcast_smoke_hello_everyone` to all 8 connected clients | `PASS` |
| `/nick <name>` (Duplicate + Valid) | `user2` tries `/nick user1`, then `/nick user2_renamed`, then reverts `/nick user2` | Duplicate refused with `Error: Nickname 'user1' is already in use.`; valid rename broadcast cleanly without deadlock | `PASS` |
| `/msg <name> <text>` | `user1` sends `/msg user2 private_payload_42` and `/msg ghost_user_999 hi` | `user2` got `[PM from user1]`, `user1` got `[PM to user2]`, `user3` received nothing; missing user returned `Error: User 'ghost_user_999' not found.` | `PASS` |
| `/quit` | `user8` sends `/quit` | `user8` received `[Server] Goodbye!`, socket closed, others received `[Server] * user8 has left the chat.` | `PASS` |
| Sudden Client Crash | `user7` socket closed abruptly without `/quit`, followed by `user1` broadcast | Server broadcast `[Server] * user7 has left the chat.` and delivered subsequent `user1` message to `user2` | `PASS` |
| CLI Client Smoke Test | `client/client_cli.py --host 127.0.0.1 --port 5557` piped login, text, `/quit` | Connected, printed welcome + broadcast, printed `[Server] Goodbye!`, exited with code `0` | `PASS` |

---

## 3. Message Delivery Latency (8 Concurrent Clients)

| Metric | Sample Count | Min (ms) | Avg (ms) | Median (ms) | p95 (ms) | Max (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Broadcast per-receiver (20 msgs × 8 clients) | 160 | 0.093 | 0.277 | 0.264 | 0.461 | 1.008 |
| Broadcast full fan-out (all 8 receivers per msg) | 20 | 0.359 | 0.453 | 0.421 | 0.682 | 1.008 |
| Private `/msg` delivery (20 rounds) | 20 | 0.088 | 0.098 | 0.096 | 0.111 | 0.112 |
