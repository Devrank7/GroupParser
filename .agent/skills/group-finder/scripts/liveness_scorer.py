#!/usr/bin/env python3
"""
Group liveness scoring algorithm.

Evaluates discovered Facebook groups and Telegram groups by their
actual engagement quality. Visits each group page via Camoufox browser
and scores them based on real activity signals to find the MOST ALIVE
groups where real people interact and would see your posts.

Scoring signals:
- Recent post frequency (posts in last 24h/7d)
- Comment density (avg comments per post)
- Comment quality (length, diversity of commenters)
- Admin/moderator activity
- Post diversity (not all promo/links)
- Member-to-engagement ratio
- Screening questions presence (anti-bot signal)
- Post approval enabled (quality signal)

Output: groups sorted by liveness_score (0-100)
"""

import asyncio
import json
import logging
import os
import random
import re
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

import click

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))


# ---------------------------------------------------------------------------
# Liveness score model
# ---------------------------------------------------------------------------

@dataclass
class LivenessReport:
    """Detailed liveness analysis for a group."""

    group_url: str
    group_name: str
    platform: str

    # Raw signals
    posts_last_24h: int = 0
    posts_last_7d: int = 0
    avg_comments_per_post: float = 0.0
    avg_comment_length: float = 0.0
    unique_commenters: int = 0
    has_screening_questions: bool = False
    has_post_approval: bool = False
    admin_posts_last_7d: int = 0
    promo_post_ratio: float = 0.0  # % of posts that are pure promo/links
    member_count: int = 0
    is_private: bool = False

    # Calculated scores (0-100 each)
    activity_score: float = 0.0      # How active is posting
    engagement_score: float = 0.0    # How much people interact
    quality_score: float = 0.0       # Quality of interactions
    moderation_score: float = 0.0    # How well moderated
    anti_bot_score: float = 0.0      # How unlikely bots are

    # Final composite
    liveness_score: float = 0.0      # 0-100, higher = more alive

    # Metadata
    scored_at: str = ""
    error: Optional[str] = None


def calculate_liveness_score(report: LivenessReport) -> float:
    """
    Calculate composite liveness score from individual signals.

    Weights:
    - Engagement (35%): comments per post, unique commenters
    - Activity (25%): post frequency
    - Quality (20%): comment length, diversity, low promo ratio
    - Moderation (10%): admin activity, post approval, screening
    - Anti-bot (10%): private group, screening questions

    Returns score 0-100.
    """
    # Activity score (0-100)
    # 5+ posts/day = 100, 1/day = 50, <1/week = 10
    if report.posts_last_24h >= 5:
        activity = 100
    elif report.posts_last_24h >= 2:
        activity = 70 + (report.posts_last_24h - 2) * 10
    elif report.posts_last_24h >= 1:
        activity = 50 + (report.posts_last_24h - 1) * 20
    elif report.posts_last_7d >= 5:
        activity = 30 + (report.posts_last_7d / 7) * 20
    else:
        activity = max(5, report.posts_last_7d * 5)
    report.activity_score = min(100, activity)

    # Engagement score (0-100)
    # 10+ avg comments = 100, 5 = 70, 2 = 40, 0 = 0
    comment_score = min(100, report.avg_comments_per_post * 10)
    commenter_diversity = min(100, report.unique_commenters * 5)
    report.engagement_score = comment_score * 0.6 + commenter_diversity * 0.4

    # Quality score (0-100)
    # Avg comment length >50 chars = good, promo ratio <20% = good
    length_score = min(100, report.avg_comment_length * 2)
    promo_penalty = max(0, 100 - report.promo_post_ratio * 200)  # 50%+ promo = 0
    report.quality_score = length_score * 0.5 + promo_penalty * 0.5

    # Moderation score (0-100)
    mod_score = 0
    if report.has_screening_questions:
        mod_score += 35
    if report.has_post_approval:
        mod_score += 25
    if report.admin_posts_last_7d >= 1:
        mod_score += 20
    if report.admin_posts_last_7d >= 3:
        mod_score += 20
    report.moderation_score = min(100, mod_score)

    # Anti-bot score (0-100)
    anti_bot = 0
    if report.is_private:
        anti_bot += 30
    if report.has_screening_questions:
        anti_bot += 30
    if report.promo_post_ratio < 0.2:
        anti_bot += 20
    if report.unique_commenters >= 10:
        anti_bot += 20
    report.anti_bot_score = min(100, anti_bot)

    # Composite liveness score (weighted)
    score = (
        report.engagement_score * 0.35
        + report.activity_score * 0.25
        + report.quality_score * 0.20
        + report.moderation_score * 0.10
        + report.anti_bot_score * 0.10
    )
    report.liveness_score = round(min(100, max(0, score)), 1)
    return report.liveness_score


