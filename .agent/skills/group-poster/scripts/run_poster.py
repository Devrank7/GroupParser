#!/usr/bin/env python3
"""
Main orchestrator for group posting campaigns.

Coordinates group loading, content spinning, account rotation,
browser management, and platform-specific posting with full
anti-ban rate limiting and crash-safe state persistence.

Usage:
    python run_poster.py --groups data/facebook.groups.json --ad data/ad.md --platform facebook
    python run_poster.py --groups data/facebook.groups.json --ad data/ad.md --platform facebook --resume
"""

import asyncio
import json
import os
import sys
import time
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import click
from rich.console import Console
from rich.table import Table

# Add scripts directory to path
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from browser_manager import BrowserManager
from human_simulator import random_delay, browse_feed, random_navigation
from content_spinner import ContentSpinner, content_hash
from account_manager import AccountManager
from posting_state import PostingState
from facebook_poster import FacebookPoster

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)
console = Console()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_config(config_path: str) -> dict:
    """Load configuration from JSON file."""
    if os.path.exists(config_path):
        with open(config_path) as f:
            return json.load(f)
    logger.warning(f"Config not found at {config_path}, using defaults")
    return {}


def load_groups(groups_path: str) -> list[dict]:
    """Load group list from JSON file."""
    with open(groups_path) as f:
        groups = json.load(f)
    logger.info(f"Loaded {len(groups)} groups from {groups_path}")
    return groups


def is_night_mode(timezone: str, sleep_start: int, sleep_end: int) -> bool:
    """Check if current time is within night mode hours for a timezone."""
    try:
        tz = ZoneInfo(timezone)
        now = datetime.now(tz)
        hour = now.hour
        if sleep_start > sleep_end:
            # Crosses midnight (e.g., 23-7)
            return hour >= sleep_start or hour < sleep_end
        else:
            return sleep_start <= hour < sleep_end
    except Exception:
        return False


async def wait_for_night_mode_end(
    timezone: str, sleep_end: int
) -> None:
    """Wait until night mode ends."""
    logger.info(
        f"Night mode active (tz={timezone}). "
        f"Waiting until {sleep_end}:00..."
    )
    while True:
        try:
            tz = ZoneInfo(timezone)
            now = datetime.now(tz)
            if now.hour >= sleep_end and now.hour < 23:
                break
        except Exception:
            break
        await asyncio.sleep(60)
    logger.info("Night mode ended, resuming...")


# ---------------------------------------------------------------------------
# Main posting loop
# ---------------------------------------------------------------------------

