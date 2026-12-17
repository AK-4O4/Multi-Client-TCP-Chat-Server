# Presentation Script & Live Demo Runbook

**Project:** Multi-Client TCP Chat Server (Project 7)  
**Course:** Parallel and Distributed Computing (CLO 5 — TCP Sockets & Thread-per-Client Concurrency)  
**Slide Deck:** `PDC_PROJECT.pptx` (8 Slides)  
**Target Duration:** ~7 minutes (6–8 minutes total across 4 speakers + live LAN demo)

---

## Speaker Allocation & Pacing

| Speaker | Roll ID | Slides | Target Time | Core Focus |
| :--- | :---: | :---: | :---: | :--- |
| **Muhammad Abdullah** | `235133` | Slides 1–2 | ~1 min 15 sec | Project intro, serial bottleneck, blocking I/O problem |
| **Sarmad Irfan** | `235124` | Slides 3–4 | ~1 min 45 sec | LAN architecture, Thread-per-Client + Dual-Thread GUI, work split & GIL release |
| **Zohaib Hassan** | `235163` | Slides 5–6 | ~1 min 50 sec | Lock Snapshot Pattern (`sendall()` outside lock), real commands, 8-client latency stats & fault tolerance |
| **Muhammad Awais** | `235167` | Slides 7–8 | ~2 min 15 sec | 4-step live LAN demo with Thread Visualizers + conclusion & Q&A handoff |

---

## Speaker 1: Muhammad Abdullah (`235133`) — Slides 1–2

### Slide 1 — Multi-Client TCP Chat Server (Title)

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Title:** `MULTI-CLIENT TCP CHAT SERVER`
- **Subtitle:** `PARALLEL & DISTRIBUTED COMPUTING • PROJECT 7 (CLO 5)` — *Python TCP Sockets | Thread-per-Client Server | Dual-Thread GUI & CLI Clients*
- **Team Members:** `MUHAMMAD ABDULLAH -> 235133`, `SARMAD IRFAN -> 235124`, `ZOHAIB HASSAN -> 235163`, `MUHAMMAD AWAIS -> 235167`

**Spoken Script (~20 sec):**
> "Assalam-o-Alaikum and good morning everyone. We are presenting Project 7 for Parallel and Distributed Computing: a **Multi-Client TCP Chat Server**, built from scratch in Python using TCP sockets and concurrency. My name is **Muhammad Abdullah**, and I'm joined by **Sarmad Irfan**, **Zohaib Hassan**, and **Muhammad Awais**. Let's start with the core concurrency problem this project solves."

---

### Slide 2 — The Problem

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Heading:** `THE PROBLEM`
- **The Serial Bottleneck:** A standard single-threaded TCP server relies on blocking I/O (`accept()`, `recv()`), forcing every client into sequential turns.
- **Blocking I/O:** If Client A connects and stays idle typing, the server stalls on `recv()`. Client B cannot connect and no messages can be routed.
- **Concurrent Solution:** Decouple connection acceptance from per-client socket I/O using a Thread-per-Client server and Dual-Thread clients so one user never freezes the room.

**Presenter Cue:** Point to each of the three bullets in sequence as you contrast single-threaded blocking vs. concurrent threads.

**Spoken Script (~55 sec):**
> "In a naive, single-threaded TCP server, everything runs sequentially on one thread. Calls like `accept()`—waiting for a new client—and `recv()`—waiting for incoming bytes—are **blocking I/O** operations.
>
> That creates an immediate **serial bottleneck**. Suppose Client A connects and pauses while typing a message. Because the single thread is blocked inside `recv()` waiting on Client A, Client B cannot even connect, and nobody else's messages can be routed until Client A sends something.
>
> Even on the client side, running `recv()` on the GUI thread freezes the entire window while waiting for data. Our **concurrent solution** decouples accepting connections from per-client I/O: the server uses a **Thread-per-Client** model, and each client uses a **Dual-Thread** design so no single user can ever stall the chat room.
>
> I'll now hand over to **Sarmad** to walk through our architecture and how the work is split across threads."

---

## Speaker 2: Sarmad Irfan (`235124`) — Slides 3–4

