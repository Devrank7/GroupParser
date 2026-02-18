#!/usr/bin/env python3
"""
LLM-powered comment generation with n-gram uniqueness validation.

Generates prompts for the AI agent to create unique, value-driven comments
tailored to each post's category and group context. Validates uniqueness
via n-gram analysis to ensure <30% overlap with any previous comment.

Supports 5 comment categories with template examples in English and Russian.
"""

import hashlib
import logging
import re
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Comment templates by category (English + Russian)
# ---------------------------------------------------------------------------

COMMENT_TEMPLATES: dict[str, list[dict[str, str]]] = {
    "lack_of_clients": [
        {
            "ru": (
                "Очень знакомая ситуация. Мы анализировали 50+ бизнес-сайтов "
                "и обнаружили, что 78% посетителей уходят, не оставив контакт. "
                "Главная причина -- нет мгновенного ответа на их вопрос. "
                "Когда добавили автоматический ответ в первые 30 секунд, "
                "конверсия выросла в 3 раза. Могу поделиться деталями, если интересно."
            ),
            "en": (
                "Very familiar situation. We analyzed 50+ business websites "
                "and found that 78% of visitors leave without making contact. "
                "Main reason -- no instant answer to their question. "
                "When we added an automatic response within 30 seconds, "
                "conversion tripled. Happy to share details if that's useful."
            ),
        },
        {
            "ru": (
                "Знакомо. Один знакомый стоматолог терял ~40% заявок потому что "
                "люди писали вечером, а ему отвечали только утром. Настроили "
                "автоответ -- за месяц +14 записей. Мелочь вроде бы, "
                "но эффект заметный. Если актуально, могу рассказать подробнее."
            ),
            "en": (
                "Relatable. A dentist I know was losing ~40% of inquiries "
                "because people messaged in the evening but got replies only "
                "next morning. Set up auto-response -- +14 bookings in a month. "
                "Seems small but the effect was significant. DM me if curious."
            ),
        },
        {
            "ru": (
                "Проблема часто не в количестве трафика, а в скорости ответа. "
                "Статистика показывает: если не ответить за 5 минут, 80% лидов "
                "уходят к конкурентам. Есть простые способы это исправить "
                "без найма лишних людей. Кому интересно -- пишите, расскажу."
            ),
            "en": (
                "The problem is often not traffic volume but response speed. "
                "Stats show if you don't respond within 5 minutes, 80% of leads "
                "go to competitors. There are simple ways to fix this without "
                "hiring extra staff. Anyone interested -- drop me a message."
            ),
        },
    ],
    "marketing_questions": [
        {
            "ru": (
                "Хороший вопрос. Из того, что работает прямо сейчас: главная "
                "проблема не в трафике, а в конверсии. 90% малых бизнесов "
                "вливают деньги в рекламу, но теряют лиды на этапе первого "
                "контакта. Самый быстрый win -- ускорить время ответа до <60 сек. "
                "Могу поделиться как это делается без доп. сотрудников."
            ),
            "en": (
                "Great question. From what's working right now: the main "
                "problem isn't traffic, it's conversion. 90% of small businesses "
                "pour money into ads but lose leads at first contact. "
                "Fastest win -- reduce response time to <60 seconds. "
                "Happy to share how that works without extra hires."
            ),
        },
        {
            "ru": (
                "По опыту, ROI от рекламы сильно зависит от того, как быстро "
                "вы обрабатываете заявки. Видел кейсы, где просто добавив "
                "мгновенный ответ в чат, люди увеличивали конверсию на 35-40%. "
                "Рекламный бюджет тот же, результат в полтора раза лучше."
            ),
            "en": (
                "In my experience, ad ROI heavily depends on how fast you "
                "handle inquiries. I've seen cases where simply adding instant "
                "chat response increased conversion by 35-40%. Same ad budget, "
                "1.5x better results. Anyone else notice this pattern?"
            ),
        },
        {
            "ru": (
                "Интересная тема. Одна вещь которая удивила -- самый дешёвый "
                "способ получить больше клиентов это не больше рекламы, "
                "а лучшая обработка существующих заявок. 62% звонков в малый "
                "бизнес остаются без ответа. Каждый пропущенный -- потерянные "
                "деньги. Если кому актуально, могу рассказать что с этим делать."
            ),
            "en": (
                "Interesting topic. One thing that surprised me -- the cheapest "
                "way to get more clients isn't more ads, it's better handling "
                "of existing inquiries. 62% of calls to small businesses go "
                "unanswered. Each missed call is lost revenue. "
                "DM me if you want to know what works here."
            ),
        },
    ],
    "ai_automation": [
        {
            "ru": (
                "Работаю в этой сфере. Самый быстрый win от AI для малого "
                "бизнеса -- это не ChatGPT для контента, а автоматизация "
                "первого контакта с клиентом. AI-ассистент отвечает за 30 сек, "
                "24/7, на любом языке. Один мой клиент получил +23 заявки "
                "за 3 недели просто потому что перестал терять ночные запросы."
            ),
            "en": (
                "I work in this space. The fastest AI win for small business "
                "isn't ChatGPT for content -- it's automating first customer "
                "contact. AI assistant responds in 30 sec, 24/7, any language. "
                "One client got +23 leads in 3 weeks just by capturing "
                "after-hours inquiries. Happy to share the approach."
            ),
        },
        {
            "ru": (
                "Согласен, AI меняет правила игры. Но важно начинать с "
                "правильной задачи. Лучший ROI дают: 1) автоответ на типовые "
                "вопросы 2) квалификация лидов 3) запись на приём. "
                "Это можно настроить за пару дней и сразу видеть результат. "
                "Кому интересно -- могу рассказать подробнее."
            ),
            "en": (
                "Agree, AI is a game changer. But the key is starting with "
                "the right task. Best ROI comes from: 1) auto-answering FAQs "
                "2) lead qualification 3) appointment booking. "
                "This can be set up in a couple of days with immediate results. "
                "Anyone interested -- feel free to reach out."
            ),
        },
        {
            "ru": (
                "Тут главное не переусложнять. Видел бизнесы которые пытались "
                "внедрить AI везде сразу и ничего не получилось. А вот те кто "
                "начал с одной конкретной задачи (обычно -- ответ на входящие) "
                "получали результат уже в первую неделю. Могу поделиться "
                "примерами если кому полезно."
            ),
            "en": (
                "Key thing is don't overcomplicate it. Seen businesses try to "
                "implement AI everywhere at once and fail. Those who start with "
                "one specific task (usually -- handling incoming inquiries) "
                "see results within the first week. Can share examples "
                "if anyone finds that useful."
            ),
        },
    ],
    "chatbot_questions": [
        {
            "ru": (
                "Классические чатботы с кнопками -- это прошлый век, согласен. "
                "Сейчас есть AI-боты которые реально понимают контекст и ведут "
                "полноценный диалог. Один из клиентов заменил кнопочного бота "
                "на AI -- конверсия из чата выросла с 8% до 23%. "
                "Разница огромная. Если интересуют детали -- пишите."
            ),
            "en": (
                "Classic button-based chatbots are outdated, agreed. "
                "Modern AI bots actually understand context and hold real "
                "conversations. One client switched from a button bot to AI "
                "-- chat conversion jumped from 8% to 23%. Huge difference. "
                "DM me if you want the details."
            ),
        },
        {
            "ru": (
                "Хороший вопрос. Разница между хорошим и плохим чат-ботом -- "
                "это как между автоответчиком и живым менеджером. Новые AI-боты "
                "умеют: отвечать на нестандартные вопросы, записывать на приём, "
                "квалифицировать лиды. И работают 24/7. По цене -- дешевле "
                "одного сотрудника. Могу показать примеры, если актуально."
            ),
            "en": (
                "Good question. Difference between a good and bad chatbot "
                "is like an answering machine vs a live agent. New AI bots "
                "can: answer non-standard questions, book appointments, "
                "qualify leads. And work 24/7. Cost-wise -- cheaper than "
                "one employee. Can show examples if that's relevant."
            ),
        },
        {
            "ru": (
                "Из того что вижу на практике -- обычные чат-боты отвечают "
                "шаблонно и раздражают клиентов. AI-чатботы нового поколения "
                "отвечают как живой человек. Один пример: бот для стоматологии "
                "сам записывает пациентов, отвечает про цены, страховку. "
                "+14 записей в месяц без участия администратора."
            ),
            "en": (
                "From what I see in practice -- regular chatbots give "
                "scripted answers that annoy customers. New generation AI "
                "chatbots respond like a real person. Example: a dental bot "
                "that books patients, answers about prices, insurance. "
                "+14 bookings per month with zero receptionist involvement."
            ),
        },
    ],
    "business_problems": [
        {
            "ru": (
                "[Имя], знакомо. Один из неочевидных способов решить это -- "
                "автоматизировать первый контакт с клиентом. Это высвобождает "
                "2-3 часа в день и убирает стресс от того что что-то "
                "пропустил. Один знакомый владелец салона так вернул себе "
                "выходные. Могу рассказать подробнее если интересно."
            ),
            "en": (
                "[Name], relatable. One non-obvious solution -- automate "
                "first customer contact. This frees up 2-3 hours daily and "
                "removes the stress of missing inquiries. A salon owner I "
                "know got their weekends back this way. "
                "Happy to share more if that's useful."
            ),
        },
        {
            "ru": (
                "Выгорание в бизнесе часто от того, что делаешь кучу "
                "повторяющихся задач руками. Ответы на одни и те же вопросы, "
                "запись клиентов, напоминания. Если автоматизировать хотя бы "
                "это -- сразу становится легче дышать. Видел случаи где люди "
                "освобождали 15-20 часов в неделю. Пишите если хотите узнать как."
            ),
            "en": (
                "Business burnout often comes from doing repetitive tasks "
                "manually. Answering the same questions, booking clients, "
                "sending reminders. Automating just this makes a huge "
                "difference. I've seen people free up 15-20 hours per week. "
                "Reach out if you want to know how."
            ),
        },
        {
            "ru": (
                "Понимаю. Когда ты один за всех -- маркетинг, продажи, "
                "обслуживание -- выгорание неизбежно. Но нанимать дорого "
                "(от 3000$/мес за сотрудника). Альтернатива -- автоматизация "
                "рутины. Это не решит всё, но снимет 30-40% нагрузки. "
                "Кому интересно -- могу рассказать с чего начать."
            ),
            "en": (
                "I hear you. When you're doing marketing, sales, and service "
                "all alone -- burnout is inevitable. But hiring is expensive "
                "($3,000+/month per person). Alternative -- automate the "
                "routine. Won't solve everything but takes 30-40% off your "
                "plate. Anyone interested -- can share where to start."
            ),
        },
    ],
}


