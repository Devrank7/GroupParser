#!/usr/bin/env python3
"""
Post type templates for content calendar.

Each post type has a description, LLM prompt template, max word count,
and example content direction derived from the marketing strategy.

Templates are keyed by PostType enum values and used by CalendarEngine
to generate ready-to-use LLM prompts for each scheduled post.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Templates dict — keys match PostType enum values from calendar_engine.py
# ---------------------------------------------------------------------------
TEMPLATES: dict[str, dict] = {
    "provocative_question": {
        "description": "Engagement-driving questions that spark discussion in the group",
        "max_words": 100,
        "prompt_template": (
            "Generate a provocative question post for a Facebook group.\n"
            "\n"
            "## Target group\n"
            "- Name: {group_name}\n"
            "- Description: {group_description}\n"
            "- Industry: {industry}\n"
            "\n"
            "## Post format\n"
            "A question that makes business owners think about a problem they have.\n"
            "Structure:\n"
            "1. Opening question (1-2 sentences) — make them stop scrolling\n"
            "2. Brief context with a specific stat (2-3 sentences)\n"
            "3. Follow-up question asking for their experience\n"
            "\n"
            "## Example (DO NOT COPY — use as inspiration only)\n"
            '"Question for business owners:\n'
            "Who has calculated how many inquiries you lose after 6 PM and on weekends?\n"
            "We analyzed 50 business websites — on average that's 35-40% of lost inquiries.\n"
            'How do you handle this?"\n'
            "\n"
            "## Rules\n"
            "1. Max {max_words} words\n"
            "2. Ask a genuine question — not rhetorical\n"
            "3. Include ONE specific stat/number\n"
            '4. NO links, NO "we offer", NO sales language\n'
            "5. End with a question that invites comments\n"
            "6. Sound like a curious peer, not a marketer\n"
            "\n"
            "Respond with ONLY the post content."
        ),
    },
    "mini_case": {
        "description": "Mini case study with shock factor — '30 seconds to a working AI widget'",
        "max_words": 150,
        "prompt_template": (
            "Generate a mini case study post for a Facebook group.\n"
            "\n"
            "## Target group\n"
            "- Name: {group_name}\n"
            "- Description: {group_description}\n"
            "- Industry: {industry}\n"
            "\n"
            "## Post format\n"
            "A short story about a real-seeming experiment/result.\n"
            "Structure:\n"
            '1. Hook — "Interesting experiment I want to share"\n'
            '2. What was done — specific, concrete (e.g., "generated an AI assistant in 30 seconds")\n'
            "3. Results — 3-4 bullet points with specific outcomes\n"
            "4. Reaction quote — the business owner's surprise\n"
            '5. CTA — "Write \'want\' in comments if you want to see this for your business"\n'
            "\n"
            "## Example direction (DO NOT COPY)\n"
            "Story about generating an AI widget for a dental clinic in 30 seconds.\n"
            "The widget knew all services, prices, could book appointments, worked 24/7.\n"
            'Owner\'s reaction: "I thought this would take a month and cost $10,000"\n'
            'CTA: "Who has a business site — write \'want\' in comments"\n'
            "\n"
            "## Rules\n"
            "1. Max {max_words} words\n"
            "2. Include specific numbers and results\n"
            '3. The "30 seconds" speed is the WOW factor — emphasize it\n'
            "4. Soft CTA: \"write 'want'\" or \"write your URL\"\n"
            '5. NO links, NO pricing, NO "we sell"\n'
            "6. Sound like sharing an experiment, not advertising\n"
            "\n"
            "Respond with ONLY the post content."
        ),
    },
    "video_post": {
        "description": "Text accompanying a screen recording video showing AI widget generation",
        "max_words": 80,
        "prompt_template": (
            "Generate text to accompany a screen recording video in a Facebook group.\n"
            "\n"
            "## Target group\n"
            "- Name: {group_name}\n"
            "- Description: {group_description}\n"
            "- Industry: {industry}\n"
            "\n"
            "## Context\n"
            "The video shows: AI chatbot widget being generated for a {industry} business in 30 seconds.\n"
            "The video demonstrates: entering a website URL, generating the widget, asking it questions, getting accurate answers.\n"
            "\n"
            "## Post format\n"
            "Short, punchy text that makes people watch the video.\n"
            "Structure:\n"
            '1. Hook (1 sentence) — "30 seconds. That\'s how long it takes..."\n'
            "2. What the video shows (2-3 sentences)\n"
            '3. CTA — "Write your website URL in comments, I\'ll generate one for free"\n'
            "\n"
            "## Rules\n"
            "1. Max {max_words} words — keep it SHORT\n"
            "2. Build curiosity about the video\n"
            "3. The CTA should generate leads (people posting their URLs = warm leads)\n"
            "4. NO links in the text\n"
            "5. Mention that it's FREE and takes 30 seconds\n"
            "\n"
            "Respond with ONLY the post text (not the video)."
        ),
    },
    "statistics": {
        "description": "Industry facts and statistics with engagement CTA",
        "max_words": 120,
        "prompt_template": (
            "Generate a statistics/facts post for a Facebook group.\n"
            "\n"
            "## Target group\n"
            "- Name: {group_name}\n"
            "- Description: {group_description}\n"
            "- Industry: {industry}\n"
            "\n"
            "## Post format\n"
            "A list of 4-5 surprising facts about customer service / response times / lead conversion.\n"
            "Structure:\n"
            '1. Title: "X facts every {industry} business owner should know in 2026"\n'
            "2. Numbered list of facts with specific stats\n"
            "3. Source attribution (Harvard Business Review, HubSpot, Drift — use real sources)\n"
            "4. Engagement CTA: \"Which fact surprised you most? Write the number below\"\n"
            "\n"
            "## Stats to reference (use 3-4 of these, adapt to industry)\n"
            "- 78% of clients expect a response within 5 minutes\n"
            "- Average business responds in 4 hours 23 minutes\n"
            "- 67% prefer chat over phone calls\n"
            "- Businesses with instant response convert 391% more\n"
            "- 53% abandon if no quick answer\n"
            "- 62% of calls go to voicemail\n"
            "- 80% who reach voicemail never call back\n"
            "- 38% of inquiries come after business hours\n"
            "\n"
            "## Rules\n"
            "1. Max {max_words} words\n"
            "2. Use REAL-sounding statistics (cite sources)\n"
            "3. Make facts industry-specific where possible\n"
            "4. The CTA should drive comments (asking to pick a number works well)\n"
            '5. NO links, NO "we offer"\n'
            "6. Factual, educational tone\n"
            "\n"
            "Respond with ONLY the post content."
        ),
    },
    "poll": {
        "description": "Quick audience poll for engagement",
        "max_words": 60,
        "prompt_template": (
            "Generate a poll post for a Facebook group.\n"
            "\n"
            "## Target group\n"
            "- Name: {group_name}\n"
            "- Description: {group_description}\n"
            "- Industry: {industry}\n"
            "\n"
            "## Post format\n"
            "A simple question with emoji-labeled answer options.\n"
            "Structure:\n"
            "1. Question about a common pain point\n"
            "2. 4-5 options with color emoji indicators\n"
            '"Write your answer in comments below"\n'
            "\n"
            "## Example direction (DO NOT COPY)\n"
            '"How fast do you respond to clients who message through your website/social?"\n'
            "Option A: Under 5 minutes\n"
            "Option B: 5-30 minutes\n"
            "Option C: 30 min to 2 hours\n"
            "Option D: 2-24 hours\n"
            "Option E: Honestly? Sometimes not at all\n"
            "\n"
            "## Rules\n"
            "1. Max {max_words} words — polls should be VERY short\n"
            "2. The question should relate to response times, lead capture, or automation\n"
            "3. Options should range from ideal to brutally honest\n"
            "4. Drive discussion in comments\n"
            "5. NO sales language\n"
            "\n"
            "Respond with ONLY the poll content."
        ),
    },
    "social_proof": {
        "description": "Results update showing progress and social proof",
        "max_words": 120,
        "prompt_template": (
            "Generate a social proof / results update post for a Facebook group.\n"
            "\n"
            "## Target group\n"
            "- Name: {group_name}\n"
            "- Description: {group_description}\n"
            "- Industry: {industry}\n"
            "\n"
            "## Post format\n"
            'An "update" sharing results from an ongoing experiment.\n'
            "Structure:\n"
            '1. Hook: "Update on my AI assistant experiment"\n'
            '2. Context: "Over the past week, generated widgets for X businesses in this group"\n'
            "3. Results: 3 specific outcomes with numbers\n"
            "4. CTA: \"Still doing free demos — write 'result' in comments\"\n"
            "\n"
            "## Example results to reference (adapt to industry)\n"
            "- Dental clinic: first appointment booked through widget within 4 hours\n"
            "- Beauty salon: AI correctly answered 92% of service questions without training\n"
            "- Real estate agency: widget auto-qualifies leads by budget and preferences\n"
            "\n"
            "## Rules\n"
            "1. Max {max_words} words\n"
            "2. Reference SPECIFIC results with numbers\n"
            '3. Frame as "experiment results" not advertising\n'
            "4. Include a CTA that generates comments (\"write 'result'\")\n"
            "5. Mention that demos are FREE\n"
            "6. Sound genuinely excited about the results, not salesy\n"
            "\n"
            "Respond with ONLY the post content."
        ),
    },
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_template_prompt(
    post_type: str,
    group_name: str = "",
    group_description: str = "",
    industry: str = "general",
) -> str:
    """
    Get the LLM prompt for a specific post type.

    Fills in group-specific details (name, description, detected industry)
    into the template.  If *industry* is ``"general"`` and group metadata
    is available, the industry is auto-detected from keywords.

    Parameters
    ----------
    post_type : str
        One of the PostType enum values (e.g. ``"provocative_question"``).
    group_name : str
        Display name of the target group.
    group_description : str
        Description or "about" text of the target group.
    industry : str
        Explicit industry override.  ``"general"`` triggers auto-detection.

    Returns
    -------
    str
        A fully formatted LLM prompt ready to send to a model.
    """
    template_data = TEMPLATES.get(post_type)
    if not template_data:
        return (
            f"Generate a post about AI business automation for the "
            f"group '{group_name}'."
        )

    # Auto-detect industry from group metadata when not explicitly set
    if industry == "general" and (group_name or group_description):
        industry = _detect_industry(group_name, group_description)

    prompt = template_data["prompt_template"].format(
        group_name=group_name,
        group_description=group_description,
        industry=industry,
        max_words=template_data["max_words"],
    )

    return prompt


def get_template_info(post_type: str) -> dict:
    """Get template metadata (description, max_words) for a post type."""
    template_data = TEMPLATES.get(post_type, {})
    return {
        "description": template_data.get("description", "Unknown post type"),
        "max_words": template_data.get("max_words", 150),
    }


def list_post_types() -> list[dict]:
    """Return a list of all available post types with their metadata."""
    result = []
    for key, data in TEMPLATES.items():
        result.append(
            {
                "post_type": key,
                "description": data["description"],
                "max_words": data["max_words"],
            }
        )
    return result


# ---------------------------------------------------------------------------
# Industry detection
# ---------------------------------------------------------------------------


def _detect_industry(group_name: str, group_description: str) -> str:
    """Simple keyword-based industry detection from group metadata.

    Scans the concatenated group name and description for industry-specific
    keywords and returns the best match.  Falls back to ``"business"`` when
    no keywords match.
    """
    text = f"{group_name} {group_description}".lower()

    industry_keywords: dict[str, list[str]] = {
        "dental": ["dental", "dentist", "orthodont", "teeth", "implant"],
        "real_estate": [
            "real estate", "realtor", "property", "homes", "realty",
            "broker", "mortgage",
        ],
        "legal": ["law", "legal", "attorney", "lawyer", "paralegal"],
        "salon": ["salon", "hair", "beauty", "spa", "nail", "barber"],
        "restaurant": [
            "restaurant", "food", "chef", "dining", "cafe", "catering",
        ],
        "medical": [
            "medical", "clinic", "doctor", "healthcare", "hospital",
            "physician",
        ],
        "fitness": ["fitness", "gym", "trainer", "yoga", "crossfit", "pilates"],
        "automotive": [
            "auto", "car", "mechanic", "repair", "dealership", "detailing",
        ],
        "agency": ["agency", "smma", "marketing agency", "digital agency"],
        "coaching": ["coach", "consulting", "mentor", "training", "consultant"],
        "construction": [
            "construct", "contractor", "roofing", "plumbing", "electrician",
        ],
        "insurance": ["insurance", "coverage", "policy", "underwriting"],
        "accounting": [
            "account", "bookkeep", "cpa", "tax", "payroll", "audit",
        ],
        "ecommerce": [
            "ecommerce", "e-commerce", "shopify", "amazon seller",
            "online store", "dropship",
        ],
        "hvac": ["hvac", "heating", "cooling", "air condition"],
    }

    scores: dict[str, int] = {}
    for industry, keywords in industry_keywords.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            scores[industry] = score

    return max(scores, key=scores.get) if scores else "business"
