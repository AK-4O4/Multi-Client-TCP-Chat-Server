import argparse
import queue
import threading
import time
import tkinter as tk
import customtkinter as ctk

try:
    from server import server as chat_server
except ImportError:
    import server as chat_server


BG_ROOT = "#0B1220"
BG_CARD = "#111C31"
BG_CANVAS = "#090F1B"
BORDER_CARD = "#243656"
TEXT_PRIMARY = "#F1F5F9"
TEXT_MUTED = "#94A3B8"
ACCENT_BLUE = "#38BDF8"
ACCENT_GREEN = "#10B981"
ACCENT_AMBER = "#F59E0B"
ACCENT_VIOLET = "#A78BFA"
ACCENT_PINK = "#F472B6"
ACCENT_RED = "#EF4444"


def draw_round_rect(canvas, x1, y1, x2, y2, radius=12, **kwargs):
    """Draw a rounded rectangle polygon on a Tkinter Canvas."""
    r = max(2, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class ServerVisualizerApp:
    def __init__(self, root, host="0.0.0.0", port=5555):
        self.root = root
        self.host = host
        self.port = port
        self.lan_ip = chat_server.get_lan_ip()

        self.event_queue = queue.Queue()
        self.stop_event = None
        self.server_thread = None
        self.server_running = False
        self.closing = False

        self.main_tid = "-"
        self.client_count = 0
        self.message_count = 0
        self.workers = {}
        self.last_lock_note = (
            "Only 1 thread touches clients{} at a time; network sends happen outside the lock."
        )

        self.main_flash_until = 0.0
        self.lock_flash_until = 0.0
        self._has_active_flash = False
        self._redraw_pending = False

        self.root.title("TCP Chat Server — Live Thread Visualizer")
        self.root.geometry("1140x740")
        self.root.minsize(920, 620)
        ctk.set_appearance_mode("Dark")
        self.root.configure(fg_color=BG_ROOT)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build_ui()
        self.start_server_thread()
        self.root.after(40, self._poll_events)

    def _build_ui(self):
        # Top Header Bar
        header = ctk.CTkFrame(
            self.root,
            fg_color=BG_CARD,
            border_color=BORDER_CARD,
            border_width=1,
            corner_radius=12,
        )
        header.pack(fill="x", padx=14, pady=(14, 10))

        title_col = ctk.CTkFrame(header, fg_color="transparent")
        title_col.pack(side="left", padx=16, pady=12)

        ctk.CTkLabel(
            title_col,
            text="TCP Chat Server — Live Thread Visualizer",
            font=("Segoe UI", 19, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w")

        self.addr_label = ctk.CTkLabel(
            title_col,
            text=f"Listening: {self.host}:{self.port}  |  LAN IP: {self.lan_ip}  |  Status: Starting...",
            font=("Segoe UI", 12),
            text_color=TEXT_MUTED,
        )
        self.addr_label.pack(anchor="w", pady=(2, 0))

        controls_col = ctk.CTkFrame(header, fg_color="transparent")
        controls_col.pack(side="right", padx=16, pady=12)

        self.stats_label = ctk.CTkLabel(
            controls_col,
            text="Threads: 1 Main + 0 Workers   |   Clients: 0   |   Messages: 0",
            font=("Segoe UI", 12, "bold"),
            text_color=ACCENT_BLUE,
        )
        self.stats_label.pack(side="left", padx=(0, 14))

        self.toggle_btn = ctk.CTkButton(
            controls_col,
            text="Stop Server",
            width=105,
            fg_color=ACCENT_RED,
            hover_color="#DC2626",
            command=self.toggle_server,
        )
        self.toggle_btn.pack(side="left", padx=(0, 8))

        self.clear_btn = ctk.CTkButton(
            controls_col,
            text="Clear Log",
            width=88,
            fg_color="#1E293B",
            hover_color="#334155",
            command=self.clear_log,
        )
        self.clear_btn.pack(side="left")

        # Main Two-Column Content Area
        content = ctk.CTkFrame(self.root, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        content.columnconfigure(0, weight=64)
        content.columnconfigure(1, weight=36)
        content.rowconfigure(0, weight=1)

        # Left Panel: Visual Thread Architecture Canvas
        left_card = ctk.CTkFrame(
            content,
            fg_color=BG_CARD,
            border_color=BORDER_CARD,
            border_width=1,
            corner_radius=12,
        )
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        left_hdr = ctk.CTkFrame(left_card, fg_color="transparent")
        left_hdr.pack(fill="x", padx=14, pady=(12, 6))

        ctk.CTkLabel(
            left_hdr,
            text="Live Thread Diagram (1 Thread per Client)",
            font=("Segoe UI", 15, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")

        legend = ctk.CTkFrame(left_hdr, fg_color="transparent")
        legend.pack(side="right")
        for dot_label, dot_color in (
            ("● Main", ACCENT_BLUE),
            ("● Lock", ACCENT_AMBER),
            ("● Worker", ACCENT_GREEN),
        ):
            ctk.CTkLabel(
                legend,
                text=dot_label,
                font=("Segoe UI", 11, "bold"),
                text_color=dot_color,
            ).pack(side="left", padx=(10, 0))

        self.canvas = tk.Canvas(
            left_card,
            bg=BG_CANVAS,
            highlightthickness=1,
            highlightbackground=BORDER_CARD,
        )
        self.canvas.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.canvas.bind("<Configure>", self._on_canvas_resize)

        # Right Panel: Plain-English Guide + Live Timeline
        right_col = ctk.CTkFrame(content, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew")
        right_col.rowconfigure(0, weight=0)
        right_col.rowconfigure(1, weight=1)
        right_col.columnconfigure(0, weight=1)

        guide_card = ctk.CTkFrame(
            right_col,
            fg_color=BG_CARD,
            border_color=BORDER_CARD,
            border_width=1,
            corner_radius=12,
        )
        guide_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        ctk.CTkLabel(
            guide_card,
            text="How Server Threads Work (Simple Words)",
            font=("Segoe UI", 14, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=14, pady=(12, 6))

        guide_items = [
            (
                "1. Main Accept Thread:",
                "Sits on accept() waiting for new PCs. As soon as someone connects, it spawns a new Worker Thread and immediately goes back to listen.",
                ACCENT_BLUE,
            ),
            (
                "2. Worker Threads (1 per Client):",
                "Each client gets its own Worker-N thread running handle_client(). If one client waits or disconnects, other users never freeze.",
                ACCENT_GREEN,
            ),
            (
                "3. threading.Lock() Safety:",
                "Guards the shared clients{} table during join, /nick, /msg, and disconnect, then unlocks BEFORE sending messages over sockets.",
                ACCENT_AMBER,
            ),
        ]
        for heading, desc, color in guide_items:
            row = ctk.CTkFrame(guide_card, fg_color="#0D1628", corner_radius=8)
            row.pack(fill="x", padx=12, pady=(0, 8))
            ctk.CTkLabel(
                row,
                text=heading,
                font=("Segoe UI", 12, "bold"),
                text_color=color,
            ).pack(anchor="w", padx=10, pady=(6, 1))
            ctk.CTkLabel(
                row,
                text=desc,
                font=("Segoe UI", 11),
                text_color="#CBD5E1",
                justify="left",
                wraplength=340,
            ).pack(anchor="w", padx=10, pady=(0, 7))

        log_card = ctk.CTkFrame(
            right_col,
            fg_color=BG_CARD,
            border_color=BORDER_CARD,
            border_width=1,
            corner_radius=12,
        )
        log_card.grid(row=1, column=0, sticky="nsew")

        ctk.CTkLabel(
            log_card,
            text="Live Thread Timeline",
            font=("Segoe UI", 14, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=14, pady=(12, 6))

        self.timeline_box = ctk.CTkTextbox(
            log_card,
            fg_color=BG_CANVAS,
            text_color="#E2E8F0",
            font=("Consolas", 11),
            wrap="word",
            state="disabled",
        )
        self.timeline_box.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def _on_canvas_resize(self, _event=None):
        if not self._redraw_pending:
            self._redraw_pending = True
            self.root.after(30, self._flush_redraw)

    def _flush_redraw(self):
        self._redraw_pending = False
        self._redraw_canvas()

    def _enqueue_event(self, event):
        self.event_queue.put(event)

    def start_server_thread(self):
        if self.server_running:
            return

        self.stop_event = threading.Event()
        self.workers.clear()
        self.client_count = 0
        self.server_running = True
        self.toggle_btn.configure(text="Stop Server", fg_color=ACCENT_RED, hover_color="#DC2626")

        def run_target():
            try:
                chat_server.start_server(
                    host=self.host,
                    port=self.port,
                    event_callback=self._enqueue_event,
                    stop_event=self.stop_event,
                )
            except OSError as exc:
                self._enqueue_event(
                    {
                        "type": "server_error",
                        "time": time.strftime("%H:%M:%S"),
                        "summary": f"Could not bind {self.host}:{self.port} ({exc}).",
                    }
                )

        self.server_thread = threading.Thread(
            target=run_target,
            name="Main Accept Thread",
            daemon=True,
        )
        self.server_thread.start()

    def stop_server_thread(self):
        if self.stop_event is not None:
            self.stop_event.set()
        self.server_running = False
        self.toggle_btn.configure(text="Start Server", fg_color=ACCENT_GREEN, hover_color="#059669")

    def toggle_server(self):
        if self.server_running:
            self.stop_server_thread()
        else:
            self.start_server_thread()

    def clear_log(self):
        self.timeline_box.configure(state="normal")
        self.timeline_box.delete("1.0", tk.END)
        self.timeline_box.configure(state="disabled")

    def _append_timeline(self, timestamp, tag, summary):
        self.timeline_box.configure(state="normal")
        self.timeline_box.insert(tk.END, f"[{timestamp}] [{tag}] {summary}\n")
        line_count = int(self.timeline_box.index("end-1c").split(".")[0])
        if line_count > 260:
            self.timeline_box.delete("1.0", f"{line_count - 250}.0")
        self.timeline_box.see(tk.END)
        self.timeline_box.configure(state="disabled")

    def _poll_events(self):
        if self.closing:
            return

        changed = False
        now = time.monotonic()

        while True:
            try:
                ev = self.event_queue.get_nowait()
            except queue.Empty:
                break

            changed = True
            etype = ev.get("type", "")
            ts = ev.get("time", time.strftime("%H:%M:%S"))
            summary = ev.get("summary", "")

            if etype == "server_started":
                self.server_running = True
                self.main_tid = ev.get("tid", "-")
                self.lan_ip = ev.get("lan_ip", self.lan_ip)
                self.addr_label.configure(
                    text=f"Listening: {self.host}:{self.port}  |  LAN IP: {self.lan_ip}  |  Status: Running"
                )
                self.toggle_btn.configure(text="Stop Server", fg_color=ACCENT_RED, hover_color="#DC2626")
                self._append_timeline(ts, "MAIN", summary)

            elif etype == "server_stopped":
                self.server_running = False
                self.workers.clear()
                self.client_count = 0
                self.addr_label.configure(
                    text=f"Listening: {self.host}:{self.port}  |  LAN IP: {self.lan_ip}  |  Status: Stopped"
                )
                self.toggle_btn.configure(text="Start Server", fg_color=ACCENT_GREEN, hover_color="#059669")
                self._append_timeline(ts, "STOP", summary)

            elif etype == "server_error":
                self.server_running = False
                self.addr_label.configure(
                    text=f"Bind Failed: {self.host}:{self.port}  |  Status: Error",
                    text_color=ACCENT_RED,
                )
                self.toggle_btn.configure(text="Start Server", fg_color=ACCENT_GREEN, hover_color="#059669")
                self._append_timeline(ts, "ERROR", summary)

            elif etype == "thread_created":
                wname = ev["thread_name"]
                self.main_flash_until = now + 1.0
                self.workers[wname] = {
                    "name": wname,
                    "tid": ev.get("tid", "-"),
                    "addr": ev.get("addr", ""),
                    "nick": None,
                    "status": "Choosing nickname...",
                    "detail": "Waiting for user to enter a unique nickname.",
                    "color": ACCENT_VIOLET,
                    "flash_until": now + 1.0,
                }
                self._append_timeline(ts, "CREATED", summary)

            elif etype == "client_registered":
                wname = ev["thread_name"]
                self.client_count = ev.get("client_count", len(self.workers))
                if wname in self.workers:
                    self.workers[wname].update(
                        {
                            "nick": ev.get("nick"),
                            "status": "Listening (recv)",
                            "detail": "Ready! Reading messages on its own thread.",
                            "color": ACCENT_GREEN,
                            "flash_until": now + 0.9,
                        }
                    )
                self._append_timeline(ts, "JOINED", summary)

            elif etype == "lock_pulse":
                self.lock_flash_until = now + 0.9
                self.client_count = ev.get("client_count", self.client_count)
                self.last_lock_note = f"{ev.get('thread_name', 'Worker')}: {ev.get('action', 'locked clients{}')}"
                wname = ev.get("thread_name")
                if wname in self.workers:
                    self.workers[wname]["flash_until"] = now + 0.75
                self._append_timeline(ts, "LOCK", summary)

            elif etype == "client_renamed":
                wname = ev["thread_name"]
                new_nick = ev.get("new_nick")
                if wname in self.workers:
                    self.workers[wname].update(
                        {
                            "nick": new_nick,
                            "status": "Renamed",
                            "detail": f"Changed nickname to {new_nick}.",
                            "color": ACCENT_AMBER,
                            "flash_until": now + 1.1,
                        }
                    )
                self._append_timeline(ts, "NICK", summary)

            elif etype == "message_routed":
                self.message_count += 1
                wname = ev["thread_name"]
                kind = ev.get("kind", "broadcast")
                preview = ev.get("preview", "")
                if wname in self.workers:
                    if kind == "pm":
                        self.workers[wname].update(
                            {
                                "status": "Private /msg",
                                "detail": f"PM -> {ev.get('target', '')}: \"{preview}\"",
                                "color": ACCENT_PINK,
                                "flash_until": now + 1.2,
                            }
                        )
                    else:
                        self.workers[wname].update(
                            {
                                "status": "Broadcasting",
                                "detail": f"Sent to {ev.get('target', 'ALL')}: \"{preview}\"",
                                "color": ACCENT_BLUE,
                                "flash_until": now + 1.2,
                            }
                        )
                tag = "PM" if kind == "pm" else "BCAST"
                self._append_timeline(ts, tag, summary)

            elif etype == "thread_ended":
                wname = ev["thread_name"]
                self.client_count = ev.get("client_count", self.client_count)
                self.workers.pop(wname, None)
                self._append_timeline(ts, "ENDED", summary)

        # Check if any temporary pulse/highlight just expired so cards return to calm state
        any_flash_active = (now < self.main_flash_until) or (now < self.lock_flash_until)
        for worker in self.workers.values():
            if now < worker["flash_until"]:
                any_flash_active = True
            elif worker["nick"] and worker["status"] != "Listening (recv)":
                worker["status"] = "Listening (recv)"
                worker["color"] = ACCENT_GREEN
                changed = True

        if self._has_active_flash and not any_flash_active:
            changed = True
        self._has_active_flash = any_flash_active

        if changed:
            self.stats_label.configure(
                text=(
                    f"Threads: {1 if self.server_running else 0} Main + "
                    f"{len(self.workers)} Workers   |   Clients: {self.client_count}   |   "
                    f"Messages: {self.message_count}"
                )
            )
            self._redraw_canvas()

        self.root.after(60, self._poll_events)

    def _redraw_canvas(self):
        c = self.canvas
        c.delete("all")

        w = max(c.winfo_width(), 620)
        h = max(c.winfo_height(), 500)
        now = time.monotonic()
        cx = w / 2

        node_w = min(w - 44, 560)
        left_x = cx - node_w / 2
        right_x = cx + node_w / 2

        # 1. Main Accept Thread Node
        main_active = self.server_running
        main_flashing = now < self.main_flash_until
        main_border = ACCENT_GREEN if main_flashing else (ACCENT_BLUE if main_active else ACCENT_RED)
        main_fill = "#132A2E" if main_flashing else "#111E36"
        main_badge = "Spawning Worker!" if main_flashing else ("accept() Loop" if main_active else "Stopped")

        draw_round_rect(c, left_x, 16, right_x, 96, radius=12, fill=main_fill, outline=main_border, width=2)
        c.create_text(
            left_x + 16,
            34,
            text=f"Main Accept Thread   (TID: {self.main_tid})",
            anchor="w",
            fill=TEXT_PRIMARY,
            font=("Segoe UI", 12, "bold"),
        )
        draw_round_rect(c, right_x - 134, 24, right_x - 14, 48, radius=8, fill=main_border, outline="")
        c.create_text(
            right_x - 74,
            36,
            text=main_badge,
            fill="#07101E",
            font=("Segoe UI", 9, "bold"),
        )
        c.create_text(
            left_x + 16,
            68,
            text="Waits for incoming TCP connections and immediately creates 1 Worker Thread per client.",
            anchor="w",
            width=node_w - 32,
            fill="#CBD5E1",
            font=("Segoe UI", 10),
        )

        # Connector Arrow: Main -> Lock
        c.create_line(cx, 96, cx, 128, fill=ACCENT_BLUE, width=2, arrow=tk.LAST)
        c.create_text(
            cx + 10,
            112,
            text="spawns workers that share",
            anchor="w",
            fill=TEXT_MUTED,
            font=("Segoe UI", 9),
        )

        # 2. Shared Lock + clients{} Node
        lock_flashing = now < self.lock_flash_until
        lock_border = ACCENT_AMBER if lock_flashing else "#475569"
        lock_fill = "#2B2110" if lock_flashing else "#131D31"
        lock_badge = "LOCKED (Updating)" if lock_flashing else "Unlocked (Safe)"

        draw_round_rect(c, left_x, 128, right_x, 206, radius=12, fill=lock_fill, outline=lock_border, width=2)
        c.create_text(
            left_x + 16,
            146,
            text=f"threading.Lock()  +  clients{{}} Dict ({self.client_count} registered)",
            anchor="w",
            fill=TEXT_PRIMARY,
            font=("Segoe UI", 12, "bold"),
        )
        draw_round_rect(c, right_x - 138, 136, right_x - 14, 160, radius=8, fill=lock_border, outline="")
        c.create_text(
            right_x - 76,
            148,
            text=lock_badge,
            fill="#07101E" if lock_flashing else TEXT_PRIMARY,
            font=("Segoe UI", 9, "bold"),
        )
        c.create_text(
            left_x + 16,
            179,
            text=self.last_lock_note,
            anchor="w",
            width=node_w - 32,
            fill="#FDE68A" if lock_flashing else "#CBD5E1",
            font=("Segoe UI", 10),
        )

        # 3. Worker Threads Area
        worker_list = list(self.workers.values())
        bus_y = 240
        c.create_line(cx, 206, cx, bus_y, fill="#475569", width=2)
        c.create_text(
            20,
            222,
            text=f"Active Worker Threads ({len(worker_list)})",
            anchor="w",
            fill=TEXT_MUTED,
            font=("Segoe UI", 10, "bold"),
        )

        area_top = 260
        if not worker_list:
            empty_x1 = max(24, cx - 250)
            empty_x2 = min(w - 24, cx + 250)
            c.create_line(cx, bus_y, cx, area_top + 12, fill="#334155", width=2, dash=(4, 4), arrow=tk.LAST)
            draw_round_rect(
                c,
                empty_x1,
                area_top + 12,
                empty_x2,
                area_top + 126,
                radius=12,
                fill="#0D1628",
                outline="#334155",
                width=2,
            )
            c.create_text(
                cx,
                area_top + 48,
                text="No Worker Threads Active Yet",
                fill=TEXT_PRIMARY,
                font=("Segoe UI", 13, "bold"),
            )
            c.create_text(
                cx,
                area_top + 84,
                text="Open a GUI or CLI client and connect to see a dedicated Worker Thread appear here in real time.",
                width=(empty_x2 - empty_x1) - 40,
                justify="center",
                fill=TEXT_MUTED,
                font=("Segoe UI", 10),
            )
            return

        cols = 2 if len(worker_list) <= 4 else 3
        max_visible = cols * 3
        visible_workers = worker_list[:max_visible]
        overflow = len(worker_list) - len(visible_workers)

        pad_x = 18
        gap_x = 14
        gap_y = 14
        card_w = (w - (2 * pad_x) - ((cols - 1) * gap_x)) / cols
        avail_h = max(120, h - area_top - (34 if overflow > 0 else 16))
        rows = (len(visible_workers) + cols - 1) // cols
        card_h = max(98, min(124, (avail_h - ((rows - 1) * gap_y)) / rows))

        # Horizontal distribution bus line across active top-row cards
        top_count = min(cols, len(visible_workers))
        first_cx = pad_x + card_w / 2
        last_cx = pad_x + (top_count - 1) * (card_w + gap_x) + card_w / 2
        if top_count > 1:
            c.create_line(min(cx, first_cx), bus_y, max(cx, last_cx), bus_y, fill="#475569", width=2)

        for idx, worker in enumerate(visible_workers):
            row = idx // cols
            col = idx % cols
            x1 = pad_x + col * (card_w + gap_x)
            y1 = area_top + row * (card_h + gap_y)
            x2 = x1 + card_w
            y2 = y1 + card_h
            card_cx = (x1 + x2) / 2

            if row == 0:
                c.create_line(card_cx, bus_y, card_cx, y1, fill=worker["color"], width=2, arrow=tk.LAST)

            flashing = now < worker["flash_until"]
            fill_col = "#16243D" if flashing else "#101B30"
            draw_round_rect(
                c,
                x1,
                y1,
                x2,
                y2,
                radius=10,
                fill=fill_col,
                outline=worker["color"],
                width=2,
            )

            # Header row: Worker-N & TID
            c.create_text(
                x1 + 12,
                y1 + 18,
                text=worker["name"],
                anchor="w",
                fill=TEXT_PRIMARY,
                font=("Segoe UI", 11, "bold"),
            )
            c.create_text(
                x2 - 12,
                y1 + 18,
                text=f"TID: {worker['tid']}",
                anchor="e",
                fill=TEXT_MUTED,
                font=("Consolas", 9),
            )

            # Nickname + IP
            user_text = f"User: {worker['nick'] or 'Pending...'}  ({worker['addr']})"
            c.create_text(
                x1 + 12,
                y1 + 40,
                text=user_text,
                anchor="w",
                width=card_w - 24,
                fill="#E2E8F0",
                font=("Segoe UI", 10, "bold"),
            )

            # Status pill
            pill_w = min(132, card_w - 24)
            draw_round_rect(c, x1 + 12, y1 + 54, x1 + 12 + pill_w, y1 + 74, radius=6, fill=worker["color"], outline="")
            c.create_text(
                x1 + 12 + pill_w / 2,
                y1 + 64,
                text=worker["status"],
                fill="#07101E",
                font=("Segoe UI", 8, "bold"),
            )

            # Plain-English current action
            c.create_text(
                x1 + 12,
                y1 + 79,
                text=worker["detail"],
                anchor="nw",
                width=card_w - 24,
                fill=TEXT_MUTED,
                font=("Segoe UI", 9),
            )

        if overflow > 0:
            c.create_text(
                cx,
                h - 14,
                text=f"+ {overflow} more active Worker Threads running concurrently",
                fill=ACCENT_BLUE,
                font=("Segoe UI", 10, "bold"),
            )

    def on_close(self):
        if self.closing:
            return
        self.closing = True
        self.stop_server_thread()
        if self.server_thread is not None and self.server_thread.is_alive():
            self.server_thread.join(timeout=1.5)
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def run_server_gui(host="0.0.0.0", port=5555):
    root = ctk.CTk()
    ServerVisualizerApp(root, host=host, port=port)
    root.mainloop()


def parse_args():
    parser = argparse.ArgumentParser(description="Multi-Client TCP Chat Server Visualizer GUI")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=5555, help="TCP port (default: 5555)")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_server_gui(host=args.host, port=args.port)
