# Project 7: Multi-Client TCP Chat Server
**Course:** Parallel and Distributed Computing
**CLO 5 Target:** Framework – TCP sockets, client-server with one thread per client.

## Command List

| Command | Syntax | Description |
| :--- | :--- | :--- |
| **/nick** | `/nick <name>` | Sets or changes the user's display name (1–32 chars, no spaces, cannot start with `/`). Refuses names already in use (case-insensitive). |
| **/msg** | `/msg <name> <text>` | Sends a private message to the specified user (case-insensitive match) and echoes `[PM to <name>]` to the sender. Returns an error if the target user is offline or self-targeted. |
| **/quit** | `/quit` | Disconnects the client cleanly, closes the socket, and broadcasts `[Server] * <name> has left the chat.` to remaining users. |
| *(none)* | `<text>` | Any standard text typed without a command prefix is broadcast to all currently connected users. |
