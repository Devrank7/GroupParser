#!/usr/bin/env python3
"""
LLM-powered content variation engine with n-gram uniqueness validation.

Generates prompts for the AI agent to create unique ad variations
tailored to each group. Validates uniqueness via n-gram analysis
to ensure <30% overlap with any previous variation.

Supports industry-specific pain-point templates for AI integration services.
"""

import hashlib
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Industry detection keywords
# ---------------------------------------------------------------------------

INDUSTRY_KEYWORDS = {
    "dental": ["dental", "dentist", "orthodont", "oral", "teeth", "smile", "hygien"],
    "real_estate": ["real estate", "realtor", "property", "homes", "realty", "broker", "listing", "mortgage"],
    "legal": ["law", "legal", "attorney", "lawyer", "firm", "litigation", "paralegal"],
    "hvac": ["hvac", "heating", "cooling", "plumbing", "air condition", "furnace"],
    "salon": ["salon", "hair", "beauty", "barber", "spa", "nail", "stylist", "esthetic"],
    "restaurant": ["restaurant", "food", "chef", "dining", "catering", "cafe", "bistro"],
    "medical": ["medical", "clinic", "doctor", "physician", "healthcare", "patient", "practice"],
    "fitness": ["fitness", "gym", "personal train", "yoga", "crossfit", "workout", "coach"],
    "automotive": ["auto", "car", "mechanic", "repair shop", "body shop", "detailing"],
    "agency": ["agency", "smma", "marketing agency", "digital agency", "social media manage"],
    "coaching": ["coach", "consulting", "mentor", "business coach", "life coach"],
    "ecommerce": ["ecommerce", "e-commerce", "online store", "shopify", "dropship"],
    "construction": ["construct", "contractor", "roofing", "remodel", "builder", "renovation"],
    "insurance": ["insurance", "insur", "coverage", "policy", "underwrite"],
    "accounting": ["account", "bookkeep", "cpa", "tax", "payroll", "financial"],
}

# Pain-point templates mapped to industries
PAIN_POINT_MAP = {
    "dental": ["missed_calls", "lost_leads", "scale_without_hiring"],
    "real_estate": ["dm_overload", "lost_leads", "competitor_advantage"],
    "legal": ["lost_leads", "missed_calls", "scale_without_hiring"],
    "hvac": ["missed_calls", "lost_leads", "scale_without_hiring"],
    "salon": ["dm_overload", "missed_calls", "scale_without_hiring"],
    "restaurant": ["lost_leads", "dm_overload", "missed_calls"],
    "medical": ["missed_calls", "lost_leads", "scale_without_hiring"],
    "fitness": ["dm_overload", "lost_leads", "competitor_advantage"],
    "automotive": ["missed_calls", "lost_leads", "scale_without_hiring"],
    "agency": ["dm_overload", "scale_without_hiring", "competitor_advantage"],
    "coaching": ["dm_overload", "competitor_advantage", "lost_leads"],
    "ecommerce": ["dm_overload", "lost_leads", "competitor_advantage"],
    "construction": ["missed_calls", "lost_leads", "scale_without_hiring"],
    "insurance": ["lost_leads", "missed_calls", "competitor_advantage"],
    "accounting": ["lost_leads", "scale_without_hiring", "missed_calls"],
}