# ---------------------------------------------------------------------------
# Facebook group liveness analysis
# ---------------------------------------------------------------------------

async def analyze_facebook_group(page, group_url: str, group_name: str) -> LivenessReport:
    """
    Analyze a Facebook group's liveness by visiting and parsing its content.

    Scrolls through recent posts and extracts engagement signals.
    """
    report = LivenessReport(
        group_url=group_url,
        group_name=group_name,
        platform="facebook",
        scored_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )

    try:
        await page.goto(group_url, wait_until="networkidle")
        await asyncio.sleep(random.uniform(3, 6))

        # Check if redirected to login
        if "login" in page.url.lower():
            report.error = "Login required"
            return report

        content = await page.content()

        # Check privacy/screening
        report.is_private = "private" in content.lower()[:5000]
        report.has_screening_questions = bool(
            re.search(r"(answer|question|screen|pending)", content[:10000], re.I)
        )

        # Try to detect post approval
        report.has_post_approval = bool(
            re.search(r"(pending.*(review|approval)|admin.*approv)", content[:10000], re.I)
        )

        # Parse member count from page
        member_match = re.search(
            r"([\d,]+\.?\d*[KkMm]?)\s*(members?|participants?)",
            content[:20000]
        )
        if member_match:
            report.member_count = _parse_count(member_match.group(1))

        # Scroll and collect post data
        posts_data = []
        for scroll_i in range(5):
            await page.evaluate("window.scrollBy(0, window.innerHeight * 0.8)")
            await asyncio.sleep(random.uniform(1.5, 3.5))

            # Random mouse movement
            x = random.randint(200, 1000)
            y = random.randint(200, 600)
            await page.mouse.move(x, y)

        # Get full page content after scrolling
        full_content = await page.content()

        # Extract engagement signals from HTML
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(full_content, "html.parser")

        # Count posts (look for post containers)
        # Facebook uses various indicators for posts
        post_indicators = soup.find_all(
            attrs={"role": "article"}
        )
        total_posts = len(post_indicators)
        report.posts_last_24h = min(total_posts, 20)  # Approximate
        report.posts_last_7d = total_posts

        # Count comments
        # Look for comment-related elements
        comment_sections = soup.find_all(
            string=re.compile(r"\d+\s*comments?", re.I)
        )
        total_comments = 0
        for cs in comment_sections:
            m = re.search(r"(\d+)\s*comments?", cs, re.I)
            if m:
                total_comments += int(m.group(1))

        if total_posts > 0:
            report.avg_comments_per_post = total_comments / total_posts

        # Estimate unique commenters
        # Look for usernames in comment areas
        commenter_links = set()
        for link in soup.find_all("a", href=True):
            href = link.get("href", "")
            if "/user/" in href or "/profile/" in href:
                commenter_links.add(href)
        report.unique_commenters = len(commenter_links)

        # Comment quality: sample comment lengths
        comment_texts = []
        for el in soup.find_all(attrs={"dir": "auto"}):
            text = el.get_text(strip=True)
            if 10 < len(text) < 500:  # Filter out very short or very long
                comment_texts.append(text)
        if comment_texts:
            report.avg_comment_length = sum(len(t) for t in comment_texts) / len(comment_texts)

        # Promo detection: count posts that are mostly links
        promo_count = 0
        for post in post_indicators:
            text = post.get_text(strip=True)
            links = post.find_all("a", href=True)
            external_links = [
                l for l in links
                if l.get("href", "").startswith("http")
                and "facebook.com" not in l.get("href", "")
            ]
            if external_links and len(text) < 200:
                promo_count += 1
        if total_posts > 0:
            report.promo_post_ratio = promo_count / total_posts

        # Admin activity detection
        admin_indicators = soup.find_all(
            string=re.compile(r"(admin|moderator)", re.I)
        )
        report.admin_posts_last_7d = min(len(admin_indicators), 10)

    except Exception as e:
        report.error = str(e)
        logger.warning(f"Error analyzing {group_name}: {e}")

    calculate_liveness_score(report)
    return report



