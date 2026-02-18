#!/usr/bin/env python3
"""
Multi-account rotation and session tracking.

Manages multiple accounts with LRU rotation, daily posting limits,
session rest enforcement, and per-account activity history.

Shared module — used by group-poster, fb-commenter, fb-dm-responder.
"""

import json
import logging
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Account:
    """Represents an automation account with its configuration and state."""

    id: str
    platform: str
    cookies_path: str
    proxy: Optional[str] = None
    timezone: str = "America/New_York"
    locale: str = "en-US"
    warmup_level: str = "aged"  # new, warmed, aged, trusted
    max_posts_per_day: int = 20
    max_actions_per_session: int = 150
    notes: str = ""

    # Runtime state (not from config)
    last_session_end: float = 0.0
    posts_today: int = 0
    posts_today_date: str = ""
    total_posts: int = 0
    last_post_time: float = 0.0
    is_active: bool = False


# Default limits by warmup level
WARMUP_LIMITS = {
    "new": {"max_posts_per_day": 5, "max_actions_per_session": 50},
    "warmed": {"max_posts_per_day": 12, "max_actions_per_session": 100},
    "aged": {"max_posts_per_day": 20, "max_actions_per_session": 150},
    "trusted": {"max_posts_per_day": 35, "max_actions_per_session": 200},
}


