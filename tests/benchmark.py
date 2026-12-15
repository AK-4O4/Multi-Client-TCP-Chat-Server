import argparse
from pathlib import Path
import queue
import socket
import statistics
import subprocess
import sys
import threading
import time


class TestClient:
    """Lightweight newline-framed TCP client for automated chat testing."""

    def __init__(self, host, port, name="client"):
        self.host = host
        self.port = port
        self.name = name
        self.sock = None
        self.inbox = queue.Queue()
        self._stop = threading.Event()
        self._thread = None

    def connect(self, timeout=5.0):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        self.sock.connect((self.host, self.port))
        self.sock.settimeout(None)
        self._thread = threading.Thread(target=self._recv_loop, daemon=True)
        self._thread.start()

    def _recv_loop(self):
        buffer = ""
        while not self._stop.is_set():
            try:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk.decode("utf-8", errors="replace")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    self.inbox.put((line.rstrip("\r"), time.perf_counter()))
            except OSError:
                break

    def send(self, text):
        payload = text if text.endswith("\n") else f"{text}\n"
        self.sock.sendall(payload.encode("utf-8"))

    def drain(self):
        while True:
            try:
                self.inbox.get_nowait()
            except queue.Empty:
                break

    def wait_for(self, predicate, timeout=4.0, description="expected message"):
        deadline = time.perf_counter() + timeout
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                raise TimeoutError(f"[{self.name}] Timed out waiting for: {description}")
            try:
                line, ts = self.inbox.get(timeout=remaining)
            except queue.Empty:
                raise TimeoutError(f"[{self.name}] Timed out waiting for: {description}")
            if predicate(line):
                return line, ts

    def assert_no_match(self, predicate, duration=0.35, description="unexpected message"):
        deadline = time.perf_counter() + duration
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return
            try:
                line, _ = self.inbox.get(timeout=remaining)
            except queue.Empty:
                return
            if predicate(line):
                raise AssertionError(f"[{self.name}] Received {description}: {line!r}")

    def login(self, nick, timeout=4.0):
        self.wait_for(
            lambda line: "Enter your nickname:" in line,
            timeout=timeout,
            description="nickname prompt",
        )
        self.send(nick)
        reply, _ = self.wait_for(
            lambda line: line.startswith("[Server] Welcome ") or line.startswith("Error:"),
            timeout=timeout,
            description=f"login response for {nick}",
        )
        if reply.startswith("Error:"):
            raise RuntimeError(reply)
        self.name = nick
        return reply

    def close(self, abrupt=False):
        self._stop.set()
        if self.sock is not None:
            if abrupt:
                try:
                    self.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            try:
                self.sock.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)


def compute_stats(samples_ms):
    ordered = sorted(samples_ms)
    count = len(ordered)
    p95_idx = min(count - 1, max(0, int(round(0.95 * (count - 1)))))
    return {
        "count": count,
        "min": ordered[0],
        "avg": statistics.mean(ordered),
        "median": statistics.median(ordered),
        "p95": ordered[p95_idx],
        "max": ordered[-1],
    }