### Slide 3 — Architecture & Design

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Heading:** `ARCHITECTURE & DESIGN`
- **Distributed LAN Setup (Port 5555):** Server binds `0.0.0.0:5555` (`get_lan_ip()`); lab PCs connect via `--host <LAN_IP>`.
- **Server Thread Model:** 1 Main Accept Thread (`accept()` loop) + N daemon `Worker-N` threads (`handle_client()`, 1 per client).
- **Dual-Thread Client (`client_gui.py`):** Main / UI Thread (`UI + sendall()`) + Receiver daemon Thread (`recv()`) using `root.after(0)` safe UI handoff.
- **TCP Framing & Live Visualizers:** Newline-delimited UTF-8 (`\n`) message framing + real-time CustomTkinter Thread Visualizer GUIs (`server_gui.py`, `client_gui.py`).
- **Right Architecture Diagram:** `Client 1 (GUI / CLI)` ↔ `TCP :5555 (\n framed)` ↔ `Server PC (0.0.0.0:5555)` (`Main Accept Thread` → spawns `Worker-1`, `Worker-2` → `threading.Lock()` → `Shared Dictionary clients = {socket: nickname}`) ↔ `Client 2 (Lab PC)`.

**Presenter Cue:** Gesture to the right-side diagram (`Server PC` box in the middle, `Client 1` and `Client 2` dual-thread boxes on the sides, and the dashed `root.after(0) safe UI handoff` arrow).

**Spoken Script (~55 sec):**
> "Thank you, Abdullah. Here is our overall distributed architecture. On the network side, the server binds to `0.0.0.0` on TCP port `5555`, automatically detects its LAN IPv4 address using `get_lan_ip()`, and accepts connections from multiple lab PCs via `--host <LAN_IP>`.
>
> Inside the server, we run **1 Main Accept Thread** dedicated strictly to `accept()`. Whenever a client connects, it spawns a daemon **`Worker-N`** thread running `handle_client()` and immediately returns to listening.
>
> Each GUI client—and our CLI client as well—is also **dual-threaded**. In `client_gui.py`, **Thread 1** is the Main UI thread that draws CustomTkinter widgets and calls `sendall()`. **Thread 2** is a daemon Receiver thread blocked on `recv()`. Because Tkinter is not thread-safe, Thread 2 never updates widgets directly; instead it schedules updates safely back onto Thread 1 using **`root.after(0)`**.
>
> Finally, because TCP is a raw byte stream, we frame every UTF-8 message with a newline `\n` in `send_line()` and `recv_lines()`, and we built live Server and Client Thread Visualizer GUIs so you can watch these threads execute in real time."

---

### Slide 4 — How the Work is Split

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Heading:** `HOW THE WORK IS SPLIT`
- **Framework:** Python standard-library `threading` module (`daemon=True` worker & receiver threads) with `socket.AF_INET` TCP streams.
- **Server Socket-Level Work Division:**
  - Main Accept Thread accepts connections and spawns `Worker-1, Worker-2, ..., Worker-N` running `handle_client()`.
  - The OS kernel schedules each worker independently on its own client socket's newline-delimited (`\n`) byte stream.
- **Client-Side 2-Thread Split (GUI & CLI):** Main / UI Thread handles rendering, user input, and `sendall()`, while background Receiver Thread blocks on `recv()` and dispatches UI updates via `root.after(0)`.
- **The Python GIL & I/O Parallelism:** While the GIL serializes CPU bytecode, blocking socket I/O (`accept()`, `recv()`, `sendall()`) releases the GIL in C — delivering true concurrent network I/O.

**Presenter Cue:** Emphasize the last bullet about the Python GIL—graders almost always ask about this in Python threading projects.

**Spoken Script (~50 sec):**
> "To break down the work division: we rely on Python's standard `threading` module with `daemon=True` threads over `AF_INET` TCP sockets—keeping external runtime dependencies minimal (`customtkinter` only for the GUIs).
>
> On the server, the Main Accept Thread delegates every connected socket to an isolated worker (`Worker-1`, `Worker-2`, up to `Worker-N`). The OS kernel schedules each worker independently against its own socket's `\n`-buffered stream. On the client, sending stays responsive on the Main UI thread while receiving blocks cleanly in the background `Client-Receiver` thread.
>
> Now, a key systems question in Python is the **Global Interpreter Lock (GIL)**. While the GIL serializes CPU-bound Python bytecode, a chat server is overwhelmingly **I/O-bound**. Python's C socket layer automatically **releases the GIL** during blocking calls like `accept()`, `recv()`, and `sendall()`, giving us true OS-level I/O concurrency across all clients.
>
> Next, **Zohaib** will explain how these worker threads safely share state without deadlocks, along with our verified benchmark results."

