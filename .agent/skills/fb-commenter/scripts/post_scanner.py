#!/usr/bin/env python3
"""
Facebook group post scanner for comment targeting.

Scans group feeds for posts matching predefined categories
(lack_of_clients, marketing_questions, ai_automation, chatbot_questions,
business_problems) and returns scored, classified posts ready for commenting.

Uses role="article" DOM pattern (same as liveness_scorer.py) for post
extraction and keyword matching for classification.
"""

import asyncio
import logging
import random
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

SCRIPT_DIR = Path(__file__).parent
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))

from human_simulator import human_scroll, random_mouse_movement, random_delay

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class ScannedPost:
    """A post discovered during group feed scanning."""

    post_id: str
    post_url: str
    author_name: str
    text: str
    comment_count: int
    category: str  # lack_of_clients, marketing_questions, ai_automation, chatbot_questions, business_problems
    relevance_score: float  # 0.0 - 1.0
    element_ref: Optional[str] = None  # CSS selector or locator reference
    group_url: str = ""
    group_name: str = ""
    scanned_at: str = ""


# ---------------------------------------------------------------------------
# Category keywords (English + Russian)
# ---------------------------------------------------------------------------

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "lack_of_clients": [
        # English
        "no clients", "losing clients", "slow month", "no leads",
        "struggling to find clients", "where are the clients",
        "client drought", "no new customers", "need more clients",
        "zero inquiries", "phone not ringing", "empty calendar",
        "bookings are down", "no appointments", "dead season",
        "how to find clients", "where to find customers",
        # Russian
        "нет клиентов", "мало клиентов", "клиентов нет",
        "куда делись клиенты", "нет заказов", "нет заявок",
        "пустой календарь", "нет записей", "нет лидов",
        "откуда брать клиентов", "где искать клиентов",
    ],
    "marketing_questions": [
        # English
        "marketing", "advertis", "how to get clients",
        "best way to promote", "social media strategy",
        "facebook ads", "google ads", "seo", "lead generation",
        "how to market", "marketing tips", "marketing advice",
        "digital marketing", "content marketing", "marketing budget",
        "roi on marketing", "marketing for small business",
        "how to attract customers", "promote my business",
        # Russian
        "маркетинг", "реклама", "продвижение",
        "как привлечь клиентов", "таргет", "как рекламировать",
        "smm", "контент-маркетинг", "лидогенерация",
        "как продвигать", "рекламный бюджет",
    ],
    "ai_automation": [
        # English
        "ai ", "a.i.", "artificial intelligence", "automation",
        "chatbot", "automate", "machine learning", "gpt",
        "ai tools", "ai for business", "ai assistant",
        "automated", "workflow automation", "ai integration",
        "ai agent", "voice ai", "ai receptionist",
        # Russian
        "ии ", "искусственный интеллект", "автоматизация",
        "нейросеть", "нейронка", "чат-бот", "автоматизировать",
        "gpt", "ai ассистент", "голосовой бот",
    ],
    "chatbot_questions": [
        # English
        "chatbot", "chat bot", "chat widget", "live chat",
        "website chat", "messenger bot", "whatsapp bot",
        "chat automation", "conversational ai", "bot for website",
        "customer chat", "chat support", "automated chat",
        "chat plugin", "intercom", "drift", "tidio",
        # Russian
        "чат-бот", "чатбот", "бот для сайта", "онлайн чат",
        "виджет чата", "бот в мессенджер", "бот для whatsapp",
        "автоответчик", "чат на сайте", "бот для бизнеса",
    ],
    "business_problems": [
        # English
        "struggling", "overwhelmed", "burned out", "burnout",
        "can't keep up", "too many hats", "working 80 hours",
        "about to quit", "considering closing", "business is hard",
        "drowning in work", "no work-life balance", "exhausted",
        "can't scale", "stuck", "plateaued", "hitting a wall",
        "how do you manage", "any advice for",
        # Russian
        "устал", "не справляюсь", "выгорание", "выгорел",
        "не хватает времени", "работаю без выходных",
        "хочу закрыть бизнес", "тяжело", "не могу масштабировать",
        "застрял", "бизнес не растёт", "как справляетесь",
    ],
}


# ---------------------------------------------------------------------------
# PostScanner
# ---------------------------------------------------------------------------

