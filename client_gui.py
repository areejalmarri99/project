"""Graphical chat client (Tkinter).

Tkinter widgets may only be touched from the main thread, so all network
reading happens in a background thread that puts each server message on a
queue. The GUI polls that queue every few milliseconds and updates the window,
which keeps the interface responsive while waiting for the network.
"""

import argparse
import queue
import socket
import threading
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

import protocol as p

POLL_INTERVAL_MS = 50

# Local events produced by the network thread (not part of the wire protocol)
CONNECTED = "CONNECTED"
CONNECT_FAILED = "CONNECT_FAILED"
DISCONNECTED = "DISCONNECTED"


class Connection:
    """A TCP connection whose incoming messages are delivered to a queue."""

    def __init__(self, events: queue.Queue):
        self._events = events
        self._sock: socket.socket | None = None

    def open(self, host: str, port: int) -> None:
        """Connect in the background so the window never freezes."""
        threading.Thread(target=self._run, args=(host, port), daemon=True).start()

    def send(self, command: str, payload: str = "") -> None:
        if self._sock is None:
            return
        try:
            self._sock.sendall(p.encode(command, payload))
        except OSError:
            pass  # the reader thread reports the disconnect

    def close(self) -> None:
        if self._sock is None:
            return
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._sock.close()

    def _run(self, host: str, port: int) -> None:
        try:
            self._sock = socket.create_connection((host, port), timeout=5)
            self._sock.settimeout(None)
        except OSError as error:
            self._events.put((CONNECT_FAILED, str(error)))
            return
        self._events.put((CONNECTED, f"{host}:{port}"))
        try:
            with self._sock.makefile("r", encoding=p.ENCODING) as reader:
                for line in reader:
                    self._events.put(p.decode(line))
        except OSError:
            pass
        self._events.put((DISCONNECTED, ""))


class LoginView(ttk.Frame):
    def __init__(self, master, host: str, port: int, on_join):
        super().__init__(master, padding=24)
        self._on_join = on_join
        self.host = tk.StringVar(value=host)
        self.port = tk.StringVar(value=str(port))
        self.username = tk.StringVar()

        ttk.Label(self, text="SE239 Chat", style="Title.TLabel").grid(row=0, column=0, columnspan=2, pady=(0, 16))
        for row, (label, var) in enumerate([("Server", self.host), ("Port", self.port), ("Username", self.username)], 1):
            ttk.Label(self, text=label).grid(row=row, column=0, sticky="w", pady=4)
            entry = ttk.Entry(self, textvariable=var, width=24)
            entry.grid(row=row, column=1, sticky="ew", pady=4)
        self.username_entry = entry
        entry.bind("<Return>", lambda _: self._submit())

        self.join_button = ttk.Button(self, text="Join chat", command=self._submit)
        self.join_button.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(12, 4))
        self.status = ttk.Label(self, text="", style="Error.TLabel", wraplength=280)
        self.status.grid(row=5, column=0, columnspan=2)
        self.columnconfigure(1, weight=1)

    def _submit(self) -> None:
        name = self.username.get().strip()
        if not name:
            self.show_error("Please enter a username.")
            return
        try:
            port = int(self.port.get())
        except ValueError:
            self.show_error("Port must be a number.")
            return
        self.set_busy(True)
        self._on_join(self.host.get().strip(), port, name)

    def set_busy(self, busy: bool) -> None:
        self.join_button.configure(state="disabled" if busy else "normal")
        if busy:
            self.status.configure(text="Connecting...", style="Muted.TLabel")

    def show_error(self, message: str) -> None:
        self.set_busy(False)
        self.status.configure(text=message, style="Error.TLabel")
        self.username_entry.focus_set()
        self.username_entry.select_range(0, "end")


class ChatView(ttk.Frame):
    def __init__(self, master, on_send, on_leave):
        super().__init__(master, padding=8)
        self._on_send = on_send

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 6))
        self.title = ttk.Label(header, text="", style="Header.TLabel")
        self.title.pack(side="left")
        self.leave_button = ttk.Button(header, text="Leave", command=on_leave)
        self.leave_button.pack(side="right")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.log = ScrolledText(body, wrap="word", state="disabled", height=14, width=40,
                                font=("DejaVu Sans", 10), relief="flat", padx=6, pady=6)
        self.log.pack(side="left", fill="both", expand=True)
        self.log.tag_configure("me", foreground="#1f6feb", font=("DejaVu Sans", 10, "bold"))
        self.log.tag_configure("sender", font=("DejaVu Sans", 10, "bold"))
        self.log.tag_configure("info", foreground="#6e7781", font=("DejaVu Sans", 10, "italic"))
        self.log.tag_configure("error", foreground="#cf222e")

        sidebar = ttk.Frame(body, padding=(8, 0, 0, 0))
        sidebar.pack(side="right", fill="y")
        self.users_label = ttk.Label(sidebar, text="Online", style="Header.TLabel")
        self.users_label.pack(anchor="w")
        self.users = tk.Listbox(sidebar, width=14, relief="flat", activestyle="none", font=("DejaVu Sans", 10))
        self.users.pack(fill="y", expand=True)

        footer = ttk.Frame(self)
        footer.pack(fill="x", pady=(6, 0))
        self.message = ttk.Entry(footer)
        self.message.pack(side="left", fill="x", expand=True)
        self.message.bind("<Return>", lambda _: self._submit())
        self.send_button = ttk.Button(footer, text="Send", command=self._submit)
        self.send_button.pack(side="right", padx=(6, 0))

    def _submit(self) -> None:
        text = self.message.get().strip()
        if text:
            self._on_send(text)
            self.message.delete(0, "end")

    def append(self, text: str, tag: str = "", sender: str = "", sender_tag: str = "sender") -> None:
        self.log.configure(state="normal")
        if sender:
            self.log.insert("end", f"{sender}: ", sender_tag)
        self.log.insert("end", text + "\n", tag)
        self.log.configure(state="disabled")
        self.log.see("end")

    def set_users(self, names: list[str]) -> None:
        self.users.delete(0, "end")
        for name in names:
            self.users.insert("end", name)
        self.users_label.configure(text=f"Online ({len(names)})")

    def disable(self) -> None:
        for widget in (self.message, self.send_button, self.leave_button):
            widget.configure(state="disabled")


