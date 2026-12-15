import argparse
import socket
import sys
import threading
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk

# --- CONFIGURATION ---
# Change this or pass --host <SERVER_IP> for the live demo on lab PCs.
SERVER_IP = '127.0.0.1'
PORT = 5555


class ChatClient:
    def __init__(self, root, host=SERVER_IP, port=PORT):
        self.root = root
        self.host = host
        self.port = port
        self.nick = None
        self._recv_buffer = ""
        self._closing = False

        self.root.title("PDC Chat App")
        self.root.geometry("520x620")
        ctk.set_appearance_mode("Dark")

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
        welcome_line = self._login_loop(initial_prompt)
        if not self.nick:
            self._close_socket()
            self.root.destroy()
            sys.exit(0)

        self.root.title(f"PDC Chat App - {self.nick}")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # --- GUI SETUP ---
        self.chat_area = ctk.CTkTextbox(root, width=500, height=500, state="disabled")
        self.chat_area.pack(pady=10, padx=10, fill="both", expand=True)

        self.bottom_frame = ctk.CTkFrame(root)
        self.bottom_frame.pack(fill="x", padx=10, pady=(0, 10))

        self.msg_entry = ctk.CTkEntry(
            self.bottom_frame,
            placeholder_text="Type message, /msg <user> <text>, /nick <name>, /quit...",
        )
        self.msg_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.msg_entry.bind("<Return>", self.send_message)

        self.send_btn = ctk.CTkButton(self.bottom_frame, text="Send", width=80, command=self.send_message)
        self.send_btn.pack(side="right")

        if welcome_line:
            self._append_message(welcome_line)

        # --- START RECEIVING THREAD ---
        threading.Thread(target=self.receive_messages, daemon=True).start()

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

    def _login_loop(self, initial_prompt):
        """Prompt for a unique nickname and retry cleanly if the server rejects it."""
        prompt_text = initial_prompt
        while True:
            dialog = ctk.CTkInputDialog(text=prompt_text, title="Login")
            entered = dialog.get_input()
            if entered is None:
                return None

            candidate = entered.strip()
            if not candidate:
                prompt_text = "Nickname cannot be empty.\nEnter your nickname:"
                continue

            try:
                self.sock.sendall(f"{candidate}\n".encode('utf-8'))
                reply = self._recv_line()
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

    def _append_message(self, line):
        """Append a line to the chat box on the Tk main thread."""
        if self._closing:
            return

        rename_prefix = f"[Server] * {self.nick} is now known as "
        if self.nick and line.startswith(rename_prefix) and line.endswith("."):
            updated_nick = line[len(rename_prefix):-1]
            if updated_nick:
                self.nick = updated_nick
                self.root.title(f"PDC Chat App - {self.nick}")

        try:
            self.chat_area.configure(state="normal")
            self.chat_area.insert(tk.END, f"{line}\n")
            self.chat_area.see(tk.END)
            self.chat_area.configure(state="disabled")
        except tk.TclError:
            pass

    def _handle_disconnect(self):
        """Disable sending and notify the user on the Tk main thread."""
        if self._closing:
            return
        try:
            self.chat_area.configure(state="normal")
            self.chat_area.insert(tk.END, "\n[!] Connection closed by server.\n")
            self.chat_area.see(tk.END)
            self.chat_area.configure(state="disabled")
            self.send_btn.configure(state="disabled")
            self.msg_entry.configure(state="disabled", placeholder_text="Disconnected from server.")
        except tk.TclError:
            pass

    def receive_messages(self):
        """Background receiver thread that schedules GUI updates onto the main thread."""
        try:
            while not self._closing:
                line = self._recv_line()
                if line is None:
                    break
                try:
                    self.root.after(0, self._append_message, line)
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
        except OSError:
            self.msg_entry.delete(0, tk.END)
            self._handle_disconnect()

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
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    root = ctk.CTk()
    app = ChatClient(root, host=args.host, port=args.port)
    root.mainloop()
