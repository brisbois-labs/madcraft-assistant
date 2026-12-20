# MadCraft Assistant - Setup and Implementation Guide

This guide is for the person who sets up and runs the chat assistant for MadCraft. Follow it in order. You do not need programming experience for steps 2, 3, 5, and 6.

For a quick overview of the project, the business facts, and the rules for any helper or LLM assistant, see [PROJECT-BRIEF.md](PROJECT-BRIEF.md).

> **Setup warning**
> The app is complete and tested, but it is **not live yet** until you do three things:
> 1. Set up **live email** (Resend or SMTP). Until then, alert emails are only saved as `.eml` files in `data/outbox/`.
> 2. **Deploy** the server to an HTTPS host with a persistent disk and set the environment variables.
> 3. Add the **one-line script tag** to madcraftfab.com so the chat button appears on the site.
>
> Do not send customers to the chat until all three are done and the go-live checklist at the end of this guide is checked.

---

## What the assistant does

The assistant is a rules-based chat filter. It has no AI vendor and no per-message cost.

- It shows Call, Text, Email, and Quote buttons at the top of the chat from the first second.
- It collects the order brief: service, material and thickness, quantity, timeline, and a phone or email. It also captures finish, file type, pickup or shipping, name, and company when the visitor gives them.
- It classifies each chat as **HOT**, **WARM**, **SUS**, or **OPEN**, and emails MadCraft sales for HOT, WARM, and SUS.
- It answers common MadCraft questions from madcraftfab.com facts (services, materials, thickness, files, lead time, shipping, finishes, payment, tolerance, and more).
- It marks a chat **Needs review** when the visitor gives an unclear answer twice. It saves the text and offers the phone button.
- It shows **Open now** or **Closed now** for Denver hours (Mon-Fri, 7 AM-4 PM Mountain Time).
- Staff read and manage every chat at `/admin` (the operator desk).

