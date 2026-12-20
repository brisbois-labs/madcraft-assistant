"""MadCraft assistant conversation engine.

This is a deterministic, rules-based assistant. It does not call an AI service.
It answers MadCraft questions, builds an order brief one question at a time,
and classifies each chat as HOT, WARM, SUS, or OPEN.

HOT  = real job with enough detail and a direct contact (or a direct request
       for a call / human).
WARM = real project intent, but not ready to be a hot lead yet.
SUS  = spam, test, abuse, unrelated, or low-intent chat. The business receives
       an email with the subject "SUS Chat Record Number -- <record>".
"""

from __future__ import annotations

import copy
import re
from datetime import datetime, timezone

BUSINESS = {
    "name": "MadCraft Design and Fabrication",
    "short_name": "MadCraft",
    "phone_display": "(720) 573-6983",
    "phone_tel": "+17205736983",
    "phone_sms": "+17205736983",
    "email": "sales@madcraftfab.com",
    "address": "4444 York St, Denver, CO 80216",
    "hours": "Monday-Friday, 7 AM-4 PM (closed weekends)",
    "website": "https://madcraftfab.com",
    "quote_url": "https://madcraftfab.com/quote",
    "contact_url": "https://madcraftfab.com/contact",
    "portal_url": "https://madcraftfab.com/portal",
    "maps_url": "https://maps.google.com/?q=4444+York+St+Denver+CO+80216",
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[\s.\-]*)?(?:\(\d{3}\)|\d{3})[\s.\-]*\d{3}[\s.\-]*\d{4}(?!\d)"
)
THICKNESS_RE = re.compile(
    r"(?<![\d/])(?:\d+\s+\d+/\d+|\d+/\d+|\d*\.\d+|\d+)\s*(?:-\s*)?"
    r"(?:inch(?:es)?|in\b|\"|\u201d|mm\b|millimeters?\b|ga\b|gauge\b|#)",
    re.I,
)

SERVICE_ORDER = ["Laser cutting", "Press brake bending", "Welding", "General fabrication"]
HARD_SUS = {"abuse", "spam", "gibberish", "test", "unrelated"}

WORD_NUMS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
}

PART_WORDS = (
    "brackets?|plates?|panels?|frames?|enclosures?|flanges?|channels?|mounts?|"
    "stands?|tables?|carts?|trailers?|guards?|gates?|railings?|shelves?|shelf|"
    "trays?|housings?|spacers?|gussets?|signs?|tubes?|couplings?|adapters?|"
    "chassis|boxes|box|covers?|tabs?|assemblies|assembly|fixtures?|jigs?|"
    "brackets?|smoker|grill|fire ?pit|work ?bench|workbench|ramp|stairs?|"
    "handrails?|posts?|beam|plate|sheet"
)
PART_RE = re.compile(r"\b(" + PART_WORDS + r")\b", re.I)

KNOWN_ACRONYMS = {
    "dxf", "dwg", "step", "stp", "iges", "igs", "pdf", "jpeg", "jpg", "png",
    "cnc", "pem", "mig", "tig", "hsla", "hrpo", "a572", "a36", "mtr", "rfq",
    "cad", "gd&t", "gdt", "shop", "smtp", "https",
}

CORRECTION_RE = re.compile(r"\b(actually|instead|change(?: it)? to|correction|make (?:it|that)|scratch that|rather)\b", re.I)
NOT_SURE_RE = re.compile(
    r"^(?:not sure|unsure|i don'?t know|i do not know|don'?t know|no idea|idk|dunno|no clue|skip|skip that|no preferences?|whatever|you (?:choose|pick|decide)|your call)\b",
    re.I,
)
DECLINE_CONTACT_RE = re.compile(
    r"^(?:skip|no|nope|no thanks|no thank you|don'?t contact me|do not contact me|i'?ll call|i will call|just call|i don'?t want (?:to be )?contacted|later)\b",
    re.I,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_text(text: str) -> str:
    """Clean visitor input and expand common measurement shorthand."""
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    text = text.replace("\u00bc", "1/4").replace("\u00bd", "1/2").replace("\u00be", "3/4")
    text = text.replace("\u215b", "1/8").replace("\u215c", "3/8").replace("\u215d", "5/8")
    text = text.replace("\u215e", "7/8").replace("\u2033", '"').replace("\u00d7", "x")
    text = text.replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text).strip()[:2000]

    replacements = [
        (r"\b(?:a\s+)?quarter[\s\-]*(?:inch|in\b|\")", "1/4 in"),
        (r"\b(?:a\s+)?half[\s\-]*(?:inch|in\b|\")", "1/2 in"),
        (r"\bthree[\s\-]*eighths?(?:[\s\-]*(?:of an?\s+)?inch)?\b", "3/8 in"),
        (r"\bone[\s\-]*eighth(?:[\s\-]*(?:of an?\s+)?inch)?\b", "1/8 in"),
        (r"\bthree[\s\-]*sixteenths?(?:[\s\-]*(?:of an?\s+)?inch)?\b", "3/16 in"),
        (r"\bfive[\s\-]*sixteenths?(?:[\s\-]*(?:of an?\s+)?inch)?\b", "5/16 in"),
        (r"\bthree[\s\-]*quarters?(?:[\s\-]*(?:of an?\s+)?inch)?\b", "3/4 in"),
    ]
    for pattern, repl in replacements:
        text = re.sub(pattern, repl, text, flags=re.I)
    return text


def _parse_word_number(phrase: str):
    p = re.sub(r"\s+", " ", phrase.lower().strip())
    if p in ("a couple", "couple", "a couple of", "couple of"):
        return 2
    if p in ("a few", "few", "a few of", "few of"):
        return 3
    if p in ("a dozen", "dozen"):
        return 12
    if p in ("a hundred", "hundred", "one hundred"):
        return 100
    parts = p.split()
    if len(parts) == 2 and parts[1] == "hundred" and parts[0] in WORD_NUMS:
        return WORD_NUMS[parts[0]] * 100
    if p in WORD_NUMS:
        return WORD_NUMS[p]
    return None