# Industry-specific examples for each pain point
INDUSTRY_EXAMPLES = {
    "dental": {
        "job_title": "dentist",
        "business_type": "dental practice",
        "typical_lead": "new patient inquiry",
        "example_result": "14 extra appointments in the first month",
        "hiring_cost": "dental receptionist at $3,200/month",
        "dm_example": "Is teeth whitening safe? How much are veneers? Do you take my insurance?",
        "call_volume": "patients call during procedures and lunch breaks",
    },
    "real_estate": {
        "job_title": "agent",
        "business_type": "real estate business",
        "typical_lead": "buyer/seller inquiry",
        "example_result": "23 qualified leads captured in first 3 weeks",
        "hiring_cost": "virtual assistant at $2,500/month",
        "dm_example": "Is this listing still available? What's the price? Can I schedule a viewing?",
        "call_volume": "you're showing houses and can't answer your phone",
    },
    "legal": {
        "job_title": "attorney",
        "business_type": "law firm",
        "typical_lead": "potential client consultation request",
        "example_result": "11 new consultations booked in the first month",
        "hiring_cost": "intake coordinator at $3,500/month",
        "dm_example": "Do you handle custody cases? What are your fees? Can I get a free consultation?",
        "call_volume": "attorneys are in court or client meetings all day",
    },
    "hvac": {
        "job_title": "HVAC owner",
        "business_type": "HVAC company",
        "typical_lead": "service request",
        "example_result": "18 additional service calls per month",
        "hiring_cost": "dispatcher at $3,000/month",
        "dm_example": "My AC isn't cooling, how fast can you come? What do you charge for a tune-up?",
        "call_volume": "your techs are on jobs and the office line rings non-stop",
    },
    "salon": {
        "job_title": "salon owner",
        "business_type": "salon/spa",
        "typical_lead": "booking request",
        "example_result": "22 more bookings per month with zero extra effort",
        "hiring_cost": "front desk person at $2,800/month",
        "dm_example": "What's the price for balayage? Do you have openings Saturday? Do you do extensions?",
        "call_volume": "stylists can't stop mid-cut to answer the phone",
    },
    "restaurant": {
        "job_title": "restaurant owner",
        "business_type": "restaurant",
        "typical_lead": "reservation or catering inquiry",
        "example_result": "35% more catering inquiries converted",
        "hiring_cost": "host/receptionist at $2,600/month",
        "dm_example": "Do you do private events? What's on the menu? Can I book for 20 people?",
        "call_volume": "the kitchen is loud and the phone rings during rush hour",
    },
    "medical": {
        "job_title": "practice owner",
        "business_type": "medical practice",
        "typical_lead": "new patient registration",
        "example_result": "16 new patients per month from after-hours inquiries",
        "hiring_cost": "receptionist at $3,400/month",
        "dm_example": "Are you accepting new patients? Do you take my insurance? What are your hours?",
        "call_volume": "providers are with patients and front desk is slammed",
    },
    "fitness": {
        "job_title": "gym owner",
        "business_type": "fitness business",
        "typical_lead": "membership/training inquiry",
        "example_result": "19 new sign-ups in the first month",
        "hiring_cost": "sales rep at $3,000/month",
        "dm_example": "How much is a membership? Do you have personal trainers? What classes do you offer?",
        "call_volume": "you're training clients and can't check your phone",
    },
    "automotive": {
        "job_title": "shop owner",
        "business_type": "auto repair shop",
        "typical_lead": "repair/service quote request",
        "example_result": "12 extra repair jobs per month",
        "hiring_cost": "service advisor at $3,200/month",
        "dm_example": "How much for brake pads? Can you look at my car today? Do you work on BMWs?",
        "call_volume": "mechanics are under cars and can't pick up the phone",
    },
    "agency": {
        "job_title": "agency owner",
        "business_type": "marketing agency",
        "typical_lead": "client inquiry about services",
        "example_result": "went from 5 to 15 discovery calls per week",
        "hiring_cost": "SDR at $4,000/month",
        "dm_example": "Do you handle Google Ads? What are your rates? Can you manage our social media?",
        "call_volume": "you're busy delivering for existing clients",
    },
    "coaching": {
        "job_title": "coach",
        "business_type": "coaching/consulting practice",
        "typical_lead": "discovery call booking",
        "example_result": "doubled discovery calls from 6 to 12 per week",
        "hiring_cost": "virtual assistant at $2,500/month",
        "dm_example": "What programs do you offer? How much is coaching? Do you have a free session?",
        "call_volume": "you're in sessions all day and can't respond fast enough",
    },
}


def _extract_ngrams(text: str, n: int) -> list[tuple]:
    """Extract character n-grams from text."""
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