async def run_campaign(
    groups: list[dict],
    ad_path: str,
    platform: str,
    config: dict,
    resume: bool,
    dry_run: bool,
    output_dir: str,
    max_posts: int,
) -> dict:
    """
    Run the full posting campaign.

    Returns campaign statistics dict.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Initialize components
    rate_limits = config.get("rate_limits", {}).get(platform, {})
    posting_config = config.get("posting", {})
    spinning_config = config.get("content_spinning", {})
    camoufox_config = config.get("camoufox", {})
    night_config = posting_config.get("night_mode", {})

    # Content spinner
    spinner = ContentSpinner(
        ad_template_path=ad_path,
        min_uniqueness_score=spinning_config.get("min_uniqueness_score", 0.7),
        max_length_words=spinning_config.get("max_length_words", 200),
    )

    # Account manager
    accounts_config = [
        a for a in config.get("accounts", [])
        if a.get("platform") == platform
    ]
    if not accounts_config:
        logger.error(f"No {platform} accounts configured")
        return {"error": f"No {platform} accounts in config"}

    account_mgr = AccountManager(
        accounts_config,
        session_rest_hours=rate_limits.get("session_rest_hours", 6),
    )
    account_state_file = os.path.join(output_dir, f"account_state_{platform}.json")
    account_mgr.load_state(account_state_file)

    # Posting state
    state_file = os.path.join(output_dir, f"posting_state_{platform}.json")
    state = PostingState(state_file if resume else state_file)

    # Filter to pending groups
    pending = state.get_pending_groups(groups)
    if max_posts > 0:
        pending = pending[:max_posts]

    logger.info(f"Campaign: {len(pending)} groups pending ({len(groups)} total)")

    if not pending:
        logger.info("No pending groups — campaign complete")
        return state.get_campaign_stats()

    # Dry run: generate content variations only
    if dry_run:
        return await _dry_run(pending, spinner, platform, output_dir)

    # Main posting loop
    batch_count = 0
    batch_size = rate_limits.get("batch_size", 3)
    post_delay_min = rate_limits.get("post_delay_min", 300)
    post_delay_max = rate_limits.get("post_delay_max", 600)
    batch_rest_min = rate_limits.get("batch_rest_min", 900)
    batch_rest_max = rate_limits.get("batch_rest_max", 1800)
    screenshot_dir = os.path.join(output_dir, "screenshots")

    current_account = None
    current_browser = None

    try:
        for gi, group in enumerate(pending, 1):
            group_url = group.get("url", "")
            group_name = group.get("name", "Unknown")

            console.print(f"\n[bold]--- [{gi}/{len(pending)}] {group_name} ---[/bold]")

            # Night mode check
            if night_config.get("enabled", False) and current_account:
                tz = current_account.timezone
                start_h = night_config.get("sleep_start_hour", 23)
                end_h = night_config.get("sleep_end_hour", 7)
                if is_night_mode(tz, start_h, end_h):
                    await wait_for_night_mode_end(tz, end_h)

            # Get next available account
            account = account_mgr.get_next_account(platform)
            if not account:
                logger.warning("No available accounts. Waiting 30 min...")
                await asyncio.sleep(1800)
                account = account_mgr.get_next_account(platform)
                if not account:
                    logger.error("Still no accounts available. Stopping campaign.")
                    break

            # Switch browser if account changed
            if current_account is None or current_account.id != account.id:
                # Close previous browser
                if current_browser:
                    account_mgr.mark_session_done(current_account.id)
                    await current_browser.close()

                # Start new browser for this account
                current_account = account
                account_mgr.mark_session_active(account.id)

                current_browser = BrowserManager(
                    proxy=account.proxy,
                    headless=camoufox_config.get("headless", False),
                    timezone=account.timezone,
                    locale=account.locale,
                    viewport_width=camoufox_config.get("viewport_width", 1366),
                    viewport_height=camoufox_config.get("viewport_height", 768),
                )
                await current_browser.start()
                await current_browser.load_cookies_for_platform(
                    account.cookies_path, platform
                )

                # Verify login
                logged_in = await current_browser.verify_login(platform)
                if not logged_in:
                    logger.error(
                        f"Account {account.id} login failed. Skipping."
                    )
                    account_mgr.mark_session_done(account.id)
                    await current_browser.close()
                    current_browser = None
                    current_account = None
                    continue

                # Session warmup: browse feed
                warmup_min = posting_config.get("session_warmup_min", 120)
                warmup_max = posting_config.get("session_warmup_max", 300)
                warmup_duration = random.uniform(warmup_min, warmup_max)
                await browse_feed(current_browser.page, platform, warmup_duration)

                batch_count = 0  # Reset batch counter for new session

            # Generate content variation
            variation_prompt = spinner.generate_variation_prompt(
                group_name=group_name,
                group_description=group.get("description", ""),
                platform=platform,
                custom_prompt=spinning_config.get("variation_prompt", ""),
            )

            # The AI agent generates the actual content when running this skill.
            # For script-only execution, use the template as-is with a note.
            content = _get_content_for_group(spinner, variation_prompt)

            # Validate uniqueness
            is_unique, similarity = spinner.validate_uniqueness(content)
            if not is_unique:
                logger.warning(
                    f"Content not unique enough (similarity: {similarity:.2f}). "
                    "Regeneration needed."
                )
                # In agent mode, the agent would regenerate. In script mode, proceed with warning.

            c_hash = spinner.add_to_history(content)

            # Post to group
            if platform == "facebook":
                poster = FacebookPoster(current_browser, screenshot_dir)
                result = await poster.post_to_group(group, content)
            else:
                logger.error(f"Unknown platform: {platform}")
                continue

            # Record result
            state.mark_posted(
                group_url=group_url,
                group_name=group_name,
                platform=platform,
                account_id=account.id,
                status=result.status,
                content_hash=c_hash,
                error=result.error,
                post_url=result.post_url,
            )
            account_mgr.record_post(account.id, group_url, result.status)

            console.print(
                f"  Status: [{'green' if result.status == 'posted' else 'yellow' if result.status == 'pending_approval' else 'red'}]"
                f"{result.status}[/]"
            )
            if result.error:
                console.print(f"  Error: {result.error}")

            # Handle blocking statuses
            if result.status in ("blocked", "captcha_required"):
                logger.warning(
                    f"Account {account.id} blocked. Switching account."
                )
                account_mgr.mark_session_done(account.id)
                await current_browser.close()
                current_browser = None
                current_account = None
                continue

            # Check session action limit
            if current_browser.get_action_count() >= account.max_actions_per_session:
                logger.info(
                    f"Session action limit reached for {account.id}. Switching."
                )
                account_mgr.mark_session_done(account.id)
                await current_browser.close()
                current_browser = None
                current_account = None
                continue

            # Batch rest pattern
            batch_count += 1
            if batch_count >= batch_size:
                rest_time = random.uniform(batch_rest_min, batch_rest_max)
                logger.info(
                    f"Batch of {batch_size} complete. Resting {rest_time:.0f}s..."
                )
                # Browse feed during rest (more natural than just waiting)
                if current_browser and current_browser.page:
                    await random_navigation(current_browser.page, platform)
                    remaining = rest_time - 15
                    if remaining > 0:
                        await asyncio.sleep(remaining)
                else:
                    await asyncio.sleep(rest_time)
                batch_count = 0
            else:
                # Normal delay between posts
                delay = random.uniform(post_delay_min, post_delay_max)
                logger.info(f"Next post in {delay:.0f}s...")
                await asyncio.sleep(delay)

    finally:
        # Clean up
        if current_browser:
            if current_account:
                account_mgr.mark_session_done(current_account.id)
            await current_browser.close()

    # Export results
    results_path = os.path.join(output_dir, f"posting_results_{platform}.json")
    state.export_results(results_path)

    stats = state.get_campaign_stats()
    return stats


def _get_content_for_group(spinner: ContentSpinner, variation_prompt: str) -> str:
    """
    Get content for a group.

    When running as part of the AI agent skill, the agent generates
    unique content. When running the script directly, uses the template.
    """
    # In standalone script mode, extract the template content from the spinner
    # The AI agent overrides this by generating content from the prompt
    template = spinner.ad_template

    # Extract content between --- markers if present
    parts = template.split("---")
    if len(parts) >= 3:
        return parts[1].strip()

    # Fall back to first non-header paragraph
    lines = []
    for line in template.split("\n"):
        line = line.strip()
        if line and not line.startswith("#") and not line.startswith("-"):
            lines.append(line)
    return " ".join(lines[:5]) if lines else template[:500]


async def _dry_run(
    groups: list[dict],
    spinner: ContentSpinner,
    platform: str,
    output_dir: str,
) -> dict:
    """Generate content variations without posting (dry run)."""
    console.print("\n[bold yellow]DRY RUN — generating content only[/bold yellow]\n")

    variations = []
    for i, group in enumerate(groups, 1):
        group_name = group.get("name", "Unknown")
        group_desc = group.get("description", "")

        prompt = spinner.generate_variation_prompt(
            group_name=group_name,
            group_description=group_desc,
            platform=platform,
        )

        content = _get_content_for_group(spinner, prompt)
        is_unique, similarity = spinner.validate_uniqueness(content)
        c_hash = spinner.add_to_history(content)

        variations.append({
            "group_name": group_name,
            "group_url": group.get("url", ""),
            "content_preview": content[:200],
            "content_hash": c_hash,
            "is_unique": is_unique,
            "max_similarity": similarity,
            "variation_prompt": prompt[:300] + "...",
        })

        console.print(f"[{i}/{len(groups)}] {group_name}")
        console.print(f"  Unique: {'yes' if is_unique else 'NO'} (sim: {similarity:.2f})")
        console.print(f"  Preview: {content[:100]}...")

    # Save dry run results
    dry_run_path = os.path.join(output_dir, f"dry_run_{platform}.json")
    Path(dry_run_path).write_text(
        json.dumps(variations, indent=2, ensure_ascii=False)
    )
    console.print(f"\n[green]Dry run results saved to {dry_run_path}[/green]")

    return {
        "dry_run": True,
        "total_groups": len(groups),
        "variations_generated": len(variations),
    }


# ---------------------------------------------------------------------------
# Need to import random for warmup duration and delay calculations
# ---------------------------------------------------------------------------
import random


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--groups", required=True, help="Path to groups JSON file")
@click.option("--ad", required=True, help="Path to ad.md file")
@click.option(
    "--platform",
    required=True,
    type=click.Choice(["facebook"]),
    help="Target platform",
)
@click.option("--config", "config_path", default="config.json", help="Path to config file")
@click.option("--resume", is_flag=True, help="Resume previous campaign")
@click.option("--dry-run", "dry_run", is_flag=True, help="Generate content only, no posting")
@click.option("--output-dir", default="./results", help="Directory for output files")
@click.option("--max-posts", default=0, help="Max posts this run (0 = unlimited)")
def main(groups, ad, platform, config_path, resume, dry_run, output_dir, max_posts):
    """
    Post advertisements to Facebook groups.

    Examples:

        python run_poster.py --groups data/facebook.groups.json --ad data/ad.md --platform facebook

        python run_poster.py --groups data/facebook.groups.json --ad data/ad.md --platform facebook --resume --max-posts 5
    """
    console.print(f"\n{'=' * 60}")
    console.print("[bold]GROUP POSTER — Ad Distribution Campaign[/bold]")
    console.print(f"{'=' * 60}")
    console.print(f"Groups:    {groups}")
    console.print(f"Ad:        {ad}")
    console.print(f"Platform:  {platform}")
    console.print(f"Resume:    {'yes' if resume else 'no'}")
    console.print(f"Dry run:   {'yes' if dry_run else 'no'}")
    console.print(f"Max posts: {max_posts if max_posts > 0 else 'unlimited'}")
    console.print(f"{'=' * 60}\n")

    config = load_config(config_path)
    group_list = load_groups(groups)

    start_time = time.time()

    stats = asyncio.run(
        run_campaign(
            groups=group_list,
            ad_path=ad,
            platform=platform,
            config=config,
            resume=resume,
            dry_run=dry_run,
            output_dir=output_dir,
            max_posts=max_posts,
        )
    )

    elapsed = time.time() - start_time

    # Print results
    console.print(f"\n{'=' * 60}")
    console.print("[bold]CAMPAIGN RESULTS[/bold]")
    console.print(f"{'=' * 60}")

    if stats.get("dry_run"):
        console.print(f"Total groups:        {stats['total_groups']}")
        console.print(f"Variations generated: {stats['variations_generated']}")
    elif stats.get("error"):
        console.print(f"[red]Error: {stats['error']}[/red]")
    else:
        table = Table(show_header=True, header_style="bold")
        table.add_column("Metric")
        table.add_column("Value", justify="right")

        table.add_row("Total attempted", str(stats.get("total_attempted", 0)))
        table.add_row("Posted", str(stats.get("posted", 0)))
        table.add_row("Pending approval", str(stats.get("pending_approval", 0)))
        table.add_row("Failed", str(stats.get("failed", 0)))
        table.add_row("Blocked", str(stats.get("blocked", 0)))
        table.add_row("Rate limited", str(stats.get("rate_limited", 0)))
        table.add_row("Skipped", str(stats.get("skipped", 0)))
        table.add_row("Success rate", f"{stats.get('success_rate', 0):.1f}%")

        console.print(table)

    console.print(f"\nTime elapsed: {elapsed:.0f}s")
    console.print(f"Results dir:  {output_dir}")
    console.print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