# ---------------------------------------------------------------------------
# N-gram uniqueness validation (same pattern as content_spinner.py)
# ---------------------------------------------------------------------------

def _extract_ngrams(text: str, n: int) -> list[tuple]:
    """Extract word n-grams from text."""
    words = re.findall(r"\w+", text.lower())
    if len(words) < n:
        return []
    return [tuple(words[i : i + n]) for i in range(len(words) - n + 1)]


def _ngram_similarity(text_a: str, text_b: str, n: int = 3) -> float:
    """
    Calculate n-gram similarity between two texts.

    Returns a float between 0.0 (completely different) and 1.0 (identical).
    Uses Jaccard similarity on n-gram sets.
    """
    ngrams_a = set(_extract_ngrams(text_a, n))
    ngrams_b = set(_extract_ngrams(text_b, n))

    if not ngrams_a or not ngrams_b:
        return 0.0

    intersection = ngrams_a & ngrams_b
    union = ngrams_a | ngrams_b

    return len(intersection) / len(union)


def comment_hash(text: str) -> str:
    """Generate a short hash of comment content for tracking."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# CommentGenerator
# ---------------------------------------------------------------------------

class CommentGenerator:
    """
    Generates LLM prompts for unique comment variations and validates uniqueness.

    Architecture: This class does NOT call the LLM directly. It generates
    prompts that the AI agent (Claude) fills. The agent reads the post context,
    understands the category, and generates a unique comment. This class
    then validates uniqueness via n-gram analysis.

    Usage flow:
    1. generator = CommentGenerator()
    2. prompt = generator.generate_comment_prompt(post_text, category, group_name, industry)
    3. comment = agent.generate(prompt)  # AI agent generates content
    4. is_unique, similarity = generator.validate_uniqueness(comment)
    5. generator.add_to_history(comment)
    """

    def __init__(
        self,
        min_uniqueness_score: float = 0.7,
        max_length_words: int = 80,
        templates_path: Optional[str] = None,
    ):
        self.min_uniqueness_score = min_uniqueness_score
        self.max_length_words = max_length_words
        self.comment_history: list[str] = []
        self.template_usage: list[str] = []  # Track which templates were used

        # Load custom templates if provided (future extension)
        if templates_path and Path(templates_path).exists():
            logger.info(f"Custom templates available at {templates_path}")

    def generate_comment_prompt(
        self,
        post_text: str,
        post_category: str,
        group_name: str,
        group_industry: str = "general",
    ) -> str:
        """
        Create an LLM prompt for generating a unique, valuable comment.

        Args:
            post_text: The original post text to comment on
            post_category: Classified category of the post
            group_name: Name of the Facebook group
            group_industry: Detected industry of the group

        Returns:
            Prompt string for the AI agent to generate a comment
        """
        # Get template examples for this category
        templates = COMMENT_TEMPLATES.get(post_category, COMMENT_TEMPLATES["business_problems"])
        template_examples = ""
        for i, tpl in enumerate(templates, 1):
            template_examples += f"\n--- Example {i} (EN) ---\n{tpl['en']}\n"
            template_examples += f"--- Example {i} (RU) ---\n{tpl['ru']}\n"

        # Detect post language
        russian_chars = sum(1 for c in post_text if "\u0400" <= c <= "\u04ff")
        total_alpha = sum(1 for c in post_text if c.isalpha())
        is_russian = russian_chars > total_alpha * 0.3 if total_alpha > 0 else False
        language = "Russian" if is_russian else "English"

        industry_label = group_industry.replace("_", " ").title() if group_industry != "general" else "Business"

        # Previous comments context to avoid repetition
        previous_context = ""
        if self.comment_history:
            n = min(5, len(self.comment_history))
            samples = self.comment_history[-n:]
            previous_context = (
                "\n\nIMPORTANT: The following comments have already been posted. "
                "Your comment MUST be significantly different in structure, "
                "wording, opening, and approach:\n"
            )
            for i, prev in enumerate(samples, 1):
                snippet = prev[:120] + "..." if len(prev) > 120 else prev
                previous_context += f"\n--- Previous comment {i} ---\n{snippet}\n"

        prompt = f"""Generate a unique, valuable comment for a Facebook group post.

