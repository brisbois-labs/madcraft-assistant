# MadCraft Assistant - Roadmap and Advanced Goals

This file lists the goals written down for later work. It is a working list, not a promise. Update it as items are started, changed, or dropped.

## Objectives

Every change must support these goals:

1. **Fastest service first.** A phone call stays the fastest path. The chat must never slow a visitor down.
2. **Simple for staff.** One operator desk, one password, no training course.
3. **No lost leads.** Every real chat becomes a record with a clear class and an alert email.
4. **Honest answers.** No invented prices, lead times, or capabilities. MadCraft confirms prices and dates.
5. **Low cost and low upkeep.** No per-message fees, one small service, one database file.
6. **Private by default.** Keep visitor data in MadCraft's own database. Do not expose it to third parties without a clear need.

---

## Done in the first release

- [x] Rules-based chat flow and order brief
- [x] HOT / WARM / SUS / OPEN classes with alert emails
- [x] Bot handoff after two unclear answers and the **Needs review** card
- [x] Denver open/closed status (Mon-Fri, 7 AM-4 PM MT)
- [x] Operator desk with search, counts, notes, reclassify, resend, CSV export
- [x] One-line embeddable widget (Shadow DOM, floating and inline modes)
- [x] Resend, SMTP, and outbox email options
- [x] Retry on network error, typing delay, record number at chat end, focus trap, screen-reader labels
- [x] `/healthz` shows the email mode
- [x] Setup guide and roadmap

---

## Visitor experience polish (do first)

These are small touches that make the chat feel guided and trustworthy. They come from the December 2026 review. Top picks for the biggest gain: **P1, P2, P3, P5**.

| ID | Item | Why it matters | Notes |
|---|---|---|---|
| P1 | Tap-to-call phone numbers and emails in bot replies | A visitor who sees `(720) 573-6983` in a reply cannot tap it today. Only web links become clickable | Update `renderRichText()` in `static/widget.js` to link `tel:` and `mailto:` as well as `https:`. Do not change the phone or email string in `bot.py` |
| P2 | Review card before send | Lets the visitor fix a wrong quantity or material before the brief goes to Brennan | When the summary step runs, show a small card with **Looks good** and **Change something** buttons. On change, offer to edit the field or restart the brief |
| P3 | Say clearly that it is a bot | Honest and builds trust | One line in the intro or header: "Automated assistant - replies in seconds". Keep it short |
| P4 | Privacy link in fine print | The fine print already says how details are used | Add a link to the MadCraft privacy page when the URL is confirmed. Do not invent a URL |
| P5 | Long-message limit feedback | Messages are cut at 2,000 characters with no warning | Show a small warning when the visitor nears the limit, and stop silently cutting the text |
| P6 | Launcher tip once per session | The "Chat with MadCraft" tip returns every time the chat is closed | Remember the dismissal in `localStorage` |
| P7 | Progress hint | Makes the order flow feel guided | Small "Step 2 of 5" or "Part 2 of 4" line near the order questions |
| P8 | Refresh open/closed status sooner | Status refreshes every 5 minutes now | Also fetch `/api/status` when the tab becomes visible again |

## Production readiness (before or right after go-live)

| ID | Item | Why it matters | Notes |
|---|---|---|---|
| P9 | Self-host fonts or drop the Google Fonts import | The widget loads Barlow and JetBrains Mono from Google. If that request is slow or blocked, text can wait. Arial fallback exists, so risk is low | Put the font files in `static/` or use system fonts |
| P10 | Browser test the retry chip and focus trap | Both were built but not viewed in a real browser yet | Open a failed reply (stop the server), click **Try again**. Tab through the open chat and check focus stays inside |
| P11 | Test on a real phone | Check tap targets, the on-screen keyboard, and `tel:` / `sms:` links on iOS and Android | Use one iPhone and one Android phone |
| P12 | Uptime monitor on `/healthz` | Catches a down site or email that fell back to outbox | Alert when `ok` is false or `email_mode` is not `live` |
| P13 | Backup script and one restore test | Protect `data/` with one command | Copy `chats.db` and `outbox/` to a dated folder. Restore once to prove the copy works |
| P14 | More real-question tests | Keeps answers correct as MadCraft's services change | Add about 10 tests from real visitor questions and FAQ wording |
| P15 | Simple checks on each push | Catches mistakes early | GitHub Actions: run `python -m unittest discover -s tests` and `node --check static/widget.js` |
| P16 | License file | Makes the repo terms clear | Choose with the owner (private use vs open source) |

## Other near-term polish (small, do soon)

| Item | Goal | Notes |
|---|---|---|
| Date filter and retention | Find old records and remove them on a schedule | Filter the desk by date; document a retention rule (for example delete SUS after 30 days, others after 12 months) |
| README screenshots and demo link | Show staff and helpers what the app looks like | Add 2-3 screenshots of the chat, desk, and alert email |
| Price-question reply check | One clear, consistent answer when a visitor asks for a price | Confirm wording: no price promise, link to `/quote` and phone |
| Record number in desk search hint | Staff find records faster from an alert email | Small UI hint; search already matches the record number |
| Keep status lines true | The README and setup guide say "not live yet" | Update them after the first live deploy and email setup |

---

## Advanced goals (medium)

Each item states a goal, what it includes, and how to tell it worked.

### M1. In-chat file upload
- **Goal:** Let a visitor attach a DXF, DWG, STEP, or PDF in the chat.
- **Include:** A small upload button in the composer, a size and type limit, virus/type checks, a stored file path on the record, and a link in the alert email.
- **Success measure:** Files arrive with the record and staff can open them from the desk.
- **Notes:** If uploads are not allowed on the chat host, link to madcraftfab.com/quote and attach the chat record number to the quote request instead.

