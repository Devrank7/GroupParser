#!/usr/bin/env python3
"""
Comment campaign state persistence for crash-safe resume.

Tracks which posts have been commented on, with what content,
and the result status. Enables resuming interrupted campaigns
without double-commenting or missing posts.

Extends BaseState from shared module for atomic persistence.
"""

import logging
import time
from dataclasses import dataclass
from typing import Optional

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))

from base_state import BaseState

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class CommentRecord:
    """Record of a single commenting attempt."""

    post_id: str
    post_url: str
    group_url: str
    group_name: str
    account_id: str
    category: str  # lack_of_clients, marketing_questions, ai_automation, chatbot_questions, business_problems
    status: str  # commented, failed, blocked
    comment_hash: str
    timestamp: str
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# CommentState
# ---------------------------------------------------------------------------

class CommentState(BaseState):
    """
    Manages comment campaign state with atomic persistence.

    Tracks every commenting attempt and enables crash-safe resume.
    Extends BaseState for atomic writes (write to temp, then rename).

    Usage:
        state = CommentState("results/comment_state.json")
        if not state.is_commented(post_id):
            # ... do the commenting ...
            state.mark_commented(post_id, ...)
    """

    def _deserialize_records(self, records_data: list[dict]) -> None:
        """Deserialize CommentRecord instances from JSON data."""
        for record_data in records_data:
            try:
                record = CommentRecord(**record_data)
                self.records[record.post_id] = record
            except (TypeError, KeyError) as e:
                logger.warning(f"Skipping malformed record: {e}")
                continue

    def _get_record_key(self, record_data: dict) -> str:
        """Get the unique key for a record (post_id)."""
        return record_data.get("post_id", "")

    def is_commented(self, post_id: str) -> bool:
        """
        Check if a post has already been successfully commented on.

        Returns True if the post was commented or is in a terminal state
        (commented, blocked). Failed posts can be retried.
        """
        record = self.records.get(post_id)
        if not record:
            return False
        # Consider commented or blocked as "done" (don't retry blocked)
        return record.status in ("commented", "blocked")

    def is_attempted(self, post_id: str) -> bool:
        """Check if a commenting attempt was made on this post (any status)."""
        return post_id in self.records

    def mark_commented(
        self,
        post_id: str,
        post_url: str,
        group_url: str,
        group_name: str,
        account_id: str,
        category: str,
        status: str,
        comment_hash: str,
        error: Optional[str] = None,
    ) -> None:
        """
        Record a commenting attempt.

        Saves atomically after each record to enable crash-safe resume.
        """
        record = CommentRecord(
            post_id=post_id,
            post_url=post_url,
            group_url=group_url,
            group_name=group_name,
            account_id=account_id,
            category=category,
            status=status,
            comment_hash=comment_hash,
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            error=error,
        )
        self.records[post_id] = record
        self.save()

        logger.info(
            f"Comment record: {status} on {post_id} "
            f"(group: {group_name}, category: {category})"
        )

    def get_pending_posts(self, scanned_posts: list) -> list:
        """
        Filter scanned posts to only those not yet commented on.

        Returns posts that either haven't been attempted or
        previously failed (allowing retry). Blocked posts are skipped.

        Args:
            scanned_posts: List of ScannedPost dataclass instances

        Returns:
            Filtered list of ScannedPost instances
        """
        pending = []
        for post in scanned_posts:
            post_id = post.post_id if hasattr(post, "post_id") else post.get("post_id", "")
            record = self.records.get(post_id)

            if record is None:
                # Never attempted
                pending.append(post)
            elif record.status == "failed":
                # Previously failed -- allow retry
                pending.append(post)
            # Skip: commented, blocked

        return pending

    def get_campaign_stats(self) -> dict:
        """Return summary statistics for the commenting campaign."""
        stats = {
            "total_attempted": len(self.records),
            "commented": 0,
            "failed": 0,
            "blocked": 0,
            "campaign_start": self.campaign_start,
            "by_category": {},
            "by_group": {},
        }

        for record in self.records.values():
            status = record.status
            if status in stats:
                stats[status] += 1

            # Category breakdown
            cat = record.category
            if cat not in stats["by_category"]:
                stats["by_category"][cat] = {"commented": 0, "failed": 0, "blocked": 0}
            if status in stats["by_category"][cat]:
                stats["by_category"][cat][status] += 1

            # Group breakdown
            gname = record.group_name
            if gname not in stats["by_group"]:
                stats["by_group"][gname] = {"commented": 0, "failed": 0, "blocked": 0}
            if status in stats["by_group"][gname]:
                stats["by_group"][gname][status] += 1

        stats["success_rate"] = (
            stats["commented"] / max(stats["total_attempted"], 1) * 100
        )

        return stats

    def get_records_by_status(self, status: str) -> list[CommentRecord]:
        """Get all records with a specific status."""
        return [r for r in self.records.values() if r.status == status]

    def get_records_by_group(self, group_url: str) -> list[CommentRecord]:
        """Get all records for a specific group."""
        return [r for r in self.records.values() if r.group_url == group_url]

    def get_today_comment_count(self, account_id: str) -> int:
        """Get the number of comments made today by a specific account."""
        today = time.strftime("%Y-%m-%d")
        count = 0
        for record in self.records.values():
            if record.account_id != account_id:
                continue
            if record.status != "commented":
                continue
            if record.timestamp.startswith(today):
                count += 1
        return count
