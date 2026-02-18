#!/usr/bin/env python3
"""
Main orchestrator for the Facebook DM Responder skill.

Coordinates trigger monitoring, DM outreach, URL checking,
demo delivery, follow-ups, and pipeline reporting with full
anti-ban rate limiting and crash-safe state persistence.

Usage:
    python run_dm_responder.py monitor --posts-file data/monitored_posts.json
    python run_dm_responder.py respond --max-dms 5
    python run_dm_responder.py check-urls
    python run_dm_responder.py send-demos
    python run_dm_responder.py follow-up
    python run_dm_responder.py pipeline
    python run_dm_responder.py queue
"""

import asyncio
import json
import os
import random
import sys
import time
import logging
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

# ---------------------------------------------------------------------------
# Path setup
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).parent
SKILL_DIR = SCRIPT_DIR.parent
SHARED_DIR = SKILL_DIR.parent.parent / "shared"
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SHARED_DIR))

from browser_manager import BrowserManager
from human_simulator import random_delay, browse_feed, random_navigation
from dm_state import DMState
from dm_conversation import DMConversation
from trigger_monitor import TriggerMonitor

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


async def setup_browser(config: dict) -> BrowserManager:
    """
    Set up and start a Camoufox browser session.

    Args:
        config: Full configuration dict

    Returns:
        Started BrowserManager instance
    """
    accounts = config.get("accounts", [])
    camoufox_config = config.get("camoufox", {})

    if not accounts:
        raise ValueError("No accounts configured. Add accounts to config.json.")

    account = accounts[0]  # Use first account by default

    browser = BrowserManager(
        proxy=account.get("proxy"),
        headless=camoufox_config.get("headless", False),
        viewport_width=camoufox_config.get("viewport_width", 1366),
        viewport_height=camoufox_config.get("viewport_height", 768),
    )
    await browser.start()

    # Load cookies
    cookies_path = account.get("cookies_path", "")
    if cookies_path:
        await browser.load_cookies_for_platform(cookies_path, "facebook")

    # Verify login
    logged_in = await browser.verify_login("facebook")
    if not logged_in:
        await browser.close()
        raise RuntimeError(
            f"Facebook login failed for account {account.get('id', 'unknown')}. "
            "Check cookies."
        )

    # Session warmup
    warmup_duration = random.uniform(60, 180)
    await browse_feed(browser.page, "facebook", warmup_duration)

    return browser


def get_account_id(config: dict) -> str:
    """Get the ID of the first configured account."""
    accounts = config.get("accounts", [])
    if accounts:
        return accounts[0].get("id", "unknown")
    return "unknown"


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------

@click.group()
@click.option(
    "--config", "config_path",
    default=str(SKILL_DIR / "config.json"),
    help="Path to config file",
)
@click.option(
    "--state-file",
    default=str(SKILL_DIR / "results" / "dm_state.json"),
    help="Path to state file",
)
@click.option(
    "--posts-file",
    default=str(SKILL_DIR / "data" / "monitored_posts.json"),
    help="Path to monitored posts file",
)
@click.option("--dry-run", is_flag=True, help="Log actions without executing")
@click.pass_context
def cli(ctx, config_path, state_file, posts_file, dry_run):
    """
    Facebook DM Responder — AI-powered lead engagement via Messenger.

    Monitors trigger words on your posts and initiates DM conversations
    to book calls.
    """
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config_path
    ctx.obj["config"] = load_config(config_path)
    ctx.obj["state_file"] = state_file
    ctx.obj["posts_file"] = posts_file
    ctx.obj["dry_run"] = dry_run


# ---------------------------------------------------------------------------
# Command: monitor
# ---------------------------------------------------------------------------

@cli.command()
@click.pass_context
def monitor(ctx):
    """Scan monitored posts for new trigger comments."""
    config = ctx.obj["config"]
    state_file = ctx.obj["state_file"]
    posts_file = ctx.obj["posts_file"]
    dry_run = ctx.obj["dry_run"]

    console.print(f"\n{'=' * 60}")
    console.print("[bold]DM RESPONDER — Trigger Monitor[/bold]")
    console.print(f"{'=' * 60}")
    console.print(f"Posts file:  {posts_file}")
    console.print(f"State file:  {state_file}")
    console.print(f"Dry run:     {'yes' if dry_run else 'no'}")
    console.print(f"{'=' * 60}\n")

    asyncio.run(_run_monitor(config, state_file, posts_file, dry_run))


