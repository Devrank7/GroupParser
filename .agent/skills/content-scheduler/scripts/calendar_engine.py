#!/usr/bin/env python3
"""
14-day content calendar engine.

Generates a structured content calendar with post type rotation,
group distribution, and scheduling. Integrates with group-poster
(for posting) and fb-commenter (for comment-only days).
"""

import json
import logging
import os
import sys
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class PostType(str, Enum):
    """Content post types for the 14-day calendar."""
    COMMENT_ONLY = "comment_only"
    PROVOCATIVE_QUESTION = "provocative_question"
    MINI_CASE = "mini_case"
    VIDEO_POST = "video_post"
    STATISTICS = "statistics"
    POLL = "poll"
    SOCIAL_PROOF = "social_proof"


# ---------------------------------------------------------------------------
# 14-day content calendar template
# Each day maps to a list of post types to create.
# Days 1-2 are comment-only (observation period).
# Days 3-14 escalate through engagement-driving formats.
# ---------------------------------------------------------------------------
CALENDAR_TEMPLATE: dict[int, list[PostType]] = {
    1: [PostType.COMMENT_ONLY],
    2: [PostType.COMMENT_ONLY],
    3: [PostType.PROVOCATIVE_QUESTION],
    4: [PostType.MINI_CASE],
    5: [PostType.VIDEO_POST],
    6: [PostType.VIDEO_POST],
    7: [PostType.STATISTICS, PostType.POLL],
    8: [PostType.STATISTICS],
    9: [PostType.SOCIAL_PROOF],
    10: [PostType.MINI_CASE, PostType.SOCIAL_PROOF],
    11: [PostType.PROVOCATIVE_QUESTION, PostType.STATISTICS],
    12: [PostType.SOCIAL_PROOF, PostType.POLL],
    13: [PostType.VIDEO_POST, PostType.MINI_CASE],
    14: [PostType.SOCIAL_PROOF, PostType.STATISTICS],
}

# How many groups to post to per post type per day
POSTS_PER_TYPE: dict[PostType, int] = {
    PostType.COMMENT_ONLY: 0,           # No posts, only comments
    PostType.PROVOCATIVE_QUESTION: 3,   # Post to 3 groups
    PostType.MINI_CASE: 2,
    PostType.VIDEO_POST: 2,
    PostType.STATISTICS: 2,
    PostType.POLL: 2,
    PostType.SOCIAL_PROOF: 3,
}


@dataclass
class ScheduledPost:
    """A single scheduled post in the calendar."""
    day: int
    post_type: str              # PostType value
    group_url: str
    group_name: str
    platform: str
    content_prompt: str         # LLM prompt for content generation
    scheduled_date: str         # ISO date string
    status: str = "pending"     # pending | generated | posted | skipped
    content: str = ""           # Filled after generation
    content_hash: str = ""


@dataclass
class DayPlan:
    """Plan for a single day in the campaign."""
    day: int
    date: str
    post_types: list[str]
    is_comment_only: bool
    scheduled_posts: list[ScheduledPost] = field(default_factory=list)
    comment_groups: list[dict] = field(default_factory=list)  # Groups to comment in


