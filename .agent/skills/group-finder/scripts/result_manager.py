#!/usr/bin/env python3
"""
Result manager for group discovery.

Handles deduplication, merging, filtering, scoring, and export
of discovered Facebook groups and Telegram groups.
"""

import csv
import json
import logging
import os
from dataclasses import dataclass, field, asdict
from typing import Optional
from urllib.parse import urlparse

import click

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Unified group model
# ---------------------------------------------------------------------------

@dataclass
class Group:
    platform: str
    name: str
    url: str
    description: str = ""
    members: Optional[int] = None
    active_users: int = 0
    privacy: str = "unknown"
    discovered_via: str = ""
    niche_relevance: float = 0.0
    location_match: bool = False
    raw_snippet: str = ""
    title: str = ""
    # Facebook search metadata (from search results page)
    posts_per_day: Optional[int] = None       # e.g. 90 from "90+ posts a day"
    posts_per_day_text: str = ""              # Raw text: "90+ posts a day"
    # Liveness scoring fields (populated by liveness_scorer.py)
    liveness_score: float = 0.0
    activity_score: float = 0.0
    engagement_score: float = 0.0
    quality_score: float = 0.0
    avg_comments_per_post: float = 0.0
    posts_last_24h: int = 0


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

def normalize_url(url: str) -> str:
    """Normalize URL to canonical form for deduplication."""
    url = url.strip().rstrip("/")
    # Remove www prefix
    url = url.replace("://www.", "://")
    # Remove trailing query params
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".lower()


def merge_groups(existing: Group, new: Group) -> Group:
    """Merge two records for the same group, keeping the richest data."""
    if not existing.description and new.description:
        existing.description = new.description
    if not existing.title and new.title:
        existing.title = new.title
    if (new.members or 0) > (existing.members or 0):
        existing.members = new.members
    if new.active_users > existing.active_users:
        existing.active_users = new.active_users
    if new.niche_relevance > existing.niche_relevance:
        existing.niche_relevance = new.niche_relevance
    if new.location_match and not existing.location_match:
        existing.location_match = True
    if existing.privacy == "unknown" and new.privacy != "unknown":
        existing.privacy = new.privacy
    # Merge posts_per_day — keep the higher value
    if (new.posts_per_day or 0) > (existing.posts_per_day or 0):
        existing.posts_per_day = new.posts_per_day
        existing.posts_per_day_text = new.posts_per_day_text
    # Merge liveness scores — keep the higher values
    if new.liveness_score > existing.liveness_score:
        existing.liveness_score = new.liveness_score
        existing.activity_score = new.activity_score
        existing.engagement_score = new.engagement_score
        existing.quality_score = new.quality_score
    if new.avg_comments_per_post > existing.avg_comments_per_post:
        existing.avg_comments_per_post = new.avg_comments_per_post
    if new.posts_last_24h > existing.posts_last_24h:
        existing.posts_last_24h = new.posts_last_24h
    # Track all discovery sources
    existing_sources = set(existing.discovered_via.split("+"))
    new_sources = set(new.discovered_via.split("+"))
    existing.discovered_via = "+".join(sorted(existing_sources | new_sources))
    return existing


# ---------------------------------------------------------------------------
# Input parsing
# ---------------------------------------------------------------------------

def load_result_file(path: str) -> list[Group]:
    """Load groups from a JSON result file (from any discovery script)."""
    with open(path) as f:
        data = json.load(f)

    groups = []
    for item in data:
        # Detect platform from item structure
        platform = item.get("platform", "")
        if not platform:
            platform = "facebook"

        group = Group(
            platform=platform,
            name=item.get("name", item.get("display_name", "")),
            url=item.get("url", ""),
            description=item.get("description", item.get("public_description", "")),
            members=item.get("members"),
            active_users=item.get("active_users", 0),
            privacy=item.get("privacy", "unknown"),
            discovered_via=item.get("discovered_via", "unknown"),
            niche_relevance=item.get("niche_relevance", 0.0),
            location_match=item.get("location_match", False),
            raw_snippet=item.get("raw_snippet", ""),
            title=item.get("title", ""),
            posts_per_day=item.get("posts_per_day"),
            posts_per_day_text=item.get("posts_per_day_text", ""),
        )
        groups.append(group)

    return groups