# ---------------------------------------------------------------------------
# Telegram group liveness analysis (via Telethon)
# ---------------------------------------------------------------------------

async def analyze_telegram_group(client, group_url: str, group_name: str) -> LivenessReport:
    """
    Analyze a Telegram group's liveness using Telethon API.

    Fetches recent messages and calculates engagement signals.
    """
    from telethon.tl.types import Channel
    from telethon.errors import (
        FloodWaitError,
        ChannelPrivateError,
        ChatAdminRequiredError,
    )
    import datetime

    report = LivenessReport(
        group_url=group_url,
        group_name=group_name,
        platform="telegram",
        scored_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )

    try:
        # Extract username from URL
        username = group_url.replace("https://t.me/", "").replace("http://t.me/", "").strip("/")
        if not username:
            report.error = "Invalid Telegram URL"
            return report

        entity = await client.get_entity(username)

        # Get member count
        if hasattr(entity, "participants_count"):
            report.member_count = entity.participants_count or 0

        # Check privacy
        report.is_private = not getattr(entity, "username", None)

        # Get description
        if hasattr(entity, "about"):
            description = entity.about or ""

        # Fetch recent messages (last 100)
        messages = []
        async for msg in client.iter_messages(entity, limit=100):
            messages.append(msg)

        if not messages:
            report.error = "No messages accessible"
            calculate_liveness_score(report)
            return report

        # Analyze timestamps for activity
        now = datetime.datetime.now(datetime.timezone.utc)
        posts_24h = 0
        posts_7d = 0
        unique_senders = set()
        total_replies = 0
        text_lengths = []

        for msg in messages:
            if msg.date:
                age = now - msg.date.replace(tzinfo=datetime.timezone.utc) if msg.date.tzinfo is None else now - msg.date
                if age.total_seconds() < 86400:  # 24h
                    posts_24h += 1
                if age.total_seconds() < 604800:  # 7d
                    posts_7d += 1

            # Track unique senders
            if msg.sender_id:
                unique_senders.add(msg.sender_id)

            # Count replies
            if msg.replies and hasattr(msg.replies, "replies"):
                total_replies += msg.replies.replies or 0

            # Track text lengths (for quality)
            if msg.text:
                text_lengths.append(len(msg.text))

        report.posts_last_24h = posts_24h
        report.posts_last_7d = posts_7d
        report.unique_commenters = len(unique_senders)

        if len(messages) > 0:
            report.avg_comments_per_post = total_replies / len(messages)

        if text_lengths:
            report.avg_comment_length = sum(text_lengths) / len(text_lengths)

        # Promo detection: messages with links but short text
        promo_count = sum(
            1 for msg in messages
            if msg.text and len(msg.text) < 200 and msg.entities
            and any(
                hasattr(e, "url") or type(e).__name__ == "MessageEntityUrl"
                for e in (msg.entities or [])
            )
        )
        if len(messages) > 0:
            report.promo_post_ratio = promo_count / len(messages)

        # Admin activity: check for admin/creator messages
        admin_count = 0
        try:
            from telethon.tl.functions.channels import GetParticipantRequest
            from telethon.tl.types import ChannelParticipantAdmin, ChannelParticipantCreator
            # Check if the entity has admin info in recent messages
            for msg in messages[:20]:
                if msg.post:  # Channel posts are always from admin
                    admin_count += 1
        except Exception:
            pass
        report.admin_posts_last_7d = admin_count

        # Screening questions (Telegram join requests)
        report.has_screening_questions = getattr(entity, "join_request", False) if hasattr(entity, "join_request") else False

    except ChannelPrivateError:
        report.error = "Channel is private"
        report.is_private = True
    except ChatAdminRequiredError:
        report.error = "Admin required"
    except FloodWaitError as e:
        wait_time = int(e.seconds * 1.2)
        logger.warning(f"FloodWaitError: waiting {wait_time}s")
        await asyncio.sleep(wait_time)
        report.error = f"FloodWait ({e.seconds}s)"
    except Exception as e:
        report.error = str(e)
        logger.warning(f"Error analyzing Telegram group {group_name}: {e}")

    calculate_liveness_score(report)
    return report


# ---------------------------------------------------------------------------
# Batch analysis
# ---------------------------------------------------------------------------

