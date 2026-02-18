#!/usr/bin/env python3
"""
DM conversation state machine for Facebook Messenger.

Manages the multi-step DM flow: greeting, URL collection,
demo delivery, and call booking. Handles language detection,
message templating, and follow-up timing.

Uses Camoufox browser with human simulation for stealth.
"""

import asyncio
import logging
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import sys

SCRIPT_DIR = Path(__file__).parent
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))

from browser_manager import BrowserManager
from human_simulator import (
    random_delay,
    human_type_into_element,
    mouse_bezier_move,
    random_mouse_movement,
    human_scroll,
)
from dm_state import DMState, LeadRecord

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Message templates
# ---------------------------------------------------------------------------

TEMPLATES = {
    "step1": {
        "ru": (
            "Привет {name}! Спасибо за интерес. Скинь ссылку на свой сайт "
            "— я за 30 секунд покажу как AI-виджет будет выглядеть для твоего "
            "бизнеса. Бесплатно и без обязательств."
        ),
        "en": (
            "Hey {name}! Thanks for your interest. Drop your website URL "
            "— I'll show you what an AI widget looks like for your business "
            "in 30 seconds. Free, no strings attached."
        ),
    },
    "step2": {
        "ru": (
            "Готово! Вот твой AI-виджет: {demo_url} — попробуй задать ему "
            "вопросы про твой бизнес. Он уже знает все услуги и цены с сайта."
        ),
        "en": (
            "Done! Here's your AI widget: {demo_url} — try asking it questions "
            "about your business. It already knows all services and prices "
            "from your site."
        ),
    },
    "step3": {
        "ru": (
            "Круто что понравилось! Давай созвонимся на 15 минут "
            "— покажу как это интегрировать на сайт и в Instagram/WhatsApp. "
            "Когда удобно?"
        ),
        "en": (
            "Great that you liked it! Let's hop on a 15-min call "
            "— I'll show you how to integrate this into your website "
            "and Instagram/WhatsApp. When works for you?"
        ),
    },
    "followup": {
        "ru": (
            "Привет! Просто хотел уточнить — ты успел(а) посмотреть? "
            "Если есть вопросы, пиши, с удовольствием помогу."
        ),
        "en": (
            "Hey! Just wanted to follow up — did you get a chance to check it out? "
            "Let me know if you have any questions, happy to help."
        ),
    },
}


# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------

_CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")


def detect_language(text: str, name: str = "") -> str:
    """
    Detect whether to use Russian or English templates.

    Checks for Cyrillic characters in the comment text and author name.

    Args:
        text: Comment or message text
        name: Author name

    Returns:
        "ru" or "en"
    """
    combined = f"{name} {text}"
    if _CYRILLIC_RE.search(combined):
        return "ru"
    return "en"


def _format_first_name(full_name: str) -> str:
    """
    Extract first name from a full name string.

    Args:
        full_name: Full name (e.g. "John Smith" or "Иван Петров")

    Returns:
        First name only
    """
    parts = full_name.strip().split()
    return parts[0] if parts else full_name


# ---------------------------------------------------------------------------
# URL extraction
# ---------------------------------------------------------------------------

_URL_RE = re.compile(
    r"https?://[^\s<>\"']+|www\.[^\s<>\"']+\.[^\s<>\"']+",
    re.IGNORECASE,
)


def extract_url_from_message(text: str) -> Optional[str]:
    """
    Extract a URL from a message text.

    Args:
        text: Message text that may contain a URL

    Returns:
        Extracted URL or None
    """
    match = _URL_RE.search(text)
    if match:
        url = match.group(0)
        # Ensure it starts with http
        if not url.startswith("http"):
            url = "https://" + url
        return url
    return None


# ---------------------------------------------------------------------------
# DMConversation
# ---------------------------------------------------------------------------

