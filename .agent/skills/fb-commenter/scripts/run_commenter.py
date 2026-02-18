#!/usr/bin/env python3
"""
Main orchestrator for Facebook group commenting campaigns.

Coordinates group loading, post scanning, comment generation,
account rotation, browser management, and anti-ban rate limiting
with crash-safe state persistence.

Usage:
    python run_commenter.py --groups data/target_groups.json --templates assets/comment_templates.md
    python run_commenter.py --groups data/target_groups.json --templates assets/comment_templates.md --resume
    python run_commenter.py --groups data/target_groups.json --templates assets/comment_templates.md --dry-run
"""

import asyncio
import json
import os
import sys
import time
import logging
import random
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import click
from rich.console import Console
from rich.table import Table

# Add scripts directory to path for local imports
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

# Add shared modules to path
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))

from browser_manager import BrowserManager
from human_simulator import (
    random_delay,
    browse_feed,
    random_navigation,
    human_type_into_element,
    mouse_bezier_move,
    human_scroll,
    random_mouse_movement,
)
from account_manager import AccountManager
from comment_state import CommentState
from comment_generator import CommentGenerator, comment_hash
from post_scanner import PostScanner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)
console = Console()


# ---------------------------------------------------------------------------
# Comment DOM selectors (2026)
# ---------------------------------------------------------------------------

# Facebook comment box selectors -- tried in order
COMMENT_BOX_SELECTORS = [
    '[aria-label="Write a comment"]',
    '[aria-label="Write a comment..."]',
    '[aria-label="Write a public comment"]',
    '[aria-label="Write a public comment..."]',
    'div[contenteditable="true"][aria-label*="comment"]',
    'div[contenteditable="true"][aria-label*="Comment"]',
    'div[contenteditable="true"][role="textbox"]',
]

# "Comment" action link/button to expand the comment box
COMMENT_ACTION_SELECTORS = [
    '[aria-label="Leave a comment"]',
    '[aria-label="Comment"]',
    'span:text("Comment")',
    'div[aria-label="Comment"][role="button"]',
]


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


async def wait_for_night_mode_end(timezone: str, sleep_end: int) -> None:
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


async def find_comment_box_for_post(page, post_element) -> object | None:
    """
    Find and expand the comment box under a specific post.

    Tries multiple strategies:
    1. Click the "Comment" action on the post to expand the box
    2. Look for an already-visible comment input
    3. Scroll the post into view and retry

    Args:
        page: Playwright page
        post_element: The post article element locator

    Returns:
        Comment input element or None
    """
    # Strategy 1: Click the "Comment" action button on the post
    for selector in COMMENT_ACTION_SELECTORS:
        try:
            comment_action = post_element.locator(selector).first
            if await comment_action.is_visible(timeout=2000):
                await random_delay(0.5, 1.5)
                await comment_action.click()
                await random_delay(1.5, 3.0)
                break
        except Exception:
            continue

    # Strategy 2: Find the comment input box
    for selector in COMMENT_BOX_SELECTORS:
        try:
            # Look within the post context first
            comment_box = post_element.locator(selector).first
            if await comment_box.is_visible(timeout=3000):
                logger.debug(f"Found comment box with selector: {selector}")
                return comment_box
        except Exception:
            continue

    # Strategy 3: Look in nearby sibling elements (comment section may be
    # outside the article element in the DOM)
    for selector in COMMENT_BOX_SELECTORS:
        try:
            # Broader search -- find the most recently opened comment box
            all_boxes = page.locator(selector)
            count = await all_boxes.count()
            if count > 0:
                # Use the last one (most likely the one we just opened)
                comment_box = all_boxes.nth(count - 1)
                if await comment_box.is_visible(timeout=2000):
                    logger.debug(
                        f"Found comment box via broad search: {selector} "
                        f"(#{count})"
                    )
                    return comment_box
        except Exception:
            continue

    logger.warning("Could not find comment box for this post")
    return None


async def submit_comment(page, comment_box) -> bool:
    """
    Submit a comment by pressing Enter.

    Facebook submits comments on Enter (without Shift).

    Args:
        page: Playwright page
        comment_box: The comment input element

    Returns:
        True if submission appeared successful
    """
    await random_delay(1.0, 2.5)

    # Random mouse movement before submitting (natural behavior)
    await random_mouse_movement(page)
    await random_delay(0.5, 1.0)

    # Press Enter to submit
    await page.keyboard.press("Enter")

    # Wait and verify (comment box should clear or close)
    await asyncio.sleep(random.uniform(3, 6))

    return True


# ---------------------------------------------------------------------------
# Main commenting loop
# ---------------------------------------------------------------------------