def content_hash(text: str) -> str:
    """Generate a short hash of text content for tracking."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def detect_industry(group_name: str, group_description: str) -> str:
    """
    Detect the industry of a group from its name and description.

    Returns the industry key or 'general' if no match.
    """
    text = f"{group_name} {group_description}".lower()

    scores = {}
    for industry, keywords in INDUSTRY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            scores[industry] = score

    if not scores:
        return "general"

    return max(scores, key=scores.get)


def get_best_pain_point(industry: str, used_templates: list[str] = None) -> str:
    """
    Get the best pain-point template for an industry.

    Rotates through templates, avoiding recently used ones.
    """
    templates = PAIN_POINT_MAP.get(industry, ["lost_leads", "dm_overload", "competitor_advantage"])

    if not used_templates:
        return templates[0]

    for template in templates:
        if template not in used_templates[-3:]:
            return template

    return templates[0]


class ContentSpinner:
    """
    Generates LLM prompts for unique ad variations and validates uniqueness.

    Architecture: This class does NOT call the LLM directly. It generates
    prompts that the AI agent (Claude) fills. The agent reads the ad template,
    understands the group context, and generates a unique variation. This class
    then validates uniqueness via n-gram analysis.

    Usage flow:
    1. spinner = ContentSpinner("data/ad.md")
    2. prompt = spinner.generate_variation_prompt(group)
    3. variation = agent.generate(prompt)  # AI agent generates content
    4. is_unique = spinner.validate_uniqueness(variation)
    5. spinner.add_to_history(variation)
    """

    def __init__(
        self,
        ad_template_path: str,
        min_uniqueness_score: float = 0.7,
        max_length_words: int = 150,
    ):
        self.ad_template = self._load_template(ad_template_path)
        self.min_uniqueness_score = min_uniqueness_score
        self.max_length_words = max_length_words
        self.variation_history: list[str] = []
        self.template_usage: list[str] = []  # Track which pain-point templates were used

    @staticmethod
    def _load_template(path: str) -> str:
        """Load ad template from markdown file."""
        content = Path(path).read_text(encoding="utf-8")
        logger.info(f"Loaded ad template from {path} ({len(content)} chars)")
        return content

    def generate_variation_prompt(
        self,
        group_name: str,
        group_description: str,
        platform: str,
        custom_prompt: str = "",
    ) -> str:
        """
        Create an LLM prompt for generating a unique ad variation.

        Detects industry, selects best pain-point template, and injects
        industry-specific examples for maximum relevance.
        """
        industry = detect_industry(group_name, group_description)
        pain_point = get_best_pain_point(industry, self.template_usage)
        self.template_usage.append(pain_point)

        examples = INDUSTRY_EXAMPLES.get(industry, {})
        industry_label = industry.replace("_", " ").title() if industry != "general" else "Business"

        # Build industry context block
        industry_context = ""
        if examples:
            industry_context = f"""
## Industry-specific context (use these details naturally)
- Industry: {industry_label}
- Job title to use: {examples.get('job_title', 'business owner')}
- Business type: {examples.get('business_type', 'business')}
- Typical lead: {examples.get('typical_lead', 'inquiry')}
- Realistic result to mention: {examples.get('example_result', 'significant improvement')}
- Hiring comparison: {examples.get('hiring_cost', 'new hire at $3,000/month')}
- Example DMs they get: {examples.get('dm_example', 'common questions')}
- Why they miss calls: {examples.get('call_volume', 'too busy to answer')}"""

        # Pain point guidance
        pain_point_guidance = {
            "lost_leads": (
                "Focus on LOST LEADS pain point: businesses losing 30-40% of leads "
                "after hours. Lead with a shocking stat about unanswered inquiries. "
                "Show how AI captures them 24/7 and books appointments automatically."
            ),
            "dm_overload": (
                "Focus on DM OVERLOAD pain point: spending 2-3 hours/day answering "
                "repetitive Instagram/WhatsApp DMs. Lead with the frustration of answering "
                "the same questions. Show how AI handles DMs and books appointments instantly."
            ),
            "missed_calls": (
                "Focus on MISSED CALLS pain point: 62% of calls to small businesses go to "
                "voicemail, 80% never call back. Lead with the revenue being lost. Show how "
                "missed-call text-back with AI captures those leads."
            ),
            "scale_without_hiring": (
                "Focus on SCALING WITHOUT HIRING pain point: hiring costs $3-4K/month per person. "
                "Lead with the cost comparison. Show how AI handles 3x more leads without "
                "adding staff, works 24/7, never calls in sick."
            ),
            "competitor_advantage": (
                "Focus on COMPETITOR ADVANTAGE pain point: fastest responder wins. Lead with "
                "the observation that top-growing businesses in this industry all respond in "
                "<60 seconds. Show how AI gives them the same edge."
            ),
        }

        selected_guidance = pain_point_guidance.get(pain_point, pain_point_guidance["lost_leads"])

        platform_guidance = ""
        if platform == "facebook":
            platform_guidance = (
                "This is for a Facebook group post. Write in a conversational, "
                "community-friendly tone. Frame it as a genuine peer sharing their "
                "experience. End with a question to trigger engagement. "
                "Light emojis okay but don't overdo. Never include links. "
                "Make it feel like you're a fellow member of this community, "
                "not someone selling."
            )

        previous_hashes = ""
        if self.variation_history:
            n = min(5, len(self.variation_history))
            samples = self.variation_history[-n:]
            previous_hashes = (
                "\n\nIMPORTANT: The following content has already been posted. "
                "Your variation MUST be significantly different in structure, "
                "wording, and approach:\n"
            )
            for i, prev in enumerate(samples, 1):
                snippet = prev[:150] + "..." if len(prev) > 150 else prev
                previous_hashes += f"\n--- Previous post {i} ---\n{snippet}\n"

        prompt = f"""Generate a unique, pain-point-driven post for a Facebook group.