## Context
- Group: {group_name}
- Group industry: {industry_label}
- Post category: {post_category}
- Comment language: {language}

## Original post to comment on
{post_text[:1500]}

## Template examples for this category (for reference -- do NOT copy directly)
{template_examples}

## Critical requirements
1. Maximum {self.max_length_words} words -- KEEP IT CONCISE
2. Include ONE concrete stat, number, or real-world example
3. Soft CTA only: "happy to share how", "DM me if curious", "anyone else deal with this?"
4. NEVER include: links, URLs, pricing, "we sell/we offer/our service/our company"
5. Sound like a genuine peer sharing experience, NOT selling
6. Directly address the post's specific problem or question
7. Start with empathy or agreement, then add value, then soft CTA
8. Use {language} language
9. If the post mentions a name, personalize the response
10. Completely REWRITE -- do not copy phrases from the templates
11. Vary the opening hook, body structure, and CTA from previous comments
{previous_context}

Respond with ONLY the comment text, no explanations or meta-commentary."""

        return prompt

    def validate_uniqueness(self, new_comment: str) -> tuple[bool, float]:
        """
        Validate that a new comment is sufficiently unique vs all previous comments.

        Returns (is_unique, worst_similarity_score).
        A comment is considered unique if max similarity with any previous
        comment is below (1 - min_uniqueness_score).
        """
        if not self.comment_history:
            return True, 0.0

        max_similarity = 0.0
        threshold = 1.0 - self.min_uniqueness_score  # 0.3 for min_uniqueness=0.7

        for prev_comment in self.comment_history:
            # Check both 2-gram and 3-gram similarity
            sim_2 = _ngram_similarity(new_comment, prev_comment, n=2)
            sim_3 = _ngram_similarity(new_comment, prev_comment, n=3)
            # Use the higher of the two as the similarity score
            sim = max(sim_2, sim_3)
            max_similarity = max(max_similarity, sim)

            if sim > threshold:
                logger.warning(
                    f"Comment too similar to a previous one "
                    f"(similarity: {sim:.2f}, threshold: {threshold:.2f})"
                )
                return False, max_similarity

        logger.debug(f"Comment uniqueness validated (max similarity: {max_similarity:.2f})")
        return True, max_similarity

    def add_to_history(self, comment: str) -> str:
        """
        Add a comment to the history for future uniqueness checks.

        Returns the comment hash.
        """
        self.comment_history.append(comment)
        h = comment_hash(comment)
        logger.debug(
            f"Added comment to history (hash: {h}, total: {len(self.comment_history)})"
        )
        return h

    def get_history_count(self) -> int:
        """Return the number of comments in history."""
        return len(self.comment_history)

    def get_template_for_category(self, category: str, language: str = "en") -> str:
        """
        Get a random template example for a category.

        Useful for dry-run mode when no LLM is available.
        """
        templates = COMMENT_TEMPLATES.get(category, COMMENT_TEMPLATES["business_problems"])
        template = templates[len(self.template_usage) % len(templates)]
        self.template_usage.append(category)
        return template.get(language, template.get("en", ""))