async def _run_monitor(
    config: dict, state_file: str, posts_file: str, dry_run: bool
) -> None:
    """Run the trigger monitoring scan."""
    state = DMState(state_file)
    triggers_config = config.get("triggers", {})
    rate_config = config.get("rate_limits", {})

    browser = await setup_browser(config)

    try:
        monitor = TriggerMonitor(
            browser=browser,
            triggers_ru=triggers_config.get("words_ru"),
            triggers_en=triggers_config.get("words_en"),
            check_interval_min=rate_config.get("monitor_interval_min", 1800),
            check_interval_max=rate_config.get("monitor_interval_max", 3600),
        )

        posts = monitor.load_monitored_posts(posts_file)
        if not posts:
            console.print("[yellow]No monitored posts found.[/yellow]")
            console.print(
                f"Add posts to {posts_file} in the format:\n"
                '  [{"post_url": "...", "group_url": "...", "group_name": "..."}]'
            )
            return

        events = await monitor.scan_posts(posts)

        # Save updated post states (last_checked, known_commenters)
        monitor.save_monitored_posts(posts, posts_file)

        # Add new leads from trigger events
        account_id = get_account_id(config)
        new_leads = 0

        for event in events:
            # Deduplicate by profile URL
            if state.lead_exists(event.author_profile_url):
                logger.debug(
                    f"Lead already exists: {event.author_name}, skipping"
                )
                continue

            lead_id = event.author_profile_url.rstrip("/").split("/")[-1]
            state.add_lead(
                lead_id=lead_id,
                author_name=event.author_name,
                author_profile_url=event.author_profile_url,
                post_id=event.post_id,
                group_url=event.group_url,
                comment_text=event.comment_text,
                trigger_type=event.trigger_type,
                account_id=account_id,
            )
            new_leads += 1

        console.print(f"\n[bold]Monitor Results:[/bold]")
        console.print(f"  Posts scanned:   {len(posts)}")
        console.print(f"  Triggers found:  {len(events)}")
        console.print(f"  New leads added: {new_leads}")

    finally:
        await browser.close()


# ---------------------------------------------------------------------------
# Command: respond
# ---------------------------------------------------------------------------

@cli.command()
@click.option("--max-dms", default=10, help="Max DMs to send this run")
@click.pass_context
def respond(ctx, max_dms):
    """Send Step 1 DMs to detected leads."""
    config = ctx.obj["config"]
    state_file = ctx.obj["state_file"]
    dry_run = ctx.obj["dry_run"]

    console.print(f"\n{'=' * 60}")
    console.print("[bold]DM RESPONDER — Send Outreach DMs[/bold]")
    console.print(f"{'=' * 60}")
    console.print(f"Max DMs:     {max_dms}")
    console.print(f"Dry run:     {'yes' if dry_run else 'no'}")
    console.print(f"{'=' * 60}\n")

    asyncio.run(_run_respond(config, state_file, max_dms, dry_run))


