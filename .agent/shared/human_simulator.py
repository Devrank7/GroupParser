#!/usr/bin/env python3
"""
Human-like behavior simulation for browser automation.

Simulates realistic mouse movements (Bezier curves), typing patterns
(variable speed with occasional typos), scrolling behavior, and
session navigation to avoid bot detection.

Shared module — used by group-poster, fb-commenter, fb-dm-responder.
"""

import asyncio
import math
import random
import logging

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Platform URLs (extensible per-skill)
# ---------------------------------------------------------------------------

DEFAULT_PLATFORM_URLS = {
    "facebook": {
        "feed": "https://www.facebook.com/",
        "navigation": [
            "https://www.facebook.com/",
            "https://www.facebook.com/notifications",
            "https://www.facebook.com/friends",
        ],
    },
    "telegram": {
        "feed": "https://web.telegram.org/",
        "navigation": [
            "https://web.telegram.org/",
        ],
    },
}


# ---------------------------------------------------------------------------
# Delay simulation
# ---------------------------------------------------------------------------

async def random_delay(min_s: float = 1.0, max_s: float = 3.0) -> float:
    """
    Gaussian-distributed delay with occasional distraction pauses.

    10% chance of a short distraction (5-15s).
    5% chance of a longer pause (15-45s), simulating the user stepped away.
    """
    # Gaussian centered between min and max
    mean = (min_s + max_s) / 2
    std = (max_s - min_s) / 4
    delay = max(min_s, min(max_s, random.gauss(mean, std)))

    # Distraction pauses
    roll = random.random()
    if roll < 0.05:
        extra = random.uniform(15.0, 45.0)
        logger.debug(f"Long distraction pause: {extra:.1f}s")
        delay += extra
    elif roll < 0.15:
        extra = random.uniform(5.0, 15.0)
        logger.debug(f"Short distraction pause: {extra:.1f}s")
        delay += extra

    await asyncio.sleep(delay)
    return delay


# ---------------------------------------------------------------------------
# Mouse movement (Bezier curves)
# ---------------------------------------------------------------------------

def _bezier_point(t: float, p0: tuple, p1: tuple, p2: tuple, p3: tuple) -> tuple:
    """Calculate point on a cubic Bezier curve at parameter t."""
    x = (
        (1 - t) ** 3 * p0[0]
        + 3 * (1 - t) ** 2 * t * p1[0]
        + 3 * (1 - t) * t ** 2 * p2[0]
        + t ** 3 * p3[0]
    )
    y = (
        (1 - t) ** 3 * p0[1]
        + 3 * (1 - t) ** 2 * t * p1[1]
        + 3 * (1 - t) * t ** 2 * p2[1]
        + t ** 3 * p3[1]
    )
    return (x, y)


def _generate_bezier_path(
    start: tuple, end: tuple, steps: int = 20
) -> list[tuple]:
    """Generate a human-like mouse path using cubic Bezier curve."""
    dx = end[0] - start[0]
    dy = end[1] - start[1]

    # Randomized control points to create natural curve
    cp1 = (
        start[0] + dx * random.uniform(0.1, 0.4) + random.uniform(-50, 50),
        start[1] + dy * random.uniform(0.1, 0.4) + random.uniform(-50, 50),
    )
    cp2 = (
        start[0] + dx * random.uniform(0.6, 0.9) + random.uniform(-50, 50),
        start[1] + dy * random.uniform(0.6, 0.9) + random.uniform(-50, 50),
    )

    path = []
    for i in range(steps + 1):
        t = i / steps
        point = _bezier_point(t, start, cp1, cp2, end)
        # Add slight jitter to each point
        jittered = (
            point[0] + random.uniform(-2, 2),
            point[1] + random.uniform(-2, 2),
        )
        path.append(jittered)

    return path


async def mouse_bezier_move(page, target_x: int, target_y: int) -> None:
    """Move mouse to target using a Bezier curve path."""
    # Get current mouse position (approximate from viewport center if unknown)
    start_x = random.randint(300, 800)
    start_y = random.randint(200, 500)

    path = _generate_bezier_path(
        (start_x, start_y),
        (target_x, target_y),
        steps=random.randint(15, 30),
    )

    for x, y in path:
        await page.mouse.move(x, y)
        # Variable speed — slow at start and end, faster in middle
        await asyncio.sleep(random.uniform(0.005, 0.025))

    logger.debug(f"Mouse moved to ({target_x}, {target_y}) via Bezier curve")


