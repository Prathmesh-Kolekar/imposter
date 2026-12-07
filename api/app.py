import os
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room
from game.room_manager import RoomManager
from game.game_engine import GameEngine
from ai.word_generator import WordGenerator

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-in-production")
socketio = SocketIO(app, cors_allowed_origins=os.getenv("CORS_ALLOWED_ORIGINS", "*"),
                    async_mode="threading")
rooms = RoomManager()
word_generator = WordGenerator()
engine = GameEngine(rooms, word_generator, socketio)

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/api/generate-word")
def generate_word():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "A JSON object is required."}, 400
    category = str(data.get("category", "Random"))
    difficulty = str(data.get("difficulty", "Medium"))
    if category not in word_generator.categories:
        return {"error": "Invalid category."}, 400
    if difficulty not in ("Easy", "Medium", "Hard"):
        return {"error": "Invalid difficulty."}, 400
    settings = {
        "category": category,
        "difficulty": difficulty,
        "custom_words": str(data.get("custom_words", ""))[:2000],
    }
    try:
        return word_generator.generate(settings)
    except ValueError as error:
        return {"error": str(error)}, 400

@socketio.on("connect")
def on_connect():
    emit("connected", {"sid": request.sid})

@socketio.on("create_room")
def on_create(data):
    result = rooms.create_room(request.sid, data.get("name", "Player"))
    join_room(result["room_code"])
    emit("room_created", result)

@socketio.on("join_room")
def on_join(data):
    result = rooms.join_room(data.get("room_code", ""), request.sid, data.get("name", "Player"),
                             data.get("reconnect_token"))
    if not result.get("ok"):
        emit("error_message", {"message": result["error"]})
        return
    join_room(result["room_code"])
    emit("joined_room", result)
    engine.broadcast_lobby(result["room_code"])
    engine.restore_player(request.sid)

@socketio.on("update_settings")
def on_settings(data):
    engine.update_settings(request.sid, data)

@socketio.on("start_game")
def on_start(data):
    engine.start_game(request.sid)

@socketio.on("submit_word")
def on_submit(data):
    engine.submit_word(request.sid, data.get("word", ""))

@socketio.on("advance_phase")
def on_advance(data):
    engine.advance_phase(request.sid)

@socketio.on("cast_vote")
def on_vote(data):
    engine.cast_vote(request.sid, data.get("target_id", ""))

@socketio.on("reset_game")
def on_reset(_data=None):
    engine.reset_game(request.sid)

@socketio.on("leave_room")
def on_leave():
    result = rooms.disconnect(request.sid)
    if result:
        engine.broadcast_lobby(result)
        engine.refresh_game(result)

@socketio.on("disconnect")
def on_disconnect():
    result = rooms.disconnect(request.sid)
    if result:
        engine.broadcast_lobby(result)
        engine.refresh_game(result)

if __name__ == "__main__":
    socketio.run(
    app,
    host="127.0.0.1",
    port=5055,
    debug=True,
    use_reloader=False
)