async def _run_respond(
    config: dict, state_file: str, max_dms: int, dry_run: bool
) -> None:
    """Send Step 1 DMs to detected leads."""
    state = DMState(state_file)
    rate_config = config.get("rate_limits", {})
    account_id = get_account_id(config)

    # Check daily DM limit
    daily_limit = rate_config.get("max_dms_per_day", 10)
    sent_today = state.get_today_dm_count(account_id)

    if sent_today >= daily_limit:
        console.print(
            f"[yellow]Daily DM limit reached ({sent_today}/{daily_limit}). "
            f"Try again tomorrow.[/yellow]"
        )
        return

    remaining = min(max_dms, daily_limit - sent_today)

    # Get leads in DETECTED stage
    detected = state.get_leads_by_stage("DETECTED")
    if not detected:
        console.print("[yellow]No leads in DETECTED stage.[/yellow]")
        return

    leads_to_dm = detected[:remaining]
    console.print(
        f"Sending Step 1 DMs to {len(leads_to_dm)} leads "
        f"(sent today: {sent_today}/{daily_limit})...\n"
    )

    browser = await setup_browser(config)
    screenshot_dir = str(SKILL_DIR / "screenshots")
    os.makedirs(screenshot_dir, exist_ok=True)

    try:
        conv = DMConversation(
            browser=browser,
            state=state,
            dry_run=dry_run,
            screenshot_dir=screenshot_dir,
        )

        sent = 0
        failed = 0
        dm_delay_min = rate_config.get("dm_delay_min", 300)
        dm_delay_max = rate_config.get("dm_delay_max", 900)

        for i, lead in enumerate(leads_to_dm, 1):
            console.print(
                f"[{i}/{len(leads_to_dm)}] DM to {lead.author_name} "
                f"({lead.author_profile_url})"
            )

            success = await conv.send_step1(lead)

            if success:
                sent += 1
                console.print(f"  [green]Sent[/green]")
            else:
                failed += 1
                console.print(f"  [red]Failed[/red]")

            # Rate limit delay between DMs
            if i < len(leads_to_dm):
                delay = random.uniform(dm_delay_min, dm_delay_max)
                logger.info(f"Next DM in {delay:.0f}s...")

                # Browse feed during delay (stealth)
                if browser.page:
                    await random_navigation(browser.page, "facebook")
                remaining_delay = delay - 15
                if remaining_delay > 0:
                    await asyncio.sleep(remaining_delay)

        console.print(f"\n[bold]Respond Results:[/bold]")
        console.print(f"  Sent:   {sent}")
        console.print(f"  Failed: {failed}")

    finally:
        await browser.close()


# ---------------------------------------------------------------------------
# Command: check-urls
# ---------------------------------------------------------------------------

@cli.command("check-urls")
@click.pass_context
def check_urls(ctx):
    """Check for URL responses in DM conversations."""
    config = ctx.obj["config"]
    state_file = ctx.obj["state_file"]
    dry_run = ctx.obj["dry_run"]

    console.print(f"\n{'=' * 60}")
    console.print("[bold]DM RESPONDER — Check URL Responses[/bold]")
    console.print(f"{'=' * 60}\n")

    asyncio.run(_run_check_urls(config, state_file, dry_run))


async def _run_check_urls(
    config: dict, state_file: str, dry_run: bool
) -> None:
    """Check for URL responses from leads in DM_STEP1 stage."""
    state = DMState(state_file)

    step1_leads = state.get_leads_by_stage("DM_STEP1")
    if not step1_leads:
        console.print("[yellow]No leads in DM_STEP1 stage to check.[/yellow]")
        return

    console.print(f"Checking {len(step1_leads)} conversations for URLs...\n")

    browser = await setup_browser(config)

    try:
        conv = DMConversation(
            browser=browser,
            state=state,
            dry_run=dry_run,
        )

        found = 0
        for i, lead in enumerate(step1_leads, 1):
            console.print(
                f"[{i}/{len(step1_leads)}] Checking {lead.author_name}..."
            )

            url = await conv.process_url_response(lead)

            if url:
                found += 1
                console.print(f"  [green]URL received: {url}[/green]")
            else:
                console.print(f"  [dim]No URL yet[/dim]")

            if i < len(step1_leads):
                await random_delay(10.0, 20.0)

        console.print(f"\n[bold]URL Check Results:[/bold]")
        console.print(f"  Checked:    {len(step1_leads)}")
        console.print(f"  URLs found: {found}")
        console.print(
            f"  Awaiting demo: {len(state.get_awaiting_demo())}"
        )

    finally:
        await browser.close()


# ---------------------------------------------------------------------------
# Command: send-demos
# ---------------------------------------------------------------------------

@cli.command("send-demos")
@click.pass_context
def send_demos(ctx):
    """Send demo links to leads with demo_url set."""
    config = ctx.obj["config"]
    state_file = ctx.obj["state_file"]
    dry_run = ctx.obj["dry_run"]

    console.print(f"\n{'=' * 60}")
    console.print("[bold]DM RESPONDER — Send Demo Links[/bold]")
    console.print(f"{'=' * 60}\n")

    asyncio.run(_run_send_demos(config, state_file, dry_run))