async def score_groups_batch(
    groups: list[dict],
    cookies_path: str = None,
    proxy: str = None,
    headless: bool = False,
    max_groups: int = 50,
    telegram_session: str = None,
    telegram_api_id: int = 0,
    telegram_api_hash: str = "",
) -> list[LivenessReport]:
    """
    Score a batch of groups for liveness.

    Facebook groups require a browser with cookies.
    Telegram groups require a Telethon session.
    """
    reports = []
    facebook_groups = [g for g in groups if g.get("platform") == "facebook"][:max_groups]
    telegram_groups = [g for g in groups if g.get("platform") == "telegram"][:max_groups]

    # Score Telegram groups (Telethon API)
    if telegram_groups and telegram_session and telegram_api_id and telegram_api_hash:
        logger.info(f"Scoring {len(telegram_groups)} Telegram groups via Telethon...")
        try:
            from telethon import TelegramClient

            client = TelegramClient(telegram_session, telegram_api_id, telegram_api_hash)
            await client.connect()

            if not await client.is_user_authorized():
                logger.error("Telegram session not authorized — skipping Telegram scoring")
            else:
                for i, group in enumerate(telegram_groups, 1):
                    name = group.get("name", "")
                    url = group.get("url", "")
                    logger.info(f"  [TG {i}/{len(telegram_groups)}] {name}")

                    report = await analyze_telegram_group(client, url, name)
                    reports.append(report)

                    logger.info(f"    Liveness: {report.liveness_score}/100 "
                               f"(activity={report.activity_score:.0f}, "
                               f"engagement={report.engagement_score:.0f}, "
                               f"quality={report.quality_score:.0f})")

                    await asyncio.sleep(random.uniform(3, 8))

            await client.disconnect()
        except ImportError:
            logger.warning("Telethon not installed — skipping Telegram scoring")
        except Exception as e:
            logger.error(f"Telegram scoring failed: {e}")
    elif telegram_groups:
        logger.warning(
            f"Skipping {len(telegram_groups)} Telegram groups — "
            "no Telethon credentials provided (--telegram-session, --telegram-api-id, --telegram-api-hash)"
        )

    # Score Facebook groups (browser required)
    if facebook_groups and cookies_path:
        logger.info(f"Scoring {len(facebook_groups)} Facebook groups via browser...")

        try:
            from camoufox.async_api import AsyncCamoufox
        except ImportError:
            try:
                from playwright.async_api import async_playwright
                logger.info("Camoufox not found, falling back to Playwright")
            except ImportError:
                logger.error(
                    "Neither Camoufox nor Playwright installed. "
                    "Cannot score Facebook groups."
                )
                return reports

        # Try Camoufox first, fall back to Playwright
        browser = None
        page = None
        try:
            try:
                from camoufox.async_api import AsyncCamoufox
                config = {"headless": headless}
                if proxy:
                    config["proxy"] = {"server": proxy}
                camoufox = AsyncCamoufox(**config)
                browser = await camoufox.__aenter__()
            except (ImportError, Exception):
                from playwright.async_api import async_playwright
                pw = await async_playwright().start()
                browser = await pw.chromium.launch(headless=headless)

            context = await browser.new_context(
                viewport={"width": 1366, "height": 768},
                locale="en-US",
                timezone_id="America/New_York",
            )

            # Load cookies
            with open(cookies_path) as f:
                cookies = json.load(f)
            pw_cookies = []
            for c in cookies:
                pc = {
                    "name": c.get("name"),
                    "value": c.get("value"),
                    "domain": c.get("domain", ".facebook.com"),
                    "path": c.get("path", "/"),
                }
                if c.get("expirationDate"):
                    pc["expires"] = c["expirationDate"]
                pw_cookies.append(pc)
            await context.add_cookies(pw_cookies)

            page = await context.new_page()

            # Verify login
            await page.goto("https://www.facebook.com/", wait_until="networkidle")
            await asyncio.sleep(3)
            if "login" in page.url.lower():
                logger.error("Facebook login failed — cookies expired")
                return reports

            for i, group in enumerate(facebook_groups, 1):
                name = group.get("name", "")
                url = group.get("url", "")
                logger.info(f"  [{i}/{len(facebook_groups)}] {name}")

                report = await analyze_facebook_group(page, url, name)
                reports.append(report)

                logger.info(f"    Liveness: {report.liveness_score}/100 "
                           f"(activity={report.activity_score:.0f}, "
                           f"engagement={report.engagement_score:.0f}, "
                           f"quality={report.quality_score:.0f})")

                # Conservative delay between groups
                await asyncio.sleep(random.uniform(8, 15))

        finally:
            if browser:
                await browser.close()

    # Sort by liveness score
    reports.sort(key=lambda r: r.liveness_score, reverse=True)
    return reports


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_count(text: str) -> int:
    """Parse member count strings like '2.3K', '1.5M', '2,340'."""
    text = text.strip().replace(",", "")
    multiplier = 1
    if text.upper().endswith("K"):
        multiplier = 1000
        text = text[:-1]
    elif text.upper().endswith("M"):
        multiplier = 1000000
        text = text[:-1]
    try:
        return int(float(text) * multiplier)
    except ValueError:
        return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--input", "input_file", required=True, help="Path to groups JSON file (from group-finder)")