class PostScanner:
    """
    Scans Facebook group feeds for posts relevant to commenting.

    Navigates to each group, scrolls through recent posts, extracts post
    content via DOM parsing, classifies posts into categories, and returns
    scored results sorted by relevance.
    """

    def __init__(
        self,
        min_relevance_score: float = 0.3,
        skip_older_than_hours: int = 72,
        categories: list[str] | None = None,
    ):
        self.min_relevance_score = min_relevance_score
        self.skip_older_than_hours = skip_older_than_hours
        self.categories = categories or list(CATEGORY_KEYWORDS.keys())

    async def scan_recent_posts(
        self,
        page,
        group: dict,
        max_posts: int = 20,
    ) -> list[ScannedPost]:
        """
        Scan a group's feed for relevant posts.

        Navigates to the group URL, scrolls to load posts, extracts post
        data from the DOM, classifies each post, and returns those meeting
        the minimum relevance threshold.

        Args:
            page: Playwright page with active Facebook session
            group: Group dict with 'url' and 'name' keys
            max_posts: Maximum number of posts to scan per group

        Returns:
            List of ScannedPost objects sorted by relevance_score descending
        """
        group_url = group.get("url", "")
        group_name = group.get("name", "Unknown Group")

        logger.info(f"Scanning group: {group_name}")
        logger.info(f"  URL: {group_url}")

        try:
            # Navigate to group
            await page.goto(group_url, wait_until="networkidle")
            await asyncio.sleep(random.uniform(3, 6))

            # Check for login redirect
            if "login" in page.url.lower():
                logger.warning(f"Login redirect for {group_name} -- session may be expired")
                return []

            # Try Discussion tab for better post feed
            try:
                discussion_tab = page.locator('a:has-text("Discussion")').first
                if await discussion_tab.is_visible(timeout=3000):
                    await discussion_tab.click()
                    await asyncio.sleep(random.uniform(2, 4))
            except Exception:
                pass

            # Extract posts from DOM
            raw_posts = await self._extract_posts_from_dom(page, max_scroll=5)
            logger.info(f"  Extracted {len(raw_posts)} posts from DOM")

            # Classify and filter
            results = []
            for post_data in raw_posts[:max_posts]:
                text = post_data.get("text", "")
                if not text or len(text.strip()) < 20:
                    continue

                category, relevance = self._classify_post(text)

                if category and relevance >= self.min_relevance_score:
                    post = ScannedPost(
                        post_id=post_data.get("post_id", f"post_{hash(text) % 100000}"),
                        post_url=post_data.get("post_url", ""),
                        author_name=post_data.get("author_name", ""),
                        text=text,
                        comment_count=post_data.get("comment_count", 0),
                        category=category,
                        relevance_score=relevance,
                        element_ref=post_data.get("element_ref"),
                        group_url=group_url,
                        group_name=group_name,
                        scanned_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    )
                    results.append(post)

            # Sort by relevance score descending
            results.sort(key=lambda p: p.relevance_score, reverse=True)

            logger.info(
                f"  Found {len(results)} relevant posts "
                f"(categories: {', '.join(set(p.category for p in results)) or 'none'})"
            )
            return results

        except Exception as e:
            logger.error(f"Error scanning {group_name}: {e}")
            return []

    def _classify_post(self, text: str) -> tuple[str, float]:
        """
        Classify a post into a category based on keyword matching.

        Returns (category, relevance_score) tuple.
        The relevance score is based on the number and weight of keyword
        matches found in the text. Returns ("", 0.0) if no category matches.
        """
        text_lower = text.lower()
        scores: dict[str, float] = {}

        for category in self.categories:
            keywords = CATEGORY_KEYWORDS.get(category, [])
            if not keywords:
                continue

            match_count = 0
            total_weight = 0.0

            for keyword in keywords:
                kw_lower = keyword.lower()
                if kw_lower in text_lower:
                    match_count += 1
                    # Longer keyword matches are more specific, worth more
                    word_count = len(kw_lower.split())
                    total_weight += 0.15 * word_count

            if match_count > 0:
                # Base score from weighted matches, capped at 1.0
                base_score = min(1.0, total_weight)

                # Bonus for multiple matches (indicates strong relevance)
                multi_match_bonus = min(0.2, (match_count - 1) * 0.05)

                # Bonus for longer posts (more context = more relevant)
                length_bonus = min(0.1, len(text) / 2000)

                # Question mark bonus (questions are best for commenting)
                question_bonus = 0.1 if "?" in text else 0.0

                score = min(1.0, base_score + multi_match_bonus + length_bonus + question_bonus)
                scores[category] = score

        if not scores:
            return ("", 0.0)

        best_category = max(scores, key=scores.get)
        return (best_category, scores[best_category])

    async def _extract_posts_from_dom(
        self,
        page,
        max_scroll: int = 5,
    ) -> list[dict]:
        """
        Extract post data from the Facebook group DOM.

        Scrolls through the feed and parses post containers using
        role="article" pattern (consistent with liveness_scorer.py).

        Args:
            page: Playwright page
            max_scroll: Number of scroll iterations to load more posts

        Returns:
            List of raw post dicts with text, author, comment_count, etc.
        """
        posts = []
        seen_texts = set()

        for scroll_i in range(max_scroll):
            # Scroll to load more posts
            await human_scroll(page, "down", random.randint(500, 900))
            await asyncio.sleep(random.uniform(2, 4))

            # Random mouse movement for natural behavior
            await random_mouse_movement(page)

            # Extract posts via JavaScript (runs in browser context)
            raw_data = await page.evaluate("""
                () => {
                    const posts = [];
                    const articles = document.querySelectorAll('[role="article"]');

                    for (const article of articles) {
                        // Extract post text from dir="auto" elements
                        const textEls = article.querySelectorAll('[dir="auto"]');
                        let text = '';
                        for (const el of textEls) {
                            const t = el.textContent.trim();
                            if (t.length > 20 && t.length < 3000) {
                                text = t;
                                break;
                            }
                        }

                        if (!text || text.length < 20) continue;

                        // Extract author name (first link in article header area)
                        let authorName = '';
                        const headerLinks = article.querySelectorAll('a[role="link"] strong, h3 a, h4 a');
                        for (const link of headerLinks) {
                            const name = link.textContent.trim();
                            if (name && name.length > 1 && name.length < 80) {
                                authorName = name;
                                break;
                            }
                        }

                        // Extract post ID from data attributes or links
                        let postId = '';
                        let postUrl = '';
                        const permalink = article.querySelector('a[href*="/posts/"], a[href*="/permalink/"], a[href*="story_fbid"]');
                        if (permalink) {
                            postUrl = permalink.href || '';
                            const match = postUrl.match(/posts\\/(\\d+)|permalink\\/(\\d+)|story_fbid=(\\d+)/);
                            if (match) {
                                postId = match[1] || match[2] || match[3] || '';
                            }
                        }

                        // Try data attributes as fallback for post ID
                        if (!postId) {
                            const dataId = article.getAttribute('data-ft') ||
                                           article.getAttribute('data-story-id') ||
                                           article.id || '';
                            if (dataId) {
                                const idMatch = dataId.match(/(\\d{10,})/);
                                if (idMatch) postId = idMatch[1];
                            }
                        }

                        // Extract comment count
                        let commentCount = 0;
                        const allText = article.textContent;
                        const commentMatch = allText.match(/(\\d+)\\s*comment/i);
                        if (commentMatch) {
                            commentCount = parseInt(commentMatch[1], 10) || 0;
                        }

                        // Generate a stable element reference index
                        const articleIndex = Array.from(
                            document.querySelectorAll('[role="article"]')
                        ).indexOf(article);

                        posts.push({
                            text: text.substring(0, 2000),
                            author_name: authorName,
                            post_id: postId || ('dom_' + articleIndex),
                            post_url: postUrl,
                            comment_count: commentCount,
                            element_ref: '[role="article"]:nth-of-type(' + (articleIndex + 1) + ')',
                        });
                    }
                    return posts;
                }
            """)

            if not raw_data:
                continue

            for post_data in raw_data:
                # Deduplicate by text content
                text_key = post_data.get("text", "")[:100]
                if text_key in seen_texts:
                    continue
                seen_texts.add(text_key)
                posts.append(post_data)

            # Reading pause between scrolls
            if scroll_i < max_scroll - 1:
                await asyncio.sleep(random.uniform(1, 3))

        logger.debug(f"Extracted {len(posts)} unique posts after {max_scroll} scrolls")
        return posts
