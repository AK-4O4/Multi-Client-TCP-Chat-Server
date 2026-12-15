import argparse
import socket
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk

# --- CONFIGURATION ---
# Change this or pass --host <SERVER_IP> for the live demo on lab PCs.
SERVER_IP = '127.0.0.1'
PORT = 5555

BG_ROOT = "#0B1220"
BG_CARD = "#111C31"
BG_CANVAS = "#090F1B"
BORDER_CARD = "#243656"
TEXT_PRIMARY = "#F1F5F9"
TEXT_MUTED = "#94A3B8"
ACCENT_BLUE = "#38BDF8"
ACCENT_GREEN = "#10B981"
ACCENT_AMBER = "#F59E0B"
ACCENT_RED = "#EF4444"


def draw_round_rect(canvas, x1, y1, x2, y2, radius=10, **kwargs):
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


class ChatClient:
    def __init__(self, root, host=SERVER_IP, port=PORT, initial_nick=None):
        self.root = root
        self.host = host
        self.port = port
        self.nick = None
        self._recv_buffer = ""
        self._closing = False
        self._connected = False
        self._threads_visible = True

        self.main_tid = threading.get_ident()
        self.recv_tid = "Starting..."
        self.main_flash_until = 0.0
        self.recv_flash_until = 0.0
        self._has_active_flash = False
        self._redraw_pending = False

        self.root.title("PDC Chat Client")
        self.root.geometry("980x690")
        self.root.minsize(760, 560)
        ctk.set_appearance_mode("Dark")
        self.root.configure(fg_color=BG_ROOT)

        # --- NETWORKING SETUP ---
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.sock.connect((self.host, self.port))
            initial_prompt = self._recv_line()
            if initial_prompt is None:
                raise ConnectionError("Server closed connection during handshake.")
        except Exception as exc:
            self._close_socket()
            messagebox.showerror(
                "Connection Error",
                f"Could not connect to server at {self.host}:{self.port}\n({exc})",
            )
            self.root.destroy()
            sys.exit(1)

        # --- LOGIN PROMPT LOOP ---
        welcome_line = self._login_loop(initial_prompt, initial_nick=initial_nick)
        if not self.nick:
            self._close_socket()
            self.root.destroy()
            sys.exit(0)

        self._connected = True
        self.root.title(f"PDC Chat Client — {self.nick}")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # --- GUI SETUP ---
        self._build_ui()

        self._log_thread_event(
            "MAIN",
            f"Main/UI Thread (TID {self.main_tid}) built chat window for '{self.nick}'.",
        )
        if welcome_line:
            self._append_message(welcome_line)

        # --- START RECEIVING THREAD ---
        recv_thread = threading.Thread(
            target=self.receive_messages,
            name="Client-Receiver",
            daemon=True,
        )
        recv_thread.start()

        self.root.after(80, self._tick_visualizer)

    def _build_ui(self):
        # Top Header Bar
        header = ctk.CTkFrame(
            self.root,
            fg_color=BG_CARD,
            border_color=BORDER_CARD,
            border_width=1,
            corner_radius=12,
        )
        header.pack(fill="x", padx=12, pady=(12, 8))

        left_info = ctk.CTkFrame(header, fg_color="transparent")
        left_info.pack(side="left", padx=14, pady=10)

        self.title_label = ctk.CTkLabel(
            left_info,
            text=f"PDC Chat Client — {self.nick}",
            font=("Segoe UI", 17, "bold"),
            text_color=TEXT_PRIMARY,
        )
        self.title_label.pack(anchor="w")

        self.server_label = ctk.CTkLabel(
            left_info,
            text=f"Server: {self.host}:{self.port}  |  Dual-Thread TCP Client",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
        )
        self.server_label.pack(anchor="w")

        right_controls = ctk.CTkFrame(header, fg_color="transparent")
        right_controls.pack(side="right", padx=14, pady=10)

        self.conn_badge = ctk.CTkLabel(
            right_controls,
            text="● Connected",
            font=("Segoe UI", 12, "bold"),
            text_color=ACCENT_GREEN,
        )
        self.conn_badge.pack(side="left", padx=(0, 12))

        self.toggle_threads_btn = ctk.CTkButton(
            right_controls,
            text="Hide Threads",
            width=110,
            fg_color="#1E293B",
            hover_color="#334155",
            command=self.toggle_thread_panel,
        )
        self.toggle_threads_btn.pack(side="left")

        # Split Content Area
        self.content = ctk.CTkFrame(self.root, fg_color="transparent")
        self.content.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.content.columnconfigure(0, weight=56)
        self.content.columnconfigure(1, weight=44)
        self.content.rowconfigure(0, weight=1)

        # Left Panel: Chat Area + Input
        chat_card = ctk.CTkFrame(
            self.content,
            fg_color=BG_CARD,
            border_color=BORDER_CARD,
            border_width=1,
            corner_radius=12,
        )
        chat_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        ctk.CTkLabel(
            chat_card,
            text="Chat Room",
            font=("Segoe UI", 14, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=14, pady=(10, 4))

        self.chat_area = ctk.CTkTextbox(
            chat_card,
            fg_color=BG_CANVAS,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 12),
            wrap="word",
            state="disabled",
        )
        self.chat_area.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        bottom_frame = ctk.CTkFrame(chat_card, fg_color="transparent")
        bottom_frame.pack(fill="x", padx=12, pady=(0, 12))

        self.msg_entry = ctk.CTkEntry(
            bottom_frame,
            placeholder_text="Type message, /msg <user> <text>, /nick <name>, /quit...",
            height=36,
        )
        self.msg_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.msg_entry.bind("<Return>", self.send_message)

        self.send_btn = ctk.CTkButton(
            bottom_frame,
            text="Send",
            width=84,
            height=36,
            fg_color=ACCENT_BLUE,
            text_color="#07101E",
            hover_color="#0EA5E9",
            font=("Segoe UI", 12, "bold"),
            command=self.send_message,
        )
        self.send_btn.pack(side="right")

        # Right Panel: Live 2-Thread Visualizer
        self.thread_panel = ctk.CTkFrame(
            self.content,
            fg_color=BG_CARD,
            border_color=BORDER_CARD,
            border_width=1,
            corner_radius=12,
        )
        self.thread_panel.grid(row=0, column=1, sticky="nsew")

        ctk.CTkLabel(
            self.thread_panel,
            text="Live Client Threads (2 Threads)",
            font=("Segoe UI", 14, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w", padx=14, pady=(10, 4))

        self.thread_canvas = tk.Canvas(
            self.thread_panel,
            height=296,
            bg=BG_CANVAS,
            highlightthickness=1,
            highlightbackground=BORDER_CARD,
        )
        self.thread_canvas.pack(fill="x", padx=12, pady=(0, 8))
        self.thread_canvas.bind("<Configure>", self._on_canvas_resize)

        callout = ctk.CTkFrame(self.thread_panel, fg_color="#0D1628", corner_radius=8)
        callout.pack(fill="x", padx=12, pady=(0, 8))
        ctk.CTkLabel(
            callout,
            text=(
                "Why 2 threads? If recv() ran on the Main Thread, this window would "
                "freeze while waiting for messages."
            ),
            font=("Segoe UI", 11),
            text_color="#CBD5E1",
            justify="left",
            wraplength=360,
        ).pack(anchor="w", padx=10, pady=7)

        ctk.CTkLabel(
            self.thread_panel,
            text="Client Thread Activity Log",
            font=("Segoe UI", 12, "bold"),
            text_color=TEXT_MUTED,
        ).pack(anchor="w", padx=14, pady=(0, 4))

        self.thread_log = ctk.CTkTextbox(
            self.thread_panel,
            fg_color=BG_CANVAS,
            text_color="#CBD5E1",
            font=("Consolas", 10),
            wrap="word",
            state="disabled",
        )
        self.thread_log.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    def toggle_thread_panel(self):
        if self._threads_visible:
            self._threads_visible = False
            self.thread_panel.grid_remove()
            self.content.columnconfigure(1, weight=0)
            self.toggle_threads_btn.configure(text="Show Threads")
        else:
            self._threads_visible = True
            self.content.columnconfigure(1, weight=44)
            self.thread_panel.grid(row=0, column=1, sticky="nsew")
            self.toggle_threads_btn.configure(text="Hide Threads")
            self._on_canvas_resize()

    def _on_canvas_resize(self, _event=None):
        if not self._redraw_pending:
            self._redraw_pending = True
            self.root.after(25, self._flush_redraw)

    def _flush_redraw(self):
        self._redraw_pending = False
        self._redraw_thread_canvas()

    def _recv_line(self):
        """Read a single newline-delimited UTF-8 line using the shared socket buffer."""
        while '\n' not in self._recv_buffer:
            chunk = self.sock.recv(4096)
            if not chunk:
                if self._recv_buffer:
                    line = self._recv_buffer.rstrip('\r')
                    self._recv_buffer = ""
                    return line
                return None
            self._recv_buffer += chunk.decode('utf-8', errors='replace')

        line, self._recv_buffer = self._recv_buffer.split('\n', 1)
        return line.rstrip('\r')

    def _drain_buffered_lines(self):
        lines = []
        while '\n' in self._recv_buffer:
            line, self._recv_buffer = self._recv_buffer.split('\n', 1)
            lines.append(line.rstrip('\r'))
        return lines

    def _try_register(self, candidate):
        self.sock.sendall(f"{candidate}\n".encode('utf-8'))
        return self._recv_line()

    def _login_loop(self, initial_prompt, initial_nick=None):
        """Register --nick if provided, or prompt with retry on duplicate/invalid names."""
        prompt_text = initial_prompt
        pending_nick = initial_nick.strip() if initial_nick else None

        while True:
            if pending_nick is not None:
                candidate = pending_nick
                pending_nick = None
            else:
                dialog = ctk.CTkInputDialog(text=prompt_text, title="Login")
                entered = dialog.get_input()
                if entered is None:
                    return None
                candidate = entered.strip()

            if not candidate:
                prompt_text = "Nickname cannot be empty.\nEnter your nickname:"
                continue

            try:
                reply = self._try_register(candidate)
            except OSError as exc:
                messagebox.showerror("Connection Error", f"Lost connection during login: {exc}")
                return None

            if reply is None:
                messagebox.showerror("Connection Error", "Server closed the connection during login.")
                return None

            if reply.startswith("Error:"):
                prompt_text = f"{reply}\nEnter your nickname:"
                continue

            if candidate.lower().startswith("/nick "):
                candidate = candidate.split(None, 1)[1].strip()
            self.nick = candidate
            return reply

    def _log_thread_event(self, tag, text):
        if self._closing:
            return
        ts = time.strftime("%H:%M:%S")
        try:
            self.thread_log.configure(state="normal")
            self.thread_log.insert(tk.END, f"[{ts}] [{tag}] {text}\n")
            line_count = int(self.thread_log.index("end-1c").split(".")[0])
            if line_count > 160:
                self.thread_log.delete("1.0", f"{line_count - 150}.0")
            self.thread_log.see(tk.END)
            self.thread_log.configure(state="disabled")
        except tk.TclError:
            pass

    def _append_message(self, line):
        """Append a line to the chat box on the Tk main thread."""
        if self._closing:
            return

        rename_prefix = f"[Server] * {self.nick} is now known as "
        if self.nick and line.startswith(rename_prefix) and line.endswith("."):
            updated_nick = line[len(rename_prefix):-1]
            if updated_nick:
                self.nick = updated_nick
                self.root.title(f"PDC Chat Client — {self.nick}")
                self.title_label.configure(text=f"PDC Chat Client — {self.nick}")

        try:
            self.chat_area.configure(state="normal")
            self.chat_area.insert(tk.END, f"{line}\n")
            self.chat_area.see(tk.END)
            self.chat_area.configure(state="disabled")
        except tk.TclError:
            pass

    def _on_receiver_started(self, tid):
        if self._closing:
            return
        self.recv_tid = tid
        self._log_thread_event(
            "CREATED",
            f"Receiver Thread (TID {tid}) started in background on recv().",
        )
        self._redraw_thread_canvas()

    def _on_message_received(self, line):
        if self._closing:
            return
        self._append_message(line)
        self.recv_flash_until = time.monotonic() + 0.75
        self._has_active_flash = True
        preview = line if len(line) <= 44 else f"{line[:41]}..."
        self._log_thread_event(
            "RECV->UI",
            f"Receiver Thread got \"{preview}\" -> handed off safely via root.after(0).",
        )
        self._redraw_thread_canvas()

    def _handle_disconnect(self):
        """Disable sending and notify the user on the Tk main thread."""
        if self._closing:
            return
        self._connected = False
        self._log_thread_event("STOPPED", f"Receiver Thread (TID {self.recv_tid}) exited after disconnect.")
        try:
            self.conn_badge.configure(text="● Disconnected", text_color=ACCENT_RED)
            self.chat_area.configure(state="normal")
            self.chat_area.insert(tk.END, "\n[!] Connection closed by server.\n")
            self.chat_area.see(tk.END)
            self.chat_area.configure(state="disabled")
            self.send_btn.configure(state="disabled")
            self.msg_entry.configure(state="disabled", placeholder_text="Disconnected from server.")
            self._redraw_thread_canvas()
        except tk.TclError:
            pass

    def receive_messages(self):
        """Background receiver thread that schedules GUI updates onto the main thread."""
        tid = threading.get_ident()
        try:
            self.root.after(0, self._on_receiver_started, tid)
        except tk.TclError:
            return

        for buffered in self._drain_buffered_lines():
            if self._closing:
                return
            try:
                self.root.after(0, self._on_message_received, buffered)
            except tk.TclError:
                return

        try:
            while not self._closing:
                line = self._recv_line()
                if line is None:
                    break
                try:
                    self.root.after(0, self._on_message_received, line)
                except tk.TclError:
                    break
        except OSError:
            pass

        if not self._closing:
            try:
                self.root.after(0, self._handle_disconnect)
            except tk.TclError:
                pass

    def send_message(self, event=None):
        """Send the entry text to the server, or trigger clean shutdown on /quit."""
        msg = self.msg_entry.get().strip()
        if not msg:
            return

        if msg.lower() == "/quit":
            self.on_close()
            return

        try:
            self.sock.sendall(f"{msg}\n".encode('utf-8'))
            self.msg_entry.delete(0, tk.END)
            self.main_flash_until = time.monotonic() + 0.75
            self._has_active_flash = True
            preview = msg if len(msg) <= 44 else f"{msg[:41]}..."
            self._log_thread_event(
                "SEND",
                f"Main/UI Thread sent \"{preview}\" over TCP socket.",
            )
            self._redraw_thread_canvas()
        except OSError:
            self.msg_entry.delete(0, tk.END)
            self._handle_disconnect()

    def _tick_visualizer(self):
        if self._closing:
            return
        now = time.monotonic()
        active = (now < self.main_flash_until) or (now < self.recv_flash_until)
        if self._has_active_flash and not active:
            self._has_active_flash = False
            self._redraw_thread_canvas()
        self.root.after(100, self._tick_visualizer)

    def _redraw_thread_canvas(self):
        if not self._threads_visible:
            return
        c = self.thread_canvas
        c.delete("all")

        w = max(c.winfo_width(), 360)
        h = max(c.winfo_height(), 292)
        now = time.monotonic()

        pad_x = 14
        card_w = w - (2 * pad_x)
        handoff_x = w - 58

        # 1. Thread 1: Main / UI Thread
        main_flashing = now < self.main_flash_until
        main_border = ACCENT_BLUE if main_flashing else "#3B82F6"
        main_fill = "#132944" if main_flashing else "#101C32"
        main_badge = "Sending over TCP!" if main_flashing else "Idle — Waiting for input"
        main_badge_col = ACCENT_BLUE if main_flashing else "#334155"

        draw_round_rect(c, pad_x, 10, w - pad_x, 96, radius=10, fill=main_fill, outline=main_border, width=2)
        c.create_text(
            pad_x + 12,
            25,
            text="Thread 1: Main / UI Thread",
            anchor="w",
            fill=TEXT_PRIMARY,
            font=("Segoe UI", 11, "bold"),
        )
        c.create_text(
            w - pad_x - 12,
            25,
            text=f"TID: {self.main_tid}",
            anchor="e",
            fill=TEXT_MUTED,
            font=("Consolas", 9),
        )
        c.create_text(
            pad_x + 12,
            48,
            text="Draws this window, reads your typing & sends messages.",
            anchor="w",
            width=card_w - 24,
            fill="#CBD5E1",
            font=("Segoe UI", 9),
        )
        draw_round_rect(c, pad_x + 12, 66, pad_x + 190, 88, radius=6, fill=main_badge_col, outline="")
        c.create_text(
            pad_x + 101,
            77,
            text=main_badge,
            fill="#07101E" if main_flashing else TEXT_PRIMARY,
            font=("Segoe UI", 8, "bold"),
        )

        # 2. Middle Row: TCP Socket Pill + Right-side Safe UI Handoff Arrow
        sock_x1 = pad_x + 8
        sock_x2 = max(sock_x1 + 150, w - 128)
        sock_cx = (sock_x1 + sock_x2) / 2
        sock_y1 = 128
        sock_y2 = 168

        # Down arrow: Thread 1 -> TCP Socket
        c.create_line(sock_cx, 96, sock_cx, sock_y1, fill=ACCENT_BLUE if main_flashing else "#64748B", width=2, arrow=tk.LAST)
        c.create_text(
            sock_cx + 8,
            112,
            text="sendall()",
            anchor="w",
            fill=ACCENT_BLUE if main_flashing else TEXT_MUTED,
            font=("Consolas", 9, "bold" if main_flashing else "normal"),
        )

        sock_border = ACCENT_GREEN if self._connected else ACCENT_RED
        draw_round_rect(c, sock_x1, sock_y1, sock_x2, sock_y2, radius=8, fill="#0E172A", outline=sock_border, width=2)
        c.create_text(
            sock_cx,
            (sock_y1 + sock_y2) / 2,
            text=f"TCP Socket ({self.host}:{self.port})",
            fill=TEXT_PRIMARY,
            font=("Segoe UI", 10, "bold"),
        )

        # Down arrow: TCP Socket -> Thread 2
        recv_flashing = now < self.recv_flash_until
        recv_arrow_col = ACCENT_GREEN if recv_flashing else "#64748B"
        c.create_line(sock_cx, sock_y2, sock_cx, 200, fill=recv_arrow_col, width=2, arrow=tk.LAST)
        c.create_text(
            sock_cx + 8,
            184,
            text="recv()",
            anchor="w",
            fill=ACCENT_GREEN if recv_flashing else TEXT_MUTED,
            font=("Consolas", 9, "bold" if recv_flashing else "normal"),
        )

        # Right-Side Upward Return Arrow: Thread 2 -> Thread 1 via root.after(0)
        handoff_col = ACCENT_GREEN if recv_flashing else "#475569"
        c.create_line(
            handoff_x,
            200,
            handoff_x,
            96,
            fill=handoff_col,
            width=2 if not recv_flashing else 3,
            dash=(4, 3),
            arrow=tk.LAST,
        )
        draw_round_rect(c, handoff_x - 48, 131, handoff_x + 44, 165, radius=6, fill="#0D1E22" if recv_flashing else "#0E172A", outline=handoff_col, width=1)
        c.create_text(
            handoff_x - 2,
            148,
            text="root.after(0)\nSafe UI Handoff",
            justify="center",
            fill=ACCENT_GREEN if recv_flashing else TEXT_MUTED,
            font=("Segoe UI", 8, "bold"),
        )

        # 3. Thread 2: Receiver Thread
        if not self._connected:
            recv_border = ACCENT_RED
            recv_fill = "#27141A"
            recv_badge = "Stopped (Disconnected)"
            recv_badge_col = ACCENT_RED
            recv_text_col = TEXT_PRIMARY
        elif recv_flashing:
            recv_border = ACCENT_GREEN
            recv_fill = "#122C2A"
            recv_badge = "Got reply! Updating UI safely"
            recv_badge_col = ACCENT_GREEN
            recv_text_col = "#07101E"
        else:
            recv_border = ACCENT_GREEN
            recv_fill = "#101C32"
            recv_badge = "Listening on recv()"
            recv_badge_col = "#1E3A3A"
            recv_text_col = "#A7F3D0"

        y2_top = 200
        y2_bot = min(h - 8, 286)
        draw_round_rect(c, pad_x, y2_top, w - pad_x, y2_bot, radius=10, fill=recv_fill, outline=recv_border, width=2)
        c.create_text(
            pad_x + 12,
            y2_top + 15,
            text="Thread 2: Receiver Thread (daemon)",
            anchor="w",
            fill=TEXT_PRIMARY,
            font=("Segoe UI", 11, "bold"),
        )
        c.create_text(
            w - pad_x - 12,
            y2_top + 15,
            text=f"TID: {self.recv_tid}",
            anchor="e",
            fill=TEXT_MUTED,
            font=("Consolas", 9),
        )
        c.create_text(
            pad_x + 12,
            y2_top + 38,
            text="Listens in background so incoming messages never freeze UI.",
            anchor="w",
            width=card_w - 24,
            fill="#CBD5E1",
            font=("Segoe UI", 9),
        )
        draw_round_rect(c, pad_x + 12, y2_top + 56, pad_x + 210, y2_top + 78, radius=6, fill=recv_badge_col, outline="")
        c.create_text(
            pad_x + 111,
            y2_top + 67,
            text=recv_badge,
            fill=recv_text_col,
            font=("Segoe UI", 8, "bold"),
        )

    def _close_socket(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def on_close(self):
        """Send /quit best-effort, close the socket, and destroy the GUI window."""
        if self._closing:
            return
        self._closing = True
        try:
            self.sock.sendall(b"/quit\n")
        except OSError:
            pass
        self._close_socket()
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def parse_args():
    parser = argparse.ArgumentParser(description="Multi-Client TCP Chat GUI Client")
    parser.add_argument("--host", default=SERVER_IP, help=f"Server IP/hostname (default: {SERVER_IP})")
    parser.add_argument("--port", type=int, default=PORT, help=f"Server TCP port (default: {PORT})")
    parser.add_argument("--nick", default=None, help="Optional nickname to register automatically")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    root = ctk.CTk()
    app = ChatClient(root, host=args.host, port=args.port, initial_nick=args.nick)
    root.mainloop()
