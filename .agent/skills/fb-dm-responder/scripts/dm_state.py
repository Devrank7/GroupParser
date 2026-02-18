#!/usr/bin/env python3
"""
DM campaign state persistence for crash-safe resume.

Tracks leads through the DM funnel pipeline: detection, outreach,
URL collection, demo delivery, and call booking. Enables resuming
interrupted campaigns and querying leads by stage.

Extends BaseState from shared module for atomic persistence.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Optional

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))

from base_state import BaseState

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

STAGES = (
    "DETECTED",
    "DM_STEP1",
    "URL_RECEIVED",
    "AWAITING_DEMO",
    "DM_STEP2",
    "POSITIVE",
    "DM_STEP3",
    "CALL_BOOKED",
    "LOST",
)

FOLLOWUP_DELAY_HOURS = 24


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class LeadRecord:
    """Record of a single lead in the DM pipeline."""

    lead_id: str
    author_name: str
    author_profile_url: str
    stage: str  # DETECTED, DM_STEP1, URL_RECEIVED, AWAITING_DEMO, DM_STEP2, POSITIVE, DM_STEP3, CALL_BOOKED, LOST
    post_id: str
    group_url: str
    timestamp: str
    account_id: str = ""
    website_url: Optional[str] = None
    demo_url: Optional[str] = None
    comment_text: str = ""
    trigger_type: str = ""
    last_contact_timestamp: Optional[str] = None
    follow_up_sent: bool = False
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# DMState
# ---------------------------------------------------------------------------

class DMState(BaseState):
    """
    Manages DM campaign state with atomic persistence.

    Tracks every lead through the DM funnel and enables crash-safe resume.
    Extends BaseState for atomic writes (write to temp, then rename).

    Usage:
        state = DMState("results/dm_state.json")
        state.add_lead(lead_id, author_name, ...)
        state.update_stage(lead_id, "DM_STEP1")
        awaiting = state.get_awaiting_demo()
    """

    def _deserialize_records(self, records_data: list[dict]) -> None:
        """Deserialize LeadRecord instances from JSON data."""
        for record_data in records_data:
            try:
                record = LeadRecord(**record_data)
                self.records[record.lead_id] = record
            except (TypeError, KeyError) as e:
                logger.warning(f"Skipping malformed lead record: {e}")
                continue

    def _get_record_key(self, record_data: dict) -> str:
        """Get the unique key for a record (lead_id)."""
        return record_data.get("lead_id", "")

    # ---------------------------------------------------------------------------
    # Lead management
    # ---------------------------------------------------------------------------

    def add_lead(
        self,
        lead_id: str,
        author_name: str,
        author_profile_url: str,
        post_id: str,
        group_url: str,
        comment_text: str = "",
        trigger_type: str = "",
        account_id: str = "",
        notes: Optional[str] = None,
    ) -> LeadRecord:
        """
        Add a new lead to the pipeline in DETECTED stage.

        Saves atomically after adding. Skips if lead already exists.

        Args:
            lead_id: Unique identifier for this lead (e.g. profile_url hash)
            author_name: Name of the comment author
            author_profile_url: Facebook profile URL of the author
            post_id: ID of the post where trigger was detected
            group_url: URL of the group containing the post
            comment_text: The triggering comment text
            trigger_type: Which trigger word matched
            account_id: ID of the account that will DM this lead
            notes: Optional notes

        Returns:
            The created LeadRecord
        """
        if lead_id in self.records:
            logger.debug(f"Lead {lead_id} already exists, skipping add")
            return self.records[lead_id]

        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        record = LeadRecord(
            lead_id=lead_id,
            author_name=author_name,
            author_profile_url=author_profile_url,
            stage="DETECTED",
            post_id=post_id,
            group_url=group_url,
            comment_text=comment_text,
            trigger_type=trigger_type,
            account_id=account_id,
            timestamp=now,
            last_contact_timestamp=None,
            follow_up_sent=False,
            notes=notes,
        )
        self.records[lead_id] = record
        self.save()

        logger.info(
            f"Lead added: {author_name} ({lead_id}) "
            f"— trigger: '{trigger_type}' in group {group_url}"
        )
        return record

    def update_stage(self, lead_id: str, new_stage: str) -> Optional[LeadRecord]:
        """
        Update a lead's pipeline stage.

        Also updates last_contact_timestamp for outreach stages.

        Args:
            lead_id: The lead to update
            new_stage: One of STAGES constants

        Returns:
            Updated LeadRecord or None if not found
        """
        record = self.records.get(lead_id)
        if not record:
            logger.warning(f"Lead {lead_id} not found for stage update")
            return None

        if new_stage not in STAGES:
            logger.warning(f"Invalid stage: {new_stage}")
            return None

        old_stage = record.stage
        record.stage = new_stage

        # Update contact timestamp for outreach stages
        if new_stage in ("DM_STEP1", "DM_STEP2", "DM_STEP3"):
            record.last_contact_timestamp = time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
            )

        self.save()

        logger.info(
            f"Lead {record.author_name} ({lead_id}): "
            f"{old_stage} -> {new_stage}"
        )
        return record

    def set_website_url(self, lead_id: str, website_url: str) -> Optional[LeadRecord]:
        """
        Set the website URL provided by the lead.

        Automatically transitions lead to AWAITING_DEMO stage.

        Args:
            lead_id: The lead to update
            website_url: URL provided by the lead

        Returns:
            Updated LeadRecord or None if not found
        """
        record = self.records.get(lead_id)
        if not record:
            logger.warning(f"Lead {lead_id} not found for URL update")
            return None

        record.website_url = website_url
        record.stage = "AWAITING_DEMO"
        self.save()

        logger.info(
            f"Lead {record.author_name}: website URL set to {website_url}, "
            f"stage -> AWAITING_DEMO"
        )
        return record

    def set_demo_url(self, lead_id: str, demo_url: str) -> Optional[LeadRecord]:
        """
        Set the demo URL for a lead (after manual demo generation).

        Does NOT advance the stage — use update_stage() to move to DM_STEP2.

        Args:
            lead_id: The lead to update
            demo_url: Generated demo widget URL

        Returns:
            Updated LeadRecord or None if not found
        """
        record = self.records.get(lead_id)
        if not record:
            logger.warning(f"Lead {lead_id} not found for demo URL update")
            return None

        record.demo_url = demo_url
        self.save()

        logger.info(f"Lead {record.author_name}: demo URL set to {demo_url}")
        return record

    def mark_follow_up_sent(self, lead_id: str) -> Optional[LeadRecord]:
        """
        Mark that a follow-up message has been sent to this lead.

        Args:
            lead_id: The lead to update

        Returns:
            Updated LeadRecord or None if not found
        """
        record = self.records.get(lead_id)
        if not record:
            logger.warning(f"Lead {lead_id} not found for follow-up mark")
            return None

        record.follow_up_sent = True
        record.last_contact_timestamp = time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
        )
        self.save()

        logger.info(f"Lead {record.author_name}: follow-up marked as sent")
        return record

    # ---------------------------------------------------------------------------
    # Queries
    # ---------------------------------------------------------------------------

    def get_leads_by_stage(self, stage: str) -> list[LeadRecord]:
        """
        Get all leads at a specific pipeline stage.

        Args:
            stage: One of STAGES constants

        Returns:
            List of LeadRecord instances at that stage
        """
        return [r for r in self.records.values() if r.stage == stage]

    def get_awaiting_demo(self) -> list[LeadRecord]:
        """
        Get leads in AWAITING_DEMO stage (need manual demo generation).

        Returns:
            List of LeadRecord instances awaiting demo
        """
        return self.get_leads_by_stage("AWAITING_DEMO")

    def get_needs_followup(self) -> list[LeadRecord]:
        """
        Get leads that need a follow-up message.

        Criteria:
        - In DM_STEP1 or DM_STEP2 stage
        - last_contact_timestamp > 24h ago
        - follow_up_sent is False

        Returns:
            List of LeadRecord instances needing follow-up
        """
        now = time.time()
        cutoff = now - (FOLLOWUP_DELAY_HOURS * 3600)
        results = []

        for record in self.records.values():
            if record.stage not in ("DM_STEP1", "DM_STEP2"):
                continue
            if record.follow_up_sent:
                continue
            if not record.last_contact_timestamp:
                continue

            # Parse ISO timestamp
            try:
                ts = time.mktime(
                    time.strptime(
                        record.last_contact_timestamp, "%Y-%m-%dT%H:%M:%SZ"
                    )
                )
                if ts < cutoff:
                    results.append(record)
            except (ValueError, OverflowError):
                logger.warning(
                    f"Invalid timestamp for lead {record.lead_id}: "
                    f"{record.last_contact_timestamp}"
                )
                continue

        return results

    def get_today_dm_count(self, account_id: str = "") -> int:
        """
        Get the number of DMs sent today.

        Args:
            account_id: Filter by account ID (empty string = all accounts)

        Returns:
            Count of DMs sent today
        """
        today = time.strftime("%Y-%m-%d")
        count = 0

        for record in self.records.values():
            if account_id and record.account_id != account_id:
                continue
            # Count stages that involved sending a DM
            if record.stage not in ("DM_STEP1", "DM_STEP2", "DM_STEP3", "POSITIVE",
                                     "CALL_BOOKED", "URL_RECEIVED", "AWAITING_DEMO"):
                continue
            if record.last_contact_timestamp and record.last_contact_timestamp.startswith(today):
                count += 1

        return count

    def get_pipeline_stats(self) -> dict:
        """
        Return summary statistics for the DM pipeline.

        Returns:
            Dict with counts per stage and conversion metrics
        """
        stats = {
            "total_leads": len(self.records),
            "campaign_start": self.campaign_start,
            "by_stage": {},
            "follow_ups_pending": 0,
            "demos_pending": 0,
            "conversion_rate": 0.0,
        }

        for stage in STAGES:
            stats["by_stage"][stage] = 0

        for record in self.records.values():
            if record.stage in stats["by_stage"]:
                stats["by_stage"][record.stage] += 1

        stats["follow_ups_pending"] = len(self.get_needs_followup())
        stats["demos_pending"] = len(self.get_awaiting_demo())

        # Conversion rate: CALL_BOOKED / total leads
        total = max(stats["total_leads"], 1)
        booked = stats["by_stage"].get("CALL_BOOKED", 0)
        stats["conversion_rate"] = booked / total * 100

        return stats

    def get_stats(self) -> dict:
        """Override BaseState.get_stats() with pipeline-specific stats."""
        return self.get_pipeline_stats()

    def lead_exists(self, author_profile_url: str) -> bool:
        """
        Check if a lead already exists by profile URL.

        Useful for deduplication before adding from trigger events.

        Args:
            author_profile_url: Facebook profile URL to check

        Returns:
            True if a lead with this profile URL already exists
        """
        for record in self.records.values():
            if record.author_profile_url == author_profile_url:
                return True
        return False
