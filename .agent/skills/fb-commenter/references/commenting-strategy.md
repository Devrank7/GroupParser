# Facebook Group Commenting Strategy

## Anti-Ban Rules

### Rate Limits
- Maximum 12 comments per day per account (aged accounts)
- Maximum 5 comments per day for new accounts (0-30 days old)
- 15-30 minutes between comments (randomized Gaussian delay)
- Batch pattern: 3-4 comments, then 30-60 minute rest
- Session warmup: browse feed 2-5 minutes before first comment
- Night mode: no commenting 11pm-7am in account timezone
- Minimum 6 hours rest between sessions per account

### Account Behavior
- Always use residential or mobile proxy (1 proxy per account)
- Never switch proxy during a session
- Warm up new accounts for 7-14 days before commenting
- Mix commenting with normal Facebook activity (liking, scrolling, reading)
- Vary session lengths and comment timing
- Never comment on the same group more than 2-3 times per day

### Content Rules
- Maximum 80 words per comment
- Every comment must be unique (<30% n-gram overlap with previous)
- Include one concrete stat or fact per comment
- Soft CTA only: "happy to share", "DM me if curious", "anyone else?"
- Never include links or URLs
- Never say "we sell", "we offer", "our service", "our company"
- Sound like a genuine peer sharing experience
- Match the language of the post (English or Russian)
- Personalize when possible (use author's name, reference specific details)

---

## Comment Selector Strategy

### Finding the Comment Box

Facebook's comment UI varies by group type, post type, and device. The
commenter uses a multi-strategy approach:

#### Strategy 1: Click the "Comment" action
Find the Comment action button/link on the post and click it to expand
the comment input area.

Selectors (tried in order):
```
[aria-label="Leave a comment"]
[aria-label="Comment"]
span:text("Comment")
div[aria-label="Comment"][role="button"]
```

#### Strategy 2: Direct comment box
Some posts show the comment box immediately without clicking.

Selectors (tried in order):
```
[aria-label="Write a comment"]
[aria-label="Write a comment..."]
[aria-label="Write a public comment"]
[aria-label="Write a public comment..."]
div[contenteditable="true"][aria-label*="comment"]
div[contenteditable="true"][aria-label*="Comment"]
div[contenteditable="true"][role="textbox"]
```

#### Strategy 3: Broader search
If the comment box is not found within the post element, search the
entire visible page for recently opened comment inputs. Facebook
sometimes renders the comment section outside the article element.

### Submitting Comments

Facebook submits comments when the user presses Enter (without Shift).
Shift+Enter creates a new line within the comment.

After pressing Enter:
- Wait 3-6 seconds for submission
- The comment box should clear if successful
- Check for error messages or rate limit warnings

---

## Facebook Comment DOM Reference

### Post Container
```html
<div role="article">
  <!-- Post header: author name, timestamp -->
  <div>
    <a role="link"><strong>Author Name</strong></a>
    <a href="/groups/.../posts/...">timestamp</a>
  </div>

  <!-- Post content -->
  <div dir="auto">Post text content here...</div>

  <!-- Engagement bar: likes, comments, shares counts -->
  <div>
    <span>42 comments</span>
  </div>

  <!-- Action buttons: Like, Comment, Share -->
  <div>
    <div aria-label="Like" role="button">Like</div>
    <div aria-label="Comment" role="button">Comment</div>
    <div aria-label="Share" role="button">Share</div>
  </div>

  <!-- Comment section (may be inside or adjacent to article) -->
  <div>
    <div contenteditable="true" aria-label="Write a comment" role="textbox">
    </div>
  </div>
</div>
```

### Key Observations
- Posts use `role="article"` consistently (stable selector)
- Post text is in elements with `dir="auto"` attribute
- Comment counts appear as text like "42 comments" within the article
- Author names are in `<strong>` tags within `<a>` elements
- Post IDs can be extracted from permalink URLs containing `/posts/` or `/permalink/`
- The comment box uses `contenteditable="true"` with `role="textbox"`
- Comment submission is via Enter key (not a submit button)

### DOM Variations
- **Public groups**: Comment box may be visible immediately
- **Private groups**: May require clicking "Comment" to expand
- **Admin-moderated**: Comments may show "pending review" after submission
- **Restricted**: Some groups disable commenting for non-members
- **Mobile-like views**: Selectors may differ on responsive layouts

---

## Comment Categories and Targeting

### 1. lack_of_clients
**Target posts**: Business owners complaining about lack of clients or leads.
**Approach**: Empathize first, then share a specific stat about lead capture,
then soft CTA.
**Key stat to use**: "78% of visitors leave without making contact" or
"40% of inquiries are lost due to slow response time."

### 2. marketing_questions
**Target posts**: Questions about marketing strategies or advertising.
**Approach**: Acknowledge the question, pivot to conversion (not just traffic),
share a concrete improvement metric.
**Key stat to use**: "90% of small businesses lose leads at first contact" or
"35-40% conversion improvement from instant response."

### 3. ai_automation
**Target posts**: Discussions about AI tools or automation for business.
**Approach**: Position as someone working in the space, focus on practical
wins (not hype), share a real result.
**Key stat to use**: "+23 leads in 3 weeks from after-hours capture" or
"AI handles 3x more inquiries than one employee."

### 4. chatbot_questions
**Target posts**: Specific questions about chatbots or live chat tools.
**Approach**: Acknowledge that old chatbots are bad, differentiate AI-powered
vs button-based, share conversion improvement.
**Key stat to use**: "Chat conversion from 8% to 23% switching to AI" or
"+14 bookings per month without receptionist."

### 5. business_problems
**Target posts**: General business struggles, burnout, overwhelm.
**Approach**: Empathize deeply, suggest automation as stress relief (not sales
pitch), share time savings.
**Key stat to use**: "Free up 2-3 hours daily" or "15-20 hours per week
saved" or "Alternative to $3,000/month hire."
