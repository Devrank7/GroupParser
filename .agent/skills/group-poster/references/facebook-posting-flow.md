# Facebook Group Posting — UI Automation Flow

## Prerequisites

- Active Facebook session (valid cookies: `c_user` + `xs`)
- User must be a member of the target group
- Camoufox browser initialized with cookies loaded

## Posting flow

### 1. Navigate to group

```python
await page.goto(group_url, wait_until="networkidle")
await human_delay(3, 8)
```

Verify page loaded correctly:
- Check URL didn't redirect to login page
- Check page contains group content (not error page)
- Check for "Join Group" button — if present, user is not a member

### 2. Find the composer (post box)

Facebook's composer DOM changes frequently. Try multiple selectors with fallbacks:

**Primary selectors (2026):**
```python
COMPOSER_SELECTORS = [
    '[role="button"][aria-label*="Write something"]',
    '[role="button"][aria-label*="on your mind"]',
    'div[data-pagelet="GroupInlineComposer"] [role="button"]',
    'div[class*="x1lliihq"] [role="button"][tabindex="0"]',
    'span:has-text("Write something")',
    'span:has-text("What\'s on your mind")',
]
```

**Fallback strategy:**
1. Try each selector in order
2. If none found, scroll down slightly (composer may be below fold)
3. If still not found, try clicking the group's "Discussion" tab first
4. Last resort: look for any `[role="textbox"]` within the main content area

### 3. Click the composer

```python
await composer.click()
await human_delay(1, 3)
```

The composer expands into a modal or inline editor. Wait for the text input area to appear:

```python
EDITOR_SELECTORS = [
    '[role="textbox"][aria-label*="Write something"]',
    '[role="textbox"][aria-label*="on your mind"]',
    'div[contenteditable="true"][role="textbox"]',
    '[data-lexical-editor="true"]',
]
```

### 4. Type the content

**Critical: type character-by-character with human-like delays.**

```python
# DO NOT use page.fill() — too fast, detectable
# Use character-by-character typing instead
for char in content:
    await editor.type(char, delay=random.uniform(50, 200))
    if char == ' ' and random.random() < 0.3:
        await asyncio.sleep(random.uniform(0.2, 0.5))
```

Notes:
- Facebook's Lexical editor handles rich text — plain text input works
- Don't paste from clipboard — paste events are detectable
- Occasionally pause mid-word (5% chance, 0.5-1.5s) to simulate thinking
- For long posts, add a 2-5s pause every 50-80 characters

### 5. Click the Post button

```python
POST_BUTTON_SELECTORS = [
    '[aria-label="Post"]',
    'div[aria-label="Post"][role="button"]',
    'span:has-text("Post"):visible',
]
```

Wait a moment before clicking (humans don't click Post instantly):
```python
await human_delay(1, 4)  # Review pause
await post_button.click()
```

### 6. Wait and verify

After clicking Post, wait for the post to appear:

```python
await asyncio.sleep(random.uniform(5, 10))
```

**Verification methods:**
1. Check if the composer closed (modal disappeared)
2. Look for a success toast/notification
3. Scroll down in group feed to find your content
4. Check for content snippet in page text

### 7. Handle special cases

**Post pending approval:**
Facebook may show a message like "Your post is pending approval." This is normal for moderated groups. Log it as status `pending_approval` — the post was submitted successfully.

**Post blocked:**
If Facebook shows "You can't post right now" or similar restriction messages, log as `blocked` and skip this account.

**CAPTCHA or checkpoint:**
If redirected to a checkpoint/CAPTCHA page, log as `checkpoint_required` and stop this account's session.

**Rate limit message:**
If Facebook shows "You're posting too fast" or similar, increase delays and try again after an extended rest.

## DOM selector maintenance

Facebook updates its DOM regularly. When selectors fail:

1. Open the group page in a regular browser
2. Right-click the composer → Inspect
3. Look for stable attributes: `role`, `aria-label`, `data-pagelet`
4. Avoid class-based selectors (randomized by Facebook's build system)
5. Update the selector constants in `facebook_poster.py`

## Media posting (optional)

To attach an image:

1. Find the media upload button near the composer
2. Use `input[type="file"]` to set the file path
3. Wait for upload to complete (loading indicator disappears)
4. Then click Post as normal

```python
MEDIA_BUTTON_SELECTORS = [
    '[aria-label="Photo/video"]',
    '[aria-label*="Photo"]',
]

file_input = await page.query_selector('input[type="file"]')
await file_input.set_input_files(image_path)
await asyncio.sleep(random.uniform(3, 6))  # Wait for upload
```