class CalendarEngine:
    """
    Generates and manages 14-day content calendars.

    Distributes post types across groups and days according to
    the CALENDAR_TEMPLATE. For comment-only days, generates a
    list of groups for the fb-commenter skill.

    Usage::

        engine = CalendarEngine(
            campaign_start_date="2026-03-01",
            groups=scored_group_list,
        )
        calendar = engine.generate_calendar()
        engine.export_calendar("results/content_calendar.json")
    """

    def __init__(
        self,
        campaign_start_date: Optional[str] = None,
        groups: Optional[list[dict]] = None,
    ):
        if campaign_start_date:
            self.start_date = datetime.fromisoformat(campaign_start_date)
        else:
            self.start_date = datetime.now().replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        self.groups: list[dict] = groups or []
        self.calendar: list[DayPlan] = []

    # ------------------------------------------------------------------
    # Calendar generation
    # ------------------------------------------------------------------

    def generate_calendar(self) -> list[DayPlan]:
        """Generate a full 14-day content calendar.

        Returns a list of DayPlan objects, one per day.  For comment-only
        days the ``comment_groups`` field is populated; for posting days
        ``scheduled_posts`` contains one ScheduledPost per group/post-type
        combination.
        """
        from post_templates import get_template_prompt

        self.calendar = []
        group_index = 0

        for day_num in range(1, 15):
            day_date = self.start_date + timedelta(days=day_num - 1)
            post_types = CALENDAR_TEMPLATE.get(day_num, [PostType.SOCIAL_PROOF])
            is_comment_only = post_types == [PostType.COMMENT_ONLY]

            day_plan = DayPlan(
                day=day_num,
                date=day_date.strftime("%Y-%m-%d"),
                post_types=[pt.value for pt in post_types],
                is_comment_only=is_comment_only,
            )

            if is_comment_only:
                # For comment-only days, assign groups for commenting
                day_plan.comment_groups = self.groups[:20]  # Max 20 groups
            else:
                # For posting days, distribute groups across post types
                for post_type in post_types:
                    num_posts = POSTS_PER_TYPE.get(post_type, 2)

                    for _ in range(num_posts):
                        if not self.groups:
                            break

                        group = self.groups[group_index % len(self.groups)]
                        group_index += 1

                        prompt = get_template_prompt(
                            post_type.value,
                            group.get("name", ""),
                            group.get("description", ""),
                        )

                        scheduled = ScheduledPost(
                            day=day_num,
                            post_type=post_type.value,
                            group_url=group.get("url", ""),
                            group_name=group.get("name", ""),
                            platform=group.get("platform", "facebook"),
                            content_prompt=prompt,
                            scheduled_date=day_date.strftime("%Y-%m-%d"),
                        )
                        day_plan.scheduled_posts.append(scheduled)

            self.calendar.append(day_plan)

        total_posts = sum(len(d.scheduled_posts) for d in self.calendar)
        comment_days = sum(1 for d in self.calendar if d.is_comment_only)
        logger.info(
            "Generated 14-day calendar starting %s",
            self.start_date.strftime("%Y-%m-%d"),
        )
        logger.info("  Total scheduled posts: %d", total_posts)
        logger.info("  Comment-only days: %d", comment_days)

        return self.calendar

    # ------------------------------------------------------------------
    # Day-level access
    # ------------------------------------------------------------------

    def get_day_plan(self, day: int) -> Optional[DayPlan]:
        """Get the plan for a specific day number (1-14)."""
        for plan in self.calendar:
            if plan.day == day:
                return plan
        return None

    def get_todays_plan(self) -> Optional[DayPlan]:
        """Get the plan for today based on campaign start date.

        Returns None if today falls outside the 14-day window.
        """
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        day_num = (today - self.start_date).days + 1
        if 1 <= day_num <= 14:
            return self.get_day_plan(day_num)
        return None

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def export_calendar(self, output_path: str) -> None:
        """Export the full calendar to a JSON file."""
        data = []
        for day_plan in self.calendar:
            day_data = {
                "day": day_plan.day,
                "date": day_plan.date,
                "post_types": day_plan.post_types,
                "is_comment_only": day_plan.is_comment_only,
                "scheduled_posts": [asdict(sp) for sp in day_plan.scheduled_posts],
                "comment_groups": day_plan.comment_groups,
                "comment_groups_count": len(day_plan.comment_groups),
            }
            data.append(day_data)

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        logger.info("Calendar exported to %s", output_path)

    def export_day_posts(self, day: int, output_path: str) -> None:
        """Export posts for a single day to a JSON file.

        Useful for passing a day's posts to the group-poster skill.
        """
        plan = self.get_day_plan(day)
        if not plan:
            logger.warning("Day %d not found in calendar", day)
            return

        data = {
            "day": plan.day,
            "date": plan.date,
            "is_comment_only": plan.is_comment_only,
            "posts": [asdict(sp) for sp in plan.scheduled_posts],
            "comment_groups": plan.comment_groups,
        }

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        logger.info("Day %d posts exported to %s", day, output_path)

    # ------------------------------------------------------------------
    # Summary / stats
    # ------------------------------------------------------------------

    def get_summary(self) -> dict:
        """Get calendar summary statistics."""
        total_posts = sum(len(d.scheduled_posts) for d in self.calendar)
        by_type: dict[str, int] = {}
        for day in self.calendar:
            for post in day.scheduled_posts:
                by_type[post.post_type] = by_type.get(post.post_type, 0) + 1

        return {
            "start_date": self.start_date.strftime("%Y-%m-%d"),
            "end_date": (self.start_date + timedelta(days=13)).strftime("%Y-%m-%d"),
            "total_days": 14,
            "comment_only_days": sum(
                1 for d in self.calendar if d.is_comment_only
            ),
            "posting_days": sum(
                1 for d in self.calendar if not d.is_comment_only
            ),
            "total_scheduled_posts": total_posts,
            "posts_by_type": by_type,
            "groups_count": len(self.groups),
        }