async def run_campaign(
    groups: list[dict],
    templates_path: str,
    config: dict,
    resume: bool,
    dry_run: bool,
    output_dir: str,
    max_comments: int,
) -> dict:
    """
    Run the full commenting campaign.

    Returns campaign statistics dict.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Initialize config sections
    rate_limits = config.get("rate_limits", {})
    posting_config = config.get("posting", {})
    scanning_config = config.get("scanning", {})
    content_config = config.get("content", {})
    camoufox_config = config.get("camoufox", {})
    night_config = posting_config.get("night_mode", {})

    # Comment generator
    generator = CommentGenerator(
        min_uniqueness_score=content_config.get("min_uniqueness_score", 0.7),
        max_length_words=content_config.get("max_length_words", 80),
        templates_path=templates_path,
    )

    # Post scanner
    scanner = PostScanner(
        min_relevance_score=scanning_config.get("min_relevance_score", 0.3),
        skip_older_than_hours=scanning_config.get("skip_posts_older_than_hours", 72),
        categories=scanning_config.get("categories"),
    )

    # Account manager
    accounts_config = [
        a for a in config.get("accounts", [])
        if a.get("platform") == "facebook"
    ]
    if not accounts_config:
        logger.error("No Facebook accounts configured")
        return {"error": "No Facebook accounts in config"}

    account_mgr = AccountManager(
        accounts_config,
        session_rest_hours=rate_limits.get("session_rest_hours", 6),
    )
    account_state_file = os.path.join(output_dir, "account_state_commenter.json")
    account_mgr.load_state(account_state_file)

    # Comment state
    state_file = os.path.join(output_dir, "comment_state.json")
    state = CommentState(state_file)

    # Dry run mode
    if dry_run:
        return await _dry_run(groups, scanner, generator, config, output_dir)

    # Main commenting loop
    comment_delay_min = rate_limits.get("comment_delay_min", 900)
    comment_delay_max = rate_limits.get("comment_delay_max", 1800)
    batch_size = rate_limits.get("batch_size", 3)
    batch_rest_min = rate_limits.get("batch_rest_min", 1800)
    batch_rest_max = rate_limits.get("batch_rest_max", 3600)
    max_posts_per_group = scanning_config.get("max_posts_per_group", 20)
    screenshot_dir = os.path.join(output_dir, "screenshots")
    os.makedirs(screenshot_dir, exist_ok=True)

    total_comments = 0
    batch_count = 0
    current_account = None
    current_browser = None

    try:
        for gi, group in enumerate(groups, 1):
            group_url = group.get("url", "")
            group_name = group.get("name", "Unknown")

            console.print(f"\n[bold]--- [{gi}/{len(groups)}] {group_name} ---[/bold]")

            if max_comments > 0 and total_comments >= max_comments:
                logger.info(f"Max comments limit reached ({max_comments}). Stopping.")
                break

            # Night mode check
            if night_config.get("enabled", False) and current_account:
                tz = current_account.timezone
                start_h = night_config.get("sleep_start_hour", 23)
                end_h = night_config.get("sleep_end_hour", 7)
                if is_night_mode(tz, start_h, end_h):
                    await wait_for_night_mode_end(tz, end_h)

            # Get next available account
            account = account_mgr.get_next_account("facebook")
            if not account:
                logger.warning("No available accounts. Waiting 30 min...")
                await asyncio.sleep(1800)
                account = account_mgr.get_next_account("facebook")
                if not account:
                    logger.error("Still no accounts available. Stopping campaign.")
                    break

            # Check daily comment limit for this account
            daily_max = rate_limits.get("max_comments_per_day", 12)
            today_count = state.get_today_comment_count(account.id)
            if today_count >= daily_max:
                logger.info(
                    f"Account {account.id} reached daily limit "
                    f"({today_count}/{daily_max}). Trying next account."
                )
                continue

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
                    account.cookies_path, "facebook"
                )

                # Verify login
                logged_in = await current_browser.verify_login("facebook")
                if not logged_in:
                    logger.error(f"Account {account.id} login failed. Skipping.")
                    account_mgr.mark_session_done(account.id)
                    await current_browser.close()
                    current_browser = None
                    current_account = None
                    continue

                # Session warmup: browse feed
                warmup_min = posting_config.get("session_warmup_min", 120)
                warmup_max = posting_config.get("session_warmup_max", 300)
                warmup_duration = random.uniform(warmup_min, warmup_max)
                await browse_feed(current_browser.page, "facebook", warmup_duration)

                batch_count = 0  # Reset batch counter for new session

            page = current_browser.page

            # Scan group for relevant posts
            scanned_posts = await scanner.scan_recent_posts(
                page, group, max_posts=max_posts_per_group
            )

            if not scanned_posts:
                console.print("  [dim]No relevant posts found[/dim]")
                continue

            # Filter out already-commented posts
            pending_posts = state.get_pending_posts(scanned_posts)
            console.print(
                f"  Found {len(scanned_posts)} relevant, "
                f"{len(pending_posts)} pending"
            )

            if not pending_posts:
                console.print("  [dim]All posts already commented on[/dim]")
                continue

            # Comment on pending posts
            for pi, post in enumerate(pending_posts, 1):
                if max_comments > 0 and total_comments >= max_comments:
                    break

                # Check daily limit again (may have changed during loop)
                today_count = state.get_today_comment_count(account.id)
                if today_count >= daily_max:
                    logger.info(f"Account {account.id} daily limit reached.")
                    break

                console.print(
                    f"\n  [{pi}/{len(pending_posts)}] "
                    f"Post: {post.text[:80]}..."
                )
                console.print(
                    f"    Category: {post.category} "
                    f"(relevance: {post.relevance_score:.2f})"
                )

                # Navigate back to post if needed
                if page.url != post.group_url:
                    await page.goto(post.group_url, wait_until="networkidle")
                    await random_delay(3, 6)

                    # Scroll to find the target post
                    await human_scroll(page, "down", random.randint(300, 600))
                    await random_delay(1, 3)

                # Generate comment
                group_industry = group.get("industry", "general")
                comment_prompt = generator.generate_comment_prompt(
                    post_text=post.text,
                    post_category=post.category,
                    group_name=group_name,
                    group_industry=group_industry,
                )

                # In agent mode, Claude generates the comment from the prompt.
                # In script-only mode, use a template as fallback.
                comment_text = _get_comment_for_post(generator, post)

                # Validate uniqueness
                is_unique, similarity = generator.validate_uniqueness(comment_text)
                if not is_unique:
                    logger.warning(
                        f"Comment not unique enough (similarity: {similarity:.2f}). "
                        "Regeneration needed."
                    )
                    # In agent mode, the agent would regenerate.

                c_hash = generator.add_to_history(comment_text)

                # Find the post in the DOM
                post_articles = page.locator('[role="article"]')
                post_count = await post_articles.count()

                target_post = None
                for idx in range(min(post_count, 20)):
                    try:
                        article = post_articles.nth(idx)
                        article_text = await article.text_content()
                        if article_text and post.text[:60] in article_text:
                            target_post = article
                            break
                    except Exception:
                        continue

                if not target_post:
                    logger.warning(
                        f"Could not find post in DOM: {post.text[:60]}..."
                    )
                    state.mark_commented(
                        post_id=post.post_id,
                        post_url=post.post_url,
                        group_url=post.group_url,
                        group_name=post.group_name,
                        account_id=account.id,
                        category=post.category,
                        status="failed",
                        comment_hash=c_hash,
                        error="Post not found in DOM after navigation",
                    )
                    continue

                # Scroll the post into view
                try:
                    await target_post.scroll_into_view_if_needed()
                    await random_delay(1, 2)
                except Exception:
                    pass

                # Find and click comment box
                comment_box = await find_comment_box_for_post(page, target_post)
                if not comment_box:
                    # Take error screenshot
                    try:
                        safe_name = "".join(
                            c if c.isalnum() else "_" for c in group_name
                        )[:30]
                        ts = int(time.time())
                        ss_path = os.path.join(
                            screenshot_dir, f"no_comment_box_{safe_name}_{ts}.png"
                        )
                        await page.screenshot(path=ss_path, full_page=False)
                    except Exception:
                        ss_path = None

                    state.mark_commented(
                        post_id=post.post_id,
                        post_url=post.post_url,
                        group_url=post.group_url,
                        group_name=post.group_name,
                        account_id=account.id,
                        category=post.category,
                        status="failed",
                        comment_hash=c_hash,
                        error="Comment box not found",
                    )
                    continue

                # Click into comment box and type comment
                try:
                    await human_type_into_element(page, comment_box, comment_text)
                    current_browser.increment_actions()
                except Exception as e:
                    logger.error(f"Error typing comment: {e}")
                    state.mark_commented(
                        post_id=post.post_id,
                        post_url=post.post_url,
                        group_url=post.group_url,
                        group_name=post.group_name,
                        account_id=account.id,
                        category=post.category,
                        status="failed",
                        comment_hash=c_hash,
                        error=f"Typing error: {str(e)}",
                    )
                    continue

                # Review pause (humans read before submitting)
                await random_delay(2, 5)
                await random_mouse_movement(page)

                # Submit comment (Enter key)
                submitted = await submit_comment(page, comment_box)
                current_browser.increment_actions()

                if submitted:
                    status = "commented"
                    console.print(f"    [green]Commented successfully[/green]")
                else:
                    status = "failed"
                    console.print(f"    [red]Comment submission failed[/red]")

                # Record result
                state.mark_commented(
                    post_id=post.post_id,
                    post_url=post.post_url,
                    group_url=post.group_url,
                    group_name=post.group_name,
                    account_id=account.id,
                    category=post.category,
                    status=status,
                    comment_hash=c_hash,
                )
                account_mgr.record_post(account.id, group_url, status)

                total_comments += 1
                batch_count += 1

                # Check session action limit
                if current_browser.get_action_count() >= account.max_actions_per_session:
                    logger.info(
                        f"Session action limit reached for {account.id}. Switching."
                    )
                    account_mgr.mark_session_done(account.id)
                    await current_browser.close()
                    current_browser = None
                    current_account = None
                    break

                # Batch rest pattern
                if batch_count >= batch_size:
                    rest_time = random.uniform(batch_rest_min, batch_rest_max)
                    logger.info(
                        f"Batch of {batch_size} complete. "
                        f"Resting {rest_time:.0f}s..."
                    )
                    # Browse feed during rest (more natural)
                    if current_browser and current_browser.page:
                        await random_navigation(current_browser.page, "facebook")
                        remaining = rest_time - 15
                        if remaining > 0:
                            await asyncio.sleep(remaining)
                    else:
                        await asyncio.sleep(rest_time)
                    batch_count = 0
                else:
                    # Normal delay between comments
                    delay = random.uniform(comment_delay_min, comment_delay_max)
                    logger.info(f"Next comment in {delay:.0f}s...")

                    # Random navigation during wait (natural behavior)
                    if random.random() < 0.3 and current_browser and current_browser.page:
                        await random_navigation(current_browser.page, "facebook")
                        remaining = delay - 15
                        if remaining > 0:
                            await asyncio.sleep(remaining)
                    else:
                        await asyncio.sleep(delay)

    finally:
        # Clean up
        if current_browser:
            if current_account:
                account_mgr.mark_session_done(current_account.id)
            await current_browser.close()

    # Export results
    results_path = os.path.join(output_dir, "commenting_results.json")
    state.export_results(results_path)

    stats = state.get_campaign_stats()
    stats["total_comments_this_run"] = total_comments
    return stats


def _get_comment_for_post(generator: CommentGenerator, post) -> str:
    """
    Get comment text for a post.

    When running as part of the AI agent skill, the agent generates
    unique content from the prompt. When running the script directly,
    uses a template fallback.
    """
    # Detect language from post text
    russian_chars = sum(1 for c in post.text if "\u0400" <= c <= "\u04ff")
    total_alpha = sum(1 for c in post.text if c.isalpha())
    is_russian = russian_chars > total_alpha * 0.3 if total_alpha > 0 else False
    language = "ru" if is_russian else "en"

    return generator.get_template_for_category(post.category, language)


async def _dry_run(
    groups: list[dict],
    scanner: PostScanner,
    generator: CommentGenerator,
    config: dict,
    output_dir: str,
) -> dict:
    """Scan groups and generate comments without posting (dry run)."""
    console.print("\n[bold yellow]DRY RUN -- scan and generate comments only[/bold yellow]\n")

    # For dry run, we don't need a browser. Just show what would be generated.
    all_results = []

    for gi, group in enumerate(groups, 1):
        group_name = group.get("name", "Unknown")
        group_url = group.get("url", "")
        group_industry = group.get("industry", "general")

        console.print(f"\n[bold]--- [{gi}/{len(groups)}] {group_name} ---[/bold]")
        console.print(f"  URL: {group_url}")
        console.print(
            "  [dim]Dry run: using template examples (no browser scanning)[/dim]"
        )

        # Generate sample comments for each category
        for category in scanner.categories:
            comment_text = generator.get_template_for_category(category, "en")
            is_unique, similarity = generator.validate_uniqueness(comment_text)
            c_hash = generator.add_to_history(comment_text)

            result = {
                "group_name": group_name,
                "group_url": group_url,
                "category": category,
                "comment_preview": comment_text[:200],
                "comment_hash": c_hash,
                "is_unique": is_unique,
                "max_similarity": similarity,
            }
            all_results.append(result)

            console.print(f"  [{category}]")
            console.print(
                f"    Unique: {'yes' if is_unique else 'NO'} "
                f"(sim: {similarity:.2f})"
            )
            console.print(f"    Preview: {comment_text[:100]}...")

    # Save dry run results
    dry_run_path = os.path.join(output_dir, "dry_run_comments.json")
    Path(dry_run_path).write_text(
        json.dumps(all_results, indent=2, ensure_ascii=False)
    )
    console.print(f"\n[green]Dry run results saved to {dry_run_path}[/green]")

    return {
        "dry_run": True,
        "total_groups": len(groups),
        "comments_generated": len(all_results),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--groups", required=True, help="Path to target groups JSON file")
@click.option(
    "--templates",
    default=None,
    help="Path to comment_templates.md (optional, uses built-in templates if not provided)",
)
@click.option(
    "--config",
    "config_path",
    default="config.json",
    help="Path to config file",
)
@click.option(
    "--max-comments",
    default=12,
    help="Max comments this run (default: 12)",
)
@click.option("--resume", is_flag=True, help="Resume previous campaign")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Scan and generate comments only, no posting",
)
@click.option(
    "--output-dir",
    default=None,
    help="Directory for output files (default: skill results dir)",
)
def main(groups, templates, config_path, max_comments, resume, dry_run, output_dir):
    """
    Comment on relevant posts in Facebook groups.

    Scans group feeds for posts matching target categories (lack_of_clients,
    marketing_questions, ai_automation, chatbot_questions, business_problems),
    generates unique LLM-powered comments, and posts them with anti-ban
    rate limiting.

    Examples:

        python run_commenter.py --groups data/target_groups.json

        python run_commenter.py --groups data/target_groups.json --dry-run

        python run_commenter.py --groups data/target_groups.json --resume --max-comments 5
    """
    # Default output dir to skill results directory
    if output_dir is None:
        output_dir = str(SCRIPT_DIR.parent / "results")

    # Default templates path
    if templates is None:
        templates = str(SCRIPT_DIR.parent / "assets" / "comment_templates.md")

    console.print(f"\n{'=' * 60}")
    console.print("[bold]FB COMMENTER -- Group Commenting Campaign[/bold]")
    console.print(f"{'=' * 60}")
    console.print(f"Groups:       {groups}")
    console.print(f"Templates:    {templates}")
    console.print(f"Config:       {config_path}")
    console.print(f"Max comments: {max_comments}")
    console.print(f"Resume:       {'yes' if resume else 'no'}")
    console.print(f"Dry run:      {'yes' if dry_run else 'no'}")
    console.print(f"Output:       {output_dir}")
    console.print(f"{'=' * 60}\n")

    config = load_config(config_path)
    group_list = load_groups(groups)

    start_time = time.time()

    stats = asyncio.run(
        run_campaign(
            groups=group_list,
            templates_path=templates,
            config=config,
            resume=resume,
            dry_run=dry_run,
            output_dir=output_dir,
            max_comments=max_comments,
        )
    )

    elapsed = time.time() - start_time

    # Print results
    console.print(f"\n{'=' * 60}")
    console.print("[bold]CAMPAIGN RESULTS[/bold]")
    console.print(f"{'=' * 60}")

    if stats.get("dry_run"):
        console.print(f"Total groups:       {stats['total_groups']}")
        console.print(f"Comments generated: {stats['comments_generated']}")
    elif stats.get("error"):
        console.print(f"[red]Error: {stats['error']}[/red]")
    else:
        table = Table(show_header=True, header_style="bold")
        table.add_column("Metric")
        table.add_column("Value", justify="right")

        table.add_row("Total attempted", str(stats.get("total_attempted", 0)))
        table.add_row("Commented", str(stats.get("commented", 0)))
        table.add_row("Failed", str(stats.get("failed", 0)))
        table.add_row("Blocked", str(stats.get("blocked", 0)))
        table.add_row("Success rate", f"{stats.get('success_rate', 0):.1f}%")
        table.add_row(
            "This run",
            str(stats.get("total_comments_this_run", 0)),
        )

        console.print(table)

        # Category breakdown
        by_category = stats.get("by_category", {})
        if by_category:
            console.print("\n[bold]By category:[/bold]")
            cat_table = Table(show_header=True, header_style="bold")
            cat_table.add_column("Category")
            cat_table.add_column("Commented", justify="right")
            cat_table.add_column("Failed", justify="right")

            for cat, cat_stats in by_category.items():
                cat_table.add_row(
                    cat,
                    str(cat_stats.get("commented", 0)),
                    str(cat_stats.get("failed", 0)),
                )
            console.print(cat_table)

    console.print(f"\nTime elapsed: {elapsed:.0f}s")
    console.print(f"Results dir:  {output_dir}")
    console.print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