### M2. SMS alerts for HOT leads
- **Goal:** Reach sales on a phone within seconds for a HOT lead.
- **Include:** A text message to one or two staff numbers with the record number and a short brief. Use an SMS provider such as Twilio. Keep email as the full record.
- **Success measure:** Time from HOT chat to staff phone under 60 seconds.
- **Notes:** SMS costs money per message. Send only for HOT and rate-limit the alerts.

### M3. Analytics view
- **Goal:** See how the chat performs.
- **Include:** Chats per week, HOT/WARM/SUS mix, most common service, page or lead source that produces HOT leads, and the question where visitors stop replying. Add a simple chart page in `/admin`.
- **Success measure:** Staff can answer "where do our best leads come from?" from the desk.

### M4. Automated follow-up email to the visitor
- **Goal:** Confirm to the visitor that the brief arrived.
- **Include:** When a WARM or HOT brief is complete and the visitor gave an email, send a short plain-text email with the record number, what they asked for, and the phone number. No prices.
- **Success measure:** Visitors reply with fewer "did you get my request?" calls.
- **Notes:** Only send when the visitor gives an email and accepts the use. Add the same SPF/DKIM protection.

### M5. Appointment or callback booking
- **Goal:** Turn a warm visitor into a scheduled call.
- **Include:** Offer 2-3 callback windows during shop hours. Save the chosen window on the record and email it to sales. Keep it rules-based, not a full calendar system.
- **Success measure:** Fewer unanswered callbacks and more booked calls.

### M6. Staff accounts and audit log
- **Goal:** Let more than one person use the desk safely.
- **Include:** Separate accounts (owner, sales), role limits for reclassify/export, and a log of who changed or exported what.
- **Success measure:** Each change in the desk shows who did it.

### M7. Data retention automation
- **Goal:** Keep only the data MadCraft needs.
- **Include:** A daily job that removes chats older than the agreed retention period, keeps an anonymized count, and writes a report line to the admin log.
- **Success measure:** Old records are removed on schedule without manual work.

### M8. Spanish language support
- **Goal:** Serve Spanish-speaking visitors.
- **Include:** Detect a Spanish greeting or offer a language toggle at the intro. Provide Spanish versions of the flow and FAQ answers. Keep the same record fields and classes.
- **Success measure:** Spanish chats complete the brief at the same rate as English chats.

---

## Advanced goals (larger)

### L1. Quote request bridge
- **Goal:** Connect the chat record to the madcraftfab.com/quote tool.
- **Include:** "Upload file for price" carries the record number and brief into the quote form, so staff see one job instead of two. Requires a small change on the MadCraft site or quote tool.
- **Success measure:** One job record for chat and quote, no duplicate entry.

### L2. CRM or spreadsheet sync
- **Goal:** Put HOT and WARM records in the place the shop already tracks jobs.
- **Include:** A one-way push (Google Sheets, HubSpot, or similar) of record number, class, contact, brief, and status. Email stays the source of alert.
- **Success measure:** No manual copy from alert email into the tracker.
- **Notes:** Pick a tool MadCraft already uses. Keep `data/chats.db` as the source of truth.

### L3. Optional AI fallback with strict guardrails
- **Goal:** Handle unusual technical questions that the rules do not cover.
- **Include:** Only after a rules-based miss, and only from a fixed set of approved MadCraft facts. Never give prices or lead times. Always offer the phone number and a human handoff. Log every AI answer with a confidence flag for review. Keep the rules-only path working if the AI service is down.
- **Success measure:** Fewer handoffs to "call us" for simple factual questions, with no wrong-fact complaints.
- **Notes:** This adds a vendor, an API key, a per-message cost, and a privacy review. Decide only after real chat logs show the gap. Do not replace the rules engine.

### L4. Multi-page widget settings
- **Goal:** Different chat behavior by page (for example, a materials page opens with the materials question; a landing page opens with the quote file link).
- **Include:** Optional `data-intent` or `data-greeting` attributes on the script tag and matching intro text.
- **Success measure:** Higher brief completion rate on key pages.

### L5. Conversion experiments
- **Goal:** Improve the share of chats that become HOT leads.
- **Include:** Compare two intro messages or button orders and measure with `mcTrack` events. One change at a time.
- **Success measure:** A measurable change in brief completion over two weeks.

### L6. Security and load review
- **Goal:** Keep the public service safe and fast as traffic grows.
- **Include:** An outside review of the API, rate limits, login, and data handling; a load test at expected peak; a restore drill from a backup.
- **Success measure:** A written review with all high items fixed and a tested restore.

---

## Notes for a helper or an LLM assistant

If an AI assistant helps with this repo, give it this section and [PROJECT-BRIEF.md](PROJECT-BRIEF.md) first.

Hard rules for any change:

1. Read [SETUP.md](SETUP.md) and [PROJECT-BRIEF.md](PROJECT-BRIEF.md) before you edit.
2. Use only the MadCraft facts in `bot.py` (`BUSINESS`, `faq_answer`). Do not invent prices, lead times, addresses, or capabilities.
3. Keep the visitor text simple and short (ASD-STE100 style). Keep the labels HOT, WARM, SUS, and Needs review out of the visitor chat.
4. Run `python -m unittest discover -s tests -v` and `node --check static/widget.js` after a change.
5. Never commit `.env`, `data/`, `legacy/`, or private notes. The repo is public.
6. Keep deployment simple: one Python service, one SQLite file, no extra vendors unless the owner approves.
7. Update this file when an item is done or dropped.

---

## How to pick the next item

1. Ask: does it save a lost lead or save staff time? Do those first.
2. Pick the smallest version that proves value.
3. Add or update tests for any scoring or answer change.
4. Write the outcome here (done, dropped, or changed) so the next person knows.