class MadCraftBot:
    def __init__(self, business=None):
        self.business = dict(BUSINESS)
        if business:
            self.business.update(business)

    # ------------------------------------------------------------------ state
    def new_state(self):
        return {
            "slots": {
                "service": "",
                "part": "",
                "material": "",
                "thickness": "",
                "quantity": "",
                "timeline": "",
                "finish": "",
                "file_status": "",
                "shipping": "",
                "contact_name": "",
                "company": "",
                "phone": "",
                "email": "",
                "notes": "",
            },
            "flags": {
                "buy_intent": False,
                "business": False,
                "production": False,
                "file_ready": False,
                "call_request": False,
                "contact_declined": False,
                "summary_done": False,
                "optional_asked": False,
                "ended": False,
                "service_inferred": False,
                "bot_unsure": False,
                "handoff": False,
            },
            "pending": "",
            "contact_attempts": 0,
            "turns": 0,
            "score": 0,
            "signals": [],
            "sus_flags": [],
            "soft_flags": [],
            "sus_score": 0,
            "lead_class": "",
            "field_misses": {},
            "unsure_fields": [],
            "created_at": _now_iso(),
        }

    # -------------------------------------------------------------- extraction
    def _strip_contacts(self, text):
        return PHONE_RE.sub(" ", EMAIL_RE.sub(" ", text))

    def extract_email(self, text):
        m = EMAIL_RE.search(text)
        if not m:
            return ""
        return m.group(0).strip(".,;:()[]").lower()

    def extract_phone(self, text):
        for m in PHONE_RE.finditer(text):
            digits = re.sub(r"\D", "", m.group(0))
            if len(digits) == 11 and digits.startswith("1"):
                digits = digits[1:]
            if len(digits) == 10:
                return f"({digits[0:3]}) {digits[3:6]}-{digits[6:10]}"
        return ""

    def extract_thickness(self, text):
        text = normalize_text(text)
        m = THICKNESS_RE.search(text)
        if not m:
            return ""
        raw = m.group(0).strip()
        raw = re.sub(r"[\"\u201d\u2033]", " in", raw)
        raw = re.sub(r"-\s*(?:inch(?:es)?|in)\b", " in", raw, flags=re.I)
        raw = re.sub(r"(\d)(mm|in|ga|gauge)\b", r"\1 \2", raw, flags=re.I)
        raw = re.sub(r"\s+", " ", raw).strip()
        return raw

    def extract_services(self, text):
        t = text.lower()
        found = []

        def add(name):
            if name not in found:
                found.append(name)

        if re.search(r"\blaser\b|\bcut(?:ting|s)?\b|\bcut\b|\bdxf\b|\bnest(?:ing)?\b|\bprofiles?\b", t):
            add("Laser cutting")
            if re.search(r"\btube\b|\bpipe\b|\bround\b.*\b(?:tube|pipe)\b|\bsquare\b.*\b(?:tube|pipe)\b", t):
                add("Tube laser")
        if re.search(r"\bbend(?:ing|s)?\b|\bbent\b|\bpress brake\b|\bbrake\b|\bform(?:ing|ed)?\b|\bflanges?\b|\bchannels?\b|\btru ?bend\b", t):
            add("Press brake bending")
        if re.search(r"\bweld(?:ing|ed|s|er)?\b|\bmig\b|\btig\b|\bspot ?weld(?:ing)?\b", t):
            add("Welding")
        if re.search(r"\bfabricat(?:e|ion|ing)\b|\bgeneral fab\b|\bcustom build\b|\bassembl(?:y|ies)\b|\bpem\b|\bsandblast(?:ing)?\b|\bgrind(?:ing)?\b|\bhardware install", t):
            add("General fabrication")
        return found

    def extract_material(self, text):
        t = text.lower()
        found = []

        def add(name):
            if name not in found:
                found.append(name)

        if re.search(r"stainless|\b304\b|\b316\b|\bss\b", t):
            add("Stainless steel")
        if re.search(r"alumin(?:i)?um|\b5052\b|\b6061\b", t):
            add("Aluminum")
        if re.search(r"\bbrass\b", t):
            add("Brass")
        if re.search(r"\bcopper\b", t):
            add("Copper")
        if re.search(r"\bhsla\b|\ba572\b|\bgr\.?\s*50\b", t):
            add("HSLA steel")
        # Do not let the word "steel" inside "stainless steel" add mild steel.
        mild_text = re.sub(r"stainless(?:\s+steel)?", " ", t)
        if re.search(r"mild steel|carbon steel|\bhrpo\b|\ba36\b|\b1018\b|\bgalvani[sz]ed\b|\bsteel\b|\bcrs\b", mild_text):
            add("Mild steel")
        return found

    def extract_quantity(self, text, pending=False):
        t = self._strip_contacts(text)
        t = THICKNESS_RE.sub(" ", t)
        t = re.sub(r"\$\s*\d[\d,.]*", " ", t)
        t = re.sub(r"\b\d+(?:\.\d+)?\s*x\s*\d+(?:\.\d+)?\b", " ", t)

        patterns = [
            r"\b(?:qty|quantity|count)\s*[:#=]?\s*(\d{1,6})\b",
            r"\b(\d{1,6})\s*(?:pcs|pc|pieces?|parts?|units?|ea|each|pairs?|sets?|brackets?|plates?|panels?|frames?|enclosures?|flanges?|channels?|tabs?|mounts?|covers?|gussets?|spacers?|signs?|tubes?|assemblies|assembly|stands?|carts?|guards?|gates?|trays?|boxes|box|housings?)\b",
            r"\b(?:need|needs|make|want|order|quote(?:d)?(?:\s+for)?|run of|batch of|lot of|production run of)\s+(?:about|approx\.?|around|roughly)?\s*(\d{1,6})\b(?!\s*(?:[/x]|\s*(?:ft|foot|feet|inch|inches|in\b|mm|cm|ga\b|gauge|lb|lbs|pounds?|kg|dollars?|weeks?|days?|months?|years?|am|pm|hours?)\b))",
            r"\b(\d{1,6})\s*(?:of them|total|in total)\b",
        ]
        for pattern in patterns:
            for m in re.finditer(pattern, t, re.I):
                val = int(m.group(1))
                if 0 < val <= 1000000:
                    return val

        word_patterns = [
            r"\b(?:need|needs|want|order|make|about|around|roughly|for|qty|quantity)\s+((?:a\s+)?(?:couple|few|dozen|hundred|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:\s+hundred)?)\b",
        ]
        for pattern in word_patterns:
            for m in re.finditer(pattern, t, re.I):
                val = _parse_word_number(m.group(1))
                if val and 0 < val <= 1000000:
                    return val

        if pending:
            m = re.search(r"(?<![\d/.])(\d{1,6})(?![\d/.])", t)
            if m:
                val = int(m.group(1))
                if 0 < val <= 1000000:
                    return val
            m = re.search(
                r"\b((?:a\s+)?(?:couple|few|dozen|hundred|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:\s+hundred)?)\b",
                t,
                re.I,
            )
            if m:
                val = _parse_word_number(m.group(1))
                if val:
                    return val
        return None

    def extract_timeline(self, text):
        t = text.lower()
        # Check "no rush" / "not urgent" before the rush keywords.
        if re.search(r"\b(?:no rush|not in a rush|no hurry|no deadline|not urgent|no time ?frame|whenever|anytime)\b", t):
            return "Flexible"
        if re.search(
            r"\b(rush|asap|a\.?s\.?a\.?p|urgent(?:ly)?|emergency|right away|immediately|today|tonight|tomorrow|this week|"
            r"by (?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)(?:day)?|"
            r"by end of (?:the )?week|end of (?:the )?week|within (?:a|1|one) week|in (?:a|1|one) week|"
            r"next few days|within \d+\s*hours?|in \d+\s*hours?)\b",
            t,
        ):
            return "Rush"

        m = re.search(
            r"\b(?:within|in|by|about|around|next)?\s*(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s*(days?|weeks?)\b",
            t,
        )
        if m:
            raw_n = m.group(1)
            n = int(raw_n) if raw_n.isdigit() else WORD_NUMS.get(raw_n, 0)
            if m.group(2).startswith("day"):
                if n <= 7:
                    return "Rush"
                if n <= 28:
                    return "Next 2-4 weeks"
                return "Flexible"
            if n <= 1:
                return "Rush"
            if n <= 4:
                return "Next 2-4 weeks"
            return "Flexible"

        if re.search(
            r"\b(next week|within (?:2|two) weeks|this month|end of (?:the )?month|next 2[- ]4 weeks|"
            r"within a month|by (?:the )?end of (?:the )?month|a few weeks)\b",
            t,
        ):
            return "Next 2-4 weeks"

        if re.search(
            r"\b(flexible|no rush|no deadline|no hurry|whenever|anytime|not sure|no idea|don'?t know|"
            r"dunno|later|next month|not urgent|when i can|no time ?frame)\b",
            t,
        ):
            return "Flexible"
        return None

    def extract_file_status(self, text):
        t = text.lower()
        if re.search(r"\b(dxf|dwg|step|stp|iges|igs|pdf)\b", t):
            if re.search(r"\bno\s+(?:dxf|dwg|step|stp|pdf)\b|\bno file\b", t):
                return "No file yet"
            m = re.search(r"\b(dxf|dwg|step|stp|iges|igs|pdf)\b", t)
            return m.group(1).upper()
        if re.search(r"\b(sketch|photo|picture)\b", t):
            return "Sketch/photo"
        if re.search(r"\b(drawing|print|blueprint|flat pattern|cad)\b", t):
            if re.search(r"\b(no|not yet|don'?t have|do not have)\b", t):
                return "No file yet"
            return "Drawing ready"
        if re.search(r"\b(no file|no drawing|no cad|don'?t have (?:a )?(?:file|drawing)|do not have (?:a )?(?:file|drawing)|not yet)\b", t):
            return "No file yet"
        return ""

    def extract_finish(self, text):
        t = text.lower()
        found = []

        def add(name):
            if name not in found:
                found.append(name)

        if re.search(r"\b(raw|as[- ]cut|no finish|no coating|untreated|bare metal)\b", t):
            add("Raw / as cut")
        if re.search(r"\bdeburr(?:ed|ing)?\b", t):
            add("Deburred")
        if re.search(r"\bsandblast(?:ed|ing)?\b|\bbed ?blast\b", t):
            add("Sandblasted")
        if re.search(r"\bpowder ?coat(?:ed|ing)?\b", t):
            add("Powder coat (outside partner)")
        if re.search(r"\bpaint(?:ed|ing)?\b|\bspray(?:ed)?\b", t):
            add("Painted")
        if re.search(r"\banodiz(?:e|ed|ing)\b", t):
            add("Anodized (outside partner)")
        if re.search(r"\b(?:zinc |chrome |nickel )?plat(?:e|ed|ing)\b", t):
            add("Plating (outside partner)")
        return " + ".join(found)

    def extract_shipping(self, text):
        t = text.lower()
        found = []
        if re.search(r"\bship(?:ping|ped)?\b|\bfreight\b|\bdeliver(?:y|ed)?\b|\bups\b|\bfedex\b|\bmail\b", t):
            found.append("Shipping")
        if re.search(r"\bpick ?up\b|\blocal\b|\bwill call\b|\bcome by\b|\bdrop by\b|\bin person\b", t):
            found.append("Pickup in Denver")
        return " + ".join(found)

    def extract_name_company(self, text):
        name, company = "", ""
        raw = text.strip()
        excluded = {
            "looking", "just", "not", "in", "from", "here", "ready", "trying",
            "interested", "wondering", "curious", "working", "calling", "the",
            "a", "an", "my", "your", "with", "at", "on", "for", "to", "of",
            "denver", "colorado", "today", "tomorrow", "friday", "monday",
            "tuesday", "wednesday", "thursday", "saturday", "sunday",
        }
        m = re.search(r"\b(?:company|business|shop)\s*(?:is|name is|:|=)\s*([A-Za-z0-9][A-Za-z0-9&.,'\- ]{1,50})", raw, re.I)
        if m:
            company = m.group(1).strip(" .,-")
        m = re.search(r"\bmy name is\s+([A-Za-z][A-Za-z.'\- ]{1,40})", raw, re.I)
        if not m:
            m = re.search(r"\bname\s*[:=]\s*([A-Za-z][A-Za-z.'\- ]{1,40})", raw, re.I)
        if m:
            name = m.group(1).strip(" .,-")
        if not name:
            m = re.search(r"\b(?:i am|i'm|this is)\s+([A-Za-z][A-Za-z'\-]{1,20})(?:\s+(?:from|at|with)\s+([A-Za-z0-9][A-Za-z0-9&.,'\- ]{1,45}))?", raw, re.I)
            if m:
                first = m.group(1).strip()
                if first.lower() not in excluded and (first[0].isupper() or first.lower() not in excluded):
                    # Require a capital letter for the short "I'm John" pattern.
                    if first[0].isupper():
                        name = first
                        if m.group(2):
                            company = m.group(2).strip(" .,-")
        if not name:
            m = re.match(r"\s*([A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+)?)\s+(?:at|from|with|of)\s+([A-Z][A-Za-z0-9&.'\-]*(?:\s+[A-Z][A-Za-z0-9&.'\-]*){0,3})", raw)
            if m and m.group(1).split()[0].lower() not in excluded:
                name = m.group(1).strip(" .,-")
                if not company:
                    company = m.group(2).strip(" .,-")
        if not company:
            m = re.search(r"\b(?:from|with|at)\s+([A-Z][A-Za-z0-9&.'\-]*(?:\s+[A-Z][A-Za-z0-9&.'\-]*){0,3})\b", raw)
            if m:
                cand = m.group(1).strip(" .,-")
                if cand.lower() not in excluded and cand.lower() not in {"denver", "colorado", "madcraft"}:
                    company = cand
        # Cut at obvious clause boundaries.
        name = re.split(r"\b(?:from|at|with|phone|email|cell|call|my)\b", name, maxsplit=1, flags=re.I)[0].strip(" .,-")[:60]
        company = re.split(r"\b(?:phone|email|cell|call|need|want|looking)\b", company, maxsplit=1, flags=re.I)[0].strip(" .,-")[:70]
        return name, company

    def extract_slots(self, text, lower, pending_before, question_like):
        slots = {}
        phone = self.extract_phone(text)
        email = self.extract_email(text)
        name, company = self.extract_name_company(text)
        # A company name like "Acme Fabrication" must not add a service to the order.
        service_text = text
        if company:
            service_text = re.sub(re.escape(company), " ", service_text, flags=re.I)
        services = self.extract_services(service_text)
        materials = self.extract_material(text)
        thickness = self.extract_thickness(text)

        part = ""
        pm = PART_RE.search(lower)
        if pm:
            part = pm.group(1).lower()

        quantity = self.extract_quantity(text, pending=(pending_before == "quantity"))
        if quantity is not None:
            slots["quantity"] = quantity
        timeline = self.extract_timeline(text)
        if timeline:
            slots["timeline"] = timeline
        if thickness:
            slots["thickness"] = thickness
        if phone:
            slots["phone"] = phone
        if email:
            slots["email"] = email
        if name:
            slots["contact_name"] = name
        if company:
            slots["company"] = company
        if part:
            slots["part"] = part

        service_inferred = False
        if not services and part and not question_like and not phone and not email:
            # A visitor describing a metal part without naming a process.
            services = ["General fabrication"]
            service_inferred = True

        if services:
            ordered = [s for s in SERVICE_ORDER if s in services]
            extra = [s for s in services if s not in ordered]
            slots["service"] = " + ".join(ordered + extra)
            slots["_service_inferred"] = service_inferred
        if materials:
            # Keep a natural order.
            mat_order = ["Mild steel", "HSLA steel", "Stainless steel", "Aluminum", "Copper", "Brass"]
            slots["material"] = " + ".join([m for m in mat_order if m in materials])

        # Optional fields only from statements, not from capability questions.
        if not question_like:
            finish = self.extract_finish(text)
            if finish and not re.search(r"\b(do you|can you|what finish|which finish|finish options)\b", lower):
                slots["finish"] = finish
            shipping = self.extract_shipping(text)
            if shipping and not re.search(r"\b(do you|can you|how do i|is (?:pickup|shipping)|ship\?)\b", lower):
                slots["shipping"] = shipping
            file_status = self.extract_file_status(text)
            if file_status:
                slots["file_status"] = file_status
        else:
            # Questions like "do you accept STEP?" should still teach the bot nothing
            # about this visitor's order, so only fill file/shipping from clear statements.
            if re.search(r"\b(?:i have|i've got|i got|here is|attached|my file|our file|file is)\b", lower):
                file_status = self.extract_file_status(text)
                if file_status:
                    slots["file_status"] = file_status

        return slots

    # ------------------------------------------------------------------ intents
    def detect_intents(self, text, lower, question_like):
        intents = {
            "greeting_only": bool(re.fullmatch(
                r"(?:hi+|hello+|hey+|hiya|howdy|good (?:morning|afternoon|evening)|gm|yo|greetings|sup)(?: there| all| team)?[\s!,.?]*",
                lower,
            )),
            "hard_sus": set(),
            "low_intent": False,
            "buy_intent": False,
            "business": False,
            "production": False,
            "call_request": False,
            "end": False,
            "thanks_only": False,
        }

        if re.search(
            r"\b(?:fuck(?:ing|er|ed)?|motherfucker|shit(?:ty)?|bitch(?:es)?|assholes?|bastards?|cunts?|dicks?|whore|slut|retard(?:ed)?|faggot|nigga|nigger|kys|shut up|stfu)\b|"
            r"\b(?:fuck|screw|piss) (?:you|off)\b|\byou(?:'re| are) (?:stupid|dumb|useless|an idiot|a moron)\b|\b(?:stupid|idiot|moron) (?:bot|robot|assistant|ai)\b",
            lower,
        ):
            intents["hard_sus"].add("abuse")

        if re.fullmatch(r"(?:just\s+|this is (?:a )?|hello[, ]+)?(?:test|testing|test test|test123|test bot|test chat|ping)(?:\s*\d{0,3})?[\s.!?]*", lower):
            intents["hard_sus"].add("test")

        if self._is_gibberish(lower):
            intents["hard_sus"].add("gibberish")

        if re.search(
            r"\b(?:crypto|bitcoin|btc|ethereum|nft|airdrop|forex|binary options|loan offer|payday loan|essay writing|write my essay|homework help|backlinks?|seo services|digital marketing services|web design services|casino|betting|dating site|porn|viagra|lottery|giveaway|free money|make money online|work from home|guest post|token launch|pump fun|memecoin)\b",
            lower,
        ):
            intents["hard_sus"].add("unrelated")

        if re.search(r"\b(?:just looking|just browsing|just checking|just curious|window shopping|no project|nothing yet|maybe later|not ready yet|just want to know|just looking around)\b", lower):
            intents["low_intent"] = True

        if re.search(
            r"\b(?:quote|quotes|quoted|price|prices|pricing|cost|costs|how much|estimate|rfq|order|purchase|buy|budget|bid|proposal)\b",
            lower,
        ):
            intents["buy_intent"] = True

        if re.search(
            r"\b(?:company|business|our (?:shop|company|team|client|customer)|we (?:need|are|have|build|make|run)|client|customer|for a job|job site|contractor|purchase order|net terms|po number|reseller|oem)\b",
            lower,
        ):
            intents["business"] = True

        if re.search(
            r"\b(?:production|recurring|ongoing|repeat(?:ing)? order|monthly|weekly order|annual|batch|thousands?|hundreds? of|per month|per year|long[- ]term)\b",
            lower,
        ):
            intents["production"] = True

        if re.search(
            r"\b(?:call me|call us|phone me|give me a call|have someone call|can you call|could you call|please call|"
            r"contact me|speak (?:to|with) (?:someone|a person|a human|a professional|your team|an engineer)|"
            r"talk (?:to|with) (?:someone|a person|a human|a professional|your team|an engineer)|"
            r"real person|human being|representative|speak to a human|talk to a human|i want to talk to someone|"
            r"i want to speak to someone|i need to talk to someone)\b",
            lower,
        ):
            intents["call_request"] = True

        if re.search(r"\b(?:bye|goodbye|good bye|see ya|see you|farewell)\b", lower) and len(lower.split()) <= 6:
            intents["end"] = True
        if re.fullmatch(
            r"(?:that'?s all|that'?s it|that is all|that is it|i'?m done|we'?re done|done|all set|no thanks|no thank you|nothing else|no that'?s it|ok(?:ay)? bye|thanks,? bye|thank you,? bye)[\s!,.?]*",
            lower,
        ):
            intents["end"] = True
        if re.fullmatch(r"(?:no|nope|nothing|nothing else|no,? thanks?|no,? thank you)[\s!,.?]*", lower):
            intents["no_more"] = True
        if re.fullmatch(r"(?:thanks|thank you|thank you so much|thanks so much|thx|ty|appreciate it|ok(?:ay)?|cool|great|perfect|awesome|got it)[\s!,.?]*", lower):
            intents["thanks_only"] = True

        intents["question_like"] = question_like
        return intents

    def _is_gibberish(self, lower):
        if not lower:
            return False
        compact = re.sub(r"\s+", "", lower)
        if re.fullmatch(r"[^a-z0-9]+", lower):
            return True
        if len(compact) >= 5 and re.search(r"(.)\1{4,}", compact):
            return True
        if re.search(r"\b(?:asdf+|qwer(?:ty)?|zxcv(?:bnm)?|hjkl|sdfg|dfgh|ghjk|fghj|lorem ipsum|random text|blah blah(?: blah)?|abcabc)\b", lower):
            return True
        tokens = re.findall(r"[a-z]{5,}", lower)
        for tok in tokens:
            if tok in KNOWN_ACRONYMS:
                continue
            if not re.search(r"[aeiouy]", tok):
                return True
        return False

    # ---------------------------------------------------------------- merging
    def _merge(self, state, ex, text, intents, pending_before):
        slots = state["slots"]
        flags = state["flags"]
        lower = text.lower()
        correction = bool(CORRECTION_RE.search(text))

        if ex.get("phone"):
            slots["phone"] = ex["phone"]
            flags["contact_declined"] = False
        if ex.get("email"):
            slots["email"] = ex["email"]
            flags["contact_declined"] = False
        if ex.get("contact_name") and (not slots["contact_name"] or correction):
            slots["contact_name"] = ex["contact_name"]
        if ex.get("company") and (not slots["company"] or correction):
            slots["company"] = ex["company"]

        if ex.get("service"):
            new_service = ex["service"]
            inferred = bool(ex.get("_service_inferred"))
            if not slots["service"] or flags.get("service_inferred") or correction:
                slots["service"] = new_service
                flags["service_inferred"] = inferred
            else:
                parts = [p.strip() for p in slots["service"].split(" + ") if p.strip()]
                for p in new_service.split(" + "):
                    if p and p not in parts:
                        parts.append(p)
                slots["service"] = " + ".join(parts)

        if ex.get("material"):
            if not slots["material"] or correction:
                slots["material"] = ex["material"]
            else:
                parts = [p.strip() for p in slots["material"].split(" + ") if p.strip()]
                for p in ex["material"].split(" + "):
                    if p and p not in parts:
                        parts.append(p)
                slots["material"] = " + ".join(parts)

        if ex.get("thickness"):
            slots["thickness"] = ex["thickness"]
        if ex.get("quantity") is not None:
            slots["quantity"] = str(ex["quantity"])
        if ex.get("timeline"):
            slots["timeline"] = ex["timeline"]
        if ex.get("finish"):
            slots["finish"] = ex["finish"]
        if ex.get("file_status"):
            slots["file_status"] = ex["file_status"]
        if ex.get("shipping"):
            slots["shipping"] = ex["shipping"]
        if ex.get("part") and (not slots["part"] or correction):
            slots["part"] = ex["part"]

        if intents["buy_intent"]:
            flags["buy_intent"] = True
        if intents["business"]:
            flags["business"] = True
        if intents["production"]:
            flags["production"] = True
        if intents["call_request"]:
            flags["call_request"] = True
            flags["buy_intent"] = True
        if ex.get("company"):
            flags["business"] = True

        # Pending-field fallbacks (only when the visitor did not give the value).
        ending = intents["end"] or (intents.get("no_more") and (flags["summary_done"] or pending_before == "optional"))
        if not ending and not intents["hard_sus"]:
            service_pending = pending_before == "service" or (state["turns"] == 1 and not pending_before)
            if service_pending and not slots["service"]:
                if NOT_SURE_RE.search(text) or re.fullmatch(r"(?:help|not sure|no idea|idk|skip)", lower):
                    slots["service"] = "Needs help choosing"
                elif PART_RE.search(lower):
                    slots["service"] = "General fabrication"
                    flags["service_inferred"] = True
                # Otherwise keep asking the service question.
            elif pending_before == "material" and not slots["material"]:
                if NOT_SURE_RE.search(text):
                    slots["material"] = "Not sure - advise me"
                elif re.fullmatch(r"[\d\s./\"a-z]{1,30}", lower) and re.search(r"[a-z]{2,}", lower) and not re.search(r"\b(?:help|what|which|why|how|service|quote|price)\b", lower):
                    clean = re.sub(r"\s+", " ", text).strip(" .,-")[:50]
                    if clean:
                        slots["material"] = clean.title() if clean.islower() else clean
            elif pending_before == "quantity" and not slots["quantity"]:
                if NOT_SURE_RE.search(text) or not re.search(r"\d", text):
                    slots["quantity"] = "Not sure"
            elif pending_before == "timeline" and not slots["timeline"]:
                if NOT_SURE_RE.search(text) or len(lower.split()) <= 4:
                    slots["timeline"] = "Flexible"
            elif pending_before == "contact" and not (slots["phone"] or slots["email"]):
                if DECLINE_CONTACT_RE.search(text) or flags.get("contact_declined"):
                    flags["contact_declined"] = True
                else:
                    state["contact_attempts"] = int(state.get("contact_attempts", 0)) + 1
                    if state["contact_attempts"] >= 2:
                        flags["contact_declined"] = True
            elif pending_before == "optional" and flags["summary_done"]:
                if ex or intents["low_intent"]:
                    pass
                elif len(text) > 1 and not intents["thanks_only"]:
                    note = re.sub(r"\s+", " ", text).strip()[:300]
                    if note:
                        existing = slots.get("notes", "")
                        slots["notes"] = (existing + " " + note).strip()[:400]

        # File flag.
        fs = slots.get("file_status", "")
        flags["file_ready"] = bool(fs) and not re.search(r"no file|not yet|none", fs, re.I)

        # Low-intent soft flag.
        if intents["low_intent"]:
            state["sus_flags"].append("low_intent")
        for flag in intents["hard_sus"]:
            state["sus_flags"].append(flag)
        # Deduplicate while keeping order.
        state["sus_flags"] = list(dict.fromkeys(state["sus_flags"]))

    def _field_filled(self, state, field):
        s = state["slots"]
        if field == "service":
            return bool(s["service"])
        if field == "material":
            return bool(s["material"])
        if field == "quantity":
            return bool(s["quantity"])
        if field == "timeline":
            return bool(s["timeline"])
        if field == "contact":
            return bool(s["phone"] or s["email"] or state["flags"].get("contact_declined"))
        return True

    def _note_add(self, state, text):
        note = re.sub(r"\s+", " ", str(text or "")).strip()[:300]
        if not note:
            return
        existing = state["slots"].get("notes", "") or ""
        if note.lower() in existing.lower():
            return
        state["slots"]["notes"] = (existing + " " + note).strip()[:400]

    def _handoff_line(self):
        b = self.business
        return (
            "I may not have understood that. I saved your note for MadCraft. "
            f"For the fastest service, call or text {b['phone_display']}. "
            f"You can also upload your file at {b['quote_url']}."
        )

    def _handoff_quick(self):
        b = self.business
        return [
            {"label": f"Call {b['phone_display']}", "href": f"tel:{b['phone_tel']}", "kind": "call"},
            {"label": "Upload file for price", "href": b["quote_url"], "kind": "link"},
            {"label": "Done - send my note", "text": "done"},
        ]

    # ------------------------------------------------------------ classification
    def _has_real_info(self, state):
        s = state["slots"]
        if s["phone"] or s["email"]:
            return True
        if s["service"] and s["service"] != "Needs help choosing":
            return True
        if s["material"] and not s["material"].startswith("Not sure"):
            return True
        if s["quantity"] and s["quantity"] != "Not sure":
            return True
        if s["timeline"] in ("Rush", "Next 2-4 weeks"):
            return True
        if s["part"] or s["file_status"] or s["finish"] or s["shipping"]:
            return True
        return False

    @staticmethod
    def _qty_value(state):
        raw = str(state["slots"].get("quantity", "")).replace(",", "")
        return int(raw) if raw.isdigit() else 0

    def _complete_required(self, state):
        s = state["slots"]
        flags = state["flags"]
        if not s["service"] or not s["material"] or not s["quantity"] or not s["timeline"]:
            return False
        if not (s["phone"] or s["email"]) and not flags.get("contact_declined"):
            return False
        return True

    def _score_and_classify(self, state):
        s = state["slots"]
        flags = state["flags"]
        score = 0
        signals = []

        if s["phone"]:
            score += 1
            signals.append("Phone number provided (+1)")
        if s["email"]:
            score += 1
            signals.append("Email provided (+1)")
        if s["phone"] and s["email"]:
            score += 1
            signals.append("Both phone and email provided (+1)")
        if s["service"] and s["service"] != "Needs help choosing":
            score += 1
            signals.append("Service identified (+1)")
        if s["material"] and not s["material"].startswith("Not sure"):
            score += 1
            signals.append("Material specified (+1)")
        if s["quantity"] and s["quantity"] != "Not sure":
            score += 1
            signals.append("Quantity specified (+1)")
            if self._qty_value(state) >= 10 or flags.get("production"):
                score += 1
                signals.append("Production volume or recurring order (+1)")
        elif flags.get("production"):
            score += 1
            signals.append("Recurring / production order (+1)")
        tl = s["timeline"]
        if tl == "Rush":
            score += 2
            signals.append("Rush timeline (+2)")
        elif tl == "Next 2-4 weeks":
            score += 1
            signals.append("Near-term timeline (+1)")
        if self._complete_required(state):
            score += 1
            signals.append("Complete order brief (+1)")
        if flags.get("file_ready"):
            score += 1
            signals.append("File or drawing ready (+1)")
        if flags.get("business"):
            score += 1
            signals.append("Business buyer (+1)")
        if flags.get("buy_intent") and not flags.get("call_request"):
            score += 1
            signals.append("Buying / quote intent (+1)")
        if flags.get("call_request"):
            score += 2
            signals.append("Asked for a call or a person (+2)")

        contact = bool(s["phone"] or s["email"])
        # If the visitor says "call me" and gives any contact or project signal,
        # treat the chat as hot immediately.
        hot = bool(flags.get("call_request") and (contact or self._has_real_info(state)))
        if not hot and contact and score >= 6:
            hot = True
        if not hot and not contact and score >= 7 and s["service"] and s["quantity"] and s["timeline"]:
            hot = True

        meaningful = self._has_real_info(state)
        hard = [f for f in state["sus_flags"] if f in HARD_SUS]
        soft = []
        if "low_intent" in state["sus_flags"] and not meaningful:
            soft.append("low_intent")
        if not meaningful and state["turns"] >= 3:
            soft.append("no_project_info")
        if not meaningful and state["turns"] >= 2 and "low_intent" in state["sus_flags"]:
            if "no_project_info" not in soft:
                soft.append("no_project_info")
        sus_score = 2 * len(set(hard)) + len(set(soft))

        if state["flags"].get("ended"):
            if hard:
                cls = "sus"
            elif hot:
                cls = "hot"
            elif meaningful:
                cls = "warm"
            elif soft or state["turns"] >= 2:
                cls = "sus"
            else:
                cls = ""
        elif hard or sus_score >= 2:
            cls = "sus"
        elif hot:
            cls = "hot"
        elif meaningful:
            cls = "warm"
        else:
            cls = ""

        state["score"] = score
        state["signals"] = signals
        state["soft_flags"] = list(dict.fromkeys(soft))
        state["sus_score"] = sus_score
        state["lead_class"] = cls
        return cls

    def _next_required(self, state):
        s = state["slots"]
        flags = state["flags"]
        if not s["service"]:
            return "service"
        if not s["material"]:
            return "material"
        if not s["quantity"]:
            return "quantity"
        if not s["timeline"]:
            return "timeline"
        if not (s["phone"] or s["email"]) and not flags.get("contact_declined"):
            return "contact"
        return ""

    def _hot_action(self, state):
        b = self.business
        return {
            "type": "hot_lead",
            "title": "HOT LEAD - call now for the fastest service",
            "phone_display": b["phone_display"],
            "phone_tel": b["phone_tel"],
            "sms": b["phone_sms"],
            "quote_url": b["quote_url"],
        }

    # -------------------------------------------------------------------- FAQ
    def contact_answer(self, lower, question_like):
        if not question_like:
            return None
        b = self.business
        if re.search(r"\b(?:hours?|what time|when (?:are you|do you) (?:open|close)|open (?:today|now|later|tomorrow)|closing time)\b", lower):
            return (
                f"We're open {b['hours']}. Local pickup is at {b['address']}. "
                f"For the fastest service, call or text {b['phone_display']}."
            )
        if re.search(r"\b(?:address|where(?: are you| is your (?:shop|location|address))?|located|location|directions|map)\b", lower):
            return (
                f"We're at {b['address']}. Local pickup runs Monday-Friday, 7 AM-4 PM. "
                f"Map: {b['maps_url']}. For the fastest service, call or text {b['phone_display']}."
            )
        if re.search(r"\b(?:contact (?:info|details|you)|how (?:do|can) i (?:contact|reach|call|email|get in touch)|your (?:phone|number)|phone number|telephone|email address|your email|e-mail)\b", lower) or (
            re.search(r"\b(?:phone|email|e-mail)\b", lower) and re.search(r"\b(?:what|your|the|have|is there|can i)\b", lower)
        ):
            return (
                f"Call or text {b['phone_display']} - that is the fastest way to reach MadCraft. "
                f"You can also email {b['email']}. We're at {b['address']}."
            )
        return None

    def faq_answer(self, lower, question_like):
        if not question_like:
            return None
        b = self.business

        if re.search(r"\b(?:what do you (?:do|make|offer)|what services|services|capabilities|what can you (?:do|make|cut|bend|weld|fabricate)|do you (?:do|offer)|help with)\b", lower) and not re.search(r"\b(?:price|cost|how much|quote)\b", lower):
            return (
                "MadCraft does CNC laser cutting (including tube), press brake bending, MIG/TIG welding, "
                "and general fabrication in Denver. One-offs and production runs are welcome."
            )
        if re.search(r"\b(?:how much|price|pricing|cost|costs|quote|estimate|bid)\b", lower) and re.search(r"\b(?:do you|how|what|can i|get|need|for|does)\b", lower):
            return (
                "For the fastest real price, upload your file at "
                f"{b['quote_url']} - DXF, DWG, or STEP works best. MadCraft reviews every part and usually "
                "sends an estimate the same day. Welding, assemblies, or rush jobs are best quoted by phone "
                f"or email: {b['phone_display']} / {b['email']}."
            )
        if re.search(r"\b(?:individuals?|personal|homeowner|residential|businesses?|companies|commercial|who do you work with)\b", lower):
            return (
                "Both. MadCraft works with small businesses, manufacturers, contractors, engineers, and "
                "individual makers - from one custom bracket to a recurring production run."
            )
        if re.search(r"\b(?:materials?|metals?|thickness|thick|what can you cut|stainless|aluminum|brass|copper|mild steel|hsla)\b", lower) and re.search(r"\b(?:what|which|can you|do you|cut|bend|weld|max|maximum|up to|thick|material|metal)\b", lower) and (not re.search(r"\b(?:weld(?:ing)?|bend(?:ing)?|press brake|laser)\b", lower) or re.search(r"\b(?:materials?|metals?|thickness)\b", lower)):
            return (
                "We work with mild steel, HSLA steel, stainless, aluminum, copper, and brass. Mild steel "
                "and stainless go up to 3/4 in; aluminum is usually up to 1/2 in, and thicker stock is case "
                "by case. We cut, bend, and weld mild steel; cut and weld stainless and aluminum. "
                "Metals only - no wood, acrylic, or other non-metals."
            )
        if re.search(r"\b(?:files?|formats?|dxf|dwg|step|stp|pdf|sketch|drawing|blueprint|cad)\b", lower) and re.search(r"\b(?:what|which|accept|file|format|dxf|dwg|step|pdf|sketch|drawing)\b", lower):
            return (
                "DXF is preferred for laser parts. DWG and STEP are accepted; STEP gives the most accurate "
                "price on bent parts. PDF, sketch, or photo can work for simple parts with a small redraw fee. "
                "For bent parts, include bend lines and a flat pattern if you can."
            )
        if re.search(r"\b(?:lead ?time|turnaround|how long|how soon|when (?:will|can|do) (?:i|you)|delivery time|ready)\b", lower):
            return (
                "Typical lead time is 5-10 business days from approved drawing to ship-ready parts. "
                "Simple flat laser parts can be faster. Assemblies, outside finishing, or large runs may take "
                "longer. Rush jobs are often possible - ask when you request a quote."
            )
        if re.search(r"\b(?:minimum|min order|min\.? order|one[- ]?off|single part|small order)\b", lower):
            return (
                "No minimum order. One-offs are welcome. Every job has a setup cost, so 1-2 parts cost more "
                "per part - we will always be up front about it."
            )
        if re.search(r"\b(?:ship|shipping|freight|deliver|delivery|pick ?up|local pickup)\b", lower) and re.search(r"\b(?:do you|can you|how|where|is|ship|pickup|deliver)\b", lower):
            return (
                f"Yes. Local pickup is Monday-Friday, 7 AM-4 PM at {b['address']}. We also ship finished "
                "parts. Mention shipping when you request a quote and we will include freight in the estimate."
            )
        if re.search(r"\b(?:finish|finishes|finishing|powder ?coat|sandblast|anodiz|plating|paint)\b", lower):
            return (
                "In-house we do sandblasting and spray paint. Powder coating, anodizing, plating, and other "
                "industrial finishes go through our outside partners as part of your order."
            )
        if re.search(r"\b(?:pay|payment|payments|deposit|net terms|credit card|ach|invoice)\b", lower):
            return (
                "New customers pay up front or a 50% deposit before production. Established accounts may "
                "qualify for net terms. You can pay invoices online by credit card through the customer "
                "portal; ACH is available too."
            )
        if re.search(r"\b(?:portal|track|status|job status)\b", lower):
            return (
                "The customer portal shows job status, invoices, and online payment. Access is created with "
                f"your first quote - no separate signup. Portal: {b['portal_url']}."
            )
        if re.search(r"\b(?:tolerance|tolerances|accuracy|precision|gdt|gd&t)\b", lower):
            return (
                "Typical laser tolerance is +/-0.005 in on cut geometry. Thicker stock may vary a little more. "
                "Tell us if you need tighter tolerances or GD&T callouts, and we will confirm before cutting."
            )
        if re.search(r"\b(?:pem|hardware|insert|self[- ]clinching|standoff|stud)\b", lower):
            return (
                "Yes. We install PEM self-clinching nuts, standoffs, and studs. Put the hardware part numbers "
                "on your drawing, or ask us and we will recommend standard options."
            )
        if re.search(r"\b(?:weld|welding|mig|tig)\b", lower) and re.search(r"\b(?:do you|can you|what|which|weld)\b", lower):
            return (
                "Yes. We have dedicated MIG and TIG welding bays for carbon steel, aluminum, stainless, and "
                "brass. We do structural and cosmetic welds, weld assemblies, repair work, grinding, and deburring."
            )
        if re.search(r"\b(?:bend|bending|press brake|brake|forming)\b", lower) and re.search(r"\b(?:do you|can you|what|which|capacity|bend)\b", lower):
            return (
                "Our press brake is a Trumpf TruBend 2100: 110 tons and a 10 ft bed. We bend mild steel up to "
                "3/8 in, from simple flanges to complex multi-bend parts."
            )
        if re.search(r"\b(?:laser|laser cutting|tube laser|fiber laser)\b", lower) and re.search(r"\b(?:do you|can you|what|which|capacity|laser)\b", lower) and not re.search(r"\b(?:price|cost|how much|quote)\b", lower):
            return (
                "Our laser is a 6 kW fiber laser with a 5x10 ft bed, plus an integrated tube laser. It cuts "
                "mild steel, stainless, aluminum, copper, and brass, with typical tolerance of +/-0.005 in."
            )
        if re.search(r"\b(?:who (?:are you|owns|runs)|about|founded|owner|adam|brennan|history)\b", lower):
            return (
                "MadCraft is a Denver fabrication shop founded in 2022 by Adam Marx. Every part is made in "
                "our shop - no brokers, no outsourcing. Brennan Milligan manages operations and customer relationships."
            )
        return None

    # --------------------------------------------------------------- questions
    def _question_for(self, field, state):
        s = state["slots"]
        if field == "service":
            return (
                "What do you need done: laser cutting, press brake bending, welding, or general fabrication?",
                [
                    {"label": "Laser cutting", "text": "Laser cutting"},
                    {"label": "Bending", "text": "Press brake bending"},
                    {"label": "Welding", "text": "Welding"},
                    {"label": "General fabrication", "text": "General fabrication"},
                    {"label": "Not sure", "text": "Not sure"},
                ],
            )
        if field == "material":
            if s["service"] == "Needs help choosing":
                lead = "No problem - MadCraft can help you choose the process. "
            else:
                lead = ""
            return (
                lead + "What material and thickness do you need? For example: 1/4 in mild steel, 1/8 in stainless, or 0.125 in aluminum.",
                [
                    {"label": "Mild steel", "text": "Mild steel"},
                    {"label": "Stainless", "text": "Stainless steel"},
                    {"label": "Aluminum", "text": "Aluminum"},
                    {"label": "Not sure", "text": "Not sure"},
                ],
            )
        if field == "quantity":
            return (
                "How many parts do you need?",
                [
                    {"label": "1", "text": "1"},
                    {"label": "10", "text": "10"},
                    {"label": "50", "text": "50"},
                    {"label": "100", "text": "100"},
                    {"label": "Not sure", "text": "Not sure"},
                ],
            )
        if field == "timeline":
            return (
                "When do you need them?",
                [
                    {"label": "Rush", "text": "Rush"},
                    {"label": "Within 2-4 weeks", "text": "Within 2-4 weeks"},
                    {"label": "Flexible", "text": "Flexible"},
                ],
            )
        if field == "contact":
            b = self.business
            return (
                "What is the best phone number or email for MadCraft to reach you? You can add your name and company too. "
                "(We only use these details to quote this job.)",
                [
                    {"label": f"Call now - {b['phone_display']}", "href": f"tel:{b['phone_tel']}", "kind": "call"},
                    {"label": "Skip contact", "text": "skip"},
                ],
            )
        return ("What else can I help you with?", [])

    def _summary_text(self, state):
        s = state["slots"]
        lines = ["Order brief:"]
        if s["service"]:
            lines.append(f"- Service: {s['service']}" + (" (MadCraft to confirm process)" if state["flags"].get("service_inferred") else ""))
        if s["part"]:
            lines.append(f"- Part: {s['part']}")
        mat = s["material"] or "Not provided"
        if s["thickness"] and s["thickness"].lower() not in mat.lower():
            mat += f", {s['thickness']}"
        lines.append(f"- Material: {mat}")
        lines.append(f"- Quantity: {s['quantity'] or 'Not provided'}")
        lines.append(f"- Timeline: {s['timeline'] or 'Not provided'}")
        if s["finish"]:
            lines.append(f"- Finish: {s['finish']}")
        if s["file_status"]:
            lines.append(f"- File: {s['file_status']}")
        if s["shipping"]:
            lines.append(f"- Delivery: {s['shipping']}")
        contact_bits = []
        if s["contact_name"]:
            contact_bits.append(s["contact_name"])
        if s["company"]:
            contact_bits.append(s["company"])
        if s["phone"]:
            contact_bits.append(s["phone"])
        if s["email"]:
            contact_bits.append(s["email"])
        if contact_bits:
            lines.append("- Contact: " + ", ".join(contact_bits))
        elif state["flags"].get("contact_declined"):
            lines.append("- Contact: Visitor chose not to leave contact details")
        if s.get("notes"):
            lines.append(f"- Notes: {s['notes']}")
        return "\n".join(lines)

    def _summary_guidance(self, state):
        b = self.business
        cls = state["lead_class"]
        has_contact = bool(state["slots"]["phone"] or state["slots"]["email"])
        if cls == "hot":
            if has_contact:
                return (
                    "This is a HOT lead. MadCraft will get this brief now. "
                    f"Call or text {b['phone_display']} for the fastest service."
                )
            return (
                "This is a HOT lead. Add a phone number or email so MadCraft can reach you - or "
                f"call or text {b['phone_display']} now for the fastest service."
            )
        return (
            "MadCraft will get this brief by email. For the fastest service, call or text "
            f"{b['phone_display']}. You can also upload your file at {b['quote_url']}."
        )

    def _optional_line(self, state):
        if state["flags"].get("contact_declined") and not (state["slots"]["phone"] or state["slots"]["email"]):
            return (
                "If you want MadCraft to reach you, send a phone number or email. "
                "To add finish, file, or pickup/shipping details, type them now. Otherwise reply 'done'."
            )
        return "To add finish, file, or pickup/shipping details, type them now. Otherwise reply 'done'."

    def _intro_text(self):
        b = self.business
        return (
            "Hi - I'm the MadCraft assistant. We cut, bend, weld, and fabricate metal parts in Denver. "
            f"For the fastest service, call or text {b['phone_display']}. "
            "Or tell me what you need and I'll build a quick order brief for MadCraft."
        )

    def _services_text(self):
        return (
            "MadCraft does laser cutting, press brake bending, MIG/TIG welding, and general fabrication in Denver. "
            "What do you need made?"
        )

    # ------------------------------------------------------------------ respond
    def respond(self, message, state=None):
        state = copy.deepcopy(state) if state else self.new_state()
        fresh = self.new_state()
        for key, value in fresh["slots"].items():
            state["slots"].setdefault(key, value)
        state["flags"] = {**fresh["flags"], **state.get("flags", {})}
        state.setdefault("sus_flags", [])
        state.setdefault("signals", [])
        state.setdefault("soft_flags", [])
        state.setdefault("contact_attempts", 0)
        state.setdefault("turns", 0)
        state.setdefault("field_misses", {})
        state.setdefault("unsure_fields", [])

        text = normalize_text(message)
        if not text:
            state["pending"] = state.get("pending") or "service"
            return self._result(
                "Please type a message. You can also call or text " + self.business["phone_display"] + ".",
                self._quick_for(state, ending=False),
                state,
            )

        state["turns"] += 1
        lower = text.lower()
        pending_before = state.get("pending", "")
        question_like = ("?" in text) or bool(re.match(
            r"^(?:do|does|can|could|is|are|was|were|what|how|where|when|who|why|will|would|which|any|"
            r"tell me|i want to know|i need to know|i'?d like to know|please tell)\b",
            lower,
        ))
        was_summary_done = bool(state["flags"].get("summary_done"))

        # 1. Extract and merge.
        ex = self.extract_slots(text, lower, pending_before, question_like)
        intents = self.detect_intents(text, lower, question_like)
        # "no", "done" and "thanks" only end a chat at the summary / optional step
        # or after the bot handed the chat to a person.
        allowed_close = bool(state["flags"].get("summary_done") or pending_before == "optional" or state["flags"].get("handoff"))
        if intents.get("no_more") and not allowed_close:
            intents["end"] = False
        if intents["thanks_only"] and not (state["flags"].get("summary_done") and pending_before == "optional"):
            intents["end"] = False
        self._merge(state, ex, text, intents, pending_before)
        ending = bool(intents["end"]) or (intents.get("no_more") and allowed_close)

        if ending:
            state["flags"]["ended"] = True

        # 2. Build FAQ text early so an unanswered question is not counted as a failed answer.
        faq = self.faq_answer(lower, question_like)
        contact_ans = self.contact_answer(lower, question_like)
        faq_text = contact_ans or faq

        # 3. Track repeated unclear answers on the current question.
        was_handoff = bool(state["flags"].get("handoff"))
        hard_now = any(f in HARD_SUS for f in state["sus_flags"])
        miss_count = 0
        if (
            not ending
            and not faq_text
            and not intents["greeting_only"]
            and not intents["thanks_only"]
            and not intents.get("no_more")
            and not hard_now
            and pending_before in ("service", "material", "quantity", "timeline", "contact")
            and not self._field_filled(state, pending_before)
        ):
            misses = state.setdefault("field_misses", {})
            miss_count = int(misses.get(pending_before, 0)) + 1
            misses[pending_before] = miss_count
            if miss_count >= 2:
                state["flags"]["bot_unsure"] = True
                state["flags"]["handoff"] = True
                unsure = state.setdefault("unsure_fields", [])
                if pending_before not in unsure:
                    unsure.append(pending_before)
                self._note_add(state, text)
                state["pending"] = ""

        # 4. Classify after this turn.
        self._score_and_classify(state)
        cls = state["lead_class"]

        # 5. Build the reply.
        quick = []
        if ending:
            state["pending"] = ""
            if cls == "sus":
                reply = (
                    "Thanks for stopping by. If a real metal part comes up, call or text "
                    f"{self.business['phone_display']} or visit {self.business['quote_url']}."
                )
            elif cls in ("hot", "warm") and self._has_real_info(state):
                if not was_summary_done and self._complete_required(state):
                    reply = (
                        self._summary_text(state) + "\n\n" + self._summary_guidance(state) +
                        "\n\nYou're all set - MadCraft has your brief. Call or text "
                        f"{self.business['phone_display']} for the fastest service."
                    )
                elif was_summary_done:
                    reply = (
                        "You're all set. MadCraft has your brief and will follow up. "
                        f"For the fastest service, call or text {self.business['phone_display']}."
                    )
                elif cls == "hot":
                    if state["slots"]["phone"] or state["slots"]["email"]:
                        who = state["slots"]["phone"] or state["slots"]["email"]
                        reply = (
                            f"Got it - MadCraft will contact you at {who}. For the fastest service, call or text "
                            f"{self.business['phone_display']} now."
                        )
                    else:
                        reply = (
                            "You're all set. For the fastest service, call or text "
                            f"{self.business['phone_display']} now."
                        )
                else:
                    reply = (
                        "You're all set. MadCraft has your notes and will follow up. "
                        f"For the fastest service, call or text {self.business['phone_display']}."
                    )
            else:
                reply = (
                    "Thanks for stopping by. When you have a metal part to make, call or text "
                    f"{self.business['phone_display']} or visit {self.business['quote_url']}."
                )
            quick = []
        elif cls == "sus" and any(f in HARD_SUS for f in state["sus_flags"]):
            tags = set(state["sus_flags"])
            if "abuse" in tags:
                reply = (
                    "Let's keep it professional. I can help with a real metal fabrication request. "
                    f"Tell me what part you need, or call {self.business['phone_display']}."
                )
            else:
                reply = (
                    "This chat is for MadCraft metal fabrication quotes in Denver. "
                    "Tell me what part you need cut, bent, or welded - or call "
                    f"{self.business['phone_display']} for the fastest service."
                )
            state["pending"] = self._next_required(state) or ("optional" if state["flags"].get("summary_done") else "")
            quick = self._quick_for(state, ending=False)
        elif self._complete_required(state) and cls in ("hot", "warm"):
            state["flags"]["summary_done"] = True
            state["pending"] = "optional"
            changed = any(ex.get(k) for k in ("finish", "file_status", "shipping", "contact_name", "company", "phone", "email", "material", "thickness", "quantity", "timeline", "part"))
            if not was_summary_done:
                prefix = (faq_text + "\n\n") if faq_text else ""
                reply = prefix + self._summary_text(state) + "\n\n" + self._summary_guidance(state) + "\n\n" + self._optional_line(state)
            elif changed:
                prefix = (faq_text + "\n\n") if faq_text else ""
                reply = prefix + "Added to your brief.\n\n" + self._summary_text(state) + "\n\n" + self._optional_line(state)
            elif faq_text:
                reply = faq_text + "\n\n" + self._optional_line(state)
            else:
                reply = (
                    "Your brief is set. MadCraft will follow up. Reply 'done' if you're finished, or call or text "
                    f"{self.business['phone_display']} for the fastest service."
                )
            quick = self._quick_for(state, ending=False)
        elif state["flags"].get("handoff") and not faq_text and not intents["thanks_only"] and not intents["low_intent"]:
            state["pending"] = ""
            b = self.business
            added = any(ex.get(k) for k in (
                "service", "material", "thickness", "quantity", "timeline", "finish",
                "file_status", "shipping", "contact_name", "company", "phone", "email", "part",
            )) or bool(intents.get("call_request") or intents.get("buy_intent"))
            if intents["greeting_only"]:
                reply = (
                    "Hi - I'm still here. For the fastest service, call or text "
                    f"{b['phone_display']}. You can also keep typing and I'll save your note for MadCraft."
                )
            elif was_handoff and added:
                reply = (
                    "Got it - I added that to your note for MadCraft. For the fastest service, call or text "
                    f"{b['phone_display']} now."
                )
            elif was_handoff:
                self._note_add(state, text)
                reply = (
                    "Got it - I saved that note for MadCraft. For the fastest service, call or text "
                    f"{b['phone_display']} now."
                )
            else:
                reply = self._handoff_line()
            quick = self._handoff_quick()
        elif cls == "hot":
            # Hot before the brief is complete: show the call CTA and keep collecting.
            next_field = self._next_required(state)
            state["pending"] = next_field
            b = self.business
            prefix = ""
            if faq_text:
                prefix = faq_text + "\n\n"
            if state["flags"].get("call_request") and (state["slots"]["phone"] or state["slots"]["email"]):
                who = state["slots"]["phone"] or state["slots"]["email"]
                lead_line = (
                    f"Got it - MadCraft will contact you at {who}. For the fastest service, call or text "
                    f"{b['phone_display']} now."
                )
            else:
                lead_line = (
                    "This looks like a live job - call or text "
                    f"{b['phone_display']} now for the fastest service."
                )
            if next_field:
                q, _ = self._question_for(next_field, state)
                reply = prefix + lead_line + "\n\n" + q
            else:
                reply = prefix + lead_line
            quick = self._quick_for(state, ending=False)
        elif intents["greeting_only"] and not self._has_real_info(state):
            state["pending"] = self._next_required(state) or ("optional" if state["flags"].get("summary_done") else "")
            if state["turns"] <= 1:
                reply = self._intro_text() + "\n\n" + self._question_for("service", state)[0]
            else:
                q, _ = self._question_for(state["pending"] or "service", state)
                reply = "Hi - I'm still here. " + q
            quick = self._quick_for(state, ending=False)
        elif faq_text or intents["thanks_only"] or intents["low_intent"]:
            if state["flags"].get("handoff"):
                state["pending"] = ""
                if faq_text:
                    base = faq_text
                elif intents["thanks_only"]:
                    base = "You're welcome."
                else:
                    self._note_add(state, text)
                    base = "No problem - I saved that note for MadCraft."
                reply = base + f"\n\nFor the fastest service, call or text {self.business['phone_display']}."
                quick = self._handoff_quick()
            else:
                next_field = self._next_required(state)
                state["pending"] = next_field
                if faq_text:
                    base = faq_text
                elif intents["thanks_only"]:
                    base = "You're welcome."
                else:
                    base = (
                        "No problem. MadCraft does laser cutting, press brake bending, welding, and general "
                        "fabrication in Denver - one-offs welcome. If you have a part in mind, tell me what it is. "
                        f"For the fastest service, call or text {self.business['phone_display']}."
                    )
                if next_field:
                    q, _ = self._question_for(next_field, state)
                    reply = base + "\n\n" + q
                elif state["flags"].get("summary_done"):
                    reply = base + "\n\n" + self._optional_line(state)
                    state["pending"] = "optional"
                else:
                    reply = base
                quick = self._quick_for(state, ending=False)
        else:
            next_field = self._next_required(state)
            state["pending"] = next_field
            if next_field:
                q, _ = self._question_for(next_field, state)
                if miss_count == 1 and next_field == pending_before:
                    reply = "I didn't catch that. " + q
                elif cls == "warm" and not self._complete_required(state) and (state["slots"]["phone"] or state["slots"]["email"]):
                    reply = "Thanks - I have your details. " + q
                else:
                    reply = q
            elif state["flags"].get("summary_done"):
                state["pending"] = "optional"
                reply = self._optional_line(state)
            else:
                reply = (
                    "Tell me what you need made, or call or text "
                    f"{self.business['phone_display']} for the fastest service."
                )
            quick = self._quick_for(state, ending=False)

        action = self._hot_action(state) if cls == "hot" and not ending else None
        if cls == "hot" and ending:
            action = self._hot_action(state)
        return self._result(reply, quick, state, action=action)

    def _quick_for(self, state, ending=False):
        b = self.business
        if ending:
            return []
        if state["lead_class"] == "hot" and not state["flags"].get("summary_done"):
            call_chip = {"label": f"Call {b['phone_display']}", "href": f"tel:{b['phone_tel']}", "kind": "call"}
        else:
            call_chip = None

        if state["flags"].get("summary_done") and state["pending"] == "optional":
            return [
                {"label": "Done - send my brief", "text": "done"},
                {"label": f"Call {b['phone_display']}", "href": f"tel:{b['phone_tel']}", "kind": "call"},
                {"label": "Upload file for price", "href": b["quote_url"], "kind": "link"},
            ]

        pending = state.get("pending") or "service"
        _, quick = self._question_for(pending, state)
        if call_chip:
            quick = [call_chip] + [q for q in quick if q.get("kind") != "call"]
        if pending == "contact" and state["lead_class"] == "hot":
            quick = [q for q in quick if q.get("text") != "skip"] + [{"label": "Upload file for price", "href": b["quote_url"], "kind": "link"}]
        return quick

    def _result(self, reply, quick, state, action=None):
        return {
            "reply": reply,
            "quick_replies": quick or [],
            "action": action if action is not None else (self._hot_action(state) if state.get("lead_class") == "hot" else None),
            "lead_class": state.get("lead_class", ""),
            "state": state,
        }

    # -------------------------------------------------------------- finalizing
    def finalize(self, state):
        """Close a chat that went idle. Re-scores it using the ended rules."""
        state = copy.deepcopy(state)
        state["flags"]["ended"] = True
        state["pending"] = ""
        self._score_and_classify(state)
        return state

    def hot_action_for(self, state):
        return self._hot_action(state)


# A small smoke test when run directly: python bot.py
if __name__ == "__main__":
    bot = MadCraftBot()
    s = None
    demo = [
        "Hi",
        "Laser cutting",
        "1/4 in mild steel",
        "50",
        "Rush",
        "John Smith at Acme Fabrication, john@acme.com, 303-555-0123, DXF ready, pickup",
    ]
    for line in demo:
        out = bot.respond(line, s)
        s = out["state"]
        print(f"\nVISITOR: {line}\nBOT [{s['lead_class'] or 'open'} score={s['score']}]:\n{out['reply']}\nQUICK: {out['quick_replies']}")
