# News Desk 📰

News Desk is a production-grade Telegram news bot built with Python 3.11+, `aiogram 3`, `aiosqlite`, `feedparser`, `httpx`, and `pytest`. It provides personalized news digests, topic customization with checkmarks (`✅`/`❌`), search, saved stories, source verification ("Who says so?"), and a Real or False fact-checking quiz, with automated daily digests in the `Asia/Tashkent` timezone.

---

## Features & Commands

- `/start` — Main menu and topic selection with interactive checkmark toggles.
- `/news` — Read today's distilled news digest (max 6 stories, newest first, max 2 consecutive per topic, deduplicated).
- `/search <query>` — Search active RSS/sample news stories.
- `/saved` — View bookmarked stories.
- `/quiz` — Take the 5-question Real or False news quiz with detailed explanations.
- `/time` — Set daily digest delivery time (presets `07:00`, `08:00`, `19:00` or custom `HH:MM`).
- `/stop` — Turn automated daily news digests off.
- `/help` — View help and guidelines.

---

## Creating the Bot in @BotFather (Exact Steps)

1. Open Telegram and search for [@BotFather](https://t.me/BotFather).
2. Send the command `/newbot`.
3. Follow the prompts:
   - Enter a display name (e.g., `News Desk`).
   - Enter a unique username ending in `bot` (e.g., `news_desk_bot`).
4. Copy the HTTP API token provided by BotFather.

---

## Installation & Running Instructions

### 1. Configure Environment
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Edit `.env` and set your token:
```env
BOT_TOKEN=your_actual_bot_token_from_botfather
```

### 2. Set Up Virtual Environment & Dependencies

#### On macOS / Linux:
```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

#### On Windows (PowerShell / Command Prompt):
```cmd
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## Running Tests
Run the comprehensive test suite with pytest:
```bash
./venv/bin/pytest test_game.py
```

---

## Running the Bot

#### On macOS / Linux:
```bash
source venv/bin/activate
python bot.py
```

#### On Windows:
```cmd
venv\Scripts\activate
python bot.py
```
