"""Compare multithreaded server vs single-client-at-a-time server.

Usage: python tests/compare_benchmark.py
Writes docs/results/results.json, results.md and PNG charts (if matplotlib exists).
"""
import json
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from benchmark import TestClient  # noqa: E402  (read-only reuse)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "results"
HOST = "127.0.0.1"
NS = [1, 2, 5, 8, 10]
TIMEOUT = 3.0
ROUNDS = 20
SERVERS = {
    "multithreaded": (ROOT / "server" / "server.py", 5601),
    "single": (ROOT / "server" / "server_single.py", 5602),
}


def start(script, port):
    p = subprocess.Popen([sys.executable, str(script), "--host", HOST, "--port", str(port)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 5
    while time.time() < end:
        try:
            socket.create_connection((HOST, port), timeout=0.2).close()
            time.sleep(0.2)
            return p
        except OSError:
            time.sleep(0.05)
    p.kill()
    raise RuntimeError(f"server {script} did not start")


def stop(p):
    p.terminate()
    try:
        p.wait(3)
    except subprocess.TimeoutExpired:
        p.kill()


def stats(v):
    v = sorted(v)
    return {"n": len(v), "median": statistics.median(v),
            "p95": v[min(len(v) - 1, int(round(0.95 * (len(v) - 1))))], "max": v[-1]}


def connect_test(port, n):
    """All n clients connect at once and register; keep them open until all finish."""
    res = [None] * n
    clients = [TestClient(HOST, port, f"c{i}") for i in range(n)]
    barrier = threading.Barrier(n)

    def run(i):
        c = clients[i]
        try:
            barrier.wait()
            t0 = time.perf_counter()
            c.connect(timeout=TIMEOUT)
            c.login(f"user{i}", timeout=TIMEOUT)
            res[i] = (time.perf_counter() - t0) * 1000
        except Exception:
            res[i] = None

    ts = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    for c in clients:
        c.close(abrupt=True)
    ok = [r for r in res if r is not None]
    return {"clients": n, "welcomed": len(ok), "blocked": n - len(ok),
            "welcome_ms_median": statistics.median(ok) if ok else None,
            "welcome_ms_max": max(ok) if ok else None}


def broadcast_test(port, n):
    clients = []
    try:
        for i in range(n):
            c = TestClient(HOST, port, f"b{i}")
            c.connect(timeout=TIMEOUT)
            c.login(f"bc{n}_{i}_{time.time_ns() % 100000}", timeout=TIMEOUT)
            clients.append(c)
    except Exception:
        for c in clients:
            c.close(abrupt=True)
        return None  # N/A: could not connect all clients
    time.sleep(0.2)
    for c in clients:
        c.drain()
    sender = clients[0]
    lat = []
    for i in range(ROUNDS):
        tok = f"bench_{i}_{time.perf_counter_ns()}"
        t0 = time.perf_counter()
        sender.send(tok)
        for c in clients:
            _, t1 = c.wait_for(lambda l, tk=tok: l.endswith(tk), timeout=TIMEOUT)
            lat.append((t1 - t0) * 1000)
    for c in clients:
        c.close(abrupt=True)
    s = stats(lat)
    s["clients"] = n
    return s


def stalled_test(port):
    a = TestClient(HOST, port, "silent")
    a.connect(timeout=TIMEOUT)  # connects, never answers nickname prompt / sends nothing
    time.sleep(0.3)
    b = TestClient(HOST, port, "b")
    t0 = time.perf_counter()
    try:
        b.connect(timeout=TIMEOUT)
        b.login("active_user", timeout=TIMEOUT)
        b.send("hello while another client is silent")
        b.wait_for(lambda l: "hello while another" in l, timeout=TIMEOUT)
        out = {"second_client_can_chat": True, "ms": (time.perf_counter() - t0) * 1000}
    except Exception as e:
        out = {"second_client_can_chat": False, "ms": None, "error": type(e).__name__}
    a.close(abrupt=True)
    b.close(abrupt=True)
    return out


def main():
    results = {"config": {"ns": NS, "client_timeout_s": TIMEOUT, "broadcast_rounds": ROUNDS}}
    for name, (script, port) in SERVERS.items():
        if not script.exists():
            print(f"missing {script}")
            sys.exit(1)
        print(f"\n=== {name} ===")
        r = {"connect": [], "broadcast": [], "stalled": None}
        for n in NS:
            p = start(script, port)
            try:
                r["connect"].append(connect_test(port, n))
            finally:
                stop(p)
            p = start(script, port)
            try:
                b = broadcast_test(port, n)
            finally:
                stop(p)
            r["broadcast"].append(b if b else {"clients": n, "na": True})
            print(" N=%d connect=%s broadcast=%s" % (n, r["connect"][-1], r["broadcast"][-1]))
        p = start(script, port)
        try:
            r["stalled"] = stalled_test(port)
        finally:
            stop(p)
        print(" stalled:", r["stalled"])
        results[name] = r

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(results, indent=2))
    md = write_md(results)
    print("\n" + md)
    charts(results)


def f(x):
    return "-" if x is None else f"{x:.2f}"


def write_md(R):
    L = ["# Multithreaded vs Single-client server: benchmark results", "",
         f"Per-client timeout {TIMEOUT}s, localhost, {ROUNDS} broadcast rounds per N. Measured by `tests/compare_benchmark.py`.", "",
         "## (a) Concurrent connect + nickname registration", "",
         "| N | Server | Welcomed | Blocked/timed out | Median welcome (ms) | Max welcome (ms) |",
         "|---|---|---|---|---|---|"]
    for i, n in enumerate(NS):
        for s in SERVERS:
            c = R[s]["connect"][i]
            L.append(f"| {n} | {s} | {c['welcomed']}/{n} | {c['blocked']} | {f(c['welcome_ms_median'])} | {f(c['welcome_ms_max'])} |")
    L += ["", "## (b) Broadcast delivery latency (ms, sender to every receiver)", "",
          "| N | Server | Median | p95 | Max |", "|---|---|---|---|---|"]
    for i, n in enumerate(NS):
        for s in SERVERS:
            b = R[s]["broadcast"][i]
            if b.get("na"):
                L.append(f"| {n} | {s} | N/A (could not connect all {n} clients) | N/A | N/A |")
            else:
                L.append(f"| {n} | {s} | {b['median']:.3f} | {b['p95']:.3f} | {b['max']:.3f} |")
    L += ["", "## (c) Stalled client: one silent client connected, can a second client chat?", "",
          "| Server | Second client chats? | Time (ms) |", "|---|---|---|"]
    for s in SERVERS:
        c = R[s]["stalled"]
        L.append(f"| {s} | {'YES' if c['second_client_can_chat'] else 'NO (timed out)'} | {f(c['ms'])} |")
    text = "\n".join(L) + "\n"
    (OUT / "results.md").write_text(text)
    return text


def charts(R):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        print("matplotlib unavailable; skipping charts")
        return
    fig, ax = plt.subplots(figsize=(6, 4))
    for s in SERVERS:
        ax.plot(NS, [c["welcomed"] for c in R[s]["connect"]], marker="o", label=s)
    ax.plot(NS, NS, "k:", label="ideal")
    ax.set_xlabel("simultaneous clients")
    ax.set_ylabel("clients welcomed within 3s")
    ax.set_title("Concurrent connect success")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "connect_success.png", dpi=130)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(6, 4))
    for s in SERVERS:
        pts = [(n, b["median"], b["p95"]) for n, b in zip(NS, R[s]["broadcast"]) if not b.get("na")]
        if pts:
            ax.errorbar([p[0] for p in pts], [p[1] for p in pts],
                        yerr=[[0] * len(pts), [p[2] - p[1] for p in pts]], marker="o", capsize=3, label=s)
    ax.set_xlabel("connected clients")
    ax.set_ylabel("delivery latency ms (median, bar to p95)")
    ax.set_title("Broadcast latency")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "broadcast_latency.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
