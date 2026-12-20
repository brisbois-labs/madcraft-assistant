# MadCraft Assistant

A custom chat assistant and lead filter for **MadCraft Design and Fabrication** (madcraftfab.com).

- **Address:** 4444 York St, Denver, CO 80216
- **Phone:** (720) 573-6983 (call or text)
- **Email:** sales@madcraftfab.com
- **Hours:** Monday-Friday, 7 AM-4 PM (closed weekends)

This project is a standalone build for MadCraft. Early prototype files are kept in `legacy/` for reference only and are not part of the app.

---

> **Setup warning - read before going live**
>
> This is a tested local build. It is **not live yet**. Three things are still needed before customers use it:
>
> 1. **Live email alerts.** Without Resend or SMTP settings in `.env`, alerts are only saved to `data/outbox/*.eml` and the desk shows an "Email delivery is not set up yet" warning.
> 2. **A deployed HTTPS server** with a persistent disk and environment variables (see section 2).
> 3. **The one-line script tag** on madcraftfab.com (see section 3).
>
> Check `/healthz` after the deploy: it must show `"ok": true` and `"email_mode": "live"`.
>
> **New to this project?** Read the short [Project Brief](docs/PROJECT-BRIEF.md) for Brennan and any helper or LLM assistant. Then read the step-by-step [Setup and Implementation Guide](docs/SETUP.md) for the full go-live checklist, staff training, backups, and troubleshooting. See [Roadmap and Advanced Goals](docs/ROADMAP.md) for polish items and planned future work.

---

## What it does

1. **Offers the fastest service at once.** A call bar sits at the top of the chat from the first second: **Call (720) 573-6983**, Text, Email, and a link to the quote tool.
2. **Organizes the order.** The assistant collects service, material and thickness, quantity, timeline, and a phone or email. It also captures finish, file type, pickup or shipping, name, and company when given.
3. **Filters every chat.**
   - **HOT lead:** the visitor has a real job brief with contact details, or asks for a call or a person. The call bar turns into a dark **HOT LEAD - call now** bar. MadCraft gets a `HOT LEAD Chat Record Number -- MCF-...` email at once.
   - **WARM lead:** real project details, but not a hot lead yet. The record is emailed as `WARM LEAD Chat Record Number -- MCF-...` when the brief is complete or the chat ends.
   - **SUS:** spam, tests, abuse, unrelated messages, or low-intent chats. MadCraft gets an email with the exact subject **`SUS Chat Record Number -- MCF-...`**. The visitor never sees the word "SUS".
   - **OPEN:** in progress. No email yet.
4. **Stops repeating itself.** If the visitor gives an unclear answer twice in a row, the bot stops asking the same question. It saves the message as a note, offers the phone button and quote link, and marks the chat **Bot not sure** for staff review. The alert email also tells Sales which answer the bot missed.
5. **Shows Denver open/closed status.** The chat header and call bar show **Open now** or **Closed now** for Monday-Friday, 7 AM-4 PM Mountain Time. After hours, the chat also says when the team returns and still shows the call buttons.
6. **Answers real questions.** Services, materials, thickness limits, files, lead time, minimum order, shipping, finishes, payment, portal, tolerance, PEM hardware, welding, bending, laser, and company facts, all taken from madcraftfab.com.
7. **Gives MadCraft a simple operator desk.** Open `/admin` to see HOT, WARM, SUS, open, and **Needs review** chats, read transcripts, call or email the visitor, add notes, resend or reclassify records, and export CSV.
8. **Embeds with one line.** Add one script tag to madcraftfab.com to show the floating chat button on every page.
9. **Uses no AI vendor.** The assistant is rules-based: no API keys, no per-message cost, no invented prices. MadCraft confirms every price and lead time.

---

## Run it now (local)

Windows Git Bash from this folder:

```bash
pip install -r requirements.txt
python app.py
```

Open:

- Chat page: http://127.0.0.1:5000/
- Operator desk: http://127.0.0.1:5000/admin

On first run the app creates `data/` and prints the generated operator password. It is also saved in `data/admin_password.txt`. Set `MADCRAFT_ADMIN_PASSWORD` in `.env` to choose your own password.

By default, email delivery is **outbox only**: every HOT, WARM, and SUS alert is saved as an `.eml` file in `data/outbox/` and logged in the desk. Nothing is lost, but live email needs the setup below.

Run the tests:

```bash
python -m unittest discover -s tests -v
```

---

## 1. Set up live email alerts

Copy `.env.example` to `.env` and choose **one** option.

### Option A: Resend (recommended for a hosted server)

1. Create a Resend account at https://resend.com.
2. Add and verify the domain `madcraftfab.com` (add the DNS records Resend shows).
3. Create an API key.
4. Put these lines in `.env`:

```env
MADCRAFT_EMAIL_PROVIDER=resend
MADCRAFT_RESEND_API_KEY=re_xxxxxxxxxxxxxxxx
MADCRAFT_EMAIL_FROM=MadCraft Chat <alerts@madcraftfab.com>
MADCRAFT_NOTIFY_EMAIL=sales@madcraftfab.com
```

`alerts@madcraftfab.com` must be an allowed sender on the verified domain. You can use an existing mailbox such as `sales@madcraftfab.com` as the `From` address if the domain is verified.

### Option B: SMTP through the shop's mailbox

Use the existing mailbox, or a dedicated mailbox. For Google Workspace or Microsoft 365, create an **app password** (do not use the normal login password, and do not commit `.env`).

```env
MADCRAFT_EMAIL_PROVIDER=smtp
MADCRAFT_SMTP_HOST=smtp.gmail.com
MADCRAFT_SMTP_PORT=587
MADCRAFT_SMTP_USER=sales@madcraftfab.com
MADCRAFT_SMTP_PASSWORD=your-app-password
MADCRAFT_SMTP_STARTTLS=true
MADCRAFT_SMTP_SSL=false
MADCRAFT_EMAIL_FROM=MadCraft Chat <sales@madcraftfab.com>
MADCRAFT_NOTIFY_EMAIL=sales@madcraftfab.com
```

Some hosts block outbound SMTP ports. If the test fails with a connection error, use Resend or another SMTP relay on port 587/465.

### Keep alerts out of the spam folder (SPF, DKIM, DMARC)

Add the DNS records that your email provider shows. In Cloudflare, use **DNS only** (grey cloud) for these records.

- **SPF:** one TXT record on `madcraftfab.com` that starts with `v=spf1`. Use the exact include values from Resend or your mailbox provider. Keep only one SPF record on the domain.
- **DKIM:** the TXT or CNAME records from Resend, Google Workspace, or Microsoft 365. Resend shows these when you verify the domain; Google Workspace and Microsoft 365 show them in the admin console.
- **DMARC:** a TXT record on `_dmarc.madcraftfab.com` such as `v=DMARC1; p=none; rua=mailto:sales@madcraftfab.com`. Start with `p=none`, check that alerts arrive, then move to `p=quarantine` when you are ready.

If MadCraft already uses Google Workspace or Microsoft 365 for `sales@madcraftfab.com`, SPF and DKIM are often already in place. Add DKIM in the mailbox admin console and add the DMARC record. After you send the test email from `/admin`, open the full email headers and confirm `spf=pass`, `dkim=pass`, and `dmarc=pass`.

### Check delivery

Restart the app, log in to `/admin`, and click **Send test email** in the green/yellow banner. The result appears under the banner.

- `sent` - live delivery works.
- `outbox` or `failed` - the alert is still saved in `data/outbox/`. The error text is shown in the desk and in the email log.

Each alert email contains the chat record number, class, score, contact details, order brief, signals, and the full transcript. The visitor's email is set as `Reply-To` when given.

