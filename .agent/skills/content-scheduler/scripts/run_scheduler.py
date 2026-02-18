#!/usr/bin/env python3
"""
Content scheduling engine — 14-day campaign calendar.

Generates a content calendar with post type rotation,
creates LLM prompts for each scheduled post, and tracks
execution state for resume support.

Usage::

    # Generate full 14-day calendar
    python run_scheduler.py --groups data/groups.json --generate-calendar

    # View specific day
    python run_scheduler.py --groups data/groups.json --day 3

    # Custom start date and output
    python run_scheduler.py --groups data/groups.json \\
        --generate-calendar --start-date 2026-03-01 \\
        --output-dir ./results --output my_calendar.json
"""

import json
import os
import sys
import logging
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

# ---------------------------------------------------------------------------
# Path setup — ensure sibling modules are importable
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from calendar_engine import CalendarEngine, PostType, CALENDAR_TEMPLATE  # noqa: E402
from post_templates import get_template_info, TEMPLATES, list_post_types  # noqa: E402
from schedule_state import ScheduleState  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)
console = Console()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


@click.command()
@click.option(
    "--groups",
    required=True,
    type=click.Path(exists=True),
    help="Path to groups JSON file (scored_groups.json from group-finder).",
)
@click.option(
    "--config",
    "config_path",
    default=None,
    type=click.Path(),
    help="Path to config file (optional).",
)
@click.option(
    "--start-date",
    default=None,
    help="Campaign start date (YYYY-MM-DD). Defaults to today.",
)
@click.option(
    "--day",
    default=0,
    type=int,
    help="Show/generate plan for a specific day (1-14). 0 = full calendar.",
)
@click.option(
    "--generate-calendar",
    "gen_cal",
    is_flag=True,
    help="Generate and export the full 14-day calendar to JSON.",
)
@click.option(
    "--export-day",
    default=0,
    type=int,
    help="Export a specific day's posts to a separate JSON file.",
)
@click.option(
    "--output-dir",
    default=None,
    help="Directory for output files. Defaults to skill results directory.",
)
@click.option(
    "--output",
    default="content_calendar.json",
    help="Calendar output filename.",
)
@click.option(
    "--list-types",
    is_flag=True,
    help="List all available post types and exit.",
)
def main(
    groups: str,
    config_path: str | None,
    start_date: str | None,
    day: int,
    gen_cal: bool,
    export_day: int,
    output_dir: str | None,
    output: str,
    list_types: bool,
) -> None:
    """
    Content scheduling engine for 14-day campaigns.

    Generates a structured content calendar that distributes post types
    across discovered groups. Designed to work with group-finder (for
    group lists) and group-poster (for posting).

    \b
    Examples:
        # Generate full calendar
        python run_scheduler.py --groups data/groups.json --generate-calendar

        # View day 5 plan
        python run_scheduler.py --groups data/groups.json --day 5

        # Export day 3 posts for group-poster
        python run_scheduler.py --groups data/groups.json --export-day 3

        # List available post types
        python run_scheduler.py --groups data/groups.json --list-types
    """
    # ------------------------------------------------------------------
    # Handle --list-types
    # ------------------------------------------------------------------
    if list_types:
        _print_post_types()
        return

    # ------------------------------------------------------------------
    # Resolve output directory
    # ------------------------------------------------------------------
    if output_dir is None:
        output_dir = str(SCRIPT_DIR.parent / "results")
    os.makedirs(output_dir, exist_ok=True)

    # ------------------------------------------------------------------
    # Load config (optional)
    # ------------------------------------------------------------------
    config: dict = {}
    if config_path and Path(config_path).exists():
        with open(config_path) as f:
            config = json.load(f)
        logger.info("Loaded config from %s", config_path)

    # ------------------------------------------------------------------
    # Load groups
    # ------------------------------------------------------------------
    with open(groups) as f:
        group_list = json.load(f)

    if not group_list:
        console.print("[red]Error: groups file is empty.[/red]")
        sys.exit(1)

    # ------------------------------------------------------------------
    # Banner
    # ------------------------------------------------------------------
    console.print(f"\n{'=' * 60}")
    console.print("[bold]CONTENT SCHEDULER — 14-Day Campaign Calendar[/bold]")
    console.print(f"{'=' * 60}")
    console.print(f"Groups:     {groups} ({len(group_list)} groups)")
    console.print(f"Start date: {start_date or 'today'}")
    console.print(f"Output dir: {output_dir}")
    console.print(f"{'=' * 60}\n")

    # ------------------------------------------------------------------
    # Generate calendar
    # ------------------------------------------------------------------
    engine = CalendarEngine(
        campaign_start_date=start_date,
        groups=group_list,
    )
    calendar = engine.generate_calendar()

    # ------------------------------------------------------------------
    # Export full calendar
    # ------------------------------------------------------------------
    if gen_cal:
        output_path = os.path.join(output_dir, output)
        engine.export_calendar(output_path)
        console.print(f"[green]Calendar exported to {output_path}[/green]\n")

    # ------------------------------------------------------------------
    # Export specific day
    # ------------------------------------------------------------------
    if export_day > 0:
        day_output = os.path.join(output_dir, f"day_{export_day}_posts.json")
        engine.export_day_posts(export_day, day_output)
        console.print(f"[green]Day {export_day} exported to {day_output}[/green]\n")

    # ------------------------------------------------------------------
    # Display calendar
    # ------------------------------------------------------------------
    if day > 0:
        plan = engine.get_day_plan(day)
        if plan:
            _print_day_plan(plan)
        else:
            console.print(f"[red]Day {day} not found in calendar.[/red]")
    else:
        _print_calendar_summary(engine)

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    summary = engine.get_summary()
    console.print(f"\n{'=' * 60}")
    console.print("[bold]CALENDAR SUMMARY[/bold]")
    console.print(f"{'=' * 60}")
    console.print(f"Period:          {summary['start_date']} -> {summary['end_date']}")
    console.print(f"Comment days:    {summary['comment_only_days']}")
    console.print(f"Posting days:    {summary['posting_days']}")
    console.print(f"Total posts:     {summary['total_scheduled_posts']}")
    console.print(f"Groups covered:  {summary['groups_count']}")

    if summary["posts_by_type"]:
        console.print("\nPosts by type:")
        for pt, count in sorted(summary["posts_by_type"].items()):
            info = get_template_info(pt)
            desc = info["description"][:50]
            console.print(f"  {pt}: {count} ({desc}...)")

    console.print(f"{'=' * 60}\n")


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------