---

## Speaker 3: Zohaib Hassan (`235163`) — Slides 5–6

### Slide 5 — Coordination & Shared Data

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Heading:** `COORDINATION & SHARED DATA`
- **The Shared Resource:** `clients = {socket: nickname}` (active connection registry)
- **The Race Condition:** If one worker thread iterates `clients{}` while another registers, renames (`/nick`), or pops a closed socket, dictionary mutation crashes or corrupts state.
- **The Lock Snapshot Pattern (`threading.Lock()`):**
  - Hold `with lock:` only for fast in-memory dictionary reads/writes (login check, `/nick`, `/msg` target lookup, `clients.pop(conn, None)`) and copying recipient sockets.
  - Unlock BEFORE calling `sendall()`: releasing the lock before network I/O prevents deadlocks and stops slow or stalled sockets from blocking other threads.
- **Bottom Code Callout (`LOCK SNAPSHOT PATTERN — server/server.py broadcast()`):**
  ```python
  with lock:   recipients = [s for s in clients if s is not exclude_sock]  # 1. Snapshot & unlock
  for sock in recipients: send_line(sock, message)                         # 2. sendall() outside lock
  ```

**Presenter Cue:** Point directly to the two-line code callout at the bottom of Slide 5 when explaining step 1 (snapshot under lock) and step 2 (`sendall()` outside lock).

**Spoken Script (~55 sec):**
> "Thank you, Sarmad. When `N` worker threads run concurrently, they share one critical data structure in `server/server.py`: the dictionary `clients = {socket: nickname}`.
>
> Without synchronization, if one worker iterates over `clients` during a broadcast while another worker adds a new user, runs `/nick`, or pops a disconnected socket, Python raises a dictionary mutation error or leaves inconsistent state.
>
> To solve this cleanly, we implemented the **Lock Snapshot Pattern** using `threading.Lock()`. Notice in the code callout at the bottom of the slide: we acquire `with lock:` **only** for microsecond-fast in-memory steps—checking unique nicknames, updating `/nick`, finding a `/msg` target, popping a closed socket, or copying the list of recipient sockets.
>
> Crucially, we **unlock before calling `sendall()`**. If we held the lock during network I/O and one client's TCP buffer stalled, every other thread would block waiting on that lock. Snapshotting first and sending outside the lock eliminates lock contention and prevents deadlocks."

---

### Slide 6 — Results & Error Handling

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Heading:** `RESULTS & ERROR HANDLING`
- **8-Client Verification (7/7 PASS):** `tests/benchmark.py` (8 concurrent clients on localhost `127.0.0.1:5556`, Python 3.14.7) passed 7/7 checks + CLI smoke test + multi-PC LAN demo support (`0.0.0.0:5555`).
- **Commands Routed (`docs/commands.md`):**
  - `<text>` — Plain text broadcasts to all users
  - `/nick <name>` — Rename (1–32 chars, no spaces, unique)
  - `/msg <name> <text>` — Private message + `[PM to]` echo
  - `/quit` — Clean exit & `[Server] * <nick> has left`
- **Fault Tolerance (`try...except...finally`):** Catches `(ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError)`. In `finally:`, runs `clients.pop(conn, None)` under lock, closes socket, and skips `'has left'` if `removed_nick` is `None` (no false leave notices on rejected duplicate logins).
- **Right Table (`LOCALHOST LATENCY (8 CLIENTS, docs/test_log.md)`):**
  - `Broadcast / receiver` (`n=160`): Min `0.093` | Avg `0.277` | Med `0.264` | p95 `0.461` | Max `1.008` ms
  - `Broadcast 8-fanout` (`n=20`): Min `0.359` | Avg `0.453` | Med `0.421` | p95 `0.682` | Max `1.008` ms
  - `Private /msg` (`n=20`): Min `0.088` | Avg `0.098` | Med `0.096` | p95 `0.111` | Max `0.112` ms
- **Right Summary Box (`7/7 AUTOMATED SUITE CHECKS PASSED`):** 1. Concurrent 8-client login, 2. Duplicate login refusal + retry, 3. Public broadcast to 8/8, 4. Lock-safe `/nick`, 5. Private `/msg` privacy + unknown user, 6. Clean `/quit`, 7. Sudden crash recovery.

