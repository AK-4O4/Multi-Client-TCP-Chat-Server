# Multithreaded vs Single-client server: benchmark results

Per-client timeout 3.0s, localhost, 20 broadcast rounds per N. Measured by `tests/compare_benchmark.py`.

## (a) Concurrent connect + nickname registration

| N | Server | Welcomed | Blocked/timed out | Median welcome (ms) | Max welcome (ms) |
|---|---|---|---|---|---|
| 1 | multithreaded | 1/1 | 0 | 1.48 | 1.48 |
| 1 | single | 1/1 | 0 | 18.66 | 18.66 |
| 2 | multithreaded | 2/2 | 0 | 1.26 | 1.35 |
| 2 | single | 1/2 | 1 | 15.15 | 15.15 |
| 5 | multithreaded | 5/5 | 0 | 1.93 | 15.38 |
| 5 | single | 1/5 | 4 | 1.40 | 1.40 |
| 8 | multithreaded | 8/8 | 0 | 2.53 | 3.30 |
| 8 | single | 1/8 | 7 | 1.84 | 1.84 |
| 10 | multithreaded | 10/10 | 0 | 2.69 | 4.07 |
| 10 | single | 1/10 | 9 | 1.69 | 1.69 |

## (b) Broadcast delivery latency (ms, sender to every receiver)

| N | Server | Median | p95 | Max |
|---|---|---|---|---|
| 1 | multithreaded | 0.096 | 0.150 | 0.231 |
| 1 | single | 0.077 | 0.117 | 0.193 |
| 2 | multithreaded | 0.093 | 0.167 | 0.228 |
| 2 | single | N/A (could not connect all 2 clients) | N/A | N/A |
| 5 | multithreaded | 0.130 | 0.217 | 0.365 |
| 5 | single | N/A (could not connect all 5 clients) | N/A | N/A |
| 8 | multithreaded | 0.185 | 0.321 | 0.523 |
| 8 | single | N/A (could not connect all 8 clients) | N/A | N/A |
| 10 | multithreaded | 0.218 | 0.404 | 0.522 |
| 10 | single | N/A (could not connect all 10 clients) | N/A | N/A |

## (c) Stalled client: one silent client connected, can a second client chat?

| Server | Second client chats? | Time (ms) |
|---|---|---|
| multithreaded | YES | 24.08 |
| single | NO (timed out) | - |