---

## 2. Deploy for business use

The app is a single Python service: Flask + SQLite + a static widget. It needs one always-on instance, a persistent disk for `data/`, and HTTPS. Any Python host works (Render, Railway, Fly.io, a VPS, etc.). Example with **Render**:

1. Put this folder in a private GitHub repository (do not commit `.env` or `data/`).
2. In Render: **New > Web Service**, connect the repo.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 60`
5. Add a **persistent disk** mounted at `/var/data` and set `MADCRAFT_DATA_DIR=/var/data`.
6. Add environment variables from `.env` (at minimum: `MADCRAFT_PUBLIC_URL`, `MADCRAFT_ADMIN_PASSWORD`, `MADCRAFT_SECRET_KEY`, `MADCRAFT_NOTIFY_EMAIL`, and one email option). Also add:
   - `MADCRAFT_TRUST_PROXY=1`
   - `MADCRAFT_SECURE_COOKIES=1`
7. Health check path: `/healthz`.
8. Use an always-on instance for business use. A sleeping free instance can miss the idle-chat email sweep and delay replies.
9. Add a custom domain such as `chat.madcraftfab.com` in Render, then add the DNS record it shows in Cloudflare (the MadCraft site uses Cloudflare DNS). Use the **DNS only** (grey cloud) record unless you configure Cloudflare proxying for WebSockets/long requests correctly; DNS only is the simplest and keeps HTTPS via Render.
10. Set `MADCRAFT_PUBLIC_URL=https://chat.madcraftfab.com` and redeploy.
11. Check `https://chat.madcraftfab.com/healthz`. It must show `{"ok": true, "service": "madcraft-assistant", "email_mode": "live"}`. If `email_mode` is `outbox`, live email is not configured yet.

For the full checklist, staff training, backup routine, and troubleshooting table, see [docs/SETUP.md](docs/SETUP.md).

Docker is also included:

```bash
docker build -t madcraft-chat .
docker run -d --name madcraft-chat -p 8000:8000 --env-file .env -v madcraft_data:/app/data madcraft-chat
```

Notes:

- Run **one** web worker so the idle-chat sweeper does not run twice. `--workers 1 --threads 8` is the tested setting and is plenty for a shop's chat volume.
- SQLite lives in `data/chats.db`. Keep the persistent disk mounted at the same path across deploys.
- Back up `data/` regularly (copy `chats.db` and `outbox/`).
- Run the service on HTTPS. The admin cookie is set to HTTPS-only when `MADCRAFT_SECURE_COOKIES=1`.

---

## 3. Put the chat on madcraftfab.com

Add this one line just before `</body>` in the site's shared template/layout so the floating chat button appears on every page:

```html
<script src="https://chat.madcraftfab.com/widget.js" data-api="https://chat.madcraftfab.com" defer></script>
```

That is all. No iframe, no build step, and no CSS changes are needed. The widget uses Shadow DOM, so the site's CSS cannot break it and its CSS cannot leak into the site.

- The chat button sits at the bottom-right and opens a 410 px panel (full-screen on phones).
- The backend already allows `https://madcraftfab.com` and `https://www.madcraftfab.com` to call the API (CORS). If the site is tested on another domain, add it to `MADCRAFT_ALLOWED_ORIGINS` in `.env`.
- `https://chat.madcraftfab.com/` itself shows a branded inline chat page. You can link to it from an email or social post, or use it as a standalone "chat with the shop" page.
- If the widget runs on the same domain as the API, omit `data-api`; it derives the API address from the script URL.
- Optional attributes: `data-inline="true" data-target="#madcraft-chat"` renders the chat inside a container instead of as a floating button (the bundled `/` page does this).
- The widget records `chat_open`, `phone_click`, `email_click`, `sms_click`, and `generate_lead` through the site's existing `window.mcTrack` / Google Tag Manager. It also sends `window.mcLeadSource()` with the first chat message, so the record in the desk shows where the visitor came from.