@click.option("--output", default="scored_groups.json", help="Output file for scored groups")
@click.option("--cookies", default=None, help="Facebook cookies JSON (required for Facebook scoring)")
@click.option("--proxy", default=None, help="Proxy for browser")
@click.option("--headless/--no-headless", default=False, help="Run browser headless")
@click.option("--max-groups", default=50, help="Max groups to score per platform")
@click.option("--min-score", default=0.0, help="Minimum liveness score to include in output")
@click.option("--min-members", default=0, type=int, help="Minimum member count to include in output")
@click.option("--telegram-session", default=None, help="Telethon session file path (for Telegram scoring)")
@click.option("--telegram-api-id", default=0, type=int, help="Telegram API ID")
@click.option("--telegram-api-hash", default="", help="Telegram API hash")
def main(input_file, output, cookies, proxy, headless, max_groups, min_score, min_members,
         telegram_session, telegram_api_id, telegram_api_hash):
    """Score discovered groups by liveness/engagement quality."""

    with open(input_file) as f:
        groups = json.load(f)

    click.echo(f"\n{'=' * 60}")
    click.echo(f"LIVENESS SCORER — Group Quality Analysis")
    click.echo(f"{'=' * 60}")
    click.echo(f"Input:      {input_file} ({len(groups)} groups)")
    click.echo(f"Max groups: {max_groups} per platform")
    click.echo(f"Min score:  {min_score}")
    click.echo(f"{'=' * 60}\n")

    reports = asyncio.run(
        score_groups_batch(
            groups=groups,
            cookies_path=cookies,
            proxy=proxy,
            headless=headless,
            max_groups=max_groups,
            telegram_session=telegram_session,
            telegram_api_id=telegram_api_id,
            telegram_api_hash=telegram_api_hash,
        )
    )

    # Filter by min score
    if min_score > 0:
        reports = [r for r in reports if r.liveness_score >= min_score]

    # Filter by min members
    if min_members > 0:
        reports = [r for r in reports if r.member_count >= min_members]

    # Export
    results = []
    for report in reports:
        # Merge liveness data back into original group data
        original = next(
            (g for g in groups if g.get("url", "").rstrip("/") == report.group_url.rstrip("/")),
            {}
        )
        merged = {**original, **asdict(report)}
        results.append(merged)

    with open(output, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    click.echo(f"\n{'=' * 60}")
    click.echo(f"LIVENESS SCORING RESULTS")
    click.echo(f"{'=' * 60}")
    click.echo(f"Scored:     {len(reports)} groups")
    click.echo(f"Output:     {output}")

    if reports:
        click.echo(f"\nTop 10 most alive groups:")
        for i, r in enumerate(reports[:10], 1):
            emoji = "🟢" if r.liveness_score >= 70 else "🟡" if r.liveness_score >= 40 else "🔴"
            members = f"{r.member_count:,}" if r.member_count else "?"
            click.echo(
                f"  {i}. [{r.liveness_score:5.1f}/100] {r.group_name} "
                f"({members} members, {r.avg_comments_per_post:.1f} comments/post)"
            )

        # Summary stats
        avg_score = sum(r.liveness_score for r in reports) / len(reports)
        high_quality = sum(1 for r in reports if r.liveness_score >= 70)
        click.echo(f"\nAvg liveness score: {avg_score:.1f}/100")
        click.echo(f"High quality (70+): {high_quality}/{len(reports)}")

    click.echo(f"{'=' * 60}")


if __name__ == "__main__":
    main()
