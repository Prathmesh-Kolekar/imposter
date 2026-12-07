import secrets
import string
import time
from threading import RLock

CATEGORIES = ["Random", "Animals", "People", "Food", "Objects", "Places",
              "Movies & Entertainment", "Sports", "Technology", "Nature",
              "Professions", "Brands", "Abstract Concepts", "Custom"]

class RoomManager:
    def __init__(self):
        self.rooms = {}
        self.sid_index = {}
        self.lock = RLock()

    def _code(self):
        alphabet = string.ascii_uppercase + "23456789"
        while True:
            code = "".join(secrets.choice(alphabet) for _ in range(6))
            if code not in self.rooms:
                return code

    def create_room(self, sid, name):
        with self.lock:
            code = self._code()
            token = secrets.token_urlsafe(24)
            player_id = secrets.token_hex(8)
            player = {"id": player_id, "name": self._clean_name(name), "sid": sid,
                      "token": token, "connected": True, "score": 0, "is_host": True}
            self.rooms[code] = {
                "code": code, "host_id": player_id, "players": {player_id: player},
                "settings": {"category": "Random", "difficulty": "Medium",
                             "word_rounds": 2, "custom_words": ""},
                "state": "lobby", "created_at": time.time(), "game": None
            }
            self.sid_index[sid] = (code, player_id)
            return {"ok": True, "room_code": code, "player_id": player_id,
                    "reconnect_token": token, "is_host": True, "room": self.public_room(code)}

    @staticmethod
    def _clean_name(name):
        name = " ".join(str(name or "Player").strip().split())[:18]
        return name or "Player"

    def join_room(self, code, sid, name, reconnect_token=None):
        code = str(code or "").strip().upper()
        with self.lock:
            room = self.rooms.get(code)
            if not room:
                return {"ok": False, "error": "Room not found. Check the code and try again."}
            if reconnect_token:
                for pid, p in room["players"].items():
                    if secrets.compare_digest(p["token"], str(reconnect_token)):
                        if p["connected"] and p["sid"] != sid:
                            return {"ok": False, "error": "This player is already connected."}
                        p["sid"], p["connected"] = sid, True
                        self.sid_index[sid] = (code, pid)
                        return {"ok": True, "room_code": code, "player_id": pid,
                                "reconnect_token": p["token"], "is_host": pid == room["host_id"],
                                "room": self.public_room(code), "reconnected": True}
            if room["state"] != "lobby":
                return {"ok": False, "error": "This game has already started. Rejoining requires your original session."}
            if len(room["players"]) >= 10:
                return {"ok": False, "error": "This room is full (maximum 10 players)."}
            token, pid = secrets.token_urlsafe(24), secrets.token_hex(8)
            room["players"][pid] = {"id": pid, "name": self._clean_name(name), "sid": sid,
                                    "token": token, "connected": True, "score": 0, "is_host": False}
            self.sid_index[sid] = (code, pid)
            return {"ok": True, "room_code": code, "player_id": pid,
                    "reconnect_token": token, "is_host": False, "room": self.public_room(code),
                    "reconnected": False}

    def by_sid(self, sid):
        with self.lock:
            ref = self.sid_index.get(sid)
            if not ref:
                return None, None
            room = self.rooms.get(ref[0])
            return (room, room["players"].get(ref[1])) if room else (None, None)

    def by_code(self, code):
        return self.rooms.get(code)

    def disconnect(self, sid):
        with self.lock:
            ref = self.sid_index.pop(sid, None)
            if not ref:
                return None
            code, pid = ref
            room = self.rooms.get(code)
            if not room:
                return None
            player = room["players"].get(pid)
            if player:
                player["connected"], player["sid"] = False, None
            if room["host_id"] == pid:
                connected = [p for p in room["players"].values() if p["connected"]]
                if connected:
                    new_host = connected[0]
                    room["host_id"] = new_host["id"]
                    for p in room["players"].values():
                        p["is_host"] = p["id"] == new_host["id"]
            return code

    def public_room(self, code):
        room = self.rooms[code]
        return {"room_code": code, "state": room["state"],
                "host_id": room["host_id"], "settings": dict(room["settings"]),
                "players": [{"id": p["id"], "name": p["name"], "connected": p["connected"],
                             "score": p["score"], "is_host": p["id"] == room["host_id"]}
                            for p in room["players"].values()]}