The widget loads Barlow, Barlow Condensed, and JetBrains Mono from Google Fonts to match the site. If the site blocks Google Fonts with a Content Security Policy, add `fonts.googleapis.com` and `fonts.gstatic.com` to the font/style rules, or the widget falls back to Arial.

---

## 4. Lead filter rules

The visitor-facing chat never says "SUS", "HOT", or "WARM". Those labels are only in the desk and alert emails.

### Score

| Signal | Points |
|---|---|
| Phone number | +1 |
| Email | +1 |
| Both phone and email | +1 |
| Service identified | +1 |
| Material specified | +1 |
| Quantity specified | +1 |
| Quantity 10+ or recurring/production order | +1 |
| Timeline "Rush" (rush, ASAP, today, tomorrow, this week, by weekday) | +2 |
| Timeline "Next 2-4 weeks" | +1 |
| Timeline "Flexible" | 0 |
| Complete brief (service, material, quantity, timeline, and contact or contact declined) | +1 |
| File or drawing ready | +1 |
| Business buyer signal | +1 |
| Quote / price / buy intent | +1 |
| Asked for a call or a person | +2 |

### Classes

- **HOT:** has a phone or email and score is 6 or more; **or** the visitor asks for a call or a person and gives contact or project info; **or** no contact yet but score is 7 or more with service, quantity, and timeline. The widget shows the HOT call bar and the HOT alert email is sent once.
- **WARM:** real project info (service, material, quantity, part, timeline, file, etc.), but not hot. The WARM alert is sent when the brief is complete or when the chat ends.
- **SUS:** any hard flag (abuse, test, gibberish, unrelated spam such as crypto or loans) **or** two soft flags (low intent such as "just looking", plus three or more turns with no project info). The SUS alert is sent once with subject `SUS Chat Record Number -- MCF-...`.
- **OPEN:** active chat without enough information yet.
- **Closed with no email:** a one-turn greeting such as "hello" that is never followed up. This avoids an email for every accidental open. Two or more turns with no real project info become SUS when the chat ends.

### When records are emailed

1. Immediately when a chat becomes HOT or SUS.
2. When a WARM brief is complete, or when a chat with real info ends.
3. When the visitor clicks **Done - send my brief** (or **Done - send my note** after a bot handoff), or types "done" or "bye" at the summary or handoff step.
4. When a chat is idle for 15 minutes (`MADCRAFT_IDLE_MINUTES`), a background sweeper closes it and emails the record if it qualifies.
5. The operator can resend or reclassify and re-email a record from the desk.

Record numbers look like `MCF-20261220-0001` (local server date plus a daily counter).

---

## 5. Operator desk (`/admin`)

- **Log in** with `MADCRAFT_ADMIN_PASSWORD`, or the generated password in `data/admin_password.txt`.
- **Counts** at the top: All, Hot, Warm, SUS, Open, Needs review. Click a card to filter.
- **Search** by record number, name, phone, email, company, service, material, page URL, or internal note.
- **Open a record** to see:
  - Contact links (click to call or email)
  - Order brief
  - Signals and SUS/soft flags
  - **Bot not sure** tags when the bot did not understand an answer (the chat also appears under **Needs review**)
  - Page and lead source
  - Full transcript
  - Internal note (not shown to the visitor)
  - Email log with status (`sent`, `outbox`, `failed`) and the `.eml` file path when saved
- **Buttons:** Mark contacted, Resend record, Reclassify (HOT / WARM / SUS) and re-email, Export CSV.
- **Auto-refresh:** the list and the selected record refresh every 20 seconds while the tab is visible. Typing in a note pauses the detail refresh so nothing is overwritten.

