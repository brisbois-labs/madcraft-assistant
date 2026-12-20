# MadCraft Assistant - Project Brief

A short, complete brief for Brennan, MadCraft staff, and any helper or LLM assistant who works on this repository.

Read this file first. Then read [SETUP.md](SETUP.md) for setup steps and [ROADMAP.md](ROADMAP.md) for planned work.

---

## 1. What this is

A custom website chat assistant and lead filter for **MadCraft Design and Fabrication**.

- It replaces no one on the team. It sorts website chats, answers common questions, and sends a clear brief to MadCraft sales.
- It is a **rules-based** system. No AI vendor, no API keys for chat, no per-message cost. It cannot invent prices or lead times.
- It is a small standalone web service: Python (Flask), one SQLite database file, and one embeddable chat widget.
- The source is public at https://github.com/brisbois-labs/madcraft-assistant. The live site is not up yet.

---

## 2. Business facts (use these exact values)

| Item | Value |
|---|---|
| Name | MadCraft Design and Fabrication |
| Address | 4444 York St, Denver, CO 80216 |
| Phone | (720) 573-6983 (call or text) |
| Email | sales@madcraftfab.com |
| Hours | Monday-Friday, 7 AM-4 PM Mountain Time. Closed weekends |
| Website | https://madcraftfab.com |
| Quote page | https://madcraftfab.com/quote |

These values live in `BUSINESS` at the top of `bot.py`. Do not add addresses, prices, or capabilities that are not on madcraftfab.com.

---

## 3. What the assistant does

1. Shows call, text, email, and quote buttons from the first second. A phone call is always the fastest path.
2. Collects the order brief one question at a time: service, material and thickness, quantity, timeline, and a phone or email. It also captures finish, file type, pickup or shipping, name, and company when given.
3. Classifies each chat:
   - **HOT**: real job with details and contact, or a direct request for a call or a person.
   - **WARM**: real project details, but not hot yet.
   - **SUS**: spam, tests, abuse, unrelated, or low-intent chats.
   - **OPEN**: in progress.
   - **Needs review**: the visitor gave an unclear answer twice; the bot stops asking and saves the text for staff.
4. Emails MadCraft sales for each HOT, WARM, and SUS chat. Subjects look like `HOT LEAD Chat Record Number -- MCF-20261220-0001`.
5. Answers common questions from MadCraft facts: services, materials, thickness, files, lead time, minimum order, shipping, finishes, payment, portal, tolerance, and more.
6. Shows Denver open or closed status.
7. Gives staff an operator desk at `/admin` to read records, call or email visitors, add notes, reclassify, resend, and export CSV.

The visitor never sees the words HOT, WARM, or SUS. Those labels are only for staff.

---

## 4. Current status

| Area | Status |
|---|---|
| Code and local tests | Done. 19 tests pass |
| Chat widget polish | Done: retry button, typing delay, record number at chat end, focus trap, screen-reader labels |
| Setup warning and docs | Done: README warning, SETUP.md, ROADMAP.md, this brief |
| Email alerts | **Not live yet.** Falls back to `.eml` files in `data/outbox/` until Resend or SMTP settings are added |
| Server deploy | **Not live yet.** Needs a hosting account, HTTPS, a persistent disk, and environment values |
| Website embed | **Not live yet.** One script tag will go on madcraftfab.com after deploy |
| Public repo | https://github.com/brisbois-labs/madcraft-assistant |

What is still blocked on MadCraft:

- Resend account and DNS access (or the sales mailbox app password) for live email.
- Hosting account, custom domain `chat.madcraftfab.com`, and environment values.
- Access to edit the madcraftfab.com template for the one-line embed.

---

## 5. How it works

| Path | Purpose |
|---|---|
| `app.py` | Flask app: chat API, alert emails, admin API, idle sweeper, `/healthz` |
| `bot.py` | Conversation flow, order brief, FAQ answers, HOT/WARM/SUS scoring |
| `store.py` | SQLite storage (`chats`, `messages`, `email_log`), record numbers `MCF-YYYYMMDD-0001` |
| `mailer.py` | Resend, SMTP, and outbox email delivery |
| `static/widget.js` | Embeddable chat widget (Shadow DOM, floating or inline) |
| `templates/` | Chat landing page, admin login, operator desk |
| `tests/test_chat.py` | Focused tests for bot, API, email, hours, handoff, and admin |
| `docs/SETUP.md` | Step-by-step setup, go-live checklist, staff routine, backups, troubleshooting |
| `docs/ROADMAP.md` | Polish backlog and advanced goals |
| `docs/PROJECT-BRIEF.md` | This file |

Commands (Windows Git Bash from the project folder):

```bash
pip install -r requirements.txt
python app.py                                 # local: http://127.0.0.1:5000 and /admin
python -m unittest discover -s tests -v       # run the tests
node --check static/widget.js                 # check widget syntax
```

Production start command:

```
gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 60
```

Health check: `/healthz` returns `ok`, `service`, and `email_mode` (`live` or `outbox`).

---

## 6. Hard rules for any change

1. **Facts come from the site.** Use only MadCraft facts already in `bot.py`. No invented prices, lead times, or services. MadCraft confirms every price and date.
2. **Simple visitor English.** Short sentences, active voice, common words. Keep bot replies brief.
3. **Keep the labels private.** HOT, WARM, SUS, and Needs review stay in the desk and alert emails only.
4. **Keep setup simple for staff.** One operator password, one desk, one service. No extra vendors or paid services unless the owner agrees.
5. **No secrets or private data in the repo.** The repo is public. Never commit `.env`, `data/`, `legacy/`, `for-brennan.md`, API keys, passwords, or personal details.
6. **Run the tests** after any change to the bot, API, or widget.
7. **Update the docs** when behavior changes. Mark items done in `ROADMAP.md`.

---

## 7. What to do next

For MadCraft (in order):

1. Set up live email with Resend or SMTP. Follow `SETUP.md`, Step 2.
2. Deploy the service with an HTTPS host, an always-on instance, and a persistent disk for `data/`.
3. Add `chat.madcraftfab.com` in DNS and set `MADCRAFT_PUBLIC_URL`.
4. Check `/healthz` shows `email_mode: live`, send a test email from `/admin`, and run one test chat.
5. Add the one-line script tag to madcraftfab.com.
6. Train staff on `/admin` with the daily routine in `SETUP.md`, Step 6.

For a developer or LLM assistant:

1. Read this file, `SETUP.md`, and `ROADMAP.md`.
2. Pick the next item from the polish backlog in `ROADMAP.md`. Top picks are P1, P2, P3, P5, P8, P9, P10.
3. Run the tests before and after the change.
4. Keep the diff small and focus on one item at a time.
5. Update the roster in `ROADMAP.md` and the docs that describe the changed behavior.

---

## 8. Questions the bot does not answer

The bot does not quote prices, promise lead times, schedule jobs, take payment, or upload files inside the chat. It directs those to the phone number, the quote page, or a person. This is on purpose. Keep it that way unless the owner approves a change.
