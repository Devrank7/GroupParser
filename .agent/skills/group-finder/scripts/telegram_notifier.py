#!/usr/bin/env python3
"""
Telegram Bot notifier for group discovery results.

Sends structured discovery results to a Telegram bot.
Handles message splitting (Telegram's 4096 char limit),
sends both summary and full JSON file.
"""

import json
import logging
import os
import tempfile
from dataclasses import asdict
from typing import Optional

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Telegram message limit
MAX_MESSAGE_LENGTH = 4096


class TelegramNotifier:
    """Send discovery results to a Telegram bot."""

    def __init__(self, bot_token: str, chat_id: str = ""):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.api_base = f"https://api.telegram.org/bot{bot_token}"
        self.client = httpx.Client(timeout=30)

    def _send_message(self, text: str, chat_id: str = "", parse_mode: str = "HTML") -> bool:
        """Send a text message via Telegram Bot API."""
        cid = chat_id or self.chat_id
        if not cid:
            logger.error("No chat_id specified")
            return False

        url = f"{self.api_base}/sendMessage"
        payload = {
            "chat_id": cid,
            "text": text,
            "parse_mode": parse_mode,
        }

        try:
            resp = self.client.post(url, json=payload)
            data = resp.json()
            if data.get("ok"):
                return True
            else:
                logger.error(f"Telegram API error: {data.get('description', 'unknown')}")
                return False
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False

    def _send_long_message(self, text: str, chat_id: str = "") -> bool:
        """Send a message, splitting into chunks if needed."""
        if len(text) <= MAX_MESSAGE_LENGTH:
            return self._send_message(text, chat_id)

        # Split by lines, respecting the limit
        lines = text.split("\n")
        chunks = []
        current_chunk = ""

        for line in lines:
            if len(current_chunk) + len(line) + 1 > MAX_MESSAGE_LENGTH - 50:
                chunks.append(current_chunk)
                current_chunk = line
            else:
                current_chunk += "\n" + line if current_chunk else line

        if current_chunk:
            chunks.append(current_chunk)

        success = True
        for i, chunk in enumerate(chunks):
            if i > 0:
                # Small delay between chunks to avoid rate limit
                import time
                time.sleep(0.5)
            if not self._send_message(chunk, chat_id):
                success = False

        return success

    def _send_document(self, file_path: str, caption: str = "", chat_id: str = "") -> bool:
        """Send a file as a document via Telegram Bot API."""
        cid = chat_id or self.chat_id
        if not cid:
            logger.error("No chat_id specified")
            return False

        url = f"{self.api_base}/sendDocument"

        try:
            with open(file_path, "rb") as f:
                files = {"document": (os.path.basename(file_path), f)}
                data = {"chat_id": cid, "caption": caption[:1024] if caption else ""}
                resp = self.client.post(url, data=data, files=files)

            result = resp.json()
            if result.get("ok"):
                return True
            else:
                logger.error(f"Telegram API error: {result.get('description', 'unknown')}")
                return False
        except Exception as e:
            logger.error(f"Failed to send Telegram document: {e}")
            return False

    def get_updates(self) -> list[dict]:
        """Get recent messages to find chat_id."""
        url = f"{self.api_base}/getUpdates"
        try:
            resp = self.client.get(url)
            data = resp.json()
            if data.get("ok"):
                return data.get("result", [])
        except Exception as e:
            logger.error(f"Failed to get updates: {e}")
        return []

    def detect_chat_id(self) -> str:
        """Auto-detect chat_id from recent messages to the bot."""
        updates = self.get_updates()
        for update in reversed(updates):
            msg = update.get("message", {})
            chat = msg.get("chat", {})
            chat_id = chat.get("id")
            if chat_id:
                self.chat_id = str(chat_id)
                logger.info(f"Detected chat_id: {self.chat_id}")
                return self.chat_id
        return ""

    def send_discovery_results(
        self,
        groups: list[dict],
        niche: str = "",
        location: str = "",
        chat_id: str = "",
        send_json_file: bool = True,
    ) -> bool:
        """
        Send discovery results to Telegram.

        Sends:
        1. Summary message with stats and top groups
        2. JSON file with all groups (as document attachment)
        """
        cid = chat_id or self.chat_id

        # Auto-detect chat_id if not set
        if not cid:
            cid = self.detect_chat_id()
            if not cid:
                logger.error(
                    "Cannot detect chat_id. Send any message to the bot first, "
                    "then retry. Or pass --chat-id explicitly."
                )
                return False

        total = len(groups)
        if total == 0:
            self._send_message("No groups found.", cid)
            return True

        # Separate by platform
        fb_groups = [g for g in groups if g.get("platform") == "facebook"]
        tg_groups = [g for g in groups if g.get("platform") == "telegram"]

        # Groups with activity data
        active_groups = [g for g in groups if (g.get("posts_per_day") or 0) > 0]

        # Build summary message
        header = f"<b>GROUP DISCOVERY RESULTS</b>\n"
        if niche:
            header += f"Niche: <b>{niche}</b>\n"
        if location:
            header += f"Location: <b>{location}</b>\n"
        header += f"\n<b>Found: {total} groups</b>\n"
        if fb_groups:
            header += f"  Facebook: {len(fb_groups)}\n"
        if tg_groups:
            header += f"  Telegram: {len(tg_groups)}\n"
        if active_groups:
            avg_ppd = sum(g.get("posts_per_day", 0) for g in active_groups) / len(active_groups)
            header += f"  With activity data: {len(active_groups)}\n"
            header += f"  Avg posts/day: {avg_ppd:.0f}\n"

        # Top groups by members
        top_fb = sorted(fb_groups, key=lambda g: g.get("members") or 0, reverse=True)[:10]
        top_tg = sorted(tg_groups, key=lambda g: g.get("members") or 0, reverse=True)[:5]

        if top_fb:
            header += f"\n<b>Top Facebook groups:</b>\n"
            for i, g in enumerate(top_fb, 1):
                name = g.get("name", "—")[:50]
                members = g.get("members")
                m_str = f"{members:,}" if members else "N/A"
                privacy = g.get("privacy", "?")
                ppd = g.get("posts_per_day")
                ppd_str = f" | {ppd}+ posts/day" if ppd else ""
                url = g.get("url", "")
                header += f"{i}. <b>{name}</b>\n"
                header += f"   {privacy} | {m_str} members{ppd_str}\n"
                if url:
                    header += f"   {url}\n"

        if top_tg:
            header += f"\n<b>Top Telegram groups:</b>\n"
            for i, g in enumerate(top_tg, 1):
                name = g.get("name", "—")[:50]
                members = g.get("members")
                m_str = f"{members:,}" if members else "N/A"
                url = g.get("url", "")
                header += f"{i}. <b>{name}</b> ({m_str} members)\n"
                if url:
                    header += f"   {url}\n"

        # Send summary
        success = self._send_long_message(header, cid)

        # Send JSON file
        if send_json_file and success:
            # Create temp file
            suffix = f"_{niche}_{location}".replace(" ", "_") if niche else ""
            tmp_path = os.path.join(
                tempfile.gettempdir(),
                f"groups{suffix}.json"
            )
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(groups, f, indent=2, ensure_ascii=False)

            caption = f"All {total} groups ({niche} {location})".strip()
            file_success = self._send_document(tmp_path, caption, cid)

            # Cleanup
            try:
                os.remove(tmp_path)
            except Exception:
                pass

            if file_success:
                logger.info(f"Sent {total} groups to Telegram bot (chat_id={cid})")
            else:
                logger.warning("Summary sent, but JSON file failed to send")

            return success and file_success

        return success


