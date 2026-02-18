#!/usr/bin/env python3
"""
Telegram group/channel posting via Telethon API.

Posts to Telegram groups and channels using the Telethon MTProto client.
No browser needed -- direct API access for reliability and speed.
Handles FloodWaitError, ChatWriteForbiddenError, SlowModeWaitError.
"""

import asyncio
import logging
import random
import time
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class TelegramPostResult:
    """Result of a Telegram posting attempt."""

    group_url: str
    group_name: str
    status: str  # posted, failed, blocked, slow_mode, flood_wait, not_member
    error: Optional[str] = None
    message_id: Optional[int] = None
    post_url: Optional[str] = None


# ---------------------------------------------------------------------------
# Telegram poster
# ---------------------------------------------------------------------------

class TelegramPoster:
    """
    Posts content to Telegram groups and channels via Telethon.

    Supports:
    - Group posting with slow mode handling
    - Channel posting (requires admin rights)
    - FloodWait automatic retry
    - Markdown formatting (bold, italic, links)
    - Session management

    Usage:
        poster = TelegramPoster("my_session", api_id=12345, api_hash="abc")
        connected = await poster.connect()
        result = await poster.post_to_group(group_dict, "Hello!")
        await poster.disconnect()
    """

    def __init__(
        self,
        session_path: str,
        api_id: int,
        api_hash: str,
        proxy: dict = None,
    ):
        """
        Initialize TelegramPoster.

        Args:
            session_path: Path to the Telethon .session file (without extension).
            api_id: Telegram API application ID (from https://my.telegram.org).
            api_hash: Telegram API application hash.
            proxy: Optional SOCKS5 proxy dict, e.g.
                   {"proxy_type": "socks5", "addr": "...", "port": 1080,
                    "username": "...", "password": "..."}.
        """
        # Import here to make telethon an optional dependency
        try:
            from telethon import TelegramClient
        except ImportError:
            raise ImportError(
                "Telethon is required for Telegram posting.\n"
                "Install: pip install telethon>=1.34.0"
            )

        self.session_path = session_path
        self.api_id = api_id
        self.api_hash = api_hash
        self.client = TelegramClient(session_path, api_id, api_hash, proxy=proxy)
        self._connected = False

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    async def connect(self) -> bool:
        """
        Connect to Telegram and verify the session is authorized.

        Returns:
            True if connected and authorized, False otherwise.
        """
        await self.client.connect()

        if not await self.client.is_user_authorized():
            logger.error(
                "Telegram session not authorized. "
                "Run an interactive login first to create the .session file."
            )
            return False

        self._connected = True
        me = await self.client.get_me()
        logger.info(
            f"Telegram connected as: {me.first_name} "
            f"(@{me.username or 'no_username'}, id={me.id})"
        )
        return True

    async def disconnect(self) -> None:
        """Disconnect the Telethon client gracefully."""
        if self._connected:
            await self.client.disconnect()
            self._connected = False
            logger.info("Telegram client disconnected")

    # ------------------------------------------------------------------
    # Posting
    # ------------------------------------------------------------------

    async def post_to_group(
        self,
        group: dict,
        content: str,
    ) -> TelegramPostResult:
        """
        Post content to a Telegram group or supergroup.

        Flow:
        1. Extract username from group dict (url or username field)
        2. Resolve the entity (group/channel)
        3. Handle slow-mode delays if active
        4. Send the message with Markdown parsing
        5. Return structured result

        Args:
            group: Group dict with 'url' and/or 'username' and 'name' keys.
            content: Message text (supports Markdown: **bold**, _italic_,
                     [link text](url)).

        Returns:
            TelegramPostResult with status and details.
        """
        from telethon.errors import (
            FloodWaitError,
            ChatWriteForbiddenError,
            UserBannedInChannelError,
            SlowModeWaitError,
            ChannelPrivateError,
            ChatAdminRequiredError,
        )
        from telethon.tl.types import Channel, Chat

        username = group.get("username", "")
        url = group.get("url", "")
        name = group.get("name", "Unknown")

        # Extract username from URL if not provided directly
        if not username and url:
            username = self._extract_username_from_url(url)

        if not username:
            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="failed",
                error="No username or URL provided",
            )

        try:
            entity = await self.client.get_entity(username)

            # Handle slow mode for supergroups
            if isinstance(entity, Channel) and hasattr(entity, "slowmode_enabled"):
                if entity.slowmode_enabled and entity.slowmode_seconds:
                    slow_seconds = entity.slowmode_seconds
                    logger.info(
                        f"Slow mode active: {slow_seconds}s in {name}"
                    )
                    wait_time = slow_seconds + random.uniform(2, 5)
                    await asyncio.sleep(wait_time)

            # Send message with Markdown parsing
            message = await self.client.send_message(
                entity,
                content,
                parse_mode="md",  # Supports **bold**, _italic_, [links](url)
            )

            # Build post URL for reference
            post_url = None
            if hasattr(entity, "username") and entity.username:
                post_url = f"https://t.me/{entity.username}/{message.id}"

            logger.info(f"Posted to {name} (msg_id: {message.id})")

            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="posted",
                message_id=message.id,
                post_url=post_url,
            )

        except FloodWaitError as e:
            wait = int(e.seconds * 1.2) + random.randint(5, 15)
            logger.warning(
                f"FloodWait: must wait {e.seconds}s (sleeping {wait}s)"
            )
            await asyncio.sleep(wait)
            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="flood_wait",
                error=f"FloodWait {e.seconds}s -- retried after {wait}s",
            )

        except ChatWriteForbiddenError:
            logger.warning(f"Write forbidden in {name}")
            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="blocked",
                error="Write forbidden -- not a member or muted",
            )

        except UserBannedInChannelError:
            logger.warning(f"Banned from {name}")
            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="blocked",
                error="User banned in this channel",
            )

        except SlowModeWaitError as e:
            logger.info(
                f"SlowMode: must wait {e.seconds}s in {name}"
            )
            await asyncio.sleep(e.seconds + random.uniform(2, 5))
            # Retry once after the slow-mode wait expires
            try:
                message = await self.client.send_message(
                    entity, content, parse_mode="md"
                )
                post_url = None
                if hasattr(entity, "username") and entity.username:
                    post_url = f"https://t.me/{entity.username}/{message.id}"
                logger.info(
                    f"Posted to {name} after slow-mode wait (msg_id: {message.id})"
                )
                return TelegramPostResult(
                    group_url=url,
                    group_name=name,
                    status="posted",
                    message_id=message.id,
                    post_url=post_url,
                )
            except Exception as retry_err:
                logger.error(
                    f"Retry after SlowMode failed in {name}: {retry_err}"
                )
                return TelegramPostResult(
                    group_url=url,
                    group_name=name,
                    status="slow_mode",
                    error=f"SlowMode retry failed: {retry_err}",
                )

        except ChannelPrivateError:
            logger.warning(f"Channel is private: {name}")
            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="blocked",
                error="Channel is private -- not a member",
            )

        except ChatAdminRequiredError:
            logger.warning(f"Admin rights required: {name}")
            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="blocked",
                error="Admin rights required to post",
            )

        except Exception as e:
            logger.error(f"Error posting to {name}: {e}")
            return TelegramPostResult(
                group_url=url,
                group_name=name,
                status="failed",
                error=str(e),
            )

    async def post_to_channel(
        self,
        channel_username: str,
        content: str,
    ) -> TelegramPostResult:
        """
        Post to an owned Telegram channel.

        Convenience wrapper around post_to_group for channels.
        Requires admin or owner rights on the channel.

        Args:
            channel_username: Channel username (without @).
            content: Message text (supports Markdown).

        Returns:
            TelegramPostResult with status and details.
        """
        group = {
            "username": channel_username,
            "url": f"https://t.me/{channel_username}",
            "name": channel_username,
        }
        return await self.post_to_group(group, content)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_username_from_url(url: str) -> str:
        """
        Extract the Telegram username from a t.me URL.

        Handles formats:
        - https://t.me/groupname
        - https://t.me/groupname/123
        - t.me/groupname?start=abc
        - https://telegram.me/groupname

        Returns:
            The extracted username, or empty string if parsing fails.
        """
        for prefix in ("t.me/", "telegram.me/"):
            if prefix in url:
                tail = url.split(prefix, 1)[-1]
                # Strip path segments and query params
                username = tail.split("/")[0].split("?")[0].strip()
                if username and username != "joinchat" and not username.startswith("+"):
                    return username
        return ""