**Presenter Cue:** Point to the Commands list first (highlighting that plain `<text>` broadcasts directly), then point to the Latency Table averages (`0.277 ms`, `0.453 ms`, `0.098 ms`).

**Spoken Script (~55 sec):**
> "Here are our verified implementation results and error-handling behavior. First, from `docs/commands.md`, the server supports four clean interactions: typing plain `<text>` directly broadcasts to every connected user—no separate broadcast command is needed; `/nick <name>` validates and renames you safely; `/msg <name> <text>` routes a private message with a `[PM to]` echo; and `/quit` exits cleanly.
>
> For **fault tolerance**, every `handle_client()` worker wraps its receive loop in `try...except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError)` so an abrupt client crash never takes down the server. In the `finally:` block, we acquire the lock, call `clients.pop(conn, None)`, close the socket, and only broadcast `'has left'` if `removed_nick` is not `None`—preventing false leave announcements when an unauthenticated duplicate login is rejected.
>
> Finally, we verified the server with our automated **8-client benchmark** (`tests/benchmark.py`) on Python 3.14.7, passing **7 out of 7** functional and crash-recovery checks plus a CLI smoke test. On localhost across 8 concurrent clients, average per-receiver broadcast latency was **0.277 milliseconds**, full 8-client fan-out averaged **0.453 milliseconds**, and private `/msg` routing averaged **0.098 milliseconds** (`p95 = 0.111 ms`).
>
> Now **Awais** will take us through the live multi-PC LAN demonstration and conclude."

---

## Speaker 4: Muhammad Awais (`235167`) — Slides 7–8

### Slide 7 — Live Demo (Operator Runbook + Spoken Walkthrough)

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Heading:** `LIVE DEMO`
- **Subtitle:** `4-Step Multi-PC LAN Walkthrough & Real-Time Thread Visualizer Observation`
- **Card 01 — Launch Server & Lab Clients:** Run `python server/server_gui.py` (binds `0.0.0.0:5555`, shows LAN IP) • Connect `client_gui.py --host <LAN_IP>` across lab PCs • Show Main Accept Thread + spawned `Worker-N` cards (`TID`, IP).
- **Card 02 — Duplicate Nickname Refusal & `/nick`:** Enter an active nickname at login → Error refused, no false `'has left'` • Connect with unique name, then run `/nick <new_name>` in chat • Watch Server lock pulse on `clients{}` + live rename broadcast.
- **Card 03 — Public Broadcast & Private `/msg`:** Type plain `<text>` → broadcast `[nick] <text>` to all users • Run `/msg <name> <text>` → target gets `[PM from]`, sender gets `[PM to]` • Verify 3rd client stays silent & lock unlocks before `sendall()`.
- **Card 04 — `/quit`, Crash Recovery & Visualizers:** Disconnect one client via `/quit` → `'[Server] * <nick> has left'` • Force-close another window → server catches `OSError` & cleans up • Show Client `Main/UI` (`sendall`) + `Receiver` (`recv` → `root.after(0)`).

#### Exact Pre-Demo Setup & Terminal Commands

1. **Server PC (from repo root `c:\Users\shehr\Abdullah\PDC\PDC_Chat_Server`):**
   - Ensure Windows Defender Firewall permits incoming TCP on port `5555` (or run on localhost fallback `127.0.0.1` if lab Wi-Fi isolates peers).
   - Launch the Server GUI Visualizer:
     ```powershell
     .\.venv\Scripts\python.exe server/server_gui.py
     # Equivalent aliases: python server/server_gui.py  OR  python server/server.py --gui
     ```
   - Read the **LAN IP** shown in the top header (`Listening: 0.0.0.0:5555 | LAN IP: <LAN_IP> | Status: Running`).
2. **Client PCs (or separate terminals for local fallback using `--host 127.0.0.1`):**
   - Launch each GUI client (without `--nick` on Client 3 so the Login `CTkInputDialog` is shown for Step 02):
     ```powershell
     .\.venv\Scripts\python.exe client/client_gui.py --host <LAN_IP> --port 5555
     ```
   - *(Optional CLI test client for abrupt terminal close in Step 04, or use a 3rd GUI client killed via Task Manager / `Stop-Process`):*
     ```powershell
     .\.venv\Scripts\python.exe client/client_cli.py --host <LAN_IP> --port 5555
     ```

