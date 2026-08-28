"""Telegram chatbot for Eyob Call."""

from __future__ import annotations

import sys
from pathlib import Path

_VENV_SITE = Path(__file__).resolve().parent.parent / ".venv" / "Lib" / "site-packages"
if _VENV_SITE.is_dir():
    sys.path.insert(0, str(_VENV_SITE))

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from eyob_call.agent import EyobAgent
from eyob_call.config import Settings, load_settings
from eyob_call import scheduler, storage

HELP = """*Eyob Call* — your reminder and alarm agent

Just chat with me, or use commands:

/remind drink water in 10 minutes
/alarm gym at 6:00
/list — show scheduled items
/cancel 3 — cancel by id
/timezone Africa/Addis\\_Ababa
/help

Examples of chat:
• remind me in 15 minutes to call mum
• alarm at 7am wake up
• list
"""


def build_application(settings: Settings | None = None) -> Application:
    settings = settings or load_settings()
    storage.init_db()
    agent = EyobAgent(settings)

    app = (
        Application.builder()
        .token(settings.telegram_token)
        .post_init(_post_init)
        .build()
    )
    app.bot_data["agent"] = agent
    app.bot_data["settings"] = settings

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("remind", cmd_remind))
    app.add_handler(CommandHandler("alarm", cmd_alarm))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("timezone", cmd_timezone))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    return app


async def _post_init(app: Application) -> None:
    scheduler.restore_jobs(app)


def _schedule(context: ContextTypes.DEFAULT_TYPE, item: storage.Reminder) -> None:
    scheduler.schedule_item(context.application, item)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    tz = storage.ensure_user(chat_id)
    await update.message.reply_text(
        f"Hi, I am *Eyob Call*.\nI will remind you and ring alarms here.\nYour timezone is `{tz}`.\n\n{HELP}",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP, parse_mode=ParseMode.MARKDOWN)


async def cmd_remind(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _command_schedule(update, context, extra="remind me ")


async def cmd_alarm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _command_schedule(update, context, extra="alarm ")


async def _command_schedule(
    update: Update, context: ContextTypes.DEFAULT_TYPE, extra: str
) -> None:
    body = " ".join(context.args or []).strip()
    if not body:
        await update.message.reply_text("Add the task and time, e.g. `/remind tea in 5 minutes`.")
        return
    await _run_agent(update, context, extra + body)


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _run_agent(update, context, "list")


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Usage: /cancel 3")
        return
    chat_id = update.effective_chat.id
    try:
        item_id = int(context.args[0].lstrip("#"))
    except ValueError:
        await update.message.reply_text("That id should be a number.")
        return
    ok = storage.deactivate(item_id, chat_id)
    if ok:
        scheduler.cancel_job(context.application, item_id)
        await update.message.reply_text(f"Cancelled #{item_id}.")
    else:
        await update.message.reply_text("I could not find an active item with that id.")


async def cmd_timezone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if not context.args:
        tz = storage.get_timezone(chat_id)
        await update.message.reply_text(
            f"Current timezone: `{tz}`\nChange with `/timezone Africa/Addis_Ababa`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return
    name = context.args[0]
    try:
        ZoneInfo(name)
    except ZoneInfoNotFoundError:
        await update.message.reply_text(
            "Unknown timezone. Use an IANA name like `Africa/Addis_Ababa` or `Europe/London`."
        )
        return
    storage.set_timezone(chat_id, name)
    await update.message.reply_text(f"Timezone saved: `{name}`", parse_mode=ParseMode.MARKDOWN)


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    await _run_agent(update, context, update.message.text)


async def _run_agent(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> None:
    agent: EyobAgent = context.application.bot_data["agent"]
    chat_id = update.effective_chat.id
    result = agent.handle(
        chat_id,
        text,
        create_scheduled=lambda item: _schedule(context, item),
    )
    await update.message.reply_text(result.reply)


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    parts = (query.data or "").split(":")
    action = parts[0]
    if len(parts) < 2:
        return
    reminder_id = int(parts[1])

    if action in {"done", "stop"}:
        storage.deactivate(reminder_id, chat_id)
        scheduler.cancel_job(context.application, reminder_id)
        await query.edit_message_text("Stopped. I will not ring this one again.")
        return

    if action == "snooze":
        seconds = int(parts[2]) if len(parts) > 2 else 300
        try:
            item = storage.get_reminder(reminder_id)
        except KeyError:
            await query.edit_message_text("That alarm is gone.")
            return
        nxt = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        item = storage.reschedule(reminder_id, nxt)
        scheduler.schedule_item(context.application, item)
        local = item.fire_at.astimezone(ZoneInfo(storage.get_timezone(chat_id)))
        await query.edit_message_text(
            f"Snoozed. Next ring at {local.strftime('%H:%M')}."
        )
