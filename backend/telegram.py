import logging
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from anyio import move_on_after, sleep

from ml.detector import ImageError

logger = logging.getLogger("uvicorn.error").getChild("telegram")
API = "https://api.telegram.org"
START = (
    "Привет! Пришли фото, и я посчитаю фрукты.\n\n"
    "Пришли снимок или файл JPEG/PNG до 15 МиБ. "
    "Распознаю четыре вида целых фруктов: яблоки, бананы, груши и апельсины.\n"
    "Отправка оригинала как файла сохраняет качество снимка.\n\n"
    "Для нового подсчёта просто пришли следующее фото."
)
HELP = (
    "Пришли фото или файл JPEG/PNG до 15 МиБ. Распознаю четыре вида целых фруктов: "
    "яблоки, бананы, груши и апельсины. Отправка оригинала как файла сохраняет качество. "
    "Чтобы результат был точнее, сними весь лоток при ровном освещении."
)
COMMANDS = [
    {"command": "start", "description": "Начать проверку фруктов"},
    {"command": "help", "description": "Как отправить фото"},
]
MAX_DOWNLOAD = 20_000_000
AnalysisResult = tuple[dict[str, int], list[str], dict] | tuple[dict[str, int], list[str]]
Analyze = Callable[[bytes, str], Awaitable[AnalysisResult]]


class TelegramError(Exception):
    def __init__(self, status: int = 0, retry_after: int = 0):
        self.status = status
        self.retry_after = retry_after
        super().__init__(f"Telegram request failed ({status})")


class Telegram:
    def __init__(self, client: httpx.AsyncClient, token: str):
        self.client = client
        self.token = token

    async def call(self, method: str, **data) -> Any:
        try:
            url = f"{API}/bot{self.token}/{method}"
            response = await self.client.post(url, json=data)
            body = response.json()
            if not isinstance(body, dict):
                raise ValueError("Invalid Telegram response")
        except (httpx.HTTPError, ValueError):
            raise TelegramError() from None
        if not response.is_success or not body.get("ok"):
            retry_after = body.get("parameters", {}).get("retry_after", 0)
            raise TelegramError(body.get("error_code", response.status_code), retry_after)
        return body["result"]

    async def download(self, file_id: str, limit: int) -> bytes:
        info = await self.call("getFile", file_id=file_id)
        if info.get("file_size", 0) > limit:
            raise ImageError(413, "upload_too_large", "Фото слишком большое. Пришлите файл до 15 МиБ.")
        path = info.get("file_path", "")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", path) or any(
            part in (".", "..") for part in path.split("/")
        ):
            raise TelegramError()
        data = bytearray()
        try:
            async with self.client.stream("GET", f"{API}/file/bot{self.token}/{path}") as response:
                response.raise_for_status()
                async for chunk in response.aiter_bytes(chunk_size=65_536):
                    if len(data) + len(chunk) > limit:
                        raise ImageError(413, "upload_too_large", "Фото слишком большое. Пришлите файл до 15 МиБ.")
                    data.extend(chunk)
        except httpx.HTTPError:
            raise TelegramError() from None
        return bytes(data)


def format_result(counts: dict[str, int], supported: list[str]) -> str:
    names = {"apple": "Яблоки", "banana": "Бананы", "pear": "Груши", "orange": "Апельсины"}
    lines = [f"{label}: {counts[name]}" for name, label in names.items() if name in supported]
    if not any(counts.values()):
        lines.insert(0, "Фото обработано: поддерживаемые целые фрукты не обнаружены.")
    if "pear" not in supported:
        lines.append("Груши пока не распознаются.")
    return "\n".join(lines)


def format_report(report: dict) -> str:
    names = {"apple": "Яблоки", "banana": "Бананы", "pear": "Груши", "orange": "Апельсины"}

    def nutrients(row):
        return (f"≈{row['mass_g']:.0f} г, {row['kcal']:.0f} ккал; "
                f"Б {row['protein_g']:.1f} / Ж {row['fat_g']:.1f} / У {row['carbs_g']:.1f} г")

    lines = ["Примерная съедобная масса и КБЖУ:"]
    # One compact row per supported class, independent of the detection count.
    rows = {row['class_name']: row for row in report.get('rows', [])}
    for name, label in names.items():
        row = rows.get(name)
        if row and row.get('count', 0):
            lines.append(f"{label}: {nutrients(row)}")
    lines.append(f"Всего: {nutrients(report['total'])}")
    lines.append("Масса рассчитана по типичной съедобной порции на фрукт, а не измерена по фото.")
    statuses = Counter((item['class_name'], item.get('status', 'unknown'))
                       for item in report.get('condition', []))
    labels = {"green_peel": "зелёная кожура", "yellow_peel": "жёлтая кожура", "suspected_spoilage": "похоже на гнилой плод: сильно потемневшая кожура", "unknown": "состояние неизвестно"}
    if statuses:
        lines.append("Внешний вид:")
        for name, label in names.items():
            parts = [f"{description}: {statuses[(name, status)]}"
                     for status, description in labels.items() if statuses[(name, status)]]
            if parts:
                lines.append(f"{label}: " + "; ".join(parts))
    lines.append("Сильное потемнение может указывать на порчу. По фото нельзя подтвердить состояние мякоти и безопасность еды.")
    return "\n".join(lines)