#### Exact Step-by-Step Operator Cues (Match Cards `01`–`04`)

| Demo Step | Exact Action / Command to Type | Expected Chat / Terminal Output | What to Point At in the Visualizers |
| :--- | :--- | :--- | :--- |
| **Step 01**<br>Launch & Connect | 1. Start `server_gui.py` on Server PC.<br>2. Launch `client_gui.py --host <LAN_IP> --port 5555` on PC 1 → enter **`Alice`**.<br>3. Launch `client_gui.py --host <LAN_IP> --port 5555` on PC 2 → enter **`Bob`**. | Both clients show:<br>`[Server] Welcome Alice! Commands: /nick <name>, /msg <name> <text>, /quit`<br>and `[Server] * Bob has joined the chat.` | **Server Visualizer:**<br>• Header shows `Threads: 1 Main + 2 Workers \| Clients: 2`.<br>• Top blue **`Main Accept Thread`** flashes green **`Spawning Worker!`** on connect, then returns to **`accept() Loop`**.<br>• Bottom cards **`Worker-1`** (`User: Alice`) and **`Worker-2`** (`User: Bob`) show unique OS **`TID`** + peer IP, steady green **`Listening (recv)`**. |
| **Step 02**<br>Duplicate Login & `/nick` | 1. Launch Client 3 (`client_gui.py --host <LAN_IP> --port 5555`).<br>2. In the Login dialog, type **`Alice`** (already active) and press OK.<br>3. In the retry dialog, type **`Charlie`** and press OK.<br>4. In **Bob**'s chat input box, type **`/nick Bobby`** and press Enter. | • Client 3 Login dialog displays:<br>`Error: Nickname 'Alice' is already in use. Enter another nickname:`<br>• `Alice` and `Bob` see **NO** false `'has left'` notice.<br>• After `Charlie` connects, `/nick Bobby` broadcasts:<br>`[Server] * Bob is now known as Bobby.`<br>• Bob's window title updates to `PDC Chat Client — Bobby`. | **Server Visualizer:**<br>• Middle amber node **`threading.Lock() + clients{} Dict`** flashes **`LOCKED (Updating)`** (`check & register 'Alice'`, then `rename 'Bob' -> 'Bobby'`) and snaps back to **`Unlocked (Safe)`**.<br>• **`Worker-2`** flashes amber **`Renamed`** before returning to **`Listening (recv)`**. |
| **Step 03**<br>Broadcast & `/msg` | 1. In **Alice**'s chat box, type plain text:<br>**`Hello everyone from the live demo!`**<br>2. In **Alice**'s chat box, type:<br>**`/msg Bobby Hey Bobby, secret check`** | • **All 3 clients** (`Alice`, `Bobby`, `Charlie`) display:<br>`[Alice] Hello everyone from the live demo!`<br>• **Bobby** displays:<br>`[PM from Alice] Hey Bobby, secret check`<br>• **Alice** displays:<br>`[PM to Bobby] Hey Bobby, secret check`<br>• **Charlie** receives **nothing** for the PM. | **Server Visualizer:**<br>• **`Worker-1`** flashes blue **`Broadcasting`** (`Sent to ALL (3)`), then pink **`Private /msg`** (`PM -> Bobby`).<br>• Lock node flashes briefly for recipient snapshot / lookup, then shows **`Unlocked (Safe)`** while messages deliver.<br>• Header **`Messages`** counter increments (`+1` per routed chat/PM). |
| **Step 04**<br>`/quit`, Crash & Client Threads | 1. Point to **Alice**'s right panel (**`Live Client Threads (2 Threads)`**). Have **Bobby** send a quick message (`Hi Alice`) while watching Alice.<br>2. In **Charlie**'s chat box, type **`/quit`** and press Enter.<br>3. **Abrupt crash:** Force-kill **Bobby**'s process without `/quit` (close its terminal window / Task Manager End Task / `Stop-Process`, *note: clicking GUI `X` calls `on_close()` which sends `/quit`*).<br>4. In **Alice**'s chat box, type **`Still alive!`** to prove the room stays responsive. | • `Charlie` exits cleanly; `Alice` & `Bobby` see:<br>`[Server] * Charlie has left the chat.`<br>• After `Bobby` is killed abruptly, server catches `OSError` and broadcasts to `Alice`:<br>`[Server] * Bobby has left the chat.`<br>• `Alice` sees `[Alice] Still alive!` with zero server crash or UI freeze. | **Client Visualizer (`Alice`):**<br>• **`Thread 1: Main / UI Thread`** (`TID`) flashes blue **`Sending over TCP!`** + **`sendall()`** arrow when sending.<br>• **`Thread 2: Receiver Thread (daemon)`** (`TID`) stays **`Listening on recv()`**, flashes green **`Got reply! Updating UI safely`** + **`recv()`** arrow + dashed **`root.after(0) Safe UI Handoff`** arrow.<br>• Mention **`Hide Threads`** / **`Show Threads`** toggle.<br>**Server Visualizer:** `Worker-3` & `Worker-2` disappear cleanly (`Clients: 1`). |

