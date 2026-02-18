#!/usr/bin/env python3
"""
Schedule state tracking for content calendar campaigns.

Persists what has been generated, posted, or skipped so that
campaigns can be resumed after interruption.  Built on top of
the shared BaseState for crash-safe JSON persistence.
"""

import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Import shared BaseState
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).parent
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))
from base_state import BaseState  # noqa: E402


@dataclass
class ScheduleRecord:
    """Record of a scheduled post's lifecycle status."""
    day: int
    post_type: str
    group_url: str
    group_name: str
    platform: str
    status: str                     # pending | generated | posted | skipped
    content_hash: str = ""
    scheduled_date: str = ""
    generated_at: str = ""
    posted_at: str = ""
    error: Optional[str] = None


class ScheduleState(BaseState):
    """Tracks content calendar execution state.

    Each record is keyed by ``{day}_{post_type}_{group_url}`` to
    uniquely identify a scheduled post across the 14-day calendar.

    Inherits crash-safe JSON persistence from BaseState (atomic
    write via tmp + rename).
    """

    # ------------------------------------------------------------------
    # BaseState overrides
    # ------------------------------------------------------------------

    def _deserialize_records(self, records_data: list[dict]) -> None:
        """Reconstruct ScheduleRecord dataclass instances from raw dicts."""
        for data in records_data:
            record = ScheduleRecord(**data)
            key = self._make_key(record.day, record.post_type, record.group_url)
            self.records[key] = record

    def _get_record_key(self, record_data: dict) -> str:
        return self._make_key(
            record_data["day"],
            record_data["post_type"],
            record_data["group_url"],
        )

    # ------------------------------------------------------------------
    # Key helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _make_key(day: int, post_type: str, group_url: str) -> str:
        return f"{day}_{post_type}_{group_url}"

    # ------------------------------------------------------------------
    # Status transitions
    # ------------------------------------------------------------------

    def mark_pending(
        self,
        day: int,
        post_type: str,
        group_url: str,
        group_name: str,
        platform: str,
        scheduled_date: str,
    ) -> None:
        """Register a post as pending (not yet generated)."""
        key = self._make_key(day, post_type, group_url)
        self.records[key] = ScheduleRecord(
            day=day,
            post_type=post_type,
            group_url=group_url,
            group_name=group_name,
            platform=platform,
            status="pending",
            scheduled_date=scheduled_date,
        )
        self.save()

    def mark_generated(
        self,
        day: int,
        post_type: str,
        group_url: str,
        group_name: str,
        platform: str,
        content_hash: str,
        scheduled_date: str,
    ) -> None:
        """Mark a post as generated (content created, not yet posted)."""
        key = self._make_key(day, post_type, group_url)
        self.records[key] = ScheduleRecord(
            day=day,
            post_type=post_type,
            group_url=group_url,
            group_name=group_name,
            platform=platform,
            status="generated",
            content_hash=content_hash,
            scheduled_date=scheduled_date,
            generated_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )
        self.save()

    def mark_posted(self, day: int, post_type: str, group_url: str) -> None:
        """Mark a post as successfully posted."""
        key = self._make_key(day, post_type, group_url)
        if key in self.records:
            self.records[key].status = "posted"
            self.records[key].posted_at = time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
            )
            self.save()

    def mark_skipped(
        self,
        day: int,
        post_type: str,
        group_url: str,
        reason: str = "",
    ) -> None:
        """Mark a post as skipped (e.g. group is closed, already posted)."""
        key = self._make_key(day, post_type, group_url)
        if key in self.records:
            self.records[key].status = "skipped"
            self.records[key].error = reason
            self.save()

    def mark_error(
        self,
        day: int,
        post_type: str,
        group_url: str,
        error: str,
    ) -> None:
        """Record an error for a post (keeps current status)."""
        key = self._make_key(day, post_type, group_url)
        if key in self.records:
            self.records[key].error = error
            self.save()

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def is_already_processed(self, day: int, post_type: str, group_url: str) -> bool:
        """Check if a post has already been generated or posted."""
        key = self._make_key(day, post_type, group_url)
        if key not in self.records:
            return False
        return self.records[key].status in ("generated", "posted")

    def get_pending_for_day(self, day: int) -> list[ScheduleRecord]:
        """Get all pending records for a specific day."""
        return [
            r for r in self.records.values()
            if r.day == day and r.status == "pending"
        ]

    def get_generated_for_day(self, day: int) -> list[ScheduleRecord]:
        """Get all generated (ready to post) records for a specific day."""
        return [
            r for r in self.records.values()
            if r.day == day and r.status == "generated"
        ]

    def get_posted_for_day(self, day: int) -> list[ScheduleRecord]:
        """Get all posted records for a specific day."""
        return [
            r for r in self.records.values()
            if r.day == day and r.status == "posted"
        ]

    def get_all_by_status(self, status: str) -> list[ScheduleRecord]:
        """Get all records with a given status."""
        return [r for r in self.records.values() if r.status == status]

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------

    def get_campaign_stats(self) -> dict:
        """Return campaign-level statistics."""
        stats: dict[str, int] = {
            "total": len(self.records),
            "pending": 0,
            "generated": 0,
            "posted": 0,
            "skipped": 0,
        }
        for r in self.records.values():
            if r.status in stats:
                stats[r.status] += 1

        # Per-day breakdown
        days: dict[int, dict[str, int]] = {}
        for r in self.records.values():
            if r.day not in days:
                days[r.day] = {"pending": 0, "generated": 0, "posted": 0, "skipped": 0}
            if r.status in days[r.day]:
                days[r.day][r.status] += 1

        return {
            **stats,
            "campaign_start": self.campaign_start,
            "by_day": days,
        }

    def get_stats(self) -> dict:
        """Override BaseState.get_stats with campaign-specific stats."""
        return self.get_campaign_stats()