async def handle_message(bot: Telegram, message: dict, analyze: Analyze, max_bytes: int) -> None:
    chat = message.get("chat", {})
    if chat.get("type") != "private":
        return
    chat_id = chat["id"]
    command = (message.get("text") or "").split(maxsplit=1)
    if command and command[0].split("@", 1)[0].lower() == "/start":
        await bot.call("sendMessage", chat_id=chat_id, text=START)
        logger.info("Telegram responded to /start")
        return
    if command and command[0].split("@", 1)[0].lower() == "/help":
        await bot.call("sendMessage", chat_id=chat_id, text=HELP)
        return
    if message.get("photo"):
        file = max(message["photo"], key=lambda item: item["width"] * item["height"])
        mime = "image/jpeg"
    else:
        file = message.get("document") or {}
        mime = file.get("mime_type")
        if mime not in ("image/jpeg", "image/png"):
            await bot.call("sendMessage", chat_id=chat_id, text=HELP)
            return
    try:
        if file.get("file_size", 0) > max_bytes:
            raise ImageError(413, "upload_too_large", "Фото слишком большое. Пришлите файл до 15 МиБ.")
        # The optional indicator has a short timeout and cannot fail a scan.
        try:
            with move_on_after(2):
                await bot.call("sendChatAction", chat_id=chat_id, action="typing")
        except TelegramError:
            logger.debug("Telegram processing indicator unavailable")
        data = await bot.download(file["file_id"], max_bytes)
        result = await analyze(data, mime)
        counts, supported = result[:2]
        report = result[2] if len(result) == 3 else None
        text = format_result(counts, supported)
        if report is not None:
            text += "\n\n" + format_report(report)
    except ImageError as exc:
        await bot.call("sendMessage", chat_id=chat_id, text=str(exc))
        return
    except TelegramError:
        await bot.call("sendMessage", chat_id=chat_id, text="Не удалось скачать фото. Отправьте его ещё раз.")
        return
    except Exception:
        logger.error("Telegram image analysis failed")
        await bot.call("sendMessage", chat_id=chat_id, text="Не удалось обработать фото. Попробуйте другое.")
        return
    reply = {}
    if "message_id" in message:
        reply["reply_parameters"] = {
            "message_id": message["message_id"], "allow_sending_without_reply": True,
        }
    await bot.call("sendMessage", chat_id=chat_id, text=text, **reply)
    logger.info("Telegram sent text counts")


async def poll_telegram(token: str, analyze: Analyze, max_bytes: int) -> None:
    # httpx normally logs full request URLs, which include the bot token.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    offset = 0
    async with httpx.AsyncClient(timeout=httpx.Timeout(40, connect=8), follow_redirects=False) as client:
        bot = Telegram(client, token)
        try:
            await bot.call("setMyCommands", commands=COMMANDS)
            logger.info("Telegram accepted bot commands")
        except TelegramError as exc:
            logger.warning("Could not register Telegram commands (status %s)", exc.status)
        while True:
            try:
                updates = await bot.call("getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
            except TelegramError as exc:
                if exc.status in (401, 404, 409):
                    logger.error("Telegram polling stopped (status %s). Check the token, webhook and other instances.",
                                 exc.status)
                    return
                logger.warning("Telegram polling unavailable (status %s). Retrying.", exc.status)
                await sleep(max(3, min(exc.retry_after, 60)))
                continue
            for update in updates:
                try:
                    if "message" in update:
                        await handle_message(bot, update["message"], analyze, min(max_bytes, MAX_DOWNLOAD))
                except TelegramError as exc:
                    logger.warning("Could not send Telegram reply (status %s)", exc.status)
                    if exc.retry_after:
                        await sleep(min(exc.retry_after, 60))
                except (KeyError, TypeError, ValueError):
                    logger.warning("Could not process Telegram update")
                offset = update["update_id"] + 1
