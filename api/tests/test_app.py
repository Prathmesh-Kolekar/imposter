import unittest
from pathlib import Path
from unittest.mock import patch

from app import app, engine, rooms, socketio


class AppRouteTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_homepage_references_assets_in_vercel_public_directory(self):
        response = self.client.get("/")
        public_dir = Path(app.root_path) / "public" / "static"

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'/static/css/style.css', response.data)
        self.assertTrue((public_dir / "css" / "style.css").is_file())
        self.assertTrue((public_dir / "js" / "app.js").is_file())

    def test_generate_word_route_uses_settings_and_returns_pair(self):
        pair = {"category": "Food", "secret_word": "Biryani", "hint": "A layered rice dish"}
        settings = {"category": "Food", "difficulty": "Hard", "custom_words": ""}
        with patch.object(engine.generator, "generate", return_value=pair) as generate:
            response = self.client.post("/api/generate-word", json=settings)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), pair)
        generate.assert_called_once_with(settings)

    def test_generate_word_route_rejects_invalid_settings(self):
        with patch.object(engine.generator, "generate") as generate:
            response = self.client.post(
                "/api/generate-word",
                json={"category": "Unrelated", "difficulty": "Hard"},
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())
        generate.assert_not_called()

    def test_reset_event_accepts_socket_payload(self):
        socket_client = socketio.test_client(app)
        socket_client.get_received()
        try:
            socket_client.emit("create_room", {"name": "Host"})
            created = next(event["args"][0] for event in socket_client.get_received()
                           if event["name"] == "room_created")
            room = rooms.by_code(created["room_code"])
            room["state"] = "playing"
            room["game"] = {"phase": "results"}

            socket_client.emit("reset_game", {"request": "play again"})

            self.assertEqual(room["state"], "lobby")
            self.assertIsNone(room["game"])
            self.assertIn("return_to_lobby",
                          [event["name"] for event in socket_client.get_received()])
        finally:
            socket_client.disconnect()


if __name__ == "__main__":
    unittest.main()