# ---------------------------------------------------------------------------
# Result manager
# ---------------------------------------------------------------------------

class ResultManager:
    """Merge, deduplicate, filter, and export discovery results."""

    def __init__(self):
        self.groups: dict[str, Group] = {}

    def add_file(self, path: str):
        """Load and merge results from a JSON file."""
        groups = load_result_file(path)
        logger.info(f"Loaded {len(groups)} groups from {path}")
        for g in groups:
            self.add_group(g)

    def add_group(self, group: Group):
        """Add a single group, merging if duplicate."""
        key = normalize_url(group.url)
        if key in self.groups:
            self.groups[key] = merge_groups(self.groups[key], group)
        else:
            self.groups[key] = group

    def filter(
        self,
        min_members: int = 0,
        min_relevance: float = 0.0,
        min_posts_per_day: int = 0,
        platforms: list[str] = None,
        location_only: bool = False,
        privacy_filter: list[str] = None,
    ) -> list[Group]:
        """Filter groups by criteria."""
        results = list(self.groups.values())

        if platforms:
            results = [g for g in results if g.platform in platforms]

        if min_members > 0:
            results = [
                g for g in results
                if (g.members or 0) >= min_members
            ]

        if min_relevance > 0:
            results = [g for g in results if g.niche_relevance >= min_relevance]

        if min_posts_per_day > 0:
            results = [
                g for g in results
                if (g.posts_per_day or 0) >= min_posts_per_day
            ]

        if location_only:
            results = [g for g in results if g.location_match]

        if privacy_filter:
            results = [g for g in results if g.privacy in privacy_filter]

        return results

    def sort(self, groups: list[Group], by: str = "members") -> list[Group]:
        """Sort groups by specified field."""
        if by == "members":
            return sorted(groups, key=lambda g: g.members or 0, reverse=True)
        elif by == "relevance":
            return sorted(groups, key=lambda g: g.niche_relevance, reverse=True)
        elif by == "liveness":
            return sorted(groups, key=lambda g: g.liveness_score, reverse=True)
        elif by == "activity":
            return sorted(groups, key=lambda g: g.posts_per_day or 0, reverse=True)
        elif by == "name":
            return sorted(groups, key=lambda g: g.name.lower())
        return groups

    def export_json(self, groups: list[Group], path: str):
        """Export groups to JSON."""
        data = [asdict(g) for g in groups]
        with open(path, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.info(f"Exported {len(groups)} groups to {path} (JSON)")

    def export_csv(self, groups: list[Group], path: str):
        """Export groups to CSV."""
        if not groups:
            logger.warning("No groups to export")
            return

        fieldnames = [
            "platform", "name", "url", "members",
            "privacy", "description", "niche_relevance", "location_match",
            "discovered_via", "title",
            "posts_per_day", "posts_per_day_text",
            "liveness_score", "activity_score", "engagement_score", "quality_score",
            "avg_comments_per_post", "posts_last_24h",
        ]

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for g in groups:
                row = asdict(g)
                writer.writerow(row)

        logger.info(f"Exported {len(groups)} groups to {path} (CSV)")

    def summary(self, groups: list[Group]) -> dict:
        """Generate summary statistics."""
        fb = [g for g in groups if g.platform == "facebook"]
        tg = [g for g in groups if g.platform == "telegram"]
        return {
            "total": len(groups),
            "facebook_groups": len(fb),
            "telegram_groups": len(tg),
            "with_location_match": sum(1 for g in groups if g.location_match),
            "avg_relevance": sum(g.niche_relevance for g in groups) / max(len(groups), 1),
            "discovery_sources": list(set(
                src for g in groups for src in g.discovered_via.split("+")
            )),
            "top_facebook": [
                {"name": g.name, "url": g.url, "members": g.members}
                for g in sorted(fb, key=lambda x: x.members or 0, reverse=True)[:5]
            ],
            "top_telegram": [
                {"name": g.name, "url": g.url, "members": g.members}
                for g in sorted(tg, key=lambda x: x.members or 0, reverse=True)[:5]
            ],
        }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--input", "input_files", multiple=True, required=True, help="Input JSON files (can specify multiple)")
@click.option("--output", default="final_results.json", help="Output file path")
@click.option("--format", "output_format", type=click.Choice(["json", "csv", "both"]), default="both")
@click.option("--min-members", default=0, type=int, help="Minimum member count filter")
@click.option("--min-relevance", default=0.0, type=float, help="Minimum relevance score (0-1)")
@click.option("--min-posts-per-day", default=0, type=int, help="Minimum posts per day (from Facebook search metadata)")
@click.option("--platforms", default="", help="Filter platforms: facebook,telegram")
@click.option("--location-only", is_flag=True, help="Only show location-matched groups")
@click.option("--sort-by", type=click.Choice(["members", "relevance", "activity", "liveness", "name"]), default="members")
@click.option("--telegram-bot-token", default="", help="Telegram bot token to send results to")
@click.option("--telegram-chat-id", default="", help="Telegram chat ID (auto-detected if empty)")
@click.option("--niche", default="", help="Niche label (for Telegram message)")
@click.option("--location", default="", help="Location label (for Telegram message)")
def main(
    input_files, output, output_format, min_members,
    min_relevance, min_posts_per_day, platforms, location_only, sort_by,
    telegram_bot_token, telegram_chat_id, niche, location,
):
    """Merge, deduplicate, filter, and export discovery results."""
    manager = ResultManager()

    for path in input_files:
        if os.path.exists(path):
            manager.add_file(path)
        else:
            # Glob support
            import glob
            for f in glob.glob(path):
                manager.add_file(f)

    platform_list = [p.strip() for p in platforms.split(",") if p.strip()] or None

    groups = manager.filter(
        min_members=min_members,
        min_relevance=min_relevance,
        min_posts_per_day=min_posts_per_day,
        platforms=platform_list,
        location_only=location_only,
    )

    groups = manager.sort(groups, by=sort_by)

    # Export
    base, ext = os.path.splitext(output)
    if output_format in ("json", "both"):
        json_path = f"{base}.json" if output_format == "both" else output
        manager.export_json(groups, json_path)
    if output_format in ("csv", "both"):
        csv_path = f"{base}.csv" if output_format == "both" else output
        manager.export_csv(groups, csv_path)

    # Print summary
    summary = manager.summary(groups)
    click.echo(f"\n{'='*60}")
    click.echo(f"DISCOVERY RESULTS SUMMARY")
    click.echo(f"{'='*60}")
    click.echo(f"Total groups: {summary['total']}")
    click.echo(f"  Facebook groups:       {summary['facebook_groups']}")
    click.echo(f"  Telegram groups:       {summary['telegram_groups']}")
    click.echo(f"  Location matched:      {summary['with_location_match']}")
    click.echo(f"  Avg relevance:         {summary['avg_relevance']:.2f}")
    click.echo(f"  Discovery sources:     {', '.join(summary['discovery_sources'])}")

    # Activity stats
    groups_with_activity = [g for g in groups if (g.posts_per_day or 0) > 0]
    if groups_with_activity:
        avg_ppd = sum(g.posts_per_day for g in groups_with_activity) / len(groups_with_activity)
        click.echo(f"  Groups with activity:  {len(groups_with_activity)}")
        click.echo(f"  Avg posts/day:         {avg_ppd:.0f}")

    if summary["top_facebook"]:
        click.echo(f"\nTop Facebook groups:")
        for g in summary["top_facebook"]:
            m = f"{g['members']:,}" if g["members"] else "N/A"
            click.echo(f"  - {g['name']} ({m} members)")

    if summary.get("top_telegram"):
        click.echo(f"\nTop Telegram groups:")
        for g in summary["top_telegram"]:
            m = f"{g['members']:,}" if g["members"] else "N/A"
            click.echo(f"  - {g['name']} ({m} members)")

    # --- Send results to Telegram bot ---
    if telegram_bot_token and groups:
        try:
            from telegram_notifier import send_results_to_telegram
            click.echo(f"\nSending results to Telegram bot...")
            group_dicts = [asdict(g) for g in groups]
            ok = send_results_to_telegram(
                group_dicts,
                bot_token=telegram_bot_token,
                chat_id=telegram_chat_id,
                niche=niche,
                location=location,
            )
            if ok:
                click.echo("Results sent to Telegram bot successfully!")
            else:
                click.echo("Failed to send results to Telegram bot (check logs).")
        except ImportError:
            click.echo("telegram_notifier not found — skipping Telegram notification.")


if __name__ == "__main__":
    main()
