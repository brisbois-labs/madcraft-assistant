"""Focused tests for the MadCraft assistant, API, email alerts, and admin desk."""

import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TMP_DIR = tempfile.mkdtemp(prefix="madcraft-test-")
os.environ["MADCRAFT_DATA_DIR"] = TMP_DIR
os.environ["MADCRAFT_DISABLE_SWEEPER"] = "1"
os.environ["MADCRAFT_ADMIN_PASSWORD"] = "test-password"
os.environ["MADCRAFT_EMAIL_PROVIDER"] = "outbox"
os.environ["MADCRAFT_NOTIFY_EMAIL"] = "sales@madcraftfab.com"
os.environ["MADCRAFT_PUBLIC_URL"] = "https://chat.example.test"
os.environ.pop("MADCRAFT_RESEND_API_KEY", None)
os.environ.pop("MADCRAFT_SMTP_HOST", None)

from app import app, business_status, limiter, mailer, store  # noqa: E402
from bot import MadCraftBot, normalize_text  # noqa: E402


class BotTests(unittest.TestCase):
    def setUp(self):
        self.bot = MadCraftBot()

    def test_measurement_and_contact_extraction(self):
        bot = self.bot
        self.assertEqual(bot.extract_thickness('1/4" mild steel'), "1/4 in")
        self.assertEqual(bot.extract_thickness("quarter inch plate"), "1/4 in")
        self.assertEqual(bot.extract_thickness("6mm aluminum"), "6 mm")
        self.assertEqual(bot.extract_phone("Call me at (303) 555-0123."), "(303) 555-0123")
        self.assertEqual(bot.extract_phone("+1 720 555 0199"), "(720) 555-0199")
        self.assertEqual(bot.extract_email("Email JOHN@ACME.COM please"), "john@acme.com")
        self.assertIn("Stainless steel", bot.extract_material("304 stainless"))
        self.assertNotIn("Mild steel", bot.extract_material("304 stainless steel"))
        self.assertEqual(bot.extract_material("aluminum 6061"), ["Aluminum"])
        self.assertEqual(bot.extract_quantity("need 50 brackets", pending=False), 50)
        self.assertEqual(bot.extract_quantity("qty: 12", pending=False), 12)
        self.assertEqual(bot.extract_quantity("a couple", pending=True), 2)
        self.assertIsNone(bot.extract_quantity("5x10 sheet, 1/4 in", pending=False))
        self.assertEqual(bot.extract_timeline("need these by Friday"), "Rush")
        self.assertEqual(bot.extract_timeline("in 2 weeks"), "Next 2-4 weeks")
        self.assertEqual(bot.extract_timeline("no rush"), "Flexible")

    def test_service_not_taken_from_company_name(self):
        state = self.bot.new_state()
        state["slots"].update({"service": "Laser cutting", "material": "Mild steel", "quantity": "50", "timeline": "Rush"})
        state["pending"] = "contact"
        out = self.bot.respond("John Smith at Acme Fabrication, john@acme.com, 303-555-0123", state)
        slots = out["state"]["slots"]
        self.assertEqual(slots["service"], "Laser cutting")
        self.assertEqual(slots["company"], "Acme Fabrication")
        self.assertEqual(slots["contact_name"], "John Smith")
        self.assertEqual(out["state"]["lead_class"], "hot")
        self.assertEqual(out["action"]["type"], "hot_lead")
        self.assertIn("Contact: John Smith, Acme Fabrication, (303) 555-0123, john@acme.com", out["reply"])

    def test_first_turn_not_sure_moves_to_material(self):
        out = self.bot.respond("Not sure", None)
        self.assertEqual(out["state"]["slots"]["service"], "Needs help choosing")
        self.assertIn("What material and thickness", out["reply"])

    def test_faq_answers(self):
        out = self.bot.respond("Do you ship?", None)
        self.assertIn("We also ship", out["reply"])
        self.assertIn("4444 York St", out["reply"])
        out = self.bot.respond("What file formats do you accept?", out["state"])
        self.assertIn("DXF is preferred", out["reply"])
        out = self.bot.respond("What are your hours?", out["state"])
        self.assertIn("Monday-Friday", out["reply"])
        out = self.bot.respond("Do you weld stainless?", out["state"])
        self.assertIn("MIG and TIG", out["reply"])
        out = self.bot.respond("What materials can you laser cut?", out["state"])
        self.assertIn("mild steel, HSLA steel, stainless", out["reply"])

    def test_call_request_with_phone_is_hot(self):
        out = self.bot.respond("Can you call me? 720-555-0123", None)
        self.assertEqual(out["state"]["lead_class"], "hot")
        self.assertIsNotNone(out["action"])
        self.assertIn("MadCraft will contact you at (720) 555-0123", out["reply"])
        self.assertIn("What do you need done", out["reply"])

    def test_spam_and_low_intent_flags(self):
        out = self.bot.respond("test", None)
        self.assertEqual(out["state"]["lead_class"], "sus")
        self.assertIn("test", out["state"]["sus_flags"])
        self.assertNotIn("SUS", out["reply"])
        out = self.bot.respond("just looking", None)
        self.assertNotEqual(out["state"]["lead_class"], "sus")
        out = self.bot.respond("just looking around", out["state"])
        self.assertEqual(out["state"]["lead_class"], "sus")
        out = self.bot.respond("I want to buy bitcoin", None)
        self.assertEqual(out["state"]["lead_class"], "sus")

    def test_two_unclear_answers_trigger_handoff(self):
        first = self.bot.respond("hello", None)
        state = first["state"]
        self.assertEqual(state["pending"], "service")

        miss1 = self.bot.respond("We have a big idea", state)
        state = miss1["state"]
        self.assertIn("I didn't catch that", miss1["reply"])
        self.assertFalse(state["flags"]["handoff"])
        self.assertEqual(state["pending"], "service")

        miss2 = self.bot.respond("It is still a secret", state)
        state = miss2["state"]
        self.assertTrue(state["flags"]["handoff"])
        self.assertTrue(state["flags"]["bot_unsure"])
        self.assertEqual(state["unsure_fields"], ["service"])
        self.assertEqual(state["pending"], "")
        self.assertIn("I may not have understood that", miss2["reply"])
        self.assertIn("It is still a secret", state["slots"]["notes"])
        self.assertNotIn("What do you need done", miss2["reply"])
        quick = miss2["quick_replies"]
        self.assertTrue(any(q.get("kind") == "call" and q.get("href", "").startswith("tel:") for q in quick))
        self.assertTrue(any(q.get("kind") == "link" for q in quick))

        # Later messages become notes instead of a repeated question, and "done" ends the chat.
        more = self.bot.respond("We also need a quote for brackets", state)
        state = more["state"]
        self.assertNotIn("What do you need done", more["reply"])
        self.assertIn("call or text", more["reply"].lower())
        ended = self.bot.respond("done", state)
        self.assertTrue(ended["state"]["flags"]["ended"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with limiter._lock:
            limiter._hits.clear()
        self._orig_testing = app.config.get("TESTING")
        app.config["TESTING"] = True

    def tearDown(self):
        app.config["TESTING"] = self._orig_testing

    def chat(self, message, session_id=None, headers=None):
        payload = {"message": message, "page_url": "https://madcraftfab.com/quote",
                   "referrer": "https://www.google.com/", "lead_source": "{\"utm_source\":\"google\"}"}
        if session_id:
            payload["session_id"] = session_id
        return self.client.post("/api/chat", json=payload, headers=headers or {})

    def new_chat(self):
        resp = self.chat("hello")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        return data["session_id"], data

    def test_hot_lead_flow_saves_brief_and_sends_one_hot_email(self):
        sid, data = self.new_chat()
        self.assertIn("fastest service", data["reply"].lower())
        self.assertIn("What do you need done", data["reply"])
        chat = store.get_chat(sid)
        self.assertEqual(store.get_emails(sid), [])

        turns = [
            ("Laser cutting", "material and thickness"),
            ("1/4 in mild steel", "How many parts"),
            ("50", "When do you need"),
            ("Rush", "best phone number or email"),
        ]
        for message, expected in turns:
            resp = self.chat(message, sid)
            self.assertEqual(resp.status_code, 200)
            body = resp.get_json()
            self.assertIn(expected.lower(), body["reply"].lower(), msg=message)

        resp = self.chat("John Smith at Acme Fabrication, john@acme.com, 303-555-0123, DXF ready, pickup", sid)
        body = resp.get_json()
        self.assertTrue(body["hot"])
        self.assertEqual(body["action"]["type"], "hot_lead")
        self.assertIn("Order brief", body["reply"])
        self.assertIn("HOT lead", body["reply"])
        self.assertIn("Laser cutting", body["reply"])
        self.assertNotIn("General fabrication", body["reply"])
        self.assertEqual(body["session_id"], sid)

        chat = store.get_chat(sid)
        self.assertEqual(chat["status"], "hot")
        self.assertEqual(chat["lead_class"], "hot")
        self.assertGreaterEqual(chat["score"], 10)
        emails = store.get_emails(sid)
        self.assertEqual(len(emails), 1)
        self.assertEqual(emails[0]["kind"], "hot")
        self.assertEqual(emails[0]["status"], "outbox")
        self.assertEqual(emails[0]["to_addr"], "sales@madcraftfab.com")
        self.assertRegex(emails[0]["subject"], r"^HOT LEAD Chat Record Number -- MCF-\d{8}-\d{4}$")
        self.assertTrue(Path(emails[0]["file_path"]).exists())
        eml = Path(emails[0]["file_path"]).read_text(encoding="utf-8", errors="replace")
        self.assertIn("HOT LEAD Chat Record Number --", eml)
        self.assertIn("Visitor:", eml)
        self.assertIn("MadCraft Assistant:", eml)
        self.assertIn("john@acme.com", eml)

        # Ending the chat and sending more messages must not create a second HOT email.
        end = self.client.post("/api/chat/end", json={"session_id": sid}).get_json()
        self.assertTrue(end["ok"])
        self.assertEqual(len(store.get_emails(sid)), 1)
        self.assertTrue(store.get_chat(sid)["state"]["flags"]["ended"])

        # A message after the end starts a new record.
        resp = self.chat("hello", sid)
        new_data = resp.get_json()
        self.assertNotEqual(new_data["session_id"], sid)

        # History endpoint restores messages and hot action for the old record.
        hist = self.client.get(f"/api/chat/{sid}").get_json()
        self.assertTrue(hist["hot"])
        self.assertTrue(hist["ended"])
        self.assertGreaterEqual(len(hist["messages"]), 10)
        self.assertEqual(hist["messages"][0]["role"], "visitor")

    def test_sus_test_chat_gets_exact_subject_and_no_duplicate(self):
        resp = self.chat("test")
        body = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(body["hot"])
        self.assertNotIn("SUS", body["reply"])
        sid = body["session_id"]
        chat = store.get_chat(sid)
        self.assertEqual(chat["status"], "sus")
        self.assertEqual(chat["lead_class"], "sus")
        emails = store.get_emails(sid)
        self.assertEqual(len(emails), 1)
        self.assertEqual(emails[0]["kind"], "sus")
        self.assertEqual(emails[0]["status"], "outbox")
        self.assertRegex(emails[0]["subject"], r"^SUS Chat Record Number -- MCF-\d{8}-\d{4}$")
        self.assertTrue(Path(emails[0]["file_path"]).exists())
        eml = Path(emails[0]["file_path"]).read_text(encoding="utf-8", errors="replace")
        self.assertIn("SUS Chat Record Number --", eml)
        self.assertIn("This chat did not look like a serious MadCraft lead.", eml)

        # More spam in the same record does not send more emails.
        self.chat("asdfasdf", sid)
        self.assertEqual(len(store.get_emails(sid)), 1)

    def test_low_intent_becomes_sus_on_second_signal(self):
        sid, _ = self.new_chat()
        self.assertEqual(store.get_emails(sid), [])
        resp = self.chat("just looking around", sid)
        self.assertFalse(resp.get_json()["hot"])
        chat = store.get_chat(sid)
        self.assertEqual(chat["lead_class"], "sus")
        emails = store.get_emails(sid)
        self.assertEqual(len(emails), 1)
        self.assertRegex(emails[0]["subject"], r"^SUS Chat Record Number -- ")

    def test_warm_lead_gets_warm_email(self):
        sid, _ = self.new_chat()
        for msg in ["Laser cutting", "Aluminum", "3", "Flexible"]:
            self.chat(msg, sid)
        resp = self.chat("bob@example.com", sid)
        body = resp.get_json()
        self.assertFalse(body["hot"])
        self.assertIn("Order brief", body["reply"])
        chat = store.get_chat(sid)
        self.assertEqual(chat["lead_class"], "warm")
        emails = store.get_emails(sid)
        self.assertEqual(len(emails), 1)
        self.assertEqual(emails[0]["kind"], "warm")
        self.assertRegex(emails[0]["subject"], r"^WARM LEAD Chat Record Number -- ")

    def test_finalize_idle_style_chat_sends_warm_record_without_contact(self):
        sid, _ = self.new_chat()
        for msg in ["Laser cutting", "1/4 in mild steel", "20", "Rush"]:
            self.chat(msg, sid)
        self.assertEqual(store.get_emails(sid), [])
        end = self.client.post("/api/chat/end", json={"session_id": sid}).get_json()
        self.assertTrue(end["ok"])
        chat = store.get_chat(sid)
        self.assertEqual(chat["lead_class"], "warm")
        emails = store.get_emails(sid)
        self.assertEqual(len(emails), 1)
        self.assertEqual(emails[0]["kind"], "warm")
        eml = Path(emails[0]["file_path"]).read_text(encoding="utf-8", errors="replace")
        self.assertIn("No contact details left.", eml)
        self.assertIn("best phone number or email", eml)

    def test_call_request_sends_hot_email_immediately(self):
        resp = self.chat("Can you call me? 720-555-0123")
        body = resp.get_json()
        self.assertTrue(body["hot"])
        sid = body["session_id"]
        self.assertEqual(store.get_chat(sid)["lead_class"], "hot")
        emails = store.get_emails(sid)
        self.assertEqual(len(emails), 1)
        self.assertEqual(emails[0]["kind"], "hot")

    def test_cors_only_for_allowed_origins(self):
        resp = self.chat("hello", headers={"Origin": "https://madcraftfab.com"})
        self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "https://madcraftfab.com")
        resp = self.chat("hello", headers={"Origin": "https://evil.example"})
        self.assertIsNone(resp.headers.get("Access-Control-Allow-Origin"))
        pre = self.client.options("/api/chat", headers={"Origin": "https://madcraftfab.com", "Access-Control-Request-Method": "POST"})
        self.assertEqual(pre.status_code, 204)
        self.assertEqual(pre.headers.get("Access-Control-Allow-Origin"), "https://madcraftfab.com")

    def test_status_endpoint_and_hours(self):
        tz = ZoneInfo("America/Denver")
        open_time = business_status(datetime(2026, 12, 21, 10, 0, tzinfo=tz))
        self.assertTrue(open_time["open"])
        self.assertEqual(open_time["label"], "Open now")
        self.assertEqual(open_time["next_close"], "today at 4 PM MT")
        self.assertEqual(open_time["hours_note"], "")

        before_open = business_status(datetime(2026, 12, 21, 6, 59, tzinfo=tz))
        self.assertFalse(before_open["open"])
        self.assertEqual(before_open["next_open"], "today at 7 AM MT")

        evening = business_status(datetime(2026, 12, 21, 18, 0, tzinfo=tz))
        self.assertFalse(evening["open"])
        self.assertEqual(evening["label"], "Closed now")
        self.assertEqual(evening["next_open"], "tomorrow at 7 AM MT")
        self.assertIn("Closed now. The team returns tomorrow at 7 AM MT.", evening["hours_note"])

        weekend = business_status(datetime(2026, 12, 19, 12, 0, tzinfo=tz))
        self.assertFalse(weekend["open"])
        self.assertEqual(weekend["next_open"], "Monday at 7 AM MT")

        friday_evening = business_status(datetime(2026, 12, 25, 17, 0, tzinfo=tz))
        self.assertFalse(friday_evening["open"])
        self.assertEqual(friday_evening["next_open"], "Monday at 7 AM MT")

        closing = business_status(datetime(2026, 12, 21, 16, 0, tzinfo=tz))
        self.assertFalse(closing["open"])

        resp = self.client.get("/api/status", headers={"Origin": "https://madcraftfab.com"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("open", data)
        self.assertIn("hours", data)
        self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "https://madcraftfab.com")
        self.assertIn("max-age=30", resp.headers.get("Cache-Control", ""))

    def test_bot_unsure_review_filter_and_email_note(self):
        sid, _ = self.new_chat()
        resp = self.chat("We have a big idea", sid)
        self.assertIn("I didn't catch that", resp.get_json()["reply"])
        resp = self.chat("It is still a secret", sid)
        body = resp.get_json()
        self.assertIn("I may not have understood that", body["reply"])
        chat = store.get_chat(sid)
        self.assertTrue(chat["state"]["flags"]["bot_unsure"])
        self.assertEqual(chat["state"]["unsure_fields"], ["service"])
        self.assertFalse(body["hot"])

        ended = self.chat("done", sid).get_json()
        self.assertTrue(ended["ended"])
        emails = store.get_emails(sid)
        self.assertEqual(len(emails), 1)
        eml = Path(emails[0]["file_path"]).read_text(encoding="utf-8", errors="replace")
        self.assertIn("Bot was not sure about: service", eml)

        login = self.client.post("/admin/login", data={"password": "test-password"})
        self.assertEqual(login.status_code, 302)
        listing = self.client.get("/admin/api/chats?status=review").get_json()
        self.assertTrue(any(c["id"] == sid and c["bot_unsure"] for c in listing["chats"]))
        self.assertGreaterEqual(listing["counts"]["review"], 1)
        detail = self.client.get(f"/admin/api/chats/{sid}").get_json()
        self.assertTrue(detail["chat"]["bot_unsure"])
        self.assertEqual(detail["unsure_fields"], ["service"])

    def test_validation(self):
        self.assertEqual(self.client.post("/api/chat", json={}).status_code, 400)
        self.assertEqual(self.client.post("/api/chat", data="not json", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post("/api/chat", json={"message": "   "}).status_code, 400)
        self.assertEqual(self.client.get("/api/chat/not-a-session").status_code, 404)
        self.assertEqual(self.client.post("/api/chat/end", json={"session_id": "0" * 32}).status_code, 404)

    def test_widget_served(self):
        resp = self.client.get("/widget.js")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("javascript", resp.headers.get("Content-Type", ""))
        self.assertIn("__madcraftAssistantLoaded", resp.get_data(as_text=True))

    def test_admin_auth_and_actions(self):
        # Unauthenticated API is blocked.
        self.assertEqual(self.client.get("/admin/api/chats").status_code, 401)
        self.assertEqual(self.client.get("/admin").status_code, 302)

        # Wrong password.
        bad = self.client.post("/admin/login", data={"password": "wrong"})
        self.assertEqual(bad.status_code, 401)

        # Create a record to work with.
        sid, _ = self.new_chat()
        self.chat("Can you call me? 303-555-0199", sid)
        chat_before = store.get_chat(sid)
        self.assertEqual(chat_before["lead_class"], "hot")

        # Login.
        login = self.client.post("/admin/login", data={"password": "test-password"})
        self.assertEqual(login.status_code, 302)
        page = self.client.get("/admin")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Chat Desk", page.get_data(as_text=True))
        with self.client.session_transaction() as sess:
            csrf = sess["csrf"]
        headers = {"X-CSRF-Token": csrf}

        # List and detail.
        listing = self.client.get("/admin/api/chats?status=hot").get_json()
        self.assertIn("chats", listing)
        self.assertTrue(any(c["id"] == sid for c in listing["chats"]))
        self.assertGreaterEqual(listing["counts"]["hot"], 1)
        detail = self.client.get(f"/admin/api/chats/{sid}").get_json()
        self.assertEqual(detail["chat"]["lead_class"], "hot")
        self.assertEqual(len(detail["emails"]), 1)
        self.assertGreaterEqual(len(detail["messages"]), 4)

        # CSRF is required for mutations.
        no_csrf = self.client.post(f"/admin/api/chats/{sid}/note", json={"note": "x"})
        self.assertEqual(no_csrf.status_code, 403)

        # Note.
        note = self.client.post(f"/admin/api/chats/{sid}/note", json={"note": "Call after lunch"}, headers=headers)
        self.assertEqual(note.status_code, 200)
        self.assertEqual(store.get_chat(sid)["admin_note"], "Call after lunch")

        # Contacted toggle.
        contact = self.client.post(f"/admin/api/chats/{sid}/contacted", json={"contacted": True}, headers=headers)
        self.assertEqual(contact.status_code, 200)
        self.assertTrue(store.get_chat(sid)["contacted_at"])

        # Resend current alert.
        resent = self.client.post(f"/admin/api/chats/{sid}/resend", json={"kind": "hot"}, headers=headers).get_json()
        self.assertTrue(resent["ok"])
        self.assertEqual(resent["email"]["status"], "outbox")
        self.assertEqual(len(store.get_emails(sid)), 2)

        # Reclassify to SUS and email again.
        rec = self.client.post(f"/admin/api/chats/{sid}/reclassify", json={"lead_class": "sus"}, headers=headers).get_json()
        self.assertTrue(rec["ok"])
        self.assertEqual(store.get_chat(sid)["lead_class"], "sus")
        self.assertEqual(store.get_chat(sid)["status"], "sus")
        self.assertEqual(len(store.get_emails(sid)), 3)
        self.assertRegex(store.get_emails(sid)[0]["subject"], r"^SUS Chat Record Number -- ")

        # Export CSV.
        csv_resp = self.client.get("/admin/export.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp.headers.get("Content-Type", ""))
        csv_text = csv_resp.get_data(as_text=True)
        self.assertIn("record_no", csv_text)
        self.assertIn(store.get_chat(sid)["record_no"], csv_text)

        # Test email endpoint (outbox mode).
        test_resp = self.client.post("/admin/api/test-email", json={}, headers=headers).get_json()
        self.assertFalse(test_resp["ok"])
        self.assertEqual(test_resp["email"]["status"], "outbox")

        # Logout.
        out = self.client.post("/admin/logout", data={"csrf": csrf})
        self.assertEqual(out.status_code, 302)
        self.assertEqual(self.client.get("/admin/api/chats").status_code, 401)


def tearDownModule():
    shutil.rmtree(TMP_DIR, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