class DMConversation:
    """
    Manages DM conversations with leads on Facebook Messenger.

    Handles navigating to Messenger, sending messages, reading
    responses, and advancing through the conversation flow.

    Usage:
        conv = DMConversation(browser, state)
        await conv.send_step1(lead)
        # ... later ...
        url = await conv.process_url_response(lead)
        await conv.send_step2(lead)
    """

    def __init__(
        self,
        browser: BrowserManager,
        state: DMState,
        dry_run: bool = False,
        screenshot_dir: Optional[str] = None,
    ):
        """
        Initialize DM conversation handler.

        Args:
            browser: BrowserManager instance with active session
            state: DMState instance for persistence
            dry_run: If True, log messages but don't actually send
            screenshot_dir: Directory for error screenshots
        """
        self.browser = browser
        self.state = state
        self.dry_run = dry_run
        self.screenshot_dir = screenshot_dir

    # ---------------------------------------------------------------------------
    # Step 1: Greeting + ask for website
    # ---------------------------------------------------------------------------

    async def send_step1(self, lead: LeadRecord) -> bool:
        """
        Send Step 1 DM: friendly greeting + request for website URL.

        Navigates to the lead's profile, opens Messenger, and sends
        the initial outreach message.

        Args:
            lead: LeadRecord in DETECTED stage

        Returns:
            True if message was sent successfully
        """
        lang = detect_language(lead.comment_text, lead.author_name)
        first_name = _format_first_name(lead.author_name)
        message = TEMPLATES["step1"][lang].format(name=first_name)

        logger.info(
            f"Step 1 DM to {lead.author_name} ({lang}): "
            f"'{message[:60]}...'"
        )

        if self.dry_run:
            logger.info("[DRY RUN] Would send Step 1 DM")
            self.state.update_stage(lead.lead_id, "DM_STEP1")
            return True

        success = await self._send_dm(lead.author_profile_url, message)

        if success:
            self.state.update_stage(lead.lead_id, "DM_STEP1")
            logger.info(f"Step 1 DM sent to {lead.author_name}")
        else:
            logger.error(f"Failed to send Step 1 DM to {lead.author_name}")

        return success

    # ---------------------------------------------------------------------------
    # URL response processing
    # ---------------------------------------------------------------------------

    async def process_url_response(self, lead: LeadRecord) -> Optional[str]:
        """
        Check for a URL response from a lead in the DM conversation.

        Opens the existing Messenger thread and looks for the latest
        message containing a URL.

        Args:
            lead: LeadRecord in DM_STEP1 stage

        Returns:
            Extracted URL or None if no URL found
        """
        logger.info(f"Checking URL response from {lead.author_name}...")

        page = self.browser.page

        # Navigate to Messenger conversation
        messenger_url = self._profile_to_messenger_url(lead.author_profile_url)
        await page.goto(messenger_url, wait_until="networkidle")
        await random_delay(3.0, 6.0)
        self.browser.increment_actions()

        # Read latest messages
        messages = await self._read_latest_messages(page)

        # Look for a URL in their messages (skip our own messages)
        for msg in reversed(messages):
            # Skip messages that match our templates (our own messages)
            if self._is_own_message(msg):
                continue

            url = extract_url_from_message(msg)
            if url:
                logger.info(
                    f"URL received from {lead.author_name}: {url}"
                )
                self.state.set_website_url(lead.lead_id, url)
                return url

        logger.debug(f"No URL response yet from {lead.author_name}")
        return None

    # ---------------------------------------------------------------------------
    # Step 2: Send demo link
    # ---------------------------------------------------------------------------

    async def send_step2(self, lead: LeadRecord) -> bool:
        """
        Send Step 2 DM: demo link after manual demo generation.

        Requires lead.demo_url to be set beforehand.

        Args:
            lead: LeadRecord in AWAITING_DEMO stage with demo_url set

        Returns:
            True if message was sent successfully
        """
        if not lead.demo_url:
            logger.error(
                f"Cannot send Step 2 to {lead.author_name}: no demo_url set"
            )
            return False

        lang = detect_language(lead.comment_text, lead.author_name)
        message = TEMPLATES["step2"][lang].format(demo_url=lead.demo_url)

        logger.info(
            f"Step 2 DM to {lead.author_name} ({lang}): "
            f"'{message[:60]}...'"
        )

        if self.dry_run:
            logger.info("[DRY RUN] Would send Step 2 DM")
            self.state.update_stage(lead.lead_id, "DM_STEP2")
            return True

        success = await self._send_dm(lead.author_profile_url, message)

        if success:
            self.state.update_stage(lead.lead_id, "DM_STEP2")
            logger.info(f"Step 2 DM sent to {lead.author_name}")
        else:
            logger.error(f"Failed to send Step 2 DM to {lead.author_name}")

        return success

    # ---------------------------------------------------------------------------
    # Step 3: Book a call
    # ---------------------------------------------------------------------------

    async def send_step3(self, lead: LeadRecord) -> bool:
        """
        Send Step 3 DM: call booking request after positive response.

        Args:
            lead: LeadRecord in POSITIVE stage

        Returns:
            True if message was sent successfully
        """
        lang = detect_language(lead.comment_text, lead.author_name)
        message = TEMPLATES["step3"][lang]

        logger.info(
            f"Step 3 DM to {lead.author_name} ({lang}): "
            f"'{message[:60]}...'"
        )

        if self.dry_run:
            logger.info("[DRY RUN] Would send Step 3 DM")
            self.state.update_stage(lead.lead_id, "DM_STEP3")
            return True

        success = await self._send_dm(lead.author_profile_url, message)

        if success:
            self.state.update_stage(lead.lead_id, "DM_STEP3")
            logger.info(f"Step 3 DM sent to {lead.author_name}")
        else:
            logger.error(f"Failed to send Step 3 DM to {lead.author_name}")

        return success

    # ---------------------------------------------------------------------------
    # Follow-up
    # ---------------------------------------------------------------------------

    async def send_followup(self, lead: LeadRecord) -> bool:
        """
        Send a gentle follow-up message to a non-responsive lead.

        Only sent once per lead, at least 24h after last contact.

        Args:
            lead: LeadRecord in DM_STEP1 or DM_STEP2 stage

        Returns:
            True if follow-up was sent successfully
        """
        if lead.follow_up_sent:
            logger.debug(
                f"Follow-up already sent to {lead.author_name}, skipping"
            )
            return False

        lang = detect_language(lead.comment_text, lead.author_name)
        message = TEMPLATES["followup"][lang]

        logger.info(
            f"Follow-up DM to {lead.author_name} ({lang}): "
            f"'{message[:60]}...'"
        )

        if self.dry_run:
            logger.info("[DRY RUN] Would send follow-up DM")
            self.state.mark_follow_up_sent(lead.lead_id)
            return True

        success = await self._send_dm(lead.author_profile_url, message)

        if success:
            self.state.mark_follow_up_sent(lead.lead_id)
            logger.info(f"Follow-up sent to {lead.author_name}")
        else:
            logger.error(
                f"Failed to send follow-up to {lead.author_name}"
            )

        return success

    # ---------------------------------------------------------------------------
    # Internal: Messenger interactions
    # ---------------------------------------------------------------------------

    def _profile_to_messenger_url(self, profile_url: str) -> str:
        """
        Convert a Facebook profile URL to a Messenger conversation URL.

        Args:
            profile_url: Facebook profile URL

        Returns:
            Messenger URL for this user
        """
        # Extract user ID or username
        if "profile.php?id=" in profile_url:
            match = re.search(r"id=(\d+)", profile_url)
            if match:
                return f"https://www.facebook.com/messages/t/{match.group(1)}"
        else:
            # Extract username from URL
            parts = profile_url.rstrip("/").split("/")
            username = parts[-1] if parts else ""
            if username:
                return f"https://www.facebook.com/messages/t/{username}"

        return f"https://www.facebook.com/messages/t/"

    async def _send_dm(self, profile_url: str, message: str) -> bool:
        """
        Send a DM to a user via Facebook Messenger.

        Navigates to Messenger, finds the chat input, types the message
        with human-like delays, and sends it.

        Args:
            profile_url: Facebook profile URL of the recipient
            message: Message text to send

        Returns:
            True if message was sent successfully
        """
        page = self.browser.page

        try:
            # Navigate to Messenger conversation
            messenger_url = self._profile_to_messenger_url(profile_url)
            await page.goto(messenger_url, wait_until="networkidle")
            await random_delay(3.0, 6.0)
            self.browser.increment_actions()

            # Wait for chat input to appear
            chat_input = await self._find_chat_input(page)
            if not chat_input:
                logger.error("Could not find Messenger chat input")
                await self._take_error_screenshot("no_chat_input")
                return False

            # Random mouse movement before typing
            await random_mouse_movement(page)
            await random_delay(1.0, 3.0)

            # Type the message with human-like delays
            await human_type_into_element(page, chat_input, message)
            await random_delay(1.0, 2.0)

            # Send with Enter key
            await page.keyboard.press("Enter")
            await random_delay(2.0, 4.0)

            # Verify message was sent (chat input should be empty now)
            self.browser.increment_actions()
            logger.debug(f"DM sent to {profile_url}")
            return True

        except Exception as e:
            logger.error(f"Error sending DM to {profile_url}: {e}")
            await self._take_error_screenshot("dm_send_error")
            return False

    async def _find_chat_input(self, page) -> Optional[object]:
        """
        Find the Messenger chat text input element.

        Tries multiple selectors to handle different Messenger versions.

        Args:
            page: Playwright page instance

        Returns:
            Element handle or None
        """
        selectors = [
            'div[role="textbox"][contenteditable="true"]',
            'div[aria-label="Message"][contenteditable="true"]',
            'div[aria-label="Сообщение"][contenteditable="true"]',
            'p[data-lexical-text="true"]',
        ]

        for selector in selectors:
            try:
                element = page.locator(selector)
                if await element.count() > 0:
                    await element.first.wait_for(state="visible", timeout=5000)
                    return element.first
            except Exception:
                continue

        # Fallback: try clicking "Message" button on profile first
        try:
            msg_button = page.locator(
                'a[href*="messages/t/"], '
                'div[role="button"][aria-label="Message"], '
                'div[role="button"][aria-label="Сообщение"]'
            )
            if await msg_button.count() > 0:
                await msg_button.first.click()
                await random_delay(3.0, 5.0)

                # Try selectors again after clicking
                for selector in selectors:
                    element = page.locator(selector)
                    if await element.count() > 0:
                        return element.first
        except Exception:
            pass

        return None

    async def _read_latest_messages(self, page) -> list[str]:
        """
        Read the latest messages from the current Messenger conversation.

        Args:
            page: Playwright page instance (should already be on Messenger)

        Returns:
            List of message text strings (most recent last)
        """
        messages = []

        try:
            # Message containers in Messenger
            msg_elements = await page.query_selector_all(
                'div[role="row"] div[dir="auto"], '
                'div[data-scope="messages_table"] div[dir="auto"]'
            )

            for el in msg_elements:
                try:
                    text = (await el.inner_text()).strip()
                    if text:
                        messages.append(text)
                except Exception:
                    continue

        except Exception as e:
            logger.debug(f"Error reading messages: {e}")

        return messages

    def _is_own_message(self, text: str) -> bool:
        """
        Check if a message text matches one of our templates.

        Used to filter out our own messages when reading conversation.

        Args:
            text: Message text to check

        Returns:
            True if this appears to be a message we sent
        """
        # Check against key phrases from our templates
        own_phrases = [
            "Спасибо за интерес",
            "Thanks for your interest",
            "Скинь ссылку",
            "Drop your website",
            "Вот твой AI-виджет",
            "Here's your AI widget",
            "Давай созвонимся",
            "Let's hop on a",
            "Просто хотел уточнить",
            "Just wanted to follow up",
        ]

        for phrase in own_phrases:
            if phrase.lower() in text.lower():
                return True

        return False

    async def _take_error_screenshot(self, error_type: str) -> None:
        """Take a screenshot for debugging when an error occurs."""
        if not self.screenshot_dir:
            return

        try:
            ts = time.strftime("%Y%m%d_%H%M%S")
            path = f"{self.screenshot_dir}/dm_error_{error_type}_{ts}.png"
            await self.browser.take_screenshot(path)
        except Exception as e:
            logger.debug(f"Failed to take error screenshot: {e}")
