#!/usr/bin/env python3
"""
Facebook comment trigger monitor.

Scans comments on monitored posts for trigger words that indicate
interest. Returns TriggerEvent instances for each matching comment
so the DM responder can initiate conversations.

Uses Camoufox browser with human simulation for stealth.
"""

import asyncio
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import sys

SCRIPT_DIR = Path(__file__).parent
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))

from browser_manager import BrowserManager
from human_simulator import (
    random_delay,
    human_scroll,
    random_mouse_movement,
    random_navigation,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_POSTS_MONITORED = 20
DEFAULT_CHECK_INTERVAL_MIN = 1800  # 30 min
DEFAULT_CHECK_INTERVAL_MAX = 3600  # 60 min

DEFAULT_TRIGGERS_RU = [
    "хочу", "результат", "интересно", "покажи", "расскажи", "как",
]
DEFAULT_TRIGGERS_EN = [
    "want", "interested", "show me", "how", "tell me", "demo",
]


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class TriggerEvent:
    """Represents a detected trigger comment on a monitored post."""

    author_name: str
    author_profile_url: str
    comment_text: str
    post_id: str
    group_url: str
    trigger_type: str
    timestamp: str


@dataclass
class MonitoredPost:
    """A post being monitored for trigger comments."""

    post_url: str
    group_url: str
    group_name: str
    post_id: str
    last_checked: Optional[str] = None
    known_commenters: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _generate_post_id(post_url: str) -> str:
    """Generate a stable post ID from the URL."""
    return hashlib.md5(post_url.encode()).hexdigest()[:12]


def _detect_triggers(
    text: str,
    triggers_ru: list[str],
    triggers_en: list[str],
) -> Optional[str]:
    """
    Check if text contains any trigger words.

    Args:
        text: Comment text to check
        triggers_ru: Russian trigger words
        triggers_en: English trigger words

    Returns:
        Matched trigger word or None
    """
    text_lower = text.lower().strip()

    for trigger in triggers_ru:
        if trigger.lower() in text_lower:
            return trigger

    for trigger in triggers_en:
        if trigger.lower() in text_lower:
            return trigger

    return None


def _extract_profile_url(href: str) -> str:
    """
    Extract clean profile URL from a comment author link.

    Handles formats like:
    - https://www.facebook.com/username
    - https://www.facebook.com/profile.php?id=100012345
    - /username?comment_id=...
    """
    if not href:
        return ""

    # Remove query params except profile ID
    if "profile.php" in href:
        match = re.search(r"profile\.php\?id=(\d+)", href)
        if match:
            return f"https://www.facebook.com/profile.php?id={match.group(1)}"
    elif "facebook.com/" in href:
        # Extract username part
        match = re.match(r"(https?://[^/]+/[^/?]+)", href)
        if match:
            return match.group(1)
    elif href.startswith("/"):
        username = href.split("?")[0].strip("/")
        if username:
            return f"https://www.facebook.com/{username}"

    return href


# ---------------------------------------------------------------------------
# TriggerMonitor
# ---------------------------------------------------------------------------

class TriggerMonitor:
    """
    Monitors Facebook posts for trigger comments.

    Scans comments on monitored posts using Camoufox browser,
    detects trigger words, and returns TriggerEvent instances
    for leads that should receive DMs.

    Usage:
        monitor = TriggerMonitor(browser_manager, config)
        posts = monitor.load_monitored_posts("data/monitored_posts.json")
        events = await monitor.scan_posts(posts)
    """

    def __init__(
        self,
        browser: BrowserManager,
        triggers_ru: Optional[list[str]] = None,
        triggers_en: Optional[list[str]] = None,
        check_interval_min: int = DEFAULT_CHECK_INTERVAL_MIN,
        check_interval_max: int = DEFAULT_CHECK_INTERVAL_MAX,
    ):
        """
        Initialize trigger monitor.

        Args:
            browser: BrowserManager instance with active session
            triggers_ru: Russian trigger words (uses defaults if None)
            triggers_en: English trigger words (uses defaults if None)
            check_interval_min: Minimum seconds between checks per post
            check_interval_max: Maximum seconds between checks per post
        """
        self.browser = browser
        self.triggers_ru = triggers_ru or DEFAULT_TRIGGERS_RU
        self.triggers_en = triggers_en or DEFAULT_TRIGGERS_EN
        self.check_interval_min = check_interval_min
        self.check_interval_max = check_interval_max

    def load_monitored_posts(self, posts_file: str) -> list[MonitoredPost]:
        """
        Load monitored posts from JSON file.

        Args:
            posts_file: Path to monitored_posts.json

        Returns:
            List of MonitoredPost instances
        """
        path = Path(posts_file)
        if not path.exists():
            logger.warning(f"Monitored posts file not found: {posts_file}")
            return []

        try:
            data = json.loads(path.read_text())
            posts = []
            for item in data[:MAX_POSTS_MONITORED]:
                post = MonitoredPost(
                    post_url=item.get("post_url", ""),
                    group_url=item.get("group_url", ""),
                    group_name=item.get("group_name", ""),
                    post_id=item.get("post_id", _generate_post_id(item.get("post_url", ""))),
                    last_checked=item.get("last_checked"),
                    known_commenters=item.get("known_commenters", []),
                )
                posts.append(post)

            logger.info(f"Loaded {len(posts)} monitored posts from {posts_file}")
            return posts

        except Exception as e:
            logger.error(f"Failed to load monitored posts: {e}")
            return []

    def save_monitored_posts(
        self, posts: list[MonitoredPost], posts_file: str
    ) -> None:
        """
        Save monitored posts back to JSON (updates last_checked, known_commenters).

        Args:
            posts: List of MonitoredPost instances
            posts_file: Path to save to
        """
        data = []
        for post in posts:
            data.append({
                "post_url": post.post_url,
                "group_url": post.group_url,
                "group_name": post.group_name,
                "post_id": post.post_id,
                "last_checked": post.last_checked,
                "known_commenters": post.known_commenters,
            })

        path = Path(posts_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        tmp_path.rename(path)

        logger.debug(f"Saved {len(posts)} monitored posts to {posts_file}")

    def _should_check(self, post: MonitoredPost) -> bool:
        """
        Determine if a post is due for checking based on last_checked.

        Args:
            post: The monitored post

        Returns:
            True if enough time has elapsed since last check
        """
        if not post.last_checked:
            return True

        try:
            last_ts = time.mktime(
                time.strptime(post.last_checked, "%Y-%m-%dT%H:%M:%SZ")
            )
            elapsed = time.time() - last_ts
            return elapsed >= self.check_interval_min
        except (ValueError, OverflowError):
            return True

    async def scan_posts(
        self, posts: list[MonitoredPost]
    ) -> list[TriggerEvent]:
        """
        Scan all due monitored posts for trigger comments.

        Args:
            posts: List of MonitoredPost instances to scan

        Returns:
            List of TriggerEvent instances for new triggers found
        """
        all_events = []

        due_posts = [p for p in posts if self._should_check(p)]
        if not due_posts:
            logger.info("No posts due for checking")
            return all_events

        logger.info(f"Scanning {len(due_posts)} posts for trigger comments...")

        for i, post in enumerate(due_posts, 1):
            logger.info(
                f"[{i}/{len(due_posts)}] Scanning post: {post.post_url} "
                f"(group: {post.group_name})"
            )

            try:
                events = await self._scan_single_post(post)
                all_events.extend(events)
                post.last_checked = time.strftime(
                    "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
                )

                if events:
                    logger.info(
                        f"  Found {len(events)} new trigger(s) on post {post.post_id}"
                    )

            except Exception as e:
                logger.error(f"  Error scanning post {post.post_url}: {e}")

            # Delay between posts for stealth
            if i < len(due_posts):
                await random_delay(10.0, 30.0)

        logger.info(
            f"Scan complete: {len(all_events)} total triggers found "
            f"across {len(due_posts)} posts"
        )
        return all_events

    async def _scan_single_post(
        self, post: MonitoredPost
    ) -> list[TriggerEvent]:
        """
        Scan a single post for trigger comments.

        Navigates to the post, expands comments, parses comment DOM,
        checks for trigger words in new (unseen) comments.

        Args:
            post: The monitored post to scan

        Returns:
            List of TriggerEvent instances for new triggers
        """
        page = self.browser.page
        events = []

        # Navigate to post
        await page.goto(post.post_url, wait_until="networkidle")
        await random_delay(3.0, 6.0)
        self.browser.increment_actions()

        # Scroll down to load comments
        await human_scroll(page, "down", 800)
        await random_delay(2.0, 4.0)

        # Try to expand "View more comments" / "Most relevant" buttons
        await self._expand_comments(page)
        await random_delay(2.0, 4.0)

        # Parse comments from DOM
        # Facebook comments are nested <div role="article"> elements
        comments = await self._parse_comments(page)
        logger.debug(f"  Parsed {len(comments)} comments on post {post.post_id}")

        for comment in comments:
            author_url = comment.get("author_url", "")
            author_name = comment.get("author_name", "")
            text = comment.get("text", "")

            # Skip if we already saw this commenter on this post
            commenter_key = _extract_profile_url(author_url)
            if commenter_key in post.known_commenters:
                continue

            # Check for trigger words
            trigger = _detect_triggers(text, self.triggers_ru, self.triggers_en)
            if trigger:
                event = TriggerEvent(
                    author_name=author_name,
                    author_profile_url=_extract_profile_url(author_url),
                    comment_text=text,
                    post_id=post.post_id,
                    group_url=post.group_url,
                    trigger_type=trigger,
                    timestamp=time.strftime(
                        "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
                    ),
                )
                events.append(event)

                logger.info(
                    f"  Trigger detected: '{trigger}' by {author_name} — "
                    f"'{text[:60]}...'"
                )

            # Mark commenter as seen (even if no trigger)
            if commenter_key:
                post.known_commenters.append(commenter_key)

        # Random mouse movement for stealth
        await random_mouse_movement(page)

        return events

    async def _expand_comments(self, page) -> None:
        """
        Try to expand all comments on a post.

        Clicks "View more comments" and "Most relevant" filter buttons
        to ensure we see all comments.
        """
        # Click "Most relevant" dropdown and switch to "All comments" if possible
        try:
            filter_button = page.locator(
                'div[role="button"]:has-text("Most relevant"), '
                'div[role="button"]:has-text("Самые релевантные")'
            )
            if await filter_button.count() > 0:
                await filter_button.first.click()
                await random_delay(1.0, 2.0)

                # Look for "All comments" option
                all_option = page.locator(
                    'div[role="menuitem"]:has-text("All comments"), '
                    'div[role="menuitem"]:has-text("Все комментарии")'
                )
                if await all_option.count() > 0:
                    await all_option.first.click()
                    await random_delay(2.0, 4.0)
        except Exception as e:
            logger.debug(f"  Could not switch comment filter: {e}")

        # Click "View more comments" buttons (up to 5 times)
        for _ in range(5):
            try:
                more_button = page.locator(
                    'div[role="button"]:has-text("View more comments"), '
                    'div[role="button"]:has-text("Ещё комментарии"), '
                    'div[role="button"]:has-text("Показать ещё")'
                )
                if await more_button.count() > 0:
                    await more_button.first.click()
                    await random_delay(1.5, 3.0)
                else:
                    break
            except Exception:
                break

    async def _parse_comments(self, page) -> list[dict]:
        """
        Parse comments from the Facebook post DOM.

        Uses role="article" to find comments (nested articles = replies).
        Extracts author name, profile URL, and comment text.

        Args:
            page: Playwright page instance

        Returns:
            List of dicts with author_name, author_url, text
        """
        comments = []

        try:
            # Facebook comments are articles nested inside the main post article
            # The outermost article is the post itself; inner ones are comments
            comment_elements = await page.query_selector_all(
                'div[role="article"] div[role="article"]'
            )

            for element in comment_elements:
                try:
                    # Extract author name and URL from the first link in the comment
                    author_link = await element.query_selector("a[role='link']")
                    if not author_link:
                        author_link = await element.query_selector("a")

                    author_name = ""
                    author_url = ""

                    if author_link:
                        author_name = (await author_link.inner_text()).strip()
                        author_url = (await author_link.get_attribute("href")) or ""

                    # Extract comment text
                    # Comment text is usually in a div with dir="auto"
                    text_el = await element.query_selector('div[dir="auto"]')
                    text = ""
                    if text_el:
                        text = (await text_el.inner_text()).strip()

                    if author_name and text:
                        comments.append({
                            "author_name": author_name,
                            "author_url": author_url,
                            "text": text,
                        })

                except Exception as e:
                    logger.debug(f"  Error parsing comment element: {e}")
                    continue

        except Exception as e:
            logger.error(f"  Error querying comment elements: {e}")

        return comments
