#!/usr/bin/env python3
"""
Camoufox browser lifecycle management.

Handles browser launch, cookie loading, login verification,
and session action counting. Uses Camoufox for zero-detection
Firefox-based automation.

Shared module — used by group-poster, fb-commenter, fb-dm-responder.
"""

import asyncio
import json
import logging
import random
from typing import Optional, Callable

logger = logging.getLogger(__name__)


def load_cookies(cookies_path: str) -> list[dict]:
    """Load cookies from JSON file."""
    with open(cookies_path) as f:
        cookies = json.load(f)
    return cookies


def validate_facebook_cookies(cookies: list[dict]) -> None:
    """Validate that required Facebook cookies are present."""
    cookie_names = {c.get("name", "") for c in cookies}
    required = {"c_user", "xs"}
    missing = required - cookie_names
    if missing:
        raise ValueError(
            f"Missing required Facebook cookies: {missing}. "
            "Need c_user and xs cookies from an active Facebook session."
        )


def cookies_to_playwright(cookies: list[dict]) -> list[dict]:
    """Convert cookie format to Playwright-compatible format."""
    pw_cookies = []
    for c in cookies:
        pc = {
            "name": c.get("name"),
            "value": c.get("value"),
            "domain": c.get("domain", ""),
            "path": c.get("path", "/"),
        }
        if c.get("expirationDate"):
            pc["expires"] = c["expirationDate"]
        pw_cookies.append(pc)
    return pw_cookies


class BrowserManager:
    """Manages Camoufox browser lifecycle and session tracking."""

    def __init__(
        self,
        proxy: Optional[str] = None,
        headless: bool = False,
        timezone: str = "America/New_York",
        locale: str = "en-US",
        viewport_width: int = 1366,
        viewport_height: int = 768,
    ):
        self.proxy = proxy
        self.headless = headless
        self.timezone = timezone
        self.locale = locale
        self.viewport_width = viewport_width
        self.viewport_height = viewport_height
        self.action_count = 0
        self.browser = None
        self.context = None
        self.page = None
        self._camoufox = None

    async def start(self) -> None:
        """Launch Camoufox browser with anti-fingerprint config."""
        try:
            from camoufox.async_api import AsyncCamoufox
        except ImportError:
            raise ImportError(
                "Camoufox is required for browser automation.\n"
                "Install: pip install camoufox && python -m camoufox fetch"
            )

        config = {
            "headless": self.headless,
        }
        if self.proxy:
            config["proxy"] = {"server": self.proxy}

        self._camoufox = AsyncCamoufox(**config)
        self.browser = await self._camoufox.__aenter__()

        self.context = await self.browser.new_context(
            viewport={"width": self.viewport_width, "height": self.viewport_height},
            locale=self.locale,
            timezone_id=self.timezone,
        )

        self.page = await self.context.new_page()
        self.action_count = 0
        logger.info(
            f"Camoufox browser started (headless={self.headless}, "
            f"proxy={'yes' if self.proxy else 'no'}, tz={self.timezone})"
        )

    async def load_cookies_for_platform(
        self, cookies_path: str, platform: str
    ) -> None:
        """Load session cookies for a specific platform."""
        cookies = load_cookies(cookies_path)

        if platform == "facebook":
            validate_facebook_cookies(cookies)

        pw_cookies = cookies_to_playwright(cookies)
        await self.context.add_cookies(pw_cookies)
        logger.info(f"Loaded {len(pw_cookies)} cookies for {platform}")

    async def verify_login(
        self,
        platform: str,
        custom_check: Optional[Callable] = None,
    ) -> bool:
        """
        Verify that the browser session is logged in.

        Supports Facebook natively. For other platforms, pass a custom_check
        callable that takes (page) and returns bool.
        """
        self.action_count += 1

        if platform == "facebook":
            await self.page.goto(
                "https://www.facebook.com/", wait_until="networkidle"
            )
            await asyncio.sleep(random.uniform(2, 4))
            if "login" in self.page.url.lower():
                logger.error("Facebook login failed — cookies may be expired")
                return False
            logger.info("Facebook login verified")
            return True

        elif custom_check:
            return await custom_check(self.page)

        return False

    async def new_page(self):
        """Create a new page in the current context."""
        self.page = await self.context.new_page()
        return self.page

    def increment_actions(self, count: int = 1) -> None:
        """Track action count for session limit enforcement."""
        self.action_count += count

    def get_action_count(self) -> int:
        """Return total actions taken in this session."""
        return self.action_count

    async def close(self) -> None:
        """Clean shutdown of browser."""
        try:
            if self.context:
                await self.context.close()
            if self._camoufox:
                await self._camoufox.__aexit__(None, None, None)
            logger.info(
                f"Browser closed (total actions: {self.action_count})"
            )
        except Exception as e:
            logger.warning(f"Error during browser close: {e}")

    async def take_screenshot(self, path: str) -> None:
        """Take a screenshot of the current page for debugging."""
        try:
            if self.page:
                await self.page.screenshot(path=path, full_page=False)
                logger.info(f"Screenshot saved: {path}")
        except Exception as e:
            logger.warning(f"Failed to take screenshot: {e}")