Full rules are in the main [README](../README.md#4-lead-filter-rules).

---

## What you need before you start

| Item | Who has it | Used for |
|---|---|---|
| A server or hosting account (Render, Railway, Fly.io, or a VPS) | MadCraft | Running the app |
| Access to Cloudflare DNS for `madcraftfab.com` | MadCraft | The `chat.madcraftfab.com` address and email DNS records |
| Access to edit the madcraftfab.com site template | MadCraft or web helper | Adding the one-line chat embed |
| Resend account **or** the `sales@madcraftfab.com` mailbox login | MadCraft | Live email alerts |
| A long private admin password | You choose | `/admin` login |

---

## Step 1 - Run it locally and try it

From the project folder (Windows Git Bash):

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000/` for the chat page and `http://127.0.0.1:5000/admin` for the operator desk.

- On first run, the app creates `data/` and prints the operator password. It is also saved in `data/admin_password.txt`.
- By default, email is in **outbox only** mode: alerts are saved to `data/outbox/*.eml` and logged in the desk.
- Run the tests before and after any change:

```bash
python -m unittest discover -s tests -v
```

---

## Step 2 - Set up live email alerts

Copy `.env.example` to `.env`. Choose **one** of the two options.

### Option A - Resend (recommended for a hosted server)

1. Create an account at https://resend.com.
2. Add the domain `madcraftfab.com` and add the DNS records Resend shows in Cloudflare (set them to **DNS only**, grey cloud).
3. Wait until the domain shows **Verified**.
4. Create an API key.
5. Put these lines in `.env`:

```env
MADCRAFT_EMAIL_PROVIDER=resend
MADCRAFT_RESEND_API_KEY=re_xxxxxxxxxxxxxxxx
MADCRAFT_EMAIL_FROM=MadCraft Chat <alerts@madcraftfab.com>
MADCRAFT_NOTIFY_EMAIL=sales@madcraftfab.com
```

The `From` address must be on the verified domain. An existing mailbox such as `sales@madcraftfab.com` also works after the domain is verified.

### Option B - SMTP through the shop mailbox

Use the existing mailbox or a dedicated one. For Google Workspace or Microsoft 365, create an **app password**. Do not use the normal login password and do not commit `.env`.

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

If the test fails with a connection error, the host may block outbound SMTP. Use Resend or another SMTP relay on port 587 or 465.

### Protect delivery (SPF, DKIM, DMARC)

The site already uses Cloudflare DNS. Add the records your email provider shows. Use **DNS only** (grey cloud) for these records.

- **SPF:** exactly one TXT record on `madcraftfab.com` that starts with `v=spf1`. Use the exact include values from Resend or the mailbox provider. Keep only one SPF record on the domain.
- **DKIM:** the TXT or CNAME records from Resend, Google Workspace, or Microsoft 365.
- **DMARC:** a TXT record on `_dmarc.madcraftfab.com` such as `v=DMARC1; p=none; rua=mailto:sales@madcraftfab.com`. Start with `p=none`. Check that alerts arrive, then move to `p=quarantine` when ready.

### Test delivery

Restart the app. Log in to `/admin` and click **Send test email** in the banner at the top.

- `sent` - live delivery works. The banner turns green.
- `outbox` or `failed` - the alert is saved in `data/outbox/`. Read the error text shown under the banner and in the email log.

Each alert email contains the chat record number, class, score, contact details, order brief, signals, the bot-unsure line (when present), and the full transcript. The visitor's email is set as `Reply-To` when given.

---

## Step 3 - Deploy the server

The app is one Python service: Flask + SQLite + one static widget. It needs one always-on instance, a persistent disk for `data/`, and HTTPS.

### Example: Render

1. Put this folder in a GitHub repository (public or private). Do not commit `.env` or `data/`.
2. In Render: **New > Web Service** and connect the repository.
3. Build command: `pip install -r requirements.txt`
4. Start command:
   ```
   gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 60
   ```
5. Add a **persistent disk** mounted at `/var/data`.
6. Add environment variables in Render (from `.env`):

| Variable | Value or note |
|---|---|
| `MADCRAFT_DATA_DIR` | `/var/data` |
| `MADCRAFT_PUBLIC_URL` | `https://chat.madcraftfab.com` |
| `MADCRAFT_ADMIN_PASSWORD` | A long private password for `/admin` |
| `MADCRAFT_SECRET_KEY` | A long random string |
| `MADCRAFT_NOTIFY_EMAIL` | `sales@madcraftfab.com` |
| `MADCRAFT_TRUST_PROXY` | `1` |
| `MADCRAFT_SECURE_COOKIES` | `1` |
| Email option settings | From Step 2 (Resend or SMTP) |

7. Health check path: `/healthz`
8. Use an **always-on** instance. A free instance that sleeps can miss the idle-chat email sweep and delay replies.
9. Add a custom domain `chat.madcraftfab.com` in Render. Add the DNS record it shows in Cloudflare as **DNS only** (grey cloud) unless you set up proxying for long requests correctly. DNS only is the simplest and keeps HTTPS from Render.
10. Redeploy after adding the domain and setting `MADCRAFT_PUBLIC_URL`.

### Docker option

```bash
docker build -t madcraft-chat .
docker run -d --name madcraft-chat -p 8000:8000 --env-file .env -v madcraft_data:/app/data madcraft-chat
```

### Hosting rules to remember

- Run **one** web process. The tested setting is `--workers 1 --threads 8`. This is plenty for a shop's chat volume and keeps the idle sweeper from running twice.
- SQLite lives in `data/chats.db`. Keep the persistent disk mounted at the same path across deploys.
- Keep `.env` private. Never commit it.

---

## Step 4 - Check the live setup

Do these checks in order after the deploy:

1. Open `https://chat.madcraftfab.com/healthz`. It must show:
   ```json
   {"ok": true, "service": "madcraft-assistant", "email_mode": "live"}
   ```
   If `email_mode` is `outbox`, live email is not configured or has an error. Fix `.env` before going on.
2. Open `https://chat.madcraftfab.com/` and send a test chat as a visitor. Use a real-looking job brief and your own phone or email.
3. Log in to `https://chat.madcraftfab.com/admin`. Confirm the record appears with the correct class (HOT, WARM, or SUS).
4. Click **Send test email** on the green banner. Confirm the email arrives at `sales@madcraftfab.com`.
5. Confirm the record number in the email matches the record in the desk.
6. Type a test message that the bot cannot understand (for example "asdf qwer") twice. Confirm the chat shows **Needs review** and the alert email says which answer the bot missed.

---

## Step 5 - Put the chat on madcraftfab.com

Add this one line just before `</body>` in the site's shared layout so the floating chat button appears on every page:

```html
<script src="https://chat.madcraftfab.com/widget.js" data-api="https://chat.madcraftfab.com" defer></script>
```

No iframe, no build step, and no CSS changes are needed. The widget uses Shadow DOM, so the site CSS cannot break it and its CSS cannot leak into the site.

- The chat button sits at the bottom-right and opens a 410 px panel (full-screen on phones).
- The backend already allows `https://madcraftfab.com` and `https://www.madcraftfab.com` (CORS). For another test domain, add it to `MADCRAFT_ALLOWED_ORIGINS`.
- `https://chat.madcraftfab.com/` itself is a branded inline chat page. You can link to it from an email or social post.
- Optional attributes:
  - `data-inline="true" data-target="#madcraft-chat"` - puts the chat inside a page container instead of a floating button.
  - `data-auto-open="true"` - opens the floating chat on page load.
- The widget loads Barlow, Barlow Condensed, and JetBrains Mono from Google Fonts to match the site. If the site's Content Security Policy blocks Google Fonts, add `fonts.googleapis.com` and `fonts.gstatic.com` to the style/font rules, or the widget falls back to Arial.
- The widget sends `chat_open`, `phone_click`, `email_click`, `sms_click`, and `generate_lead` through the site's existing `window.mcTrack` / Google Tag Manager. It also sends `window.mcLeadSource()` with the first chat message.

After adding the tag, open madcraftfab.com. Check that the chat button appears on desktop and phone and that a test chat reaches `/admin`.

---

## Step 6 - Train the staff on the operator desk

Share the `/admin` address and the operator password only with staff.

What the desk shows:

- **Counts** at the top: All, Hot, Warm, SUS, Open, Needs review. Click a card to filter.
- **Search:** record number, name, phone, email, company, service, material, page URL, or note.
- **Record view:** contact links, order brief, signals, bot-unsure tags, page and lead source, full transcript, internal note, and email log.
- **Buttons:** Mark contacted, Resend record, Reclassify (HOT / WARM / SUS) and re-email, Export CSV.
- **Auto-refresh:** the list and record refresh every 20 seconds while the tab is visible.

Daily routine for sales:

1. Open `/admin` in the morning.
2. Click **Hot** first. Call or text HOT leads at once.
3. Check **Needs review** and read the note for any answer the bot missed.
4. Add an internal note after contact and click **Mark contacted**.
5. Each alert email also carries the record number so it can be found in the desk.

Staff safety rules:

- The visitor-facing chat never says HOT, WARM, or SUS. Keep those labels inside the desk and alert emails.
- The bot does not quote prices or promise lead times. MadCraft confirms both.
- Delete old records when they are no longer needed (privacy).

---

## Step 7 - Backups and maintenance

- Back up `data/` regularly: copy `chats.db` and the `outbox/` folder from the persistent disk to secure storage (for example a weekly copy).
- Keep the admin password and API keys out of email and chat. Store them in the hosting dashboard or a password manager.
- Check `/healthz` after each deploy: `ok: true` and `email_mode: live`.
- Run `python -m unittest discover -s tests -v` after any code change.
- Check email deliverability once a quarter: send a test email from `/admin` and confirm it arrives in the inbox, not spam.

---

## Go-live checklist

- [ ] `.env` has `MADCRAFT_ADMIN_PASSWORD`, `MADCRAFT_SECRET_KEY`, and `MADCRAFT_PUBLIC_URL`
- [ ] Live email option is set (Resend or SMTP) and the test email arrives at `sales@madcraftfab.com`
- [ ] SPF, DKIM, and DMARC records are added in Cloudflare
- [ ] The server is deployed on an always-on instance with HTTPS and a persistent disk
- [ ] `https://chat.madcraftfab.com/healthz` shows `"ok": true` and `"email_mode": "live"`
- [ ] A test chat produces a record in `/admin` and an alert email with the same record number
- [ ] The one-line script tag is on madcraftfab.com and the chat button shows on desktop and phone
- [ ] Staff know the `/admin` password and the daily routine above
- [ ] A backup routine for `data/` is agreed

---

## Troubleshooting

| Problem | What to check |
|---|---|
| Banner says "Email delivery is not set up yet" | Add the Resend or SMTP values to `.env`, restart, then send a test email |
| `/healthz` shows `email_mode: outbox` | Same as above. The email option is missing or the provider name is wrong |
| Test email is `failed` | Read the error under the banner. Check the API key, sender domain, or SMTP password/app password |
| Alert email goes to spam | Check SPF, DKIM, and DMARC records and open the full email headers |
| Chat widget does not appear on the site | Check the script tag is before `</body>`, the host is reachable, and the browser console shows no blocked request. Check CSP rules for `chat.madcraftfab.com` |
| Chat panel opens but shows "I could not reach the chat server" | Check `data-api` in the script tag, `/healthz`, and that the site origin is in `MADCRAFT_ALLOWED_ORIGINS`. The visitor can use the Try again button |
| Admin page says "Too many login attempts" | Wait a few minutes and try again |
| No email sent for a short chat like "hello" | Expected. A one-turn greeting with no project info is closed without an email |
| Data is gone after a deploy | The persistent disk is missing or `MADCRAFT_DATA_DIR` is wrong |

---

## Recommended further advancements

See [ROADMAP.md](ROADMAP.md) for the full lists: visitor experience polish, production readiness items, and advanced goals for later work. The top items are:

1. Visitor polish: tap-to-call phone numbers and emails in replies, a review card before send, a clear "automated assistant" line, a long-message warning, and a once-per-session launcher tip.
2. Production readiness: self-host or drop the Google Fonts load, browser-test the retry chip and focus trap, test on a real phone, monitor `/healthz`, and add a backup script with one restore test.
3. A date filter and a retention rule in the desk.
4. In-chat file upload, or a short link that sends the visitor to `/quote` with the chat record attached.
5. SMS alerts for HOT leads and a simple analytics view (lead sources, hot rate, drop-off question).
6. Automated tests for more real customer questions.
