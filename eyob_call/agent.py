"""The AI layer: optional LLM with tools, plus a built-in fallback parser."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from eyob_call.config import Settings
from eyob_call.parser import parse_intent, parse_when
from eyob_call import storage

SYSTEM_PROMPT = """You are Eyob Call, a friendly reminder and alarm assistant on Telegram.
You help the user remember things and wake them with alarms.

Rules:
- Always use tools to create, list, or cancel reminders. Do not pretend you set one.
- A reminder fires once. An alarm repeats every 5 minutes until the user stops it.
- Times are in the user's timezone unless they say otherwise.
- Keep replies short and confirm the local time you scheduled.
- If the time is missing, ask one clear question.
- You can chat normally, but you exist to help with reminders and alarms.
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "set_reminder",
            "description": "Create a one-time reminder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "when": {
                        "type": "string",
                        "description": "When it should fire, e.g. 'in 10 minutes' or 'tomorrow 8am'.",
                    },
                },
                "required": ["title", "when"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_alarm",
            "description": "Create a repeating alarm until the user stops it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "when": {"type": "string"},
                },
                "required": ["title", "when"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_items",
            "description": "List the user's active reminders and alarms.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_item",
            "description": "Cancel one active reminder or alarm by id.",
            "parameters": {
                "type": "object",
                "properties": {"item_id": {"type": "integer"}},
                "required": ["item_id"],
            },
        },
    },
]


class AgentResult:
    def __init__(self, reply: str, created: storage.Reminder | None = None) -> None:
        self.reply = reply
        self.created = created


def format_item(item: storage.Reminder, timezone: str) -> str:
    local = item.fire_at.astimezone(ZoneInfo(timezone))
    icon = "⏰" if item.kind == "alarm" else "🔔"
    return f"{icon} #{item.id} {item.title} — {local.strftime('%a %Y-%m-%d %H:%M')}"


class EyobAgent:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        if settings.llm_enabled:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
            )

    def handle(
        self,
        chat_id: int,
        user_text: str,
        create_scheduled,
    ) -> AgentResult:
        """create_scheduled(reminder) is provided by the bot so jobs get queued."""
        tz = storage.ensure_user(chat_id)
        if self._client is not None:
            try:
                return self._handle_llm(chat_id, user_text, tz, create_scheduled)
            except Exception as exc:
                fallback = self._handle_rules(chat_id, user_text, tz, create_scheduled)
                fallback.reply = (
                    f"{fallback.reply}\n\n(AI chat failed: {exc}. Used the built-in parser.)"
                )
                return fallback
        return self._handle_rules(chat_id, user_text, tz, create_scheduled)

    def _handle_rules(
        self,
        chat_id: int,
        user_text: str,
        tz: str,
        create_scheduled,
    ) -> AgentResult:
        lowered = user_text.lower().strip()
        if lowered in {"hi", "hello", "hey", "start"}:
            return AgentResult(
                "Hey, I am Eyob Call. Tell me what to remind you, for example:\n"
                "• remind me in 10 minutes to drink water\n"
                "• alarm at 6am gym\n"
                "• /list to see what is scheduled"
            )
        if lowered in {"list", "/list", "show reminders", "what do i have"}:
            return AgentResult(self._list_text(chat_id, tz))

        cancel_match = None
        for prefix in ("cancel ", "delete ", "stop "):
            if lowered.startswith(prefix):
                cancel_match = lowered[len(prefix) :].strip().lstrip("#")
                break
        if cancel_match and cancel_match.isdigit():
            ok = storage.deactivate(int(cancel_match), chat_id)
            return AgentResult("Cancelled." if ok else "I could not find that id.")

        parsed = parse_intent(user_text, tz)
        if parsed is None:
            return AgentResult(
                "I can set reminders and alarms. Try:\n"
                "`remind me in 5 minutes to stretch`\n"
                "`alarm at 7:30 call Eyob`\n"
                "Or use /help."
            )
        item = storage.add_reminder(
            chat_id=chat_id,
            kind=parsed.kind,
            title=parsed.title,
            fire_at=parsed.when,
            repeat_seconds=parsed.repeat_seconds,
        )
        create_scheduled(item)
        return AgentResult(self._confirm(item, tz), created=item)

    def _handle_llm(
        self,
        chat_id: int,
        user_text: str,
        tz: str,
        create_scheduled,
    ) -> AgentResult:
        now = datetime.now(ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M %Z")
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT + f"\nUser timezone: {tz}. Current local time: {now}."},
            {"role": "user", "content": user_text},
        ]
        created: storage.Reminder | None = None

        for _ in range(4):
            response = self._client.chat.completions.create(
                model=self.settings.openai_model,
                messages=messages,
                tools=TOOLS,
            )
            choice = response.choices[0].message
            tool_calls = choice.tool_calls or []
            if not tool_calls:
                return AgentResult((choice.content or "Done.").strip(), created=created)

            messages.append(
                {
                    "role": "assistant",
                    "content": choice.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in tool_calls
                    ],
                }
            )
            for tc in tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                result, maybe_created = self._run_tool(
                    tc.function.name, args, chat_id, tz, create_scheduled
                )
                if maybe_created is not None:
                    created = maybe_created
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    }
                )
        return AgentResult("I set that up. Use /list to review.", created=created)

    def _run_tool(
        self,
        name: str,
        args: dict[str, Any],
        chat_id: int,
        tz: str,
        create_scheduled,
    ) -> tuple[str, storage.Reminder | None]:
        if name == "list_items":
            return self._list_text(chat_id, tz), None
        if name == "cancel_item":
            item_id = int(args["item_id"])
            ok = storage.deactivate(item_id, chat_id)
            return ("Cancelled." if ok else "Id not found."), None
        if name in {"set_reminder", "set_alarm"}:
            kind: storage.Kind = "alarm" if name == "set_alarm" else "reminder"
            when = parse_when(str(args["when"]), tz)
            if when is None:
                return f"Could not parse time: {args['when']}", None
            item = storage.add_reminder(
                chat_id=chat_id,
                kind=kind,
                title=str(args["title"]),
                fire_at=when,
                repeat_seconds=300 if kind == "alarm" else None,
            )
            create_scheduled(item)
            return self._confirm(item, tz), item
        return f"Unknown tool {name}", None

    def _list_text(self, chat_id: int, tz: str) -> str:
        items = storage.list_active(chat_id)
        if not items:
            return "You have no active reminders or alarms."
        lines = ["Here is what I have:"]
        lines.extend(format_item(i, tz) for i in items)
        lines.append("Cancel with /cancel <id>, for example /cancel 3")
        return "\n".join(lines)

    def _confirm(self, item: storage.Reminder, tz: str) -> str:
        local = item.fire_at.astimezone(ZoneInfo(tz))
        if item.kind == "alarm":
            return (
                f"Alarm set: {item.title}\n"
                f"First ring: {local.strftime('%A %H:%M')} ({tz})\n"
                f"I will keep ringing every 5 minutes until you stop it. Id #{item.id}"
            )
        return (
            f"Reminder set: {item.title}\n"
            f"When: {local.strftime('%A %Y-%m-%d %H:%M')} ({tz})\n"
            f"Id #{item.id}"
        )
