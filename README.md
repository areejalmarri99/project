# SE239 Network Programming: Multi-Client Chat

A TCP chat application in Python, using only the standard library. One server
accepts many clients at once. Each client must **log in (join) with a unique
username** before it can chat.

## Team

| Name | GitHub | Contribution |
|------|--------|--------------|
| Madhawi | malbakr25 | Server (`server.py`), evidence (`docs/`) |
| Felwa | felwaalsabi | Client (`client.py`), `.gitignore` |
| Reema | ralmohaya | Protocol (`protocol.py`) |
| Munirah | mbinmoammar | Tests (`tests/test_server.py`) |
| Nora | nalrugaib | README |

## Requirements

- Python 3.10 or newer (no third-party packages)
- Tkinter for the GUI client. It ships with the python.org installers for
  Windows and macOS. On Ubuntu/Debian: `sudo apt install python3-tk`

## Running

Start the server (default `127.0.0.1:5050`):

```bash
python3 server.py
```

Start as many GUI clients as you like (one window each):

```bash
python3 client_gui.py
```

Enter a username and click **Join chat**. Type a message and press Enter or
**Send**. The **Online** panel lists everyone connected, and **Leave**
disconnects cleanly.

A terminal client is also available:

```bash
python3 client.py
```

To run across machines on the same network, start the server with
`--host 0.0.0.0` and connect clients with `--host <server-ip>`. Both programs
accept `--port`.

Inside either client:

| Input        | Action                       |
|--------------|------------------------------|
| any text     | send a chat message to all   |
| `/list`      | show who is online           |
| `/quit`      | leave the chat               |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests start a real server on a free port and connect real TCP clients.

## Design

```
client_gui.py ──TCP──┐
client_gui.py ──TCP──┼──> server.py (one thread per client, shared user registry)
client.py     ──TCP──┘
```

- **`protocol.py`**: the shared wire format. Every message is one UTF-8 line,
  `COMMAND [payload]\n`.
- **`server.py`**: `accept()` loop. Each connection gets its own thread. Logged-in
  users are stored in a dictionary protected by a lock. Each socket has its own
  send lock, so broadcasts from different threads never interleave.
- **`client.py`**: the main thread reads the keyboard and a background thread
  prints messages from the server.
- **`client_gui.py`**: Tkinter client. A background thread reads from the socket
  and puts each message on a `queue.Queue`. The Tk main loop checks the queue
  every 50 ms and updates the window. Tkinter is not thread-safe, so only the
  main thread touches widgets, and the window stays responsive while waiting
  for the network.

### Protocol

| Direction        | Message                    | Meaning                                  |
|------------------|----------------------------|------------------------------------------|
| client → server  | `JOIN <username>`          | log in (required first)                  |
| client → server  | `MSG <text>`               | send a chat message                      |
| client → server  | `LIST`                     | ask who is online                        |
| client → server  | `QUIT`                     | leave                                    |
| server → client  | `WELCOME <username> <n>`   | login accepted, `n` users online         |
| server → client  | `ERROR <reason>`           | e.g. name taken, invalid, not logged in  |
| server → client  | `CHAT <username> <text>`   | a chat message, broadcast to everyone    |
| server → client  | `INFO <text>`              | join/leave notifications                 |
| server → client  | `USERS <a,b,c>`            | reply to `LIST`                          |
| server → client  | `BYE`                      | reply to `QUIT`                          |

Usernames are 1 to 16 letters, digits or `_`, and must be unique.

## Milestones

See [docs/EVIDENCE.md](docs/EVIDENCE.md) for screenshots and the demo video.

- [x] **Week 6: First connection.** One client connects and exchanges a message.
- [x] **Week 8: Multiple clients.** Three clients are connected at once and the login/join step works.