class ChatApp(tk.Tk):
    def __init__(self, host: str, port: int):
        super().__init__()
        self.title("SE239 Chat")
        self.geometry("560x460")
        self.minsize(420, 320)
        self._configure_styles()

        self.events: queue.Queue = queue.Queue()
        self.connection: Connection | None = None
        self.username: str | None = None
        self._pending_name = ""

        self.login_view = LoginView(self, host, port, on_join=self._join)
        self.chat_view = ChatView(self, on_send=self._send, on_leave=self._leave)
        self.login_view.pack(expand=True)
        self.login_view.username_entry.focus_set()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(POLL_INTERVAL_MS, self._poll_events)

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Title.TLabel", font=("DejaVu Sans", 16, "bold"))
        style.configure("Header.TLabel", font=("DejaVu Sans", 10, "bold"))
        style.configure("Error.TLabel", foreground="#cf222e")
        style.configure("Muted.TLabel", foreground="#6e7781")
        self.configure(background=style.lookup("TFrame", "background"))

    # ---- user actions ----------------------------------------------------

    def _join(self, host: str, port: int, name: str) -> None:
        self._pending_name = name
        if self.connection is None:
            self.connection = Connection(self.events)
            self.connection.open(host, port)  # JOIN is sent once CONNECTED arrives
        else:
            self.connection.send(p.JOIN, name)

    def _send(self, text: str) -> None:
        if text == "/list":
            self.connection.send(p.LIST)
        elif text == "/quit":
            self._leave()
        else:
            self.connection.send(p.MSG, text)

    def _leave(self) -> None:
        self.connection.send(p.QUIT)

    def _on_close(self) -> None:
        if self.connection:
            self.connection.send(p.QUIT)
            self.connection.close()
        self.destroy()

    # ---- network events (always handled on the main thread) -------------

    def _poll_events(self) -> None:
        while True:
            try:
                command, payload = self.events.get_nowait()
            except queue.Empty:
                break
            self._handle(command, payload)
        self.after(POLL_INTERVAL_MS, self._poll_events)

    def _handle(self, command: str, payload: str) -> None:
        if command == CONNECTED:
            self.connection.send(p.JOIN, self._pending_name)
        elif command == CONNECT_FAILED:
            self.connection = None
            self.login_view.show_error(f"Could not connect: {payload}")
        elif command == p.WELCOME:
            self._enter_chat(payload)
        elif command == p.ERROR:
            if self.username is None:
                self.login_view.show_error(payload)
            else:
                self.chat_view.append(payload, "error")
        elif command == p.CHAT:
            sender, _, text = payload.partition(" ")
            self.chat_view.append(text, sender=sender, sender_tag="me" if sender == self.username else "sender")
        elif command == p.INFO:
            self.chat_view.append(payload, "info")
            self.connection.send(p.LIST)  # someone joined or left: refresh the list
        elif command == p.USERS:
            self.chat_view.set_users(payload.split(",") if payload else [])
        elif command == p.BYE:
            self.chat_view.append("You left the chat.", "info")
            self.chat_view.set_users([])
            self.chat_view.disable()
            self.connection.close()
        elif command == DISCONNECTED:
            self._on_disconnected()

    def _enter_chat(self, payload: str) -> None:
        self.username, _, online = payload.partition(" ")
        self.title(f"SE239 Chat - {self.username}")
        self.login_view.pack_forget()
        self.chat_view.pack(fill="both", expand=True)
        self.chat_view.title.configure(text=f"Logged in as {self.username}")
        self.chat_view.append(f"Welcome, {self.username}! {online} user(s) online.", "info")
        self.chat_view.message.focus_set()
        self.connection.send(p.LIST)

    def _on_disconnected(self) -> None:
        if self.username is None:
            self.connection = None
            self.login_view.show_error("The server closed the connection.")
        elif str(self.chat_view.send_button["state"]) != "disabled":
            self.chat_view.append("Connection to the server was lost.", "error")
            self.chat_view.set_users([])
            self.chat_view.disable()


def main() -> None:
    parser = argparse.ArgumentParser(description="SE239 chat client (GUI)")
    parser.add_argument("--host", default=p.DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=p.DEFAULT_PORT)
    args = parser.parse_args()
    ChatApp(args.host, args.port).mainloop()


if __name__ == "__main__":
    main()
