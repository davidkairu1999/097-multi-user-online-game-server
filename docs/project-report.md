# Project 097 · Multi-User Online Game Server

## Goal

Implement a playable two-seat game where the server decides the board, active player and outcome. A client cannot claim a new identity on a move, skip a turn or overwrite a prior action.

## Decisions

The [protocol](architecture.md) uses small full-board snapshots. A per-room lock serializes moves, disconnects, reconnects and expiry. The writer for each connection has a bounded queue so a slow client cannot hold the room lock during network I/O. Seats persist across transport loss, while explicit leave retires the room and revokes both credentials.

## Evidence

The [demonstration](demo.txt) follows Amber and Jade from competing opening attempts through disconnect, credential rotation, synchronized recovery and an Amber win. A separate [verification suite](verification.md) checks draws, rejected actions and room isolation. Public receipts contain only board, status and operational observations.

## Limitations and handoff

The server and clients run on one trusted host in one event loop. Sessions are short-lived, volatile and unencrypted. A process restart loses every room. No public service, persistent identity, latency objective or anti-cheat guarantee is claimed. Personal review and the [independent learner exercise](learning-guide.md) remain pending.

## Draft résumé evidence

Built an AI-assisted two-player WebSocket game with authoritative state transitions, bounded room lifetimes and reconnect snapshots. Verified simultaneous turns, replay rejection and shared outcomes through distinct local client connections.