async def _run_send_demos(
    config: dict, state_file: str, dry_run: bool
) -> None:
    """Send Step 2 DMs with demo links."""
    state = DMState(state_file)
    rate_config = config.get("rate_limits", {})

    awaiting = state.get_awaiting_demo()
    ready = [lead for lead in awaiting if lead.demo_url]

    if not ready:
        console.print(
            "[yellow]No leads with demo URLs ready to send.[/yellow]"
        )
        awaiting_count = len(awaiting)
        if awaiting_count:
            console.print(
                f"[dim]{awaiting_count} leads still awaiting demo generation. "
                f"Use 'queue' command to see them.[/dim]"
            )
        return

    console.print(f"Sending demo links to {len(ready)} leads...\n")

    browser = await setup_browser(config)
    screenshot_dir = str(SKILL_DIR / "screenshots")
    os.makedirs(screenshot_dir, exist_ok=True)

    try:
        conv = DMConversation(
            browser=browser,
            state=state,
            dry_run=dry_run,
            screenshot_dir=screenshot_dir,
        )

        sent = 0
        dm_delay_min = rate_config.get("dm_delay_min", 300)
        dm_delay_max = rate_config.get("dm_delay_max", 900)

        for i, lead in enumerate(ready, 1):
            console.print(
                f"[{i}/{len(ready)}] Sending demo to {lead.author_name} "
                f"({lead.demo_url})"
            )

            success = await conv.send_step2(lead)
            if success:
                sent += 1
                console.print(f"  [green]Demo link sent[/green]")
            else:
                console.print(f"  [red]Failed to send[/red]")

            if i < len(ready):
                delay = random.uniform(dm_delay_min, dm_delay_max)
                logger.info(f"Next DM in {delay:.0f}s...")
                await asyncio.sleep(delay)

        console.print(f"\n[bold]Demo Send Results:[/bold]")
        console.print(f"  Sent: {sent}/{len(ready)}")

    finally:
        await browser.close()


# ---------------------------------------------------------------------------
# Command: follow-up
# ---------------------------------------------------------------------------

@cli.command("follow-up")
@click.pass_context
def follow_up(ctx):
    """Send follow-up messages to non-responsive leads (24h+)."""
    config = ctx.obj["config"]
    state_file = ctx.obj["state_file"]
    dry_run = ctx.obj["dry_run"]

    console.print(f"\n{'=' * 60}")
    console.print("[bold]DM RESPONDER — Follow-Up[/bold]")
    console.print(f"{'=' * 60}\n")

    asyncio.run(_run_follow_up(config, state_file, dry_run))


async def _run_follow_up(
    config: dict, state_file: str, dry_run: bool
) -> None:
    """Send follow-up DMs to non-responsive leads."""
    state = DMState(state_file)
    rate_config = config.get("rate_limits", {})
    followup_config = config.get("followup", {})

    if not followup_config.get("enabled", True):
        console.print("[yellow]Follow-ups are disabled in config.[/yellow]")
        return

    max_followups = rate_config.get("max_followups_per_day", 3)
    needs_followup = state.get_needs_followup()

    if not needs_followup:
        console.print("[yellow]No leads need follow-up at this time.[/yellow]")
        return

    leads_to_follow = needs_followup[:max_followups]
    console.print(
        f"Sending follow-ups to {len(leads_to_follow)} leads...\n"
    )

    browser = await setup_browser(config)
    screenshot_dir = str(SKILL_DIR / "screenshots")
    os.makedirs(screenshot_dir, exist_ok=True)

    try:
        conv = DMConversation(
            browser=browser,
            state=state,
            dry_run=dry_run,
            screenshot_dir=screenshot_dir,
        )

        sent = 0
        dm_delay_min = rate_config.get("dm_delay_min", 300)
        dm_delay_max = rate_config.get("dm_delay_max", 900)

        for i, lead in enumerate(leads_to_follow, 1):
            console.print(
                f"[{i}/{len(leads_to_follow)}] Follow-up to "
                f"{lead.author_name} (stage: {lead.stage})"
            )

            success = await conv.send_followup(lead)
            if success:
                sent += 1
                console.print(f"  [green]Follow-up sent[/green]")
            else:
                console.print(f"  [red]Failed[/red]")

            if i < len(leads_to_follow):
                delay = random.uniform(dm_delay_min, dm_delay_max)
                logger.info(f"Next follow-up in {delay:.0f}s...")
                await asyncio.sleep(delay)

        console.print(f"\n[bold]Follow-Up Results:[/bold]")
        console.print(f"  Sent: {sent}/{len(leads_to_follow)}")

    finally:
        await browser.close()


