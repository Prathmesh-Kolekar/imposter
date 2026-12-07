import unittest
from unittest.mock import patch

from game.game_engine import GameEngine
from game.room_manager import RoomManager


class FakeSocketIO:
    def __init__(self):
        self.events = []

    def emit(self, event, data, to=None):
        self.events.append((event, data, to))


class FakeWordGenerator:
    categories = ["Random", "Custom"]

    def generate(self, settings):
        return {"category": "Animals", "secret_word": "Otter", "hint": "River mammal"}


class GameEngineTurnOrderTests(unittest.TestCase):
    def setUp(self):
        self.rooms = RoomManager()
        self.socketio = FakeSocketIO()
        self.engine = GameEngine(self.rooms, FakeWordGenerator(), self.socketio)
        self.host = self.rooms.create_room("sid-0", "Host")
        self.code = self.host["room_code"]
        self.sids = ["sid-0"]
        for index in range(1, 4):
            joined = self.rooms.join_room(self.code, f"sid-{index}", f"Player {index}")
            self.assertTrue(joined["ok"])
            self.sids.append(f"sid-{index}")

    def test_words_must_be_submitted_in_randomized_order(self):
        room = self.rooms.by_code(self.code)
        player_ids = list(room["players"])
        with patch("game.game_engine.random.shuffle", side_effect=lambda order: order.reverse()):
            self.engine.start_game("sid-0")
            turn_order = room["game"]["turn_order"]
            self.assertEqual(turn_order, list(reversed(player_ids)))

            first_player_id = turn_order[0]
            wrong_sid = next(sid for sid in self.sids
                             if self.rooms.by_sid(sid)[1]["id"] != first_player_id)
            self.engine.submit_word(wrong_sid, "clue")
            self.assertEqual(room["game"]["submissions"], {})
            self.assertIn("Wait for your turn", self.socketio.events[-1][1]["message"])

            for player_id in turn_order:
                self.engine.submit_word(room["players"][player_id]["sid"], "clue")

        self.assertEqual(room["game"]["phase"], "discussion")
        self.assertEqual(set(room["game"]["submissions"][1]), set(player_ids))

    def test_disconnected_players_are_skipped_in_turn_order(self):
        room = self.rooms.by_code(self.code)
        player_ids = list(room["players"])
        with patch("game.game_engine.random.shuffle", side_effect=lambda order: order.reverse()):
            self.engine.start_game("sid-0")

        skipped_id = room["game"]["turn_order"][0]
        skipped_sid = room["players"][skipped_id]["sid"]
        self.rooms.disconnect(skipped_sid)
        self.engine.refresh_game(self.code)
        remaining_order = room["game"]["turn_order"][1:]

        for player_id in remaining_order:
            self.engine.submit_word(room["players"][player_id]["sid"], "clue")

        self.assertEqual(room["game"]["phase"], "discussion")
        self.assertNotIn(skipped_id, room["game"]["submissions"][1])
        self.assertEqual(len(room["game"]["submissions"][1]), len(player_ids) - 1)

    def test_each_word_round_gets_a_new_turn_order(self):
        room = self.rooms.by_code(self.code)
        room["settings"]["word_rounds"] = 2
        shuffle_calls = []

        def deterministic_shuffle(order):
            if shuffle_calls:
                order.append(order.pop(0))
            else:
                order.reverse()
            shuffle_calls.append(True)

        with patch("game.game_engine.random.shuffle", side_effect=deterministic_shuffle):
            self.engine.start_game("sid-0")
            first_order = room["game"]["turn_order"][:]
            for player_id in first_order:
                self.engine.submit_word(room["players"][player_id]["sid"], "clue")
            self.engine.advance_phase("sid-0")

        self.assertEqual(room["game"]["round"], 2)
        self.assertNotEqual(room["game"]["turn_order"], first_order)


if __name__ == "__main__":
    unittest.main()
