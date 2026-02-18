#!/usr/bin/env python3
"""
Base class for crash-safe JSON state persistence.

Provides atomic write (tmp + rename), load/save, export,
and stats template methods. Used by posting_state, comment_state,
dm_state, and schedule_state.

Shared module — used by group-poster, fb-commenter, fb-dm-responder,
content-scheduler.
"""

import json
import logging
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class BaseState:
    """
    Base class for crash-safe JSON state persistence.

    Subclasses define their own record type and implement
    get_stats() for campaign-specific statistics.
    """

    def __init__(self, state_file: str):
        self.state_file = state_file
        self.records: dict[str, Any] = {}  # keyed by unique ID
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
            self._deserialize_records(data.get("records", []))
            logger.info(
                f"Loaded state: {len(self.records)} records "
                f"(campaign started: {self.campaign_start})"
            )
        except Exception as e:
            logger.warning(f"Failed to load state from {self.state_file}: {e}")
            self.campaign_start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def _deserialize_records(self, records_data: list[dict]) -> None:
        """
        Deserialize records from JSON data.

        Override in subclasses to create proper dataclass instances.
        Default implementation stores raw dicts.
        """
        for record_data in records_data:
            key = self._get_record_key(record_data)
            self.records[key] = record_data

    def _get_record_key(self, record_data: dict) -> str:
        """
        Get the unique key for a record.

        Override in subclasses. Default uses 'group_url' or 'post_id'.
        """
        return record_data.get("group_url", record_data.get("post_id", ""))

    def save(self) -> None:
        """Atomically save state to disk."""
        data = {
            "campaign_start": self.campaign_start,
            "records": self._serialize_records(),
        }

        path = Path(self.state_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".tmp")

        tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        tmp_path.rename(path)

        logger.debug(f"State saved ({len(self.records)} records)")

    def _serialize_records(self) -> list[dict]:
        """
        Serialize records to JSON-serializable list.

        Override in subclasses if records are dataclass instances.
        """
        results = []
        for record in self.records.values():
            if hasattr(record, "__dataclass_fields__"):
                results.append(asdict(record))
            elif isinstance(record, dict):
                results.append(record)
            else:
                results.append(record)
        return results

    def export_results(self, output_path: str) -> None:
        """Export all records to a JSON file."""
        results = self._serialize_records()
        results.sort(key=lambda r: r.get("timestamp", ""))

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(results, indent=2, ensure_ascii=False))
        logger.info(f"Results exported to {output_path} ({len(results)} records)")

    def get_stats(self) -> dict:
        """
        Return summary statistics.

        Override in subclasses for campaign-specific stats.
        """
        return {
            "total_records": len(self.records),
            "campaign_start": self.campaign_start,
        }

    def clear(self) -> None:
        """Clear all records and reset state."""
        self.records.clear()
        self.campaign_start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.save()