class AccountManager:
    """
    Manages account rotation, session tracking, and daily limits.

    Uses Least Recently Used (LRU) rotation to distribute activity
    load evenly across accounts.
    """

    def __init__(self, accounts_config: list[dict], session_rest_hours: float = 6.0):
        self.session_rest_hours = session_rest_hours
        self.accounts: dict[str, Account] = {}
        self.state_file: Optional[str] = None

        for cfg in accounts_config:
            account = Account(
                id=cfg["id"],
                platform=cfg["platform"],
                cookies_path=cfg["cookies_path"],
                proxy=cfg.get("proxy"),
                timezone=cfg.get("timezone", "America/New_York"),
                locale=cfg.get("locale", "en-US"),
                warmup_level=cfg.get("warmup_level", "aged"),
                max_posts_per_day=cfg.get(
                    "max_posts_per_day",
                    WARMUP_LIMITS.get(cfg.get("warmup_level", "aged"), {}).get(
                        "max_posts_per_day", 20
                    ),
                ),
                max_actions_per_session=cfg.get(
                    "max_actions_per_session",
                    WARMUP_LIMITS.get(cfg.get("warmup_level", "aged"), {}).get(
                        "max_actions_per_session", 150
                    ),
                ),
                notes=cfg.get("notes", ""),
            )
            self.accounts[account.id] = account

        logger.info(
            f"AccountManager initialized with {len(self.accounts)} accounts "
            f"(rest: {session_rest_hours}h)"
        )

    def load_state(self, state_file: str) -> None:
        """Load account state from a previous session."""
        self.state_file = state_file
        path = Path(state_file)
        if not path.exists():
            return

        try:
            state = json.loads(path.read_text())
            for account_id, account_state in state.items():
                if account_id in self.accounts:
                    acc = self.accounts[account_id]
                    acc.last_session_end = account_state.get("last_session_end", 0.0)
                    acc.posts_today = account_state.get("posts_today", 0)
                    acc.posts_today_date = account_state.get("posts_today_date", "")
                    acc.total_posts = account_state.get("total_posts", 0)
                    acc.last_post_time = account_state.get("last_post_time", 0.0)
            logger.info(f"Loaded account state from {state_file}")
        except Exception as e:
            logger.warning(f"Failed to load account state: {e}")

    def save_state(self) -> None:
        """Save account state to disk."""
        if not self.state_file:
            return

        state = {}
        for account_id, acc in self.accounts.items():
            state[account_id] = {
                "last_session_end": acc.last_session_end,
                "posts_today": acc.posts_today,
                "posts_today_date": acc.posts_today_date,
                "total_posts": acc.total_posts,
                "last_post_time": acc.last_post_time,
            }

        path = Path(self.state_file)
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(state, indent=2))
        tmp_path.rename(path)

    def _reset_daily_count_if_needed(self, account: Account) -> None:
        """Reset daily post count if the date has changed."""
        today = time.strftime("%Y-%m-%d")
        if account.posts_today_date != today:
            account.posts_today = 0
            account.posts_today_date = today

    def is_rested(self, account_id: str) -> bool:
        """Check if account has rested enough since its last session."""
        account = self.accounts[account_id]
        if account.last_session_end == 0:
            return True
        hours_since = (time.time() - account.last_session_end) / 3600
        return hours_since >= self.session_rest_hours

    def is_under_daily_limit(self, account_id: str) -> bool:
        """Check if account is under its daily posting limit."""
        account = self.accounts[account_id]
        self._reset_daily_count_if_needed(account)
        return account.posts_today < account.max_posts_per_day

    def get_available_accounts(self, platform: str) -> list[Account]:
        """
        Return accounts that are rested, under daily limit, and not active.

        Sorted by last_post_time ascending (LRU — least recently used first).
        """
        available = []
        for acc in self.accounts.values():
            if acc.platform != platform:
                continue
            if acc.is_active:
                continue
            if not self.is_rested(acc.id):
                continue
            if not self.is_under_daily_limit(acc.id):
                continue
            available.append(acc)

        available.sort(key=lambda a: a.last_post_time)
        return available

    def get_next_account(self, platform: str) -> Optional[Account]:
        """
        Get the next available account using LRU rotation.

        Returns None if no accounts are available.
        """
        available = self.get_available_accounts(platform)
        if not available:
            logger.warning(f"No available {platform} accounts (all busy, resting, or at daily limit)")
            return None

        account = available[0]
        logger.info(
            f"Selected account: {account.id} "
            f"(posts today: {account.posts_today}/{account.max_posts_per_day}, "
            f"level: {account.warmup_level})"
        )
        return account

    def mark_session_active(self, account_id: str) -> None:
        """Mark an account as actively in use."""
        self.accounts[account_id].is_active = True
        logger.debug(f"Account {account_id} marked active")

    def mark_session_done(self, account_id: str) -> None:
        """Mark an account's session as completed."""
        account = self.accounts[account_id]
        account.is_active = False
        account.last_session_end = time.time()
        self.save_state()
        logger.info(f"Account {account_id} session done (posts today: {account.posts_today})")

    def record_post(self, account_id: str, group_url: str, status: str) -> None:
        """Record an activity attempt for an account."""
        account = self.accounts[account_id]
        self._reset_daily_count_if_needed(account)

        if status in ("posted", "pending_approval", "commented"):
            account.posts_today += 1
            account.total_posts += 1

        account.last_post_time = time.time()
        self.save_state()

        logger.info(
            f"Account {account_id}: {status} to {group_url} "
            f"(day: {account.posts_today}/{account.max_posts_per_day})"
        )

    def get_daily_post_count(self, account_id: str) -> int:
        """Get the number of posts made today by this account."""
        account = self.accounts[account_id]
        self._reset_daily_count_if_needed(account)
        return account.posts_today

    def get_summary(self) -> dict:
        """Get a summary of all accounts' status."""
        summary = {
            "total_accounts": len(self.accounts),
            "accounts": [],
        }
        for acc in self.accounts.values():
            self._reset_daily_count_if_needed(acc)
            summary["accounts"].append({
                "id": acc.id,
                "platform": acc.platform,
                "warmup_level": acc.warmup_level,
                "posts_today": acc.posts_today,
                "max_posts_per_day": acc.max_posts_per_day,
                "total_posts": acc.total_posts,
                "is_rested": self.is_rested(acc.id),
                "is_active": acc.is_active,
            })
        return summary