**Spoken Script (~1 min 40 sec, narrated while operating):**
> "Thank you, Zohaib. I will now run our 4-step live LAN walkthrough and show both real-time Thread Visualizers in action.
>
> **Step 1:** On the Server PC, we launched `server_gui.py` on port `5555`, and it displays our LAN IP right in the header. Two lab clients are connected as **Alice** and **Bob**. Look at the Server Visualizer: the blue **Main Accept Thread** flashed green to spawn **Worker-1** and **Worker-2**, each with its own OS thread ID and IP address.
>
> **Step 2:** Now a third client connects and tries to register as **Alice**—which is already active. Notice the server immediately rejects it with `'Error: Nickname Alice is already in use'`, and existing users receive **zero** false `'has left'` messages. I'll retry with **Charlie** to join cleanly. Next, **Bob** runs `/nick Bobby`—watch the amber `threading.Lock()` box pulse **`LOCKED (Updating)`** on `clients{}` and snap back to **`Unlocked`**, broadcasting the rename to everyone and updating Bobby's window title.
>
> **Step 3:** To broadcast publicly, **Alice** simply types plain text—`'Hello everyone from the live demo!'`—and **Worker-1** flashes blue **`Broadcasting`** to all 3 clients. Now Alice sends a private message: `/msg Bobby Hey Bobby, secret check`. **Worker-1** flashes pink **`Private /msg`**, Bobby gets `[PM from Alice]`, Alice gets `[PM to Bobby]`, and Charlie stays completely isolated.
>
> **Step 4:** Before disconnecting, look at the right side of Alice's window—our **Live 2-Thread Client Visualizer**. **Thread 1 (Main / UI)** flashes blue on `sendall()`, while **Thread 2 (Receiver daemon)** blocks on `recv()` and flashes green along the **`root.after(0)` Safe UI Handoff** arrow whenever a message arrives. Now **Charlie** types `/quit` for a graceful exit, and we'll force-terminate **Bobby**'s process abruptly without `/quit`. The server catches the socket `OSError`, pops Bobby from `clients{}` inside `finally:`, notifies Alice, and Alice's chat keeps running smoothly."

**Quick Backup Cue (if lab Wi-Fi blocks peer TCP):**
> Run the server and all 3 GUI clients on one presenter laptop using `--host 127.0.0.1 --port 5555`, or run `.\.venv\Scripts\python.exe tests/benchmark.py --auto-server --port 5556 --clients 8 --messages 20` to display the 7/7 pass log and latency metrics live.

---

### Slide 8 — Conclusion & Q&A

**On-Slide Sync (`PDC_PROJECT.pptx`):**
- **Heading:** `CONCLUSION & Q&A`
- **01 Concurrent I/O Scalability:** Thread-per-client server (`1 Main + N Workers`) and dual-thread clients (`root.after(0)`) eliminate blocking I/O stalls — verified at 8 clients with `0.277 ms` avg broadcast and `0.098 ms` avg `/msg` latency.
- **02 Deadlock-Free Lock Design:** `threading.Lock()` guards `clients = {socket: nickname}` only during fast in-memory updates and recipient snapshots, unlocking BEFORE `sendall()` so slow sockets never block other threads.
- **03 Fault Tolerance & Thread Observability:** Robust `(ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError)` handling and `clients.pop(conn, None)` in `finally:` prevent false leave notices, paired with live Server & Client Thread Visualizers.
- **Right Block:** `THANK YOU` — *Questions & Discussion | Multi-Client TCP Chat Server | Port 5555 • 8-Client Suite: 7/7 PASS*

