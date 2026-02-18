#!/usr/bin/env python3
"""
Facebook group posting automation via Camoufox.

Handles the full Facebook group posting flow: navigation to group,
composer detection, human-like content entry, post submission,
and result verification. Includes anti-ban measures and error handling.

IMPORTANT: Requires active Facebook session cookies.
See references/facebook-posting-flow.md for full UI flow documentation.
"""

import asyncio
import logging
import os
import random
import time
from dataclasses import dataclass
from typing import Optional

from human_simulator import (
    random_delay,
    human_type,
    mouse_bezier_move,
    random_mouse_movement,
    human_scroll,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class PostResult:
    """Result of a posting attempt."""

    group_url: str
    group_name: str
    status: str  # posted, pending_approval, failed, blocked, composer_not_found
    error: Optional[str] = None
    post_url: Optional[str] = None
    screenshot_path: Optional[str] = None


# ---------------------------------------------------------------------------
# DOM selectors (2026)
# ---------------------------------------------------------------------------

# Facebook updates its DOM frequently. These selectors use stable attributes
# (role, aria-label) rather than dynamic class names. Update as needed.

COMPOSER_SELECTORS = [
    '[role="button"][aria-label*="Write something"]',
    '[role="button"][aria-label*="on your mind"]',
    'div[data-pagelet="GroupInlineComposer"] [role="button"]',
    'span:text("Write something")',
    'span:text("What\'s on your mind")',
]

EDITOR_SELECTORS = [
    '[role="textbox"][aria-label*="Write something"]',
    '[role="textbox"][aria-label*="on your mind"]',
    'div[contenteditable="true"][role="textbox"]',
    '[data-lexical-editor="true"]',
]

POST_BUTTON_SELECTORS = [
    '[aria-label="Post"][role="button"]',
    'div[aria-label="Post"]',
    'span:text("Post")',
]

# Indicators that the user is not a group member
NOT_MEMBER_INDICATORS = [
    'text="Join group"',
    'text="Join Group"',
    '[aria-label="Join group"]',
    '[aria-label="Join Group"]',
]

# Indicators that posting is restricted
RESTRICTION_INDICATORS = [
    'text="You can\'t post right now"',
    'text="Your post is pending"',
    'text="temporarily restricted"',
]


# ---------------------------------------------------------------------------
# Facebook poster
# ---------------------------------------------------------------------------

class FacebookPoster:
    """Posts content to Facebook groups using Camoufox browser automation."""

    def __init__(self, browser_manager, screenshot_dir: str = "screenshots"):
        """
        Initialize FacebookPoster.

        Args:
            browser_manager: BrowserManager instance with active session
            screenshot_dir: Directory for error screenshots
        """
        self.bm = browser_manager
        self.screenshot_dir = screenshot_dir
        os.makedirs(screenshot_dir, exist_ok=True)

    async def post_to_group(self, group: dict, content: str) -> PostResult:
        """
        Post content to a Facebook group.

        Full flow:
        1. Navigate to group URL
        2. Detect and click composer
        3. Type content with human-like delays
        4. Click Post button
        5. Verify post succeeded

        Args:
            group: Group dict with at least 'url' and 'name'
            content: The text content to post

        Returns:
            PostResult with status and details
        """
        group_url = group.get("url", "")
        group_name = group.get("name", "Unknown Group")
        page = self.bm.page

        logger.info(f"Posting to Facebook group: {group_name}")
        logger.info(f"  URL: {group_url}")

        try:
            # Step 1: Navigate to group
            await random_delay(2, 5)
            await page.goto(group_url, wait_until="networkidle")
            self.bm.increment_actions()
            await random_delay(3, 7)

            # Check for login redirect
            if "login" in page.url.lower():
                return PostResult(
                    group_url=group_url,
                    group_name=group_name,
                    status="blocked",
                    error="Session expired — redirected to login",
                )

            # Check if user is a member
            not_member = await self._check_not_member(page)
            if not_member:
                return PostResult(
                    group_url=group_url,
                    group_name=group_name,
                    status="skipped",
                    error="Not a member of this group",
                )

            # Check for posting restrictions
            restricted = await self._check_restrictions(page)
            if restricted:
                return PostResult(
                    group_url=group_url,
                    group_name=group_name,
                    status="blocked",
                    error=restricted,
                )

            # Step 2: Find and click the composer
            composer = await self._find_composer(page)
            if not composer:
                screenshot = await self._take_error_screenshot(page, group_name)
                return PostResult(
                    group_url=group_url,
                    group_name=group_name,
                    status="composer_not_found",
                    error="Could not find the post composer",
                    screenshot_path=screenshot,
                )

            await random_delay(0.5, 1.5)
            await mouse_bezier_move(page, random.randint(400, 800), random.randint(300, 500))
            await composer.click()
            self.bm.increment_actions()
            await random_delay(1.5, 3.5)

            # Step 3: Find the text editor
            editor = await self._find_editor(page)
            if not editor:
                screenshot = await self._take_error_screenshot(page, group_name)
                return PostResult(
                    group_url=group_url,
                    group_name=group_name,
                    status="failed",
                    error="Could not find text editor after clicking composer",
                    screenshot_path=screenshot,
                )

            # Step 4: Type the content
            await self._type_content(page, editor, content)
            self.bm.increment_actions()

            # Step 5: Review pause (humans read before posting)
            await random_delay(2, 5)
            await random_mouse_movement(page)

            # Step 6: Click the Post button
            post_button = await self._find_post_button(page)
            if not post_button:
                screenshot = await self._take_error_screenshot(page, group_name)
                return PostResult(
                    group_url=group_url,
                    group_name=group_name,
                    status="failed",
                    error="Could not find Post button",
                    screenshot_path=screenshot,
                )

            await random_delay(1, 3)
            await post_button.click()
            self.bm.increment_actions()

            # Step 7: Wait and verify
            result = await self._verify_post(page, content, group_url, group_name)
            return result

        except Exception as e:
            logger.error(f"Error posting to {group_name}: {e}")
            screenshot = await self._take_error_screenshot(page, group_name)
            return PostResult(
                group_url=group_url,
                group_name=group_name,
                status="failed",
                error=str(e),
                screenshot_path=screenshot,
            )

    async def _find_composer(self, page) -> Optional[object]:
        """Try multiple selectors to find the post composer."""
        for selector in COMPOSER_SELECTORS:
            try:
                element = page.locator(selector).first
                if await element.is_visible(timeout=2000):
                    logger.debug(f"Found composer with selector: {selector}")
                    return element
            except Exception:
                continue

        # Fallback: try scrolling down to find it
        logger.debug("Composer not found, trying to scroll down")
        await human_scroll(page, "down", 400)
        await random_delay(1, 2)

        for selector in COMPOSER_SELECTORS:
            try:
                element = page.locator(selector).first
                if await element.is_visible(timeout=2000):
                    logger.debug(f"Found composer after scroll: {selector}")
                    return element
            except Exception:
                continue

        # Last resort: try Discussion tab
        try:
            discussion_tab = page.locator('a:has-text("Discussion")').first
            if await discussion_tab.is_visible(timeout=2000):
                await discussion_tab.click()
                await random_delay(2, 4)
                for selector in COMPOSER_SELECTORS:
                    try:
                        element = page.locator(selector).first
                        if await element.is_visible(timeout=2000):
                            return element
                    except Exception:
                        continue
        except Exception:
            pass

        logger.warning("Could not find composer on this page")
        return None

    async def _find_editor(self, page) -> Optional[object]:
        """Find the expanded text editor after clicking composer."""
        for selector in EDITOR_SELECTORS:
            try:
                element = page.locator(selector).first
                if await element.is_visible(timeout=5000):
                    logger.debug(f"Found editor with selector: {selector}")
                    return element
            except Exception:
                continue

        logger.warning("Could not find text editor")
        return None

    async def _find_post_button(self, page) -> Optional[object]:
        """Find the Post submit button."""
        for selector in POST_BUTTON_SELECTORS:
            try:
                element = page.locator(selector).first
                if await element.is_visible(timeout=3000):
                    logger.debug(f"Found Post button: {selector}")
                    return element
            except Exception:
                continue

        logger.warning("Could not find Post button")
        return None

    async def _type_content(self, page, editor, content: str) -> None:
        """Type content into the editor with human-like behavior."""
        await editor.click()
        await asyncio.sleep(random.uniform(0.3, 0.8))

        chars_since_pause = 0
        next_pause_at = random.randint(50, 80)

        for char in content:
            # Occasional typo (3% chance for letters)
            if random.random() < 0.03 and char.isalpha():
                nearby = _get_nearby_key(char)
                if nearby:
                    await editor.type(nearby, delay=random.uniform(50, 150))
                    await asyncio.sleep(random.uniform(0.1, 0.3))
                    await page.keyboard.press("Backspace")
                    await asyncio.sleep(random.uniform(0.2, 0.5))

            # Type the character
            delay = random.uniform(50, 200)
            if char.isupper() or not char.isalnum():
                delay = random.uniform(100, 300)

            await editor.type(char, delay=delay)

            # Word boundary pause
            if char == " " and random.random() < 0.3:
                await asyncio.sleep(random.uniform(0.2, 0.6))

            # Punctuation pause
            if char in ".!?," and random.random() < 0.5:
                await asyncio.sleep(random.uniform(0.3, 1.0))

            # Thinking pause every 50-80 chars
            chars_since_pause += 1
            if chars_since_pause >= next_pause_at:
                await asyncio.sleep(random.uniform(1.5, 4.0))
                chars_since_pause = 0
                next_pause_at = random.randint(50, 80)

        logger.debug(f"Typed {len(content)} characters into editor")

    async def _verify_post(
        self, page, content: str, group_url: str, group_name: str
    ) -> PostResult:
        """Verify the post was submitted successfully."""
        await asyncio.sleep(random.uniform(5, 10))

        # Check for "pending approval" message
        try:
            pending = page.locator('text="pending"').first
            if await pending.is_visible(timeout=2000):
                logger.info(f"Post pending approval in {group_name}")
                return PostResult(
                    group_url=group_url,
                    group_name=group_name,
                    status="pending_approval",
                )
        except Exception:
            pass

        # Check if composer closed (success indicator)
        composer_gone = True
        for selector in EDITOR_SELECTORS:
            try:
                element = page.locator(selector).first
                if await element.is_visible(timeout=1000):
                    composer_gone = False
                    break
            except Exception:
                continue

        if composer_gone:
            logger.info(f"Post successful in {group_name}")
            return PostResult(
                group_url=group_url,
                group_name=group_name,
                status="posted",
            )

        # If composer still visible, might have failed
        logger.warning(f"Post may have failed in {group_name} — composer still visible")
        screenshot = await self._take_error_screenshot(page, group_name)
        return PostResult(
            group_url=group_url,
            group_name=group_name,
            status="failed",
            error="Composer still visible after submission",
            screenshot_path=screenshot,
        )

    async def _check_not_member(self, page) -> bool:
        """Check if the user is not a member of the group."""
        for selector in NOT_MEMBER_INDICATORS:
            try:
                element = page.locator(selector).first
                if await element.is_visible(timeout=2000):
                    return True
            except Exception:
                continue
        return False

    async def _check_restrictions(self, page) -> Optional[str]:
        """Check for posting restrictions."""
        for selector in RESTRICTION_INDICATORS:
            try:
                element = page.locator(selector).first
                if await element.is_visible(timeout=2000):
                    text = await element.text_content()
                    return text or "Posting restricted"
            except Exception:
                continue
        return None

    async def _take_error_screenshot(self, page, group_name: str) -> Optional[str]:
        """Take a screenshot for debugging."""
        try:
            safe_name = "".join(c if c.isalnum() else "_" for c in group_name)[:50]
            ts = int(time.time())
            path = os.path.join(self.screenshot_dir, f"error_{safe_name}_{ts}.png")
            await page.screenshot(path=path, full_page=False)
            logger.info(f"Error screenshot saved: {path}")
            return path
        except Exception as e:
            logger.warning(f"Failed to take screenshot: {e}")
            return None


def _get_nearby_key(char: str) -> Optional[str]:
    """Return a random nearby key on QWERTY keyboard for typo simulation."""
    neighbors = {
        "a": "sq", "b": "vn", "c": "xv", "d": "sf", "e": "wr",
        "f": "dg", "g": "fh", "h": "gj", "i": "uo", "j": "hk",
        "k": "jl", "l": "ko", "m": "nj", "n": "bm", "o": "ip",
        "p": "ol", "q": "wa", "r": "et", "s": "ad", "t": "ry",
        "u": "yi", "v": "cb", "w": "qe", "x": "zc", "y": "tu", "z": "xs",
    }
    nearby = neighbors.get(char.lower(), "")
    if not nearby:
        return None
    result = random.choice(nearby)
    return result.upper() if char.isupper() else result
