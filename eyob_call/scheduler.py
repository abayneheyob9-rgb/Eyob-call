"""Schedule Telegram messages when reminders and alarms fire."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, ContextTypes

from eyob_call import storage

JOB_PREFIX = "eyob-"


def job_name(reminder_id: int) -> str:
    return f"{JOB_PREFIX}{reminder_id}"


def keyboard(reminder_id: int, kind: storage.Kind) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("Done", callback_data=f"done:{reminder_id}"),
        ]
    ]
    if kind == "alarm":
        rows[0].append(
            InlineKeyboardButton("Snooze 5 min", callback_data=f"snooze:{reminder_id}:300")
        )
        rows.append(
            [
                InlineKeyboardButton("Snooze 10 min", callback_data=f"snooze:{reminder_id}:600"),
                InlineKeyboardButton("Stop alarm", callback_data=f"stop:{reminder_id}"),
            ]
        )
    return InlineKeyboardMarkup(rows)


async def fire_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    reminder_id = int(context.job.data["reminder_id"])
    try:
        item = storage.get_reminder(reminder_id)
    except KeyError:
        return
    if not item.active:
        return

    tz = ZoneInfo(storage.get_timezone(item.chat_id))
    local = item.fire_at.astimezone(tz)
    kind_label = "ALARM" if item.kind == "alarm" else "Reminder"
    text = (
        f"*{kind_label}* — Eyob Call\n"
        f"{item.title}\n"
        f"{local.strftime('%Y-%m-%d %H:%M')}"
    )
    await context.bot.send_message(
        chat_id=item.chat_id,
        text=text,
        reply_markup=keyboard(item.id, item.kind),
    )

    if item.kind == "reminder":
        storage.deactivate(item.id, item.chat_id)
        return

    # Alarms keep ringing until the user stops them.
    delay = item.repeat_seconds or 300
    nxt = datetime.now(timezone.utc) + timedelta(seconds=delay)
    storage.reschedule(item.id, nxt)
    schedule_item(context.application, storage.get_reminder(item.id))


def schedule_item(app: Application, item: storage.Reminder) -> None:
    jq = app.job_queue
    if jq is None:
        raise RuntimeError("JobQueue is missing. Install python-telegram-bot[job-queue].")
    name = job_name(item.id)
    for existing in jq.get_jobs_by_name(name):
        existing.schedule_removal()

    now = datetime.now(timezone.utc)
    when = item.fire_at.astimezone(timezone.utc)
    delay = (when - now).total_seconds()
    if delay < 0:
        delay = 0
    jq.run_once(fire_job, when=delay, data={"reminder_id": item.id}, name=name)


def cancel_job(app: Application, reminder_id: int) -> None:
    jq = app.job_queue
    if jq is None:
        return
    for existing in jq.get_jobs_by_name(job_name(reminder_id)):
        existing.schedule_removal()


def restore_jobs(app: Application) -> None:
    for item in storage.list_due_or_upcoming():
        schedule_item(app, item)