async def random_mouse_movement(page) -> None:
    """Perform a random mouse movement across the page."""
    x = random.randint(100, 1200)
    y = random.randint(100, 600)
    await mouse_bezier_move(page, x, y)


# ---------------------------------------------------------------------------
# Typing simulation
# ---------------------------------------------------------------------------

async def human_type(page, selector: str, text: str) -> None:
    """
    Type text with human-like patterns.

    Features:
    - Variable inter-key delays (50-300ms)
    - Longer pauses between words
    - Occasional typo + backspace correction (3% chance per character)
    - Pause every 50-80 chars to simulate thinking
    """
    element = page.locator(selector)
    await element.click()
    await asyncio.sleep(random.uniform(0.3, 0.8))

    chars_since_pause = 0
    next_pause_at = random.randint(50, 80)

    for i, char in enumerate(text):
        # Occasional typo (3% chance, not on spaces or special chars)
        if random.random() < 0.03 and char.isalpha():
            # Type a wrong character
            nearby_keys = _get_nearby_keys(char)
            if nearby_keys:
                wrong_char = random.choice(nearby_keys)
                await element.type(wrong_char, delay=random.uniform(50, 150))
                await asyncio.sleep(random.uniform(0.1, 0.3))
                # Backspace to correct
                await page.keyboard.press("Backspace")
                await asyncio.sleep(random.uniform(0.2, 0.5))

        # Type the correct character
        delay = random.uniform(50, 200)
        # Slower for uppercase (shift key) and special chars
        if char.isupper() or not char.isalnum():
            delay = random.uniform(100, 300)

        await element.type(char, delay=delay)

        # Longer pause between words
        if char == " " and random.random() < 0.3:
            await asyncio.sleep(random.uniform(0.2, 0.6))

        # Pause after punctuation
        if char in ".!?," and random.random() < 0.5:
            await asyncio.sleep(random.uniform(0.3, 1.0))

        # Thinking pause every 50-80 chars
        chars_since_pause += 1
        if chars_since_pause >= next_pause_at:
            await asyncio.sleep(random.uniform(1.5, 4.0))
            chars_since_pause = 0
            next_pause_at = random.randint(50, 80)

    logger.debug(f"Typed {len(text)} characters with human-like delays")


async def human_type_into_element(page, element, text: str) -> None:
    """
    Type text into a specific Playwright element (not by selector).

    Same human-like patterns as human_type but works with element directly.
    """
    await element.click()
    await asyncio.sleep(random.uniform(0.3, 0.8))

    chars_since_pause = 0
    next_pause_at = random.randint(50, 80)

    for i, char in enumerate(text):
        if random.random() < 0.03 and char.isalpha():
            nearby_keys = _get_nearby_keys(char)
            if nearby_keys:
                wrong_char = random.choice(nearby_keys)
                await element.type(wrong_char, delay=random.uniform(50, 150))
                await asyncio.sleep(random.uniform(0.1, 0.3))
                await page.keyboard.press("Backspace")
                await asyncio.sleep(random.uniform(0.2, 0.5))

        delay = random.uniform(50, 200)
        if char.isupper() or not char.isalnum():
            delay = random.uniform(100, 300)

        await element.type(char, delay=delay)

        if char == " " and random.random() < 0.3:
            await asyncio.sleep(random.uniform(0.2, 0.6))

        if char in ".!?," and random.random() < 0.5:
            await asyncio.sleep(random.uniform(0.3, 1.0))

        chars_since_pause += 1
        if chars_since_pause >= next_pause_at:
            await asyncio.sleep(random.uniform(1.5, 4.0))
            chars_since_pause = 0
            next_pause_at = random.randint(50, 80)

    logger.debug(f"Typed {len(text)} characters into element")