Security: admin login uses a signed, HTTP-only session cookie; admin changes require a CSRF token; login attempts are rate-limited; chat messages are rate-limited per IP (30/minute by default); the API only allows listed origins; the public widget only reads and writes its own session and never sees other records. There is one operator password and no separate user accounts, so share it only with staff.

---

## 6. Files and data

| Path | Purpose |
|---|---|
| `app.py` | Flask app, chat API, email alerts, admin API, idle sweeper |
| `bot.py` | Conversation flow, order brief, FAQ answers, HOT/WARM/SUS scoring |
| `store.py` | SQLite storage (`chats`, `messages`, `email_log`) |
| `mailer.py` | Resend / SMTP / outbox email delivery |
| `static/widget.js` | Embeddable floating chat widget and styles |
| `templates/index.html` | Branded chat page with inline chat |
| `templates/admin_login.html` | Operator login |
| `templates/admin.html` | Operator desk |
| `tests/test_chat.py` | Focused tests for bot, API, email, hours, handoff, and admin |
| `docs/SETUP.md` | Step-by-step setup, go-live checklist, staff routine, backups, troubleshooting |
| `docs/ROADMAP.md` | Polish backlog and advanced goals written down for later work |
| `docs/PROJECT-BRIEF.md` | Short project brief for Brennan, staff, and any helper or LLM assistant |
| `.env.example` | All settings with comments |
| `Dockerfile`, `Procfile`, `requirements.txt` | Deployment |
| `data/chats.db` | Runtime database (created on first run; do not commit) |
| `data/outbox/` | `.eml` backup copies of alerts when live email is not set or fails |
| `data/admin_password.txt` | Generated local admin password if no env password is set |
| `data/secret.key` | Generated session secret if no env secret is set |
| `legacy/` | Archived early prototype files, kept for reference only |

Privacy: chats can contain names, phone numbers, and email addresses. The widget tells visitors the details are used only to quote the job. Do not commit the `data/` folder. Delete old records when they are no longer needed, and keep the admin password private.

---

## 7. Customize

- **Business facts, phone, email, hours, links:** `BUSINESS` at the top of `bot.py`.
- **FAQ answers and services:** `faq_answer()` in `bot.py` (source facts came from madcraftfab.com/services, /faq, /about, /contact, and /quote).
- **Questions and order flow:** `_question_for()`, `_merge()`, `_score_and_classify()` in `bot.py`.
- **Widget text, colors, and phone links:** constants and `CSS` at the top of `static/widget.js`.
- **Landing page:** `templates/index.html`.
- **Tests:** `python -m unittest discover -s tests -v`.

Changing the HOT threshold or adding fields is safe if you rerun the tests. Update or add tests when you change scoring.

---

## 8. Current status and limits

- Built and tested locally. **Not deployed yet** - deployment needs the MadCraft hosting account and DNS access, and live email needs the mailbox or Resend credentials.
- Email delivery is in **outbox mode** until SMTP or Resend is set in `.env`. The alert emails are written to `data/outbox/` and logged, but are not sent until live email is configured.
- The assistant is deterministic, not an LLM. It handles the documented MadCraft services and FAQ well. It will not invent answers to unusual technical questions; it directs those to the team or the phone number.
- File upload happens on madcraftfab.com/quote, not inside the chat. The chat links to the quote tool and records the file type the visitor says they have.
- Text and email buttons open the visitor's phone SMS app or email app. The app does not send SMS itself.
- The assistant does not take payment or promise a price or lead time. MadCraft confirms both.

---

## 9. Docs

- [docs/PROJECT-BRIEF.md](docs/PROJECT-BRIEF.md) - the short brief: what the app is, business facts, status, hard rules, and next steps for Brennan and any helper or LLM assistant.
- [docs/SETUP.md](docs/SETUP.md) - how to implement the chat for MadCraft, check the live setup, train staff, back up data, and fix common problems.
- [docs/ROADMAP.md](docs/ROADMAP.md) - visitor experience polish, production readiness items, and advanced goals for later work.
