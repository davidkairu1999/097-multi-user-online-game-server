"""The authoritative state machine. Only the room host invokes these operations."""

import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass, field
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, TypeAdapter, field_validator

PLAYERS = ("Amber", "Jade")
SQUARES = tuple((i, i + 1, i + 4, i + 5) for i in range(11) if i % 4 < 3)


class Denied(Exception):
    """Only fixed error codes are sent to clients."""


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    room: str = Field(pattern=r"^[a-z]{1,12}$")


class Join(Message):
    op: Literal["join"]


class Resume(Message):
    op: Literal["resume"]
    player: Literal["Amber", "Jade"]
    ticket: SecretStr = Field(min_length=43, max_length=43)

    @field_validator("ticket")
    @classmethod
    def valid_shape(cls, value):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", value.get_secret_value()):
            raise ValueError("invalid credential format")
        return value


class Move(Message):
    op: Literal["move"]
    revision: int = Field(ge=0, le=2**31 - 1)
    action: int = Field(ge=1, le=9999)
    cell: int = Field(ge=0, le=15)


class Leave(Message):
    op: Literal["leave"]


MESSAGES = TypeAdapter(Annotated[Join | Resume | Move | Leave, Field(discriminator="op")])


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def parse(raw):
    if not isinstance(raw, str) or len(raw) > 1024:
        raise Denied("invalid")
    try:
        return MESSAGES.validate_python(json.loads(raw, object_pairs_hook=unique))
    except (ValueError, RecursionError):
        raise Denied("invalid") from None


def digest(ticket: str):
    return hashlib.sha256(ticket.encode()).digest()


@dataclass
class Seat:
    peer: object | None
    verifier: bytes = field(repr=False)


class Game:
    def __init__(self, name: str, deadline: float):
        self.name = name
        self.deadline = deadline
        self.seats: dict[str, Seat] = {}
        self.cells = ["."] * 16
        self.turn = PLAYERS[0]
        self.revision = 0
        self.played: dict[tuple[str, int], tuple[int, int]] = {}
        self.winner = None
        self.closed = False

    def status(self):
        if self.closed:
            return "closed"
        if self.winner:
            return "won"
        if len(self.played) == 16:
            return "draw"
        if len(self.seats) < 2:
            return "waiting"
        if any(s.peer is None for s in self.seats.values()):
            return "paused"
        return "active"

    def snapshot(self):
        status = self.status()
        return {
            "event": "state",
            "room": self.name,
            "revision": self.revision,
            "status": status,
            "board": "".join(self.cells),
            "winner": self.winner,
            "turn": self.turn if status == "active" else None,
            "online": [player for player, s in self.seats.items() if s.peer is not None],
        }

    def verify_room(self, cmd, now):
        if self.closed or now >= self.deadline:
            raise Denied("expired")
        if cmd.room != self.name:
            raise Denied("cross_room")

    def attach(self, cmd: Join | Resume, peer, now):
        self.verify_room(cmd, now)
        if any(seat.peer is peer for seat in self.seats.values()):
            raise Denied("already_joined")
        if isinstance(cmd, Join):
            if len(self.seats) == 2:
                raise Denied("full")
            player = PLAYERS[len(self.seats)]
        elif isinstance(cmd, Resume):
            player = cmd.player
            seat = self.seats.get(player)
            if (
                seat is None
                or seat.peer is not None
                or not hmac.compare_digest(seat.verifier, digest(cmd.ticket.get_secret_value()))
            ):
                raise Denied("unauthorized")
        else:
            raise Denied("join_first")
        # The raw credential is only sent once, privately, to this connection.
        ticket = secrets.token_urlsafe(32)
        self.seats[player] = Seat(peer, digest(ticket))
        self.revision += 1
        return player, ticket

    def disconnect(self, peer):
        for seat in self.seats.values():
            if seat.peer is peer:
                seat.peer = None
                self.revision += 1
                return True
        return False

    def move(self, cmd: Move, peer, now):
        self.verify_room(cmd, now)
        player = next((p for p, s in self.seats.items() if s.peer is peer), None)
        if player is None:
            raise Denied("unauthorized")
        action = (player, cmd.action)
        signature = (cmd.revision, cmd.cell)
        if action in self.played:
            raise Denied("duplicate" if self.played[action] == signature else "conflict")
        if cmd.revision != self.revision:
            raise Denied("stale")
        if self.status() != "active":
            raise Denied("inactive")
        if self.turn != player:
            raise Denied("turn")
        if self.cells[cmd.cell] != ".":
            raise Denied("occupied")
        self.played[action] = signature
        self.cells[cmd.cell] = player[0]
        if any(all(self.cells[i] == player[0] for i in group) for group in SQUARES):
            self.winner = player
        self.turn = PLAYERS[1] if player == PLAYERS[0] else PLAYERS[0]
        self.revision += 1

    def retire(self):
        self.seats.clear()
        self.closed = True
        self.revision += 1
