# DM Conversation Flow Guide

Detailed guide for the Facebook DM Responder conversation flow, messaging rules, language detection, and follow-up strategy.

## Conversation Flow

### Stage 1: Trigger Detection

The monitor scans comments on our posts in Facebook groups. When a comment contains a trigger word, a new lead is created.

**Trigger words (Russian):** "хочу", "результат", "интересно", "покажи", "расскажи", "как"

**Trigger words (English):** "want", "interested", "show me", "how", "tell me", "demo"

These are configurable in `config.json` under `triggers.words_ru` and `triggers.words_en`.

### Stage 2: Step 1 DM (Greeting)

After detection, we send a friendly DM asking for their website URL.

**Russian template:**
> Привет {name}! Спасибо за интерес. Скинь ссылку на свой сайт — я за 30 секунд покажу как AI-виджет будет выглядеть для твоего бизнеса. Бесплатно и без обязательств.

**English template:**
> Hey {name}! Thanks for your interest. Drop your website URL — I'll show you what an AI widget looks like for your business in 30 seconds. Free, no strings attached.

### Stage 3: URL Collection

The `check-urls` command reads Messenger conversations and extracts URLs from the lead's replies. Once a URL is found, the lead moves to AWAITING_DEMO.

### Stage 4: Demo Generation (Manual)

This is a manual step. The operator:
1. Runs `queue` to see leads awaiting demo
2. Generates the AI widget demo for each lead's website
3. Updates the state with the demo URL using `state.set_demo_url(lead_id, url)`

### Stage 5: Step 2 DM (Demo Link)

**Russian template:**
> Готово! Вот твой AI-виджет: {demo_url} — попробуй задать ему вопросы про твой бизнес. Он уже знает все услуги и цены с сайта.

**English template:**
> Done! Here's your AI widget: {demo_url} — try asking it questions about your business. It already knows all services and prices from your site.

### Stage 6: Positive Response Detection

Currently requires manual stage advancement when the lead responds positively to the demo. Future versions may automate sentiment detection.

### Stage 7: Step 3 DM (Call Booking)

**Russian template:**
> Круто что понравилось! Давай созвонимся на 15 минут — покажу как это интегрировать на сайт и в Instagram/WhatsApp. Когда удобно?

**English template:**
> Great that you liked it! Let's hop on a 15-min call — I'll show you how to integrate this into your website and Instagram/WhatsApp. When works for you?

## Pipeline Stage Transitions

```
DETECTED
  |
  v  (send_step1)
DM_STEP1
  |
  v  (process_url_response)
URL_RECEIVED --> AWAITING_DEMO
                    |
                    v  (set_demo_url + send_step2)
                 DM_STEP2
                    |
                    v  (manual: positive response)
                 POSITIVE
                    |
                    v  (send_step3)
                 DM_STEP3
                    |
                    v  (manual: call scheduled)
                 CALL_BOOKED

Any stage --> LOST  (manual: lead went cold)
```

## Language Detection Rules

Language is detected by checking for Cyrillic characters in the comment text and author name:

1. If the comment text or author name contains any Cyrillic character (Unicode range U+0400 to U+04FF), use **Russian** templates
2. Otherwise, use **English** templates

This is intentionally simple and covers the primary use case of Russian-speaking and English-speaking leads.

## Follow-Up Strategy

### Timing
- Follow-up is sent **24 hours** after the last contact (configurable via `followup.delay_hours`)
- Maximum **1 follow-up** per lead (configurable via `followup.max_followups`)
- Maximum **3 follow-ups** per day across all leads (configurable via `rate_limits.max_followups_per_day`)

### Follow-up Templates

**Russian:**
> Привет! Просто хотел уточнить — ты успел(а) посмотреть? Если есть вопросы, пиши, с удовольствием помогу.

**English:**
> Hey! Just wanted to follow up — did you get a chance to check it out? Let me know if you have any questions, happy to help.

### Follow-up Rules
- Only sent to leads in DM_STEP1 or DM_STEP2 stages
- Never sent if `follow_up_sent` is already True
- Respects the same rate limits as regular DMs

## DO and DON'T

### DO
- Use the lead's first name in greetings
- Keep messages conversational and friendly
- Wait at least 5-15 minutes between DMs to different leads
- Run `--dry-run` first to verify message content
- Monitor the pipeline stats regularly
- Follow up exactly once after 24h of silence
- Use residential proxies for each account

### DON'T
- Send more than 10 DMs per day per account
- Send follow-ups before 24h has elapsed
- Send multiple follow-ups to the same lead
- Use the same account for monitoring and DMing simultaneously
- Skip the session warmup (browsing feed before actions)
- Hardcode credentials in scripts
- Send DMs to leads who are already in CALL_BOOKED or LOST stage
- Override rate limits in config (they exist for account safety)

## Error Handling

### Common Issues

1. **Login failed / cookies expired**: Re-export fresh cookies from the browser
2. **Chat input not found**: Facebook UI may have changed; check DOM selectors in `dm_conversation.py`
3. **Message not delivered**: Account may be restricted; switch to a different account
4. **Rate limit hit**: Stop for the day, resume tomorrow

### Error Screenshots

When errors occur during DM sending, screenshots are saved to the `screenshots/` directory with timestamps. Review these to diagnose DOM selector issues or account restrictions.

## File Locations

| File | Purpose |
|------|---------|
| `scripts/run_dm_responder.py` | CLI orchestrator |
| `scripts/trigger_monitor.py` | Comment scanning |
| `scripts/dm_conversation.py` | Messenger interactions |
| `scripts/dm_state.py` | State persistence |
| `data/monitored_posts.json` | Posts to monitor |
| `data/demo_queue.json` | Demo queue (deprecated, use state) |
| `results/dm_state.json` | Pipeline state |
| `assets/config_template.json` | Config template |
