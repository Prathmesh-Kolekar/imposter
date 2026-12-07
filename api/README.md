# Words of Deception

A mobile-first, real-time social deduction party game. Players sit together and discuss clues offline; phones are used for private roles, clue submissions, and voting.

## Features

- 4–10 players per room, exactly one imposter
- No accounts; nickname + room code
- Flask + Flask-SocketIO real-time rooms
- Private role delivery (imposter receives a difficult one-word hint; everyone else receives the secret word)
- 1–5 configurable word rounds and offline discussion
- Simultaneous private voting, tie-break revote, results and room leaderboard
- Reconnect token support
- AI provider adapter for OpenAI, Gemini, and Groq, with a local fallback word bank
- Custom word list mode

## Run locally

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 in multiple browsers/devices on the same network. For phones on the same Wi-Fi, open `http://YOUR_COMPUTER_LAN_IP:5000`.

## AI configuration

The game works without an API key using the built-in word bank.

To use OpenAI:
```bash
# Windows PowerShell
$env:AI_PROVIDER="openai"
$env:OPENAI_API_KEY="your-key"
$env:OPENAI_MODEL="gpt-4o-mini"
python app.py
```

To use Gemini:
```bash
$env:AI_PROVIDER="gemini"
$env:GEMINI_API_KEY="your-key"
$env:GEMINI_MODEL="gemini-2.0-flash"
python app.py
```

To use Groq with LangChain function calling:
```bash
# Windows PowerShell
$env:AI_PROVIDER="groq"
$env:GROQ_API_KEY="your-key"
$env:GROQ_MODEL="qwen/qwen3.8-27b"
python app.py
```

The host can also request a word pair with `POST /api/generate-word`, sending JSON with `category`, `difficulty`, and optional `custom_words`. For Groq, LangChain forces a `generate_word_and_hint` function call with a fixed schema. The prompt asks for a category-relevant secret word and a difficult, indirect, single-word hint. The endpoint uses the same configured provider and local fallback as game starts.

If the provider request fails, the game falls back to the local word bank. Never put API keys in frontend JavaScript or commit them to source control.

## Gameplay

1. Create a room and share the six-character code or invite link.
2. 4–10 players join.
3. Host selects category, difficulty, number of word rounds, and optionally supplies custom words (choose `Custom` category to use them).
4. Start the game. Every player privately receives their word or hint.
5. Players take turns in a newly randomized speaking order each round. Each player says a clue out loud, then submits one word on their phone.
6. Once everyone submits, the host advances. The group discusses offline.
7. Repeat for the configured number of rounds.
8. Everyone privately votes. If the top vote is tied, a revote is held between tied candidates. A second tie means the imposter escapes.
9. Scores update: caught imposter = every civilian gets +R; escaped imposter = imposter gets +2R; each correct civilian voter gets +1.

## Important MVP limitations

- Room/game state is in process memory. Restarting the server clears rooms and scores.
- For a public multi-worker deployment, use a shared Socket.IO message queue (Redis), shared room/session storage, and sticky sessions. This starter is designed for local play or a single server process.
- Reconnection works while the server process is alive and the browser retains its room token. The invite room code is kept in the URL to make refreshing easier. Active-game reconnects restore the private role and current game view. If the host disconnects, the next connected player becomes host.
- After results, the host uses **Play another game** to reset the game state while preserving the room leaderboard.
- In this MVP, disconnected players are retained in the room. If a player disconnects during a game, reconnect them before completing submissions/voting; connected-player completion is used for phase progress.
- A tie-break vote is limited to players tied for the top vote count.
- The leaderboard is per room and is not permanent across server restarts.
- AI generation is best-effort. The fallback bank keeps the game playable without external services.

## Deploy to Vercel

The application is packaged in this directory so it can be selected as the Vercel project root.

1. Import the GitHub repository in Vercel and set **Root Directory** to `api`.
2. Vercel detects `app.py` as the Flask entrypoint and installs `requirements.txt`.
3. Add these environment variables in the Vercel project settings:
   - `SECRET_KEY`: a long random value
   - `AI_PROVIDER`: `groq` (or `openai`, `gemini`, or `fallback`)
   - The corresponding provider API key and optional model setting
   - `CORS_ALLOWED_ORIGINS`: your deployed origin if you do not want the default wildcard
4. Deploy. The browser uses WebSocket transport directly, and Vercel serves the CSS and JavaScript from `public/`.

This deployment keeps room and game state in process memory. No Redis is configured, which is fine for a small best-effort deployment, but Vercel can run multiple function instances; separate players may not share the same in-memory room. Reconnects or new deployments can also lose state. Test with multiple browser sessions before sharing the URL.

For local development, create a virtual environment, run `pip install -r requirements.txt`, then `python app.py`.
