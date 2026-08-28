"""Run with: python -m eyob_call"""

try:
    from eyob_call.bot import build_application
except ModuleNotFoundError as exc:
    if exc.name == "telegram":
        raise SystemExit(
            "Missing package 'telegram'. In the VS Code terminal run:\n"
            "  python -m pip install -r requirements.txt\n"
            "Or select interpreter: reminder-agent\\.venv\\Scripts\\python.exe"
        ) from exc
    raise


def main() -> None:
    app = build_application()
    print("Eyob Call is running. Talk to your bot on Telegram. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
