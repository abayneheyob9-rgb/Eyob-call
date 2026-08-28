# Eyob Call

Telegram chatbot that acts as your reminder and alarm agent. You chat with it in Telegram; it stores what you asked for and messages you when the time comes.

## What it does

- Talk in normal language: `remind me in 10 minutes to drink water`
- One-shot **reminders** and repeating **alarms** (alarms keep ringing every 5 minutes until you tap Stop)
- Commands: `/start` `/remind` `/alarm` `/list` `/cancel` `/timezone` `/help`
- Optional LLM (OpenAI-compatible) so chat feels like an assistant. If you skip the API key, the built-in parser still sets reminders.

## 1. Create the Telegram bot

1. Open Telegram and search for **@BotFather**
2. Send `/newbot`
3. Name: `Eyob Call`
4. Username: something unique, e.g. `eyob_call_bot`
5. Copy the token BotFather gives you (looks like `123456:ABC...`)

## 2. Install and configure

You need Python 3.10 or newer.

```powershell
cd C:\Users\user\reminder-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and paste your token:

```
TELEGRAM_BOT_TOKEN=paste_token_here
```

Leave `OPENAI_API_KEY` empty until you want AI chat. The bot works without it.

## 3. Run

```powershell
python -m eyob_call
```

Keep this window open. Open Telegram, find your bot, send `/start`, then:

- `remind me in 1 minute to test Eyob Call`
- `alarm at 6am gym`

The process must stay running or it cannot send the ping at the right time.

## Optional: smarter chat

In `.env`:

```
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```

Or Groq (example):

```
OPENAI_API_KEY=gsk-...
OPENAI_BASE_URL=https://api.groq.com/openai/v1
OPENAI_MODEL=llama-3.3-70b-versatile
```

## Project layout

| File | Role |
| --- | --- |
| `eyob_call/bot.py` | Telegram commands, chat, and alarm buttons |
| `eyob_call/agent.py` | Understands the user (LLM tools or rules) |
| `eyob_call/parser.py` | Turns “in 10 minutes” / “at 7am” into a datetime |
| `eyob_call/storage.py` | SQLite users + reminders |
| `eyob_call/scheduler.py` | Fires messages on time, restores jobs after restart |
| `eyob_call/config.py` | Reads `.env` |
| `data/eyob_call.sqlite3` | Created automatically when you first run |

## First change to try

Edit the welcome text in `cmd_start` inside `eyob_call/bot.py`, restart `python -m eyob_call`, and send `/start` again in Telegram.
