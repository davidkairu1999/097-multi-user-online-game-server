import json

import pytest

from gridmatch.game import Denied, Game, Move, parse
from gridmatch.server import Lobby


def join(name="garden"):
    return parse(json.dumps({"room": name, "op": "join"}))


def new_game():
    game = Game("garden", 100)
    users = (object(), object())
    for seat in users:
        game.attach(join(), seat, 1)
    return game, users


def command(revision, cell, action=1):
    return Move(op="move", room="garden", revision=revision, cell=cell, action=action)


def play(game, users, cells):
    for turn, cell in enumerate(cells):
        game.move(command(game.revision, cell, turn + 1), users[turn % 2], 2)


def test_all_nine_square_locations_and_edge_alignment():
    for row in range(3):
        for col in range(3):
            game, users = new_game()
            first = row * 4 + col
            square = [first, first + 4, first + 1, first + 5]
            empty = [cell for cell in range(16) if cell not in square]
            cells = [square[0], empty[0], square[1], empty[1], square[2], empty[2], square[3]]
            play(game, users, cells)
            assert game.status() == "won" and game.winner == "Amber"
    game, users = new_game()
    play(game, users, [3, 1, 4, 5, 7, 10, 8])
    assert game.status() == "active" and game.winner is None


def test_second_player_can_win_and_terminal_moves_do_not_change_state():
    game, users = new_game()
    play(game, users, [2, 0, 7, 1, 8, 4, 13, 5])
    finished = game.snapshot()
    assert finished["status"] == "won" and finished["winner"] == "Jade"
    with pytest.raises(Denied, match="inactive"):
        game.move(command(game.revision, 15, 9), users[0], 2)
    assert game.snapshot() == finished


def test_lifecycle_rejects_invalid_transitions_and_preserves_state():
    game = Game("garden", 5)
    user = object()
    game.attach(join(), user, 0)
    assert game.status() == "waiting"
    prior = game.snapshot()
    with pytest.raises(Denied, match="already_joined"):
        game.attach(join(), user, 1)
    with pytest.raises(Denied, match="inactive"):
        game.move(command(1, 0), user, 2)
    with pytest.raises(Denied, match="expired"):
        game.attach(join(), object(), 5)
    with pytest.raises(Denied, match="expired"):
        game.move(command(1, 0), user, 6)
    assert game.snapshot() == prior
    assert game.disconnect(user) and not game.disconnect(user)
    game.retire()
    assert not game.seats and game.status() == "closed"


def test_replay_and_conflict_are_bound_to_player_and_accepted_signature():
    game, (a, b) = new_game()
    first = command(2, 3)
    game.move(first, a, 0)
    game.move(command(3, 7), b, 0)
    before = game.snapshot()
    for move, peer, code in [
        (first, a, "duplicate"),
        (command(2, 4), a, "conflict"),
        (command(4, 3), a, "conflict"),
        (command(8, 0, 3), a, "stale"),
        (command(4, 4, 3), object(), "unauthorized"),
        (command(4, 1, 2), b, "turn"),
    ]:
        with pytest.raises(Denied, match=code):
            game.move(move, peer, 2)
        assert game.snapshot() == before
    assert len(game.played) == 2


@pytest.mark.parametrize(
    "invalid",
    [
        {"cell": -1},
        {"cell": 16},
        {"cell": True},
        {"cell": "2"},
        {"revision": 2.0},
        {"revision": -1},
        {"action": 0},
        {"action": 10000},
        {"player": "Amber"},
        {"op": "spectate"},
        {"room": "../x"},
        {"room": "room\n"},
        {"room": "z" * 13},
    ],
)
def test_strict_parser_rejects_bad_request_shapes(invalid):
    packet = command(1, 0).model_dump() | invalid
    with pytest.raises(Denied, match="invalid"):
        parse(json.dumps(packet))


def test_nontyped_wire_and_secret_fields_are_never_echoed():
    bad = [
        "[" * 1025,
        b"",
        "]",
        "true",
        "null",
        '{"op":"join","op":"leave"}',
        '{"op":"resume","room":"garden","player":"Amber","ticket":"bad"}',
        json.dumps({"op": "resume", "room": "a", "player": "Amber", "ticket": "!" * 43}),
    ]
    for raw in bad:
        with pytest.raises(Denied, match="^invalid$"):
            parse(raw)


def test_room_capacity_and_lifetime_bounds():
    for value in (0, -1, 121, float("nan")):
        with pytest.raises(ValueError):
            Lobby(room_seconds=value)
        with pytest.raises(ValueError):
            Lobby(connection_seconds=value)
    lobby = Lobby()
    for name in "abcdefgh":
        lobby.select(join(name), 1)
    with pytest.raises(Denied, match="room_capacity"):
        lobby.select(join("extra"), 2)
    assert lobby.select(join("a"), 3).game.deadline == 121