# ---------------------------------------------------------------------------
# Command: pipeline
# ---------------------------------------------------------------------------

@cli.command()
@click.pass_context
def pipeline(ctx):
    """Show pipeline statistics (leads by stage)."""
    state_file = ctx.obj["state_file"]
    state = DMState(state_file)
    stats = state.get_pipeline_stats()

    console.print(f"\n{'=' * 60}")
    console.print("[bold]DM RESPONDER — Pipeline Stats[/bold]")
    console.print(f"{'=' * 60}\n")

    table = Table(show_header=True, header_style="bold")
    table.add_column("Stage", min_width=18)
    table.add_column("Count", justify="right", min_width=8)

    stage_colors = {
        "DETECTED": "white",
        "DM_STEP1": "cyan",
        "URL_RECEIVED": "cyan",
        "AWAITING_DEMO": "yellow",
        "DM_STEP2": "blue",
        "POSITIVE": "green",
        "DM_STEP3": "green",
        "CALL_BOOKED": "bold green",
        "LOST": "dim",
    }

    for stage, count in stats["by_stage"].items():
        color = stage_colors.get(stage, "white")
        table.add_row(
            f"[{color}]{stage}[/{color}]",
            f"[{color}]{count}[/{color}]",
        )

    console.print(table)

    console.print(f"\n  Total leads:       {stats['total_leads']}")
    console.print(f"  Demos pending:     {stats['demos_pending']}")
    console.print(f"  Follow-ups needed: {stats['follow_ups_pending']}")
    console.print(f"  Conversion rate:   {stats['conversion_rate']:.1f}%")
    console.print(f"  Campaign start:    {stats['campaign_start']}")
    console.print(f"{'=' * 60}\n")


# ---------------------------------------------------------------------------
# Command: queue
# ---------------------------------------------------------------------------

@cli.command()
@click.pass_context
def queue(ctx):
    """Show demo queue (leads awaiting manual demo generation)."""
    state_file = ctx.obj["state_file"]
    state = DMState(state_file)

    awaiting = state.get_awaiting_demo()

    console.print(f"\n{'=' * 60}")
    console.print("[bold]DM RESPONDER — Demo Queue[/bold]")
    console.print(f"{'=' * 60}\n")

    if not awaiting:
        console.print("[yellow]No leads awaiting demo generation.[/yellow]")
        console.print(f"{'=' * 60}\n")
        return

    table = Table(show_header=True, header_style="bold")
    table.add_column("Lead", min_width=20)
    table.add_column("Website URL", min_width=30)
    table.add_column("Demo URL", min_width=15)
    table.add_column("Since", min_width=15)

    for lead in awaiting:
        demo_status = (
            f"[green]{lead.demo_url}[/green]" if lead.demo_url
            else "[yellow]Pending[/yellow]"
        )
        table.add_row(
            lead.author_name,
            lead.website_url or "N/A",
            demo_status,
            lead.timestamp[:10] if lead.timestamp else "N/A",
        )

    console.print(table)

    console.print(
        f"\n  Total awaiting: {len(awaiting)}"
    )
    ready = sum(1 for l in awaiting if l.demo_url)
    console.print(f"  Ready to send:  {ready}")
    console.print(
        f"\n  To set a demo URL:\n"
        f"    Update the state file or use the API to call\n"
        f"    state.set_demo_url(lead_id, demo_url)\n"
        f"  Then run: python run_dm_responder.py send-demos"
    )
    console.print(f"{'=' * 60}\n")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    cli()
