# Personal study plan

Documentation review, a code walkthrough and an independently implemented change remain pending.

## Learn the model

A WebSocket keeps a two-way connection open. A broadcast sends one state update to every connected player in a room. A revision is the number attached to the latest state change. The server decides whether a move is allowed. The terminal displays its decision.

## Read the source in order

1. Read `gridmatch/game.py`. Draw the board and follow the nine winning squares. Explain why cells 3, 4, 7 and 8 do not form one.
2. Read `gridmatch/server.py`. Find the lock, the transition and the two outgoing queues. Identify which functions can await and which must finish atomically.
3. Read `gridmatch/client.py`. Track both clients' snapshots. Identify where the client checks revision order and how it privately reconnects.
4. Read `gridmatch/demo.py` and compare the [recorded events](demo.txt) with the state machine. Explain which information should never appear in a receipt.
5. Read `tests/test_network.py`. Distinguish a real protocol connection from a unit-level call into the game model.

## Predict before running

- Start with revision 2 after both joins. What two error codes could Jade receive in a simultaneous opening attempt? Which board is possible in both cases?
- After one accepted move, Jade disconnects and resumes. Predict the board, revision and active player after each event.
- Play the cells 0 through 15 in order. Which columns belong to each player? Explain why no winning square appears.

## Debugging exercises

Run the [verification commands](verification.md). Use a breakpoint in `Game.move` and inspect only the board, revision and turn. Avoid displaying private admission frames.

- Trace the duplicate and conflict branches. Explain how changing the order of replay and stale checks affects the returned error.
- Find the race between two attempts to reconnect one disconnected seat. Identify the exact state change that rejects the second claimant.
- In a private exercise, intentionally remove one square from the winning geometry. Predict which unit assertion fails, run it and restore the original implementation.

## Interview questions

- Why does a turn check alone fail to reject every delayed command?
- What happens if a client stops reading broadcasts?
- Why send a complete snapshot after a disconnect?
- What data would a durable multi-process game service have to coordinate?
- How does explicit leave differ from a network interruption?

## Reserved exercise

**Reserved independent challenge:** Add a read-only spectator mode with explicit permission and synchronization tests.

The challenge is unimplemented. Complete it yourself and keep an explanation and focused tests as evidence of personal learning.