def start_auto_server(host, port):
    repo_root = Path(__file__).resolve().parent.parent
    server_script = repo_root / "server" / "server.py"
    proc = subprocess.Popen(
        [sys.executable, str(server_script), "--host", host, "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    connect_host = "127.0.0.1" if host == "0.0.0.0" else host
    deadline = time.perf_counter() + 5.0
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate()
            raise RuntimeError(f"Auto-server exited prematurely:\n{out}\n{err}")
        try:
            with socket.create_connection((connect_host, port), timeout=0.2):
                time.sleep(0.05)
                return proc
        except OSError:
            time.sleep(0.05)

    proc.terminate()
    raise RuntimeError(f"Timed out waiting for auto-server on {connect_host}:{port}")


def run_suite(host, port, num_clients, num_messages):
    if num_clients < 3:
        raise ValueError("--clients must be at least 3 to test broadcast and /msg privacy.")

    connect_host = "127.0.0.1" if host == "0.0.0.0" else host
    clients = []
    results = []

    def record(name, passed, detail=""):
        status = "PASS" if passed else "FAIL"
        results.append((name, passed, detail))
        suffix = f" ({detail})" if detail else ""
        print(f"[{status}] {name}{suffix}")

    try:
        # 1. Concurrent multi-client connect & login
        connect_errors = []

        def connect_one(idx):
            nick = f"user{idx + 1}"
            c = TestClient(connect_host, port, nick)
            try:
                c.connect()
                c.login(nick)
                clients.append((idx, c))
            except Exception as exc:
                connect_errors.append((nick, exc))
                c.close()

        threads = [threading.Thread(target=connect_one, args=(i,)) for i in range(num_clients)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        clients.sort(key=lambda item: item[0])
        ordered_clients = [c for _, c in clients]

        if connect_errors or len(ordered_clients) != num_clients:
            record(
                f"Concurrent connect ({num_clients} clients)",
                False,
                f"errors={connect_errors}",
            )
            return False
        record(f"Concurrent connect ({num_clients} clients)", True, "all joined concurrently")

        for c in ordered_clients:
            c.drain()

        # 2. Duplicate nickname refusal + retry without false leave broadcast
        dup = TestClient(connect_host, port, "dup_probe")
        try:
            dup.connect()
            dup.wait_for(lambda l: "Enter your nickname:" in l, description="initial prompt")
            dup.send("user1")
            err_line, _ = dup.wait_for(
                lambda l: l.startswith("Error:") and "already in use" in l,
                description="duplicate nickname error",
            )
            ordered_clients[0].assert_no_match(
                lambda l: "user1 has left" in l,
                duration=0.25,
                description="false leave broadcast after duplicate rejection",
            )
            dup.send("retry_user")
            welcome, _ = dup.wait_for(
                lambda l: l.startswith("[Server] Welcome retry_user!"),
                description="retry welcome",
            )
            dup.send("/quit")
            dup.wait_for(lambda l: "[Server] Goodbye!" in l, description="dup client goodbye")
            record("Duplicate nickname refusal + retry", True, err_line)
        finally:
            dup.close()

        for c in ordered_clients:
            c.drain()

        # 3. Public broadcast reaches all connected clients
        marker = "broadcast_smoke_hello_everyone"
        ordered_clients[0].send(marker)
        for c in ordered_clients:
            c.wait_for(
                lambda l, m=marker: f"[user1] {m}" == l,
                description=f"broadcast delivery to {c.name}",
            )
        record("Public broadcast to all clients", True, f"verified on {num_clients}/{num_clients} clients")

        for c in ordered_clients:
            c.drain()

        # 4. /nick duplicate refusal & rename without server deadlock
        ordered_clients[1].send("/nick user1")
        nick_err, _ = ordered_clients[1].wait_for(
            lambda l: l.startswith("Error:") and "already in use" in l,
            description="duplicate /nick error",
        )
        ordered_clients[1].send("/nick user2_renamed")
        for c in ordered_clients:
            c.wait_for(
                lambda l: "[Server] * user2 is now known as user2_renamed." == l,
                description=f"/nick broadcast on {c.name}",
            )
        ordered_clients[1].send("/nick user2")
        for c in ordered_clients:
            c.wait_for(
                lambda l: "[Server] * user2_renamed is now known as user2." == l,
                description=f"/nick revert broadcast on {c.name}",
            )
        record("/nick rename + duplicate refusal (lock-safe)", True, nick_err)

        for c in ordered_clients:
            c.drain()

        # 5. /msg private message routing, privacy & unknown-user handling
        pm_secret = "private_payload_42"
        ordered_clients[0].send(f"/msg user2 {pm_secret}")
        ordered_clients[1].wait_for(
            lambda l: l == f"[PM from user1] {pm_secret}",
            description="target PM receipt",
        )
        ordered_clients[0].wait_for(
            lambda l: l == f"[PM to user2] {pm_secret}",
            description="sender PM echo",
        )
        ordered_clients[2].assert_no_match(
            lambda l: pm_secret in l,
            duration=0.3,
            description="private message leak to third client",
        )
        ordered_clients[0].send("/msg ghost_user_999 hi")
        missing_err, _ = ordered_clients[0].wait_for(
            lambda l: "not found" in l and l.startswith("Error:"),
            description="unknown PM target error",
        )
        record("/msg private routing + privacy + missing user", True, missing_err)

        for c in ordered_clients:
            c.drain()

        # Benchmark A: Broadcast latency
        bcast_per_recv_ms = []
        bcast_fanout_ms = []
        for i in range(num_messages):
            token = f"bench_bcast_{i}_{time.perf_counter_ns()}"
            t_send = time.perf_counter()
            ordered_clients[0].send(token)
            round_recv_times = []
            for c in ordered_clients:
                _, t_recv = c.wait_for(
                    lambda l, tok=token: l == f"[user1] {tok}",
                    description=f"benchmark broadcast {i} on {c.name}",
                )
                elapsed_ms = (t_recv - t_send) * 1000.0
                bcast_per_recv_ms.append(elapsed_ms)
                round_recv_times.append(elapsed_ms)
            bcast_fanout_ms.append(max(round_recv_times))

        # Benchmark B: Private message (/msg) latency
        pm_rounds = min(max(10, num_messages), 20)
        pm_latencies_ms = []
        for i in range(pm_rounds):
            token = f"bench_pm_{i}_{time.perf_counter_ns()}"
            t_send = time.perf_counter()
            ordered_clients[0].send(f"/msg user2 {token}")
            _, t_recv = ordered_clients[1].wait_for(
                lambda l, tok=token: l == f"[PM from user1] {tok}",
                description=f"benchmark PM {i}",
            )
            ordered_clients[0].wait_for(
                lambda l, tok=token: l == f"[PM to user2] {tok}",
                description=f"benchmark PM echo {i}",
            )
            pm_latencies_ms.append((t_recv - t_send) * 1000.0)

        for c in ordered_clients:
            c.drain()

        # 6. Clean /quit disconnect & broadcast
        last_client = ordered_clients[-1]
        last_nick = last_client.name
        last_client.send("/quit")
        last_client.wait_for(lambda l: "[Server] Goodbye!" in l, description="clean /quit goodbye")
        last_client.close()
        ordered_clients[0].wait_for(
            lambda l, n=last_nick: f"{n} has left" in l,
            description=f"leave announcement for {last_nick}",
        )
        record("/quit clean disconnect + broadcast", True, f"{last_nick} left cleanly")

        for c in ordered_clients[:-1]:
            c.drain()

        # 7. Sudden client crash (abrupt socket close without /quit)
        crash_client = ordered_clients[-2]
        crash_nick = crash_client.name
        crash_client.close(abrupt=True)
        ordered_clients[0].wait_for(
            lambda l, n=crash_nick: f"{n} has left" in l,
            description=f"crash leave announcement for {crash_nick}",
        )
        health_token = "post_crash_health_ok"
        ordered_clients[0].send(health_token)
        ordered_clients[1].wait_for(
            lambda l: l == f"[user1] {health_token}",
            description="server health after abrupt disconnect",
        )
        record("Sudden client disconnect recovery", True, f"{crash_nick} abrupt close handled")

        # Print latency summary
        bcast_stats = compute_stats(bcast_per_recv_ms)
        fanout_stats = compute_stats(bcast_fanout_ms)
        pm_stats = compute_stats(pm_latencies_ms)

        print("\n--- Latency Benchmark Summary ---")
        print(
            f"Broadcast per-receiver ({num_messages} msgs x {num_clients} clients, n={bcast_stats['count']}): "
            f"min={bcast_stats['min']:.3f} ms | avg={bcast_stats['avg']:.3f} ms | "
            f"median={bcast_stats['median']:.3f} ms | p95={bcast_stats['p95']:.3f} ms | max={bcast_stats['max']:.3f} ms"
        )
        print(
            f"Broadcast full fan-out ({num_messages} rounds, n={fanout_stats['count']}): "
            f"min={fanout_stats['min']:.3f} ms | avg={fanout_stats['avg']:.3f} ms | "
            f"median={fanout_stats['median']:.3f} ms | p95={fanout_stats['p95']:.3f} ms | max={fanout_stats['max']:.3f} ms"
        )
        print(
            f"Private /msg delivery ({pm_rounds} rounds, n={pm_stats['count']}): "
            f"min={pm_stats['min']:.3f} ms | avg={pm_stats['avg']:.3f} ms | "
            f"median={pm_stats['median']:.3f} ms | p95={pm_stats['p95']:.3f} ms | max={pm_stats['max']:.3f} ms"
        )

        return all(passed for _, passed, _ in results)
    except Exception as exc:
        record("Benchmark execution", False, str(exc))
        return False
    finally:
        for _, c in clients:
            c.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Multi-Client TCP Chat Server Test & Latency Benchmark")
    parser.add_argument("--host", default="127.0.0.1", help="Server host/IP (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5555, help="Server port (default: 5555)")
    parser.add_argument("--clients", type=int, default=8, help="Concurrent test clients (default: 8)")
    parser.add_argument("--messages", type=int, default=20, help="Broadcast benchmark rounds (default: 20)")
    parser.add_argument(
        "--auto-server",
        action="store_true",
        help="Automatically spawn server/server.py for the benchmark and stop it on exit",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    server_proc = None
    try:
        if args.auto_server:
            server_proc = start_auto_server(args.host, args.port)
        ok = run_suite(args.host, args.port, args.clients, args.messages)
        sys.exit(0 if ok else 1)
    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    main()