# ---------------------------------------------------------------------------
# Standalone usage
# ---------------------------------------------------------------------------

def send_results_to_telegram(
    groups: list[dict],
    bot_token: str,
    chat_id: str = "",
    niche: str = "",
    location: str = "",
) -> bool:
    """
    Convenience function to send results to Telegram.

    Supports multiple chat_ids separated by comma:
        send_results_to_telegram(groups, "TOKEN", chat_id="123,456")

    Usage:
        from telegram_notifier import send_results_to_telegram
        send_results_to_telegram(groups, "BOT_TOKEN", chat_id="123456")
    """
    notifier = TelegramNotifier(bot_token)

    # Support multiple chat_ids separated by comma
    chat_ids = [cid.strip() for cid in chat_id.split(",") if cid.strip()] if chat_id else []

    if not chat_ids:
        # Auto-detect if no chat_ids given
        return notifier.send_discovery_results(groups, niche, location)

    all_ok = True
    for cid in chat_ids:
        logger.info(f"Sending results to chat_id={cid}")
        ok = notifier.send_discovery_results(groups, niche, location, chat_id=cid)
        if not ok:
            all_ok = False
    return all_ok


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import click

    @click.command()
    @click.option("--input", "input_file", required=True, help="JSON file with groups")
    @click.option("--bot-token", required=True, help="Telegram bot token")
    @click.option("--chat-id", default="", help="Telegram chat ID (auto-detected if empty)")
    @click.option("--niche", default="", help="Niche label for the message")
    @click.option("--location", default="", help="Location label for the message")
    def main(input_file, bot_token, chat_id, niche, location):
        """Send discovery results to a Telegram bot."""
        with open(input_file) as f:
            groups = json.load(f)

        click.echo(f"Loaded {len(groups)} groups from {input_file}")

        notifier = TelegramNotifier(bot_token, chat_id)

        if not chat_id:
            click.echo("No --chat-id provided. Trying auto-detection...")
            click.echo("(Send any message to the bot first if this fails)")
            detected = notifier.detect_chat_id()
            if detected:
                click.echo(f"Detected chat_id: {detected}")
            else:
                click.echo("Failed to detect chat_id. Send a message to the bot and retry.")
                return

        success = notifier.send_discovery_results(
            groups, niche=niche, location=location,
        )

        if success:
            click.echo("Results sent to Telegram successfully!")
        else:
            click.echo("Failed to send results to Telegram.")

    main()
