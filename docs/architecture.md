# Rooms, turns and reconnects

## Process model

The CLI starts one asyncio WebSocket server and two separate client connections. Frames traverse an actual IPv4 loopback TCP listener on an OS-assigned port. All three endpoints live in one process. The server has its own authoritative board. Clients keep distinct copies updated only by received messages.

~~~text
Amber socket ─┐
              ├─ room lock → validate → mutate once → enqueue full snapshots
 Jade socket ─┘                                          ↓
                       independent bounded sender per connection
~~~

The lobby maps room names to a game and an asyncio lock. Lookup and creation are synchronous on one event loop. Within each room, command handling, disconnect and expiry run under that room's lock. A transition does not await network I/O. It queues events in the same order as state changes. Separate writers isolate slow peers. A full outbox cancels that writer and disconnects the affected client.

The game holds a sixteen-element cell array, two seats, a turn, an optional winner, a revision and a map of accepted move identifiers. A cell is `.`, `A` or `J`. For each of nine valid upper-left positions, the four offsets are 0, 1, 4 and 5. Row boundaries prevent wrapping. A winning square takes precedence over a full-board draw.

## Wire contract

Connect to `/game` on the owned loopback listener. The protocol accepts JSON text objects. Each has an `op` and a room label of one to twelve lowercase ASCII letters. Binary messages, duplicate keys, unknown fields and incorrect JSON types are rejected. Browser origins are refused. The clients bypass environment proxies.

| Operation | Additional fields | Effect |
| --- | --- | --- |
| `join` | None | Create or join a room. The server assigns Amber first, then Jade. A disconnected seat stays reserved. |
| `resume` | Player and disposable ticket from the previous private welcome | Reclaim the matching disconnected seat, rotate its credential and receive a fresh snapshot. |
| `move` | Integer `action` from 1 to 9999, current integer `revision` and integer `cell` from 0 to 15 | Apply one authorized placement, then broadcast. |
| `leave` | None | End the room, revoke both seats and close both connections. |

For example, at revision 2 with both clients joined, Amber can submit one public move.

~~~json
{"op":"move","room":"garden","revision":2,"action":1,"cell":0}
~~~

`welcome` is private to the joining connection. The server draws a fresh disposable value from the system random source and retains a SHA-256 verifier. A resume compares the supplied verifier in constant time and rejects a seat already online. Only the server-assigned seat may move on a socket. The local client keeps the admission value in memory, redacts its representation and clears it when the match closes. No credentials enter the public snapshot, demonstration, URL or terminal output. Wire logging is disabled.

`state` contains room, revision, sixteen-character board, status, online players, turn and winner. Status is waiting, active, paused, won or draw. A terminal result survives a disconnect. `error` contains a fixed code. `ended` gives room, revision and a reason of leave, expired or shutdown. Errors do not echo user data.

## Serialization and recovery

Joining, disconnecting, resuming, accepting a move and retiring a room each advance that game's revision once. Rejections never advance it. A fresh game can reuse a retired room name, but no previous session can act in that game.

The replay key combines the server-assigned seat and action number. An accepted action records its revision and cell. Repeating the same pair is a duplicate. Changing either field under that key is a conflict. The log holds at most sixteen entries. Only successful moves consume keys. New actions must match the current revision, target the bound room and an empty cell, and come from the active player while both seats are online.

Two clients can submit against the same revision. If Jade arrives first on Amber's turn, Jade receives `turn`. If Amber moves first, Jade receives `stale`. Either ordering commits exactly one move. The losing client can receive the error and the broadcast in either order.

A disconnect preserves the board and pauses an unfinished two-player match. The other player receives a snapshot. A successful resume rotates the credential and sends the full current snapshot to both clients. Losing the private response after rotation can leave that seat unavailable until the room ends. There is no durable session recovery after a server restart.

## Bounds and trust

| Resource | Bound |
| --- | --- |
| Rooms and live application handlers | 8 rooms, 24 handlers |
| Lifetime | 120 seconds per room, 90 per connection, 5 seconds to send the first command |
| Input | 64 messages per connection, 1,024 bytes per message, inbound frame high-water mark of 8 |
| Output | 16 queued events per connection and a one-second send deadline |
| Cleanup | Expiry checks every 50 ms, one-second WebSocket close timeout |

Room deadlines use monotonic time and are checked during transitions as well as during the sweep. Deadlines are cooperative. Scheduler delays and closing handshakes can add elapsed time. These are application bounds, not operating-system connection limits.

This exercise assumes a trusted local machine and plaintext loopback transport. It does not provide TLS, durable accounts, public matchmaking, abuse protection against an untrusted host, chat or payments. Never use real personal identifiers.