def _print_day_plan(plan) -> None:
    """Print a detailed day plan with all scheduled posts."""
    console.print(f"\n[bold]Day {plan.day} — {plan.date}[/bold]")

    if plan.is_comment_only:
        console.print(
            "  [yellow]COMMENT ONLY[/yellow] — No posts, focus on commenting"
        )
        console.print(f"  Groups to comment in: {len(plan.comment_groups)}")
        if plan.comment_groups:
            for i, g in enumerate(plan.comment_groups[:5], 1):
                name = g.get("name", g.get("url", "unknown"))
                console.print(f"    {i}. {name}")
            if len(plan.comment_groups) > 5:
                console.print(
                    f"    ... and {len(plan.comment_groups) - 5} more"
                )
    else:
        console.print(f"  Post types: {', '.join(plan.post_types)}")
        console.print(f"  Scheduled posts: {len(plan.scheduled_posts)}")

        for i, post in enumerate(plan.scheduled_posts, 1):
            console.print(f"\n  [{i}] {post.post_type} -> {post.group_name}")
            console.print(f"      Platform: {post.platform}")
            console.print(f"      URL:      {post.group_url}")
            # Show first 120 chars of prompt
            prompt_preview = post.content_prompt[:120].replace("\n", " ")
            console.print(f"      Prompt:   {prompt_preview}...")


def _print_calendar_summary(engine) -> None:
    """Print a compact calendar overview table."""
    table = Table(
        title="14-Day Content Calendar",
        show_header=True,
        header_style="bold",
    )
    table.add_column("Day", justify="right", width=4)
    table.add_column("Date", width=12)
    table.add_column("Type", width=35)
    table.add_column("Posts", justify="right", width=6)
    table.add_column("Status", width=10)

    for plan in engine.calendar:
        types_str = ", ".join(plan.post_types)
        if plan.is_comment_only:
            post_count = "—"
            status = "[yellow]comment[/yellow]"
        else:
            post_count = str(len(plan.scheduled_posts))
            status = "[green]post[/green]"

        table.add_row(
            str(plan.day),
            plan.date,
            types_str,
            post_count,
            status,
        )

    console.print(table)


def _print_post_types() -> None:
    """Print all available post types with descriptions."""
    console.print("\n[bold]Available Post Types[/bold]\n")

    table = Table(show_header=True, header_style="bold")
    table.add_column("Post Type", width=25)
    table.add_column("Max Words", justify="right", width=10)
    table.add_column("Description", width=50)

    for pt_info in list_post_types():
        table.add_row(
            pt_info["post_type"],
            str(pt_info["max_words"]),
            pt_info["description"],
        )

    console.print(table)
    console.print()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    main()
