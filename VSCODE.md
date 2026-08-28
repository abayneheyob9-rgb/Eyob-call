Copy this whole folder into VS Code and run it from there.

1. Copy folder
   Source: C:\Users\user\reminder-agent
   Paste it anywhere you like (Desktop is fine). Keep the inner files together.

2. Open in VS Code
   File → Open Folder → select reminder-agent
   Install the Python extension if VS Code asks.

3. Terminal in VS Code (Ctrl+`)
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   copy .env.example .env

4. Edit .env
   Put your Telegram token from @BotFather:
   TELEGRAM_BOT_TOKEN=paste_here

5. Test without Telegram (parser only)
   Run and Debug → "Run parser tests"
   or in the terminal:
   python -m unittest discover -s tests -v

6. Run the bot
   Run and Debug → "Eyob Call (Telegram bot)" → green play / F5
   Leave it running, then in Telegram send /start and:
   remind me in 1 minute to test Eyob Call
