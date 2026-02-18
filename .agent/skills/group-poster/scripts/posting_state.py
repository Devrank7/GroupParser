#!/usr/bin/env python3
"""
Campaign state persistence for crash-safe resume.

Tracks which groups have been posted to, with what content,
and the result status. Enables resuming interrupted campaigns
without double-posting or missing groups.
"""

import json
import logging
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class PostRecord:
    """Record of a single posting attempt."""

    group_url: str
    group_name: str
    platform: str
    account_id: str
    status: str  # posted, pending_approval, failed, blocked, rate_limited, skipped
    content_hash: str
    timestamp: str
    error: Optional[str] = None
    post_url: Optional[str] = None


class PostingState:
    """
    Manages campaign posting state with atomic persistence.

    Tracks every posting attempt and enables crash-safe resume.
    Uses atomic writes (write to temp, then rename) to prevent
    data corruption on interruption.
    """

    def __init__(self, state_file: str = "posting_state.json"):
        self.state_file = state_file
        self.records: dict[str, PostRecord] = {}  # keyed by group_url
        self.campaign_start: Optional[str] = None
        self._load()

    def _load(self) -> None:
        """Load state from file if it exists."""
        path = Path(self.state_file)
        if not path.exists():
            self.campaign_start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return

        try:
            data = json.loads(path.read_text())
            self.campaign_start = data.get("campaign_start", "")

            for record_data in data.get("records", []):
                record = PostRecord(**record_data)
                self.records[record.group_url] = record

            logger.info(
                f"Loaded posting state: {len(self.records)} records "
                f"(campaign started: {self.campaign_start})"
            )
        except Exception as e:
            logger.warning(f"Failed to load posting state: {e}")
            self.campaign_start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def save(self) -> None:
        """Atomically save state to disk."""
        data = {
            "campaign_start": self.campaign_start,
            "records": [asdict(r) for r in self.records.values()],
        }

        path = Path(self.state_file)
        tmp_path = path.with_suffix(".tmp")

        tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        tmp_path.rename(path)

        logger.debug(f"Posting state saved ({len(self.records)} records)")

    def mark_posted(
        self,
        group_url: str,
        group_name: str,
        platform: str,
        account_id: str,
        status: str,
        content_hash: str,
        error: Optional[str] = None,
        post_url: Optional[str] = None,
    ) -> None:
        """Record a posting attempt."""
        record = PostRecord(
            group_url=group_url,
            group_name=group_name,
            platform=platform,
            account_id=account_id,
            status=status,
            content_hash=content_hash,
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            error=error,
            post_url=post_url,
        )
        self.records[group_url] = record
        self.save()

    def is_posted(self, group_url: str) -> bool:
        """Check if a group has already been successfully posted to."""
        record = self.records.get(group_url)
        if not record:
            return False
        # Consider posted or pending_approval as "done"
        return record.status in ("posted", "pending_approval")

    def is_attempted(self, group_url: str) -> bool:
        """Check if a posting attempt was made to this group (any status)."""
        return group_url in self.records

    def get_pending_groups(self, all_groups: list[dict]) -> list[dict]:
        """
        Filter group list to only those not yet posted to.

        Returns groups that either haven't been attempted or
        previously failed (allowing retry).
        """
        pending = []
        for group in all_groups:
            url = group.get("url", "")
            record = self.records.get(url)

            if record is None:
                # Never attempted
                pending.append(group)
            elif record.status in ("failed", "rate_limited"):
                # Previously failed — allow retry
                pending.append(group)
            # Skip: posted, pending_approval, blocked, skipped

        return pending

    def get_campaign_stats(self) -> dict:
        """Return summary statistics for the campaign."""
        stats = {
            "total_attempted": len(self.records),
            "posted": 0,
            "pending_approval": 0,
            "failed": 0,
            "blocked": 0,
            "rate_limited": 0,
            "skipped": 0,
            "campaign_start": self.campaign_start,
        }

        for record in self.records.values():
            status = record.status
            if status in stats:
                stats[status] += 1

        stats["success_rate"] = (
            (stats["posted"] + stats["pending_approval"])
            / max(stats["total_attempted"], 1)
            * 100
        )

        return stats

    def get_records_by_status(self, status: str) -> list[PostRecord]:
        """Get all records with a specific status."""
        return [r for r in self.records.values() if r.status == status]

    def export_results(self, output_path: str) -> None:
        """Export all posting results to a JSON file."""
        results = [asdict(r) for r in self.records.values()]
        results.sort(key=lambda r: r["timestamp"])

        path = Path(output_path)
        path.write_text(json.dumps(results, indent=2, ensure_ascii=False))
        logger.info(f"Results exported to {output_path} ({len(results)} records)")
