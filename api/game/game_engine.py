import random
import secrets
from collections import Counter

class GameEngine:
    def __init__(self, rooms, generator, socketio):
        self.rooms, self.generator, self.socketio = rooms, generator, socketio

    def _error(self, sid, message):
        self.socketio.emit("error_message", {"message": message}, to=sid)

    def _context(self, sid):
        room, player = self.rooms.by_sid(sid)
        if not room or not player:
            self._error(sid, "Join a room first.")
            return None, None
        return room, player

    def _host(self, room, player, sid):
        if room["host_id"] != player["id"]:
            self._error(sid, "Only the host can do that.")
            return False
        return True

    def broadcast_lobby(self, code):
        room = self.rooms.by_code(code)
        if room:
            self.socketio.emit("lobby_update", self.rooms.public_room(code), to=code)

    def refresh_game(self, code):
        room = self.rooms.by_code(code)
        if room and room.get("game") and room["game"]["phase"] == "word":
            self._broadcast_game(room)

    def update_settings(self, sid, data):
        room, player = self._context(sid)
        if not room or not self._host(room, player, sid): return
        if room["state"] != "lobby":
            return self._error(sid, "Settings cannot be changed after the game starts.")
        category = str(data.get("category", "Random"))
        difficulty = str(data.get("difficulty", "Medium"))
        rounds = data.get("word_rounds", 2)
        try: rounds = int(rounds)
        except (ValueError, TypeError): rounds = 2
        if category not in self.generator.categories:
            return self._error(sid, "Invalid category.")
        if difficulty not in ("Easy", "Medium", "Hard"):
            return self._error(sid, "Invalid difficulty.")
        if rounds not in range(1, 6):
            return self._error(sid, "Choose between 1 and 5 word rounds.")
        custom_words = str(data.get("custom_words", ""))[:2000]
        room["settings"] = {"category": category, "difficulty": difficulty,
                            "word_rounds": rounds, "custom_words": custom_words}
        self.broadcast_lobby(room["code"])

    def start_game(self, sid):
        room, player = self._context(sid)
        if not room or not self._host(room, player, sid): return
        connected = [p for p in room["players"].values() if p["connected"]]
        if room["state"] != "lobby":
            return self._error(sid, "The current game has not been reset yet.")
        if len(connected) < 4:
            return self._error(sid, "At least 4 connected players are required.")
        if len(connected) > 10:
            return self._error(sid, "A room can have at most 10 players.")
        try:
            pair = self.generator.generate(room["settings"])
        except Exception:
            return self._error(sid, "Could not generate a word. Please try again.")
        turn_order = [p["id"] for p in connected]
        random.shuffle(turn_order)
        imposter = secrets.choice(connected)
        game = {"imposter_id": imposter["id"], "secret_word": pair["secret_word"],
                "hint": pair["hint"], "category": pair["category"],
                "rounds_total": room["settings"]["word_rounds"], "round": 1,
                "submissions": {}, "votes": {}, "revote_targets": [],
                "voting_round": 1, "phase": "word", "winner": None,
                "turn_order": turn_order, "turn_index": 0}
        room["game"], room["state"] = game, "playing"
        for p in connected:
            payload = {"role": "imposter", "hint": pair["hint"], "category": pair["category"]} if p["id"] == imposter["id"] else {
                "role": "civilian", "word": pair["secret_word"], "category": pair["category"]}
            self.socketio.emit("your_secret", payload, to=p["sid"])
        self._broadcast_game(room)

    def restore_player(self, sid):
        room, player = self._context(sid)
        if not room or not room.get("game"):
            return
        game = room["game"]
        if game["phase"] == "results":
            if game.get("result"):
                self.socketio.emit("game_results", game["result"], to=sid)
            return
        if player["id"] == game["imposter_id"]:
            payload = {"role": "imposter", "hint": game["hint"], "category": game["category"]}
        else:
            payload = {"role": "civilian", "word": game["secret_word"], "category": game["category"]}
        self.socketio.emit("your_secret", payload, to=sid)
        self._broadcast_game(room, to=sid)

    def reset_game(self, sid):
        room, player = self._context(sid)
        if not room or not self._host(room, player, sid):
            return
        if not room.get("game") or room["game"]["phase"] != "results":
            return self._error(sid, "The current game must finish before starting another.")
        room["game"] = None
        room["state"] = "lobby"
        self.broadcast_lobby(room["code"])
        self.socketio.emit("return_to_lobby", {}, to=room["code"])

    def _broadcast_game(self, room, to=None):
        game = room["game"]
        current_turn_id = self._current_turn_id(room, game) if game["phase"] == "word" else None
        players = [{"id": p["id"], "name": p["name"], "connected": p["connected"],
                    "is_host": p["id"] == room["host_id"], "score": p["score"]}
                   for p in room["players"].values()]
        turn_order = [{"id": pid, "name": room["players"][pid]["name"]}
                      for pid in game["turn_order"] if pid in room["players"]]
        submissions = []
        for r, entries in game["submissions"].items():
            for pid, word in entries.items():
                p = room["players"].get(pid)
                if p: submissions.append({"round": r, "player_id": pid, "name": p["name"], "word": word})
        data = {"players": players, "phase": game["phase"], "round": game["round"],
                "rounds_total": game["rounds_total"], "submissions": submissions,
                "submitted_count": len(game["submissions"].get(game["round"], {})),
                "player_count": len(players), "voting_round": game["voting_round"],
                "turn_order": turn_order, "current_turn_id": current_turn_id,
                "voted_ids": list(game["votes"].keys()),
                "revote_targets": game["revote_targets"]}
        self.socketio.emit("game_update", data, to=to or room["code"])

    @staticmethod
    def _current_turn_id(room, game):
        entries = game["submissions"].get(game["round"], {})
        while game["turn_index"] < len(game["turn_order"]):
            player_id = game["turn_order"][game["turn_index"]]
            player = room["players"].get(player_id)
            if player and player["connected"] and player_id not in entries:
                return player_id
            game["turn_index"] += 1
        return None

    def submit_word(self, sid, word):
        room, player = self._context(sid)
        if not room or room["state"] != "playing": return self._error(sid, "No active game.")
        game = room["game"]
        if game["phase"] != "word": return self._error(sid, "Word submissions are closed.")
        word = " ".join(str(word or "").strip().split())[:32]
        if not word or len(word) > 32: return self._error(sid, "Enter a word (maximum 32 characters).")
        entries = game["submissions"].get(game["round"], {})
        if player["id"] in entries: return self._error(sid, "You have already submitted this round.")
        if player["id"] != self._current_turn_id(room, game):
            return self._error(sid, "Wait for your turn in the randomized speaking order.")
        entries = game["submissions"].setdefault(game["round"], {})
        entries[player["id"]] = word
        game["turn_index"] += 1
        self._broadcast_game(room)
        if self._current_turn_id(room, game) is None:
            game["phase"] = "discussion"
            self._broadcast_game(room)
            self.socketio.emit("phase_notice", {"message": "Everyone has submitted. Discuss offline, then the host can continue."}, to=room["code"])

    def advance_phase(self, sid):
        room, player = self._context(sid)
        if not room or not self._host(room, player, sid): return
        game = room.get("game")
        if not game: return self._error(sid, "No active game.")
        if game["phase"] == "discussion":
            if game["round"] < game["rounds_total"]:
                game["round"] += 1
                game["phase"] = "word"
                game["turn_order"] = [p["id"] for p in room["players"].values() if p["connected"]]
                random.shuffle(game["turn_order"])
                game["turn_index"] = 0
            else:
                game["phase"], game["votes"], game["voting_round"] = "voting", {}, 1
        elif game["phase"] == "revote_wait":
            game["phase"], game["votes"] = "voting", {}
        else:
            return self._error(sid, "The game cannot advance right now.")
        self._broadcast_game(room)

    def cast_vote(self, sid, target_id):
        room, player = self._context(sid)
        if not room or room["state"] != "playing": return self._error(sid, "No active game.")
        game = room["game"]
        if game["phase"] != "voting": return self._error(sid, "Voting is not open.")
        allowed = game["revote_targets"] if game["voting_round"] > 1 else list(room["players"])
        if target_id not in allowed: return self._error(sid, "That player cannot be selected.")
        if target_id == player["id"]: return self._error(sid, "You cannot vote for yourself.")
        if player["id"] in game["votes"]: return self._error(sid, "You have already voted.")
        game["votes"][player["id"]] = target_id
        active = [p for p in room["players"].values() if p["connected"]]
        self.socketio.emit("vote_progress", {"count": len(game["votes"]), "total": len(active)}, to=room["code"])
        if all(p["id"] in game["votes"] for p in active):
            counts = Counter(game["votes"].values())
            max_votes = max(counts.values())
            tied = [pid for pid, count in counts.items() if count == max_votes]
            if len(tied) == 1:
                self._finish(room, tied[0], counts)
            elif game["voting_round"] == 1:
                game["revote_targets"] = tied
                game["voting_round"] = 2
                game["votes"] = {}
                game["phase"] = "revote_wait"
                names = [room["players"][pid]["name"] for pid in tied]
                self.socketio.emit("revote_notice", {"names": names}, to=room["code"])
                self._broadcast_game(room)
            else:
                self._finish(room, None, counts)

    def _finish(self, room, accused_id, counts):
        game = room["game"]
        caught = accused_id == game["imposter_id"]
        r = game["rounds_total"]
        if caught:
            for p in room["players"].values():
                if p["id"] != game["imposter_id"]:
                    p["score"] += r
        else:
            room["players"][game["imposter_id"]]["score"] += 2 * r
        correct_voters = [pid for pid, target in game["votes"].items() if target == game["imposter_id"]]
        for pid in correct_voters:
            room["players"][pid]["score"] += 1
        game["phase"], game["winner"] = "results", "civilians" if caught else "imposter"
        result = {"caught": caught, "accused_id": accused_id,
                  "imposter_id": game["imposter_id"], "secret_word": game["secret_word"],
                  "hint": game["hint"], "category": game["category"],
                  "votes": [{"voter": room["players"][v]["name"],
                             "target": room["players"][t]["name"]}
                            for v, t in game["votes"].items()],
                  "scores": [{"id": p["id"], "name": p["name"], "score": p["score"]}
                             for p in sorted(room["players"].values(), key=lambda x: -x["score"])],
                  "rounds": r, "correct_voters": [room["players"][pid]["name"] for pid in correct_voters]}
        game["result"] = result
        self.socketio.emit("game_results", result, to=room["code"])