**Spoken Script (~35 sec):**
> "To wrap up our project in three takeaways:
> 1. **Concurrent I/O Scalability:** Pairing a Thread-per-Client server with dual-thread `root.after(0)` clients eliminates blocking stalls—validated across 8 concurrent clients at **0.277 ms** average broadcast and **0.098 ms** average `/msg` latency.
> 2. **Deadlock-Free Lock Design:** Keeping `threading.Lock()` strictly around dictionary updates and recipient snapshots—never around `sendall()`—prevents deadlocks and slow-socket stalls.
> 3. **Fault Tolerance & Observability:** Proper `OSError` subclass handling and `clients.pop(conn, None)` cleanup in `finally:` eliminate crashes and ghost notifications, while our live visualizers make every thread and lock state visible.
>
> Thank you all for listening. We are now open for any questions."

---

## 30-Second Q&A Cheat Sheet (Verified Numbers & Concepts)

### Exact Benchmark & System Numbers (`docs/test_log.md` & Live Code)
- **Test Environment:** Windows 11, Python `3.14.7` (`.venv`), localhost TCP `127.0.0.1:5556`, app default port `5555` (`0.0.0.0:5555`, `listen(32)`).
- **Automated Suite (`tests/benchmark.py`):** **7/7 checks PASS** (`--clients 8 --messages 20`) + **1/1** CLI client smoke test PASS (`client/client_cli.py`).
- **Broadcast Latency (per-receiver, 20 msgs × 8 clients, `n=160`):** Min `0.093 ms` | **Avg `0.277 ms`** | Median `0.264 ms` | p95 `0.461 ms` | Max `1.008 ms`.
- **Broadcast Latency (full 8-client fan-out per msg, `n=20`):** Min `0.359 ms` | **Avg `0.453 ms`** | Median `0.421 ms` | p95 `0.682 ms` | Max `1.008 ms`.
- **Private `/msg` Latency (20 rounds, `n=20`):** Min `0.088 ms` | **Avg `0.098 ms`** | Median `0.096 ms` | p95 `0.111 ms` | Max `0.112 ms`.
- **External Dependencies (`requirements.txt`):** `customtkinter==5.2.1` (and `packaging`); core server/CLI run on pure Python stdlib (`socket`, `threading`, `argparse`, `time`).

### Rapid-Fire Answers to Expected Questions
1. **Why doesn't Python's GIL block concurrent clients?**  
   The GIL only serializes CPU-bound Python bytecode. Blocking socket C calls (`accept()`, `recv()`, `sendall()`) release the GIL while waiting on the OS kernel, so `Worker-1..N` run I/O concurrently.
2. **Why unlock `threading.Lock()` before calling `sendall()`?**  
   Holding a lock across network I/O lets one slow or stalled socket block every other worker trying to join, `/nick`, `/msg`, or disconnect—and invites deadlocks. Snapshotting `recipients` under lock and calling `send_line()` outside keeps the critical section to microseconds.
3. **Why use `root.after(0, ...)` in `client_gui.py`?**  
   Tkinter/CustomTkinter widgets are not thread-safe. Modifying UI elements directly from the background `Client-Receiver` thread causes crashes or race bugs, so `root.after(0, ...)` queues UI callbacks onto Thread 1's main event loop.
4. **Why newline (`\n`) framing with `recv(4096)`?**  
   TCP is a continuous byte stream (`SOCK_STREAM`), not message-delimited. Multiple messages can coalesce or one message can arrive in chunks; buffering until `\n` guarantees complete, clean message boundaries.
5. **What prevents false `"<user> has left"` messages on duplicate login refusal?**  
   If a connecting client fails registration (duplicate nickname or `/quit` during login), its socket is never inserted into `clients{}`. In `handle_client()`'s `finally:`, `removed_nick = clients.pop(conn, None)` returns `None`, and the leave broadcast runs only `if removed_nick is not None:`.
6. **Is there a `/broadcast` command?**  
   No. Any plain text without a `/` command prefix broadcasts to all connected users (`[<nick>] <text>`). Only `/nick <name>`, `/msg <name> <text>`, and `/quit` are commands (`docs/commands.md`).
7. **Does `client_gui.py` handle abrupt crashes vs clicking window `X`?**  
   Clicking `X` triggers `on_close()`, which sends `/quit\n` best-effort before closing. If a client process crashes or drops network without `/quit`, the server catches `(ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError)`, cleans up `clients{}` in `finally:`, and notifies remaining users.