def _get_nearby_keys(char: str) -> list[str]:
    """Return keys near the given key on a QWERTY keyboard."""
    keyboard_neighbors = {
        "a": ["s", "q", "z"],
        "b": ["v", "n", "g", "h"],
        "c": ["x", "v", "d", "f"],
        "d": ["s", "f", "e", "r", "c", "x"],
        "e": ["w", "r", "d", "s"],
        "f": ["d", "g", "r", "t", "v", "c"],
        "g": ["f", "h", "t", "y", "b", "v"],
        "h": ["g", "j", "y", "u", "n", "b"],
        "i": ["u", "o", "k", "j"],
        "j": ["h", "k", "u", "i", "m", "n"],
        "k": ["j", "l", "i", "o", "m"],
        "l": ["k", "o", "p"],
        "m": ["n", "j", "k"],
        "n": ["b", "m", "h", "j"],
        "o": ["i", "p", "k", "l"],
        "p": ["o", "l"],
        "q": ["w", "a"],
        "r": ["e", "t", "d", "f"],
        "s": ["a", "d", "w", "e", "x", "z"],
        "t": ["r", "y", "f", "g"],
        "u": ["y", "i", "h", "j"],
        "v": ["c", "b", "f", "g"],
        "w": ["q", "e", "a", "s"],
        "x": ["z", "c", "s", "d"],
        "y": ["t", "u", "g", "h"],
        "z": ["a", "s", "x"],
    }
    return keyboard_neighbors.get(char.lower(), [])


# ---------------------------------------------------------------------------
# Scrolling simulation
# ---------------------------------------------------------------------------

async def human_scroll(page, direction: str = "down", distance: int = 500) -> None:
    """
    Scroll with human-like variable speed and reading pauses.

    Scrolls in small increments with varying speeds, occasionally
    pausing to simulate reading content.
    """
    scrolled = 0
    sign = 1 if direction == "down" else -1

    while scrolled < distance:
        # Variable scroll increment
        increment = random.randint(80, 200)
        increment = min(increment, distance - scrolled)

        await page.evaluate(f"window.scrollBy(0, {sign * increment})")
        scrolled += increment

        # Variable delay between scroll increments
        await asyncio.sleep(random.uniform(0.1, 0.4))

        # Reading pause (20% chance)
        if random.random() < 0.2:
            await asyncio.sleep(random.uniform(1.0, 3.0))

    logger.debug(f"Scrolled {direction} {distance}px")


# ---------------------------------------------------------------------------
# Session behavior simulation
# ---------------------------------------------------------------------------

async def browse_feed(
    page,
    platform: str,
    duration_s: float = 180,
    platform_urls: dict = None,
) -> None:
    """
    Simulate browsing the platform feed for a duration.

    Scrolls through feed, pauses to "read" content, occasionally
    moves mouse to different elements. Used for session warmup.
    """
    urls = (platform_urls or DEFAULT_PLATFORM_URLS).get(platform, {})
    feed_url = urls.get("feed", "https://www.facebook.com/")

    logger.info(f"Session warmup: browsing {platform} feed for ~{duration_s:.0f}s")
    await page.goto(feed_url, wait_until="networkidle")
    await asyncio.sleep(random.uniform(2, 5))
    elapsed = 0

    while elapsed < duration_s:
        # Scroll down
        await human_scroll(page, "down", random.randint(300, 700))

        # Reading pause
        pause = random.uniform(3, 10)
        await asyncio.sleep(pause)
        elapsed += pause + 1

        # Random mouse movement
        await random_mouse_movement(page)

        # Occasionally scroll back up slightly (10% chance)
        if random.random() < 0.1:
            await human_scroll(page, "up", random.randint(100, 300))
            await asyncio.sleep(random.uniform(1, 3))
            elapsed += 2

    logger.info(f"Session warmup complete ({elapsed:.0f}s)")


async def random_navigation(
    page,
    platform: str,
    platform_urls: dict = None,
) -> None:
    """
    Occasionally visit non-target pages to appear natural.

    Simulates a user checking notifications, profile, etc.
    between posting actions.
    """
    urls = (platform_urls or DEFAULT_PLATFORM_URLS).get(platform, {})
    destinations = urls.get("navigation", ["https://www.facebook.com/"])

    if not destinations:
        return

    url = random.choice(destinations)
    logger.debug(f"Random navigation: {url}")
    await page.goto(url, wait_until="networkidle")
    await asyncio.sleep(random.uniform(5, 15))
    await human_scroll(page, "down", random.randint(200, 500))
    await asyncio.sleep(random.uniform(2, 5))