## Target group
- Name: {group_name}
- Description: {group_description}
- Platform: {platform}
- Detected industry: {industry_label}

## Pain point to target
{selected_guidance}
{industry_context}

## Platform guidance
{platform_guidance}

## Full ad template (for reference — do NOT copy directly)
{self.ad_template}

## Critical requirements
1. Maximum {self.max_length_words} words — KEEP IT SHORT and punchy
2. Lead with the PAIN POINT — make them feel the problem before offering the solution
3. Include ONE specific number/stat (e.g., "38% of inquiries", "62% of calls", "$3,200/month")
4. Include ONE realistic result (e.g., "14 extra appointments first month")
5. Completely REWRITE — do not copy phrases from the template
6. Sound like a genuine community member sharing, NOT an ad
7. Soft CTA only: "happy to share how", "DM me if curious", "anyone else deal with this?"
8. NEVER include: links, pricing, "we offer/we provide", sales jargon, excessive exclamation marks
9. Vary the opening hook, body structure, and CTA from previous posts
10. Adapt all examples and language to the {industry_label} industry specifically
{previous_hashes}
{f"## Additional instructions{chr(10)}{custom_prompt}" if custom_prompt else ""}

Respond with ONLY the post content, no explanations or meta-commentary."""

        return prompt

    def validate_uniqueness(self, new_text: str) -> tuple[bool, float]:
        """
        Validate that new content is sufficiently unique vs all previous posts.

        Returns (is_unique, worst_similarity_score).
        A text is considered unique if max similarity with any previous
        variation is below (1 - min_uniqueness_score).
        """
        if not self.variation_history:
            return True, 0.0

        max_similarity = 0.0
        threshold = 1.0 - self.min_uniqueness_score  # 0.3 for min_uniqueness=0.7

        for prev_text in self.variation_history:
            # Check both 2-gram and 3-gram similarity
            sim_2 = _ngram_similarity(new_text, prev_text, n=2)
            sim_3 = _ngram_similarity(new_text, prev_text, n=3)
            # Use the higher of the two as the similarity score
            sim = max(sim_2, sim_3)
            max_similarity = max(max_similarity, sim)

            if sim > threshold:
                logger.warning(
                    f"Content too similar to a previous post "
                    f"(similarity: {sim:.2f}, threshold: {threshold:.2f})"
                )
                return False, max_similarity

        logger.debug(f"Content uniqueness validated (max similarity: {max_similarity:.2f})")
        return True, max_similarity

    def add_to_history(self, text: str) -> str:
        """
        Add a variation to the history for future uniqueness checks.

        Returns the content hash.
        """
        self.variation_history.append(text)
        h = content_hash(text)
        logger.debug(f"Added variation to history (hash: {h}, total: {len(self.variation_history)})")
        return h

    def get_history_count(self) -> int:
        """Return the number of variations in history."""
        return len(self.variation_history)

    def get_detected_industry(self, group_name: str, group_description: str) -> str:
        """Public method to detect industry for a group."""
        return detect_industry(group_name, group_description)
