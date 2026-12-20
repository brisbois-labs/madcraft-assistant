/* MadCraft Assistant embeddable chat widget.
 * One-line embed on madcraftfab.com:
 *   <script src="https://YOUR-CHAT-HOST/widget.js" defer></script>
 * Optional attributes: data-api="https://chat.madcraftfab.com" data-inline="true" data-target="#madcraft-chat"
 */
(function () {
  "use strict";
  if (window.__madcraftAssistantLoaded) return;
  window.__madcraftAssistantLoaded = true;

  var script = document.currentScript || document.querySelector('script[src*="widget.js"]');
  function attr(name, fallback) {
    return (script && script.getAttribute(name)) || fallback || "";
  }

  var API = attr("data-api", "").replace(/\/+$/, "");
  if (!API && script && script.src) {
    try { API = new URL(script.src, window.location.href).origin; } catch (e) { API = window.location.origin; }
  }
  if (!API) API = window.location.origin;

  var INLINE = attr("data-inline", "false") === "true";
  var TARGET = attr("data-target", "#madcraft-chat");
  var AUTO_OPEN = attr("data-auto-open", "false") === "true";

  var PHONE_DISPLAY = "(720) 573-6983";
  var PHONE_TEL = "+17205736983";
  var PHONE_SMS = "+17205736983";
  var SMS_HREF = "sms:" + PHONE_SMS + "?&body=" + encodeURIComponent("Hi MadCraft, I need a quote for a metal part.");
  var EMAIL_HREF = "mailto:sales@madcraftfab.com?subject=" + encodeURIComponent("Quote request from website chat") + "&body=" + encodeURIComponent("Hi MadCraft,\n\nI need a quote for:\n- Part:\n- Material:\n- Quantity:\n- Timeline:\n\nName:\nPhone:\n");
  var QUOTE_URL = "https://madcraftfab.com/quote";
  var STORAGE_KEY = "madcraft_assistant_session_v1";
  var INTRO = "Hi - I'm the MadCraft assistant. We cut, bend, weld, and fabricate metal parts in Denver. For the fastest service, call or text " + PHONE_DISPLAY + ". Or tell me what you need and I'll build a quick order brief for MadCraft.";
  var INTRO_QUICK = [
    { label: "Laser cutting", text: "Laser cutting" },
    { label: "Bending", text: "Press brake bending" },
    { label: "Welding", text: "Welding" },
    { label: "General fabrication", text: "General fabrication" },
    { label: "Not sure", text: "Not sure" },
    { label: "Upload file for price", href: QUOTE_URL, kind: "link" }
  ];

  function track(name, params) {
    try { if (typeof window.mcTrack === "function") window.mcTrack(name, params || {}); } catch (e) {}
    try { if (typeof window.gtag === "function" && name !== "generate_lead") window.gtag("event", name, params || {}); } catch (e) {}
  }

  function getStorage(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }
  function setStorage(key, val) {
    try { window.localStorage.setItem(key, val); } catch (e) {}
  }
  function removeStorage(key) {
    try { window.localStorage.removeItem(key); } catch (e) {}
  }

  var CSS = `
    @import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800;900&family=Barlow:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600&display=swap');

    :host { all: initial; }
    *, *::before, *::after { box-sizing: border-box; }
    [hidden] { display: none !important; }
    button, input { font: inherit; }
    button { -webkit-tap-highlight-color: transparent; }

    .mc-root {
      --blue: #2563eb;
      --blue-dark: #1d4ed8;
      --blue-soft: #eff6ff;
      --ink: #12151c;
      --gray: #5a6072;
      --gray-2: #8b91a3;
      --line: rgba(15, 23, 42, 0.10);
      --bg: #f5f6f9;
      --white: #ffffff;
      --display: 'Barlow Condensed', 'Arial Narrow', Arial, sans-serif;
      --body: 'Barlow', 'Segoe UI', Arial, sans-serif;
      --mono: 'JetBrains Mono', Consolas, monospace;
      font-family: var(--body);
      color: var(--ink);
      line-height: 1.45;
      height: 100%;
    }

    .shell {
      position: relative;
      display: flex;
      flex-direction: column;
      width: 100%;
      height: 100%;
      overflow: hidden;
      background: var(--white);
      border: 1px solid rgba(15, 23, 42, 0.14);
      border-radius: 18px;
      box-shadow: 0 30px 80px rgba(9, 15, 35, 0.28), 0 2px 0 rgba(255, 255, 255, 0.35) inset;
      text-align: left;
    }
    .shell.floating {
      position: fixed;
      right: 20px;
      bottom: 20px;
      width: 410px;
      height: min(720px, calc(100vh - 40px));
      height: min(720px, calc(100dvh - 40px));
      z-index: 2147483000;
      transform-origin: 100% 100%;
      animation: mc-rise 0.22s cubic-bezier(0.2, 0.8, 0.2, 1) both;
    }
    .shell.inline { min-height: 620px; height: 100%; }

    @keyframes mc-rise {
      from { opacity: 0; transform: translateY(14px) scale(0.985); }
      to { opacity: 1; transform: translateY(0) scale(1); }
    }
    @keyframes mc-pulse {
      0%, 100% { box-shadow: 0 0 0 0 rgba(37, 99, 235, 0.5); }
      50% { box-shadow: 0 0 0 6px rgba(37, 99, 235, 0); }
    }
    @keyframes mc-blink {
      0%, 80%, 100% { opacity: 0.25; transform: translateY(0); }
      40% { opacity: 1; transform: translateY(-2px); }
    }

    /* Header */
    .head {
      position: relative;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 12px 14px 12px 15px;
      background-color: var(--ink);
      background-image:
        linear-gradient(rgba(37, 99, 235, 0.14) 1px, transparent 1px),
        linear-gradient(90deg, rgba(37, 99, 235, 0.14) 1px, transparent 1px);
      background-size: 22px 22px;
      color: #fff;
      border-bottom: 2px solid var(--blue);
      flex: 0 0 auto;
    }
    .brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .brand-mark {
      flex: 0 0 36px;
      width: 36px;
      height: 36px;
      display: grid;
      place-items: center;
      background: var(--blue);
      border: 1px solid rgba(255, 255, 255, 0.24);
      border-radius: 5px;
      box-shadow: 0 4px 12px rgba(37, 99, 235, 0.35);
    }
    .brand-mark svg { width: 24px; height: 24px; display: block; }
    .brand-copy { min-width: 0; }
    .brand-name {
      display: flex;
      align-items: baseline;
      gap: 7px;
      font-family: var(--display);
      font-weight: 800;
      font-size: 20px;
      line-height: 1;
      letter-spacing: 0.035em;
      text-transform: uppercase;
      white-space: nowrap;
    }
    .brand-name .tag {
      font-family: var(--mono);
      font-size: 9px;
      font-weight: 500;
      letter-spacing: 0.13em;
      color: #bfdbfe;
      padding: 2px 5px;
      border: 1px solid rgba(191, 219, 254, 0.35);
      border-radius: 2px;
      transform: translateY(-1px);
    }
    .brand-sub {
      margin-top: 4px;
      display: flex;
      align-items: center;
      gap: 5px;
      font-family: var(--mono);
      font-size: 8.5px;
      font-weight: 500;
      letter-spacing: 0.11em;
      color: #93a3bd;
      text-transform: uppercase;
      min-width: 0;
    }
    .brand-sub .status-copy {
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .brand-sub .status-dot {
      display: none;
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: #4ade80;
      flex: 0 0 6px;
    }
    .brand-sub.has-status .status-dot { display: inline-block; }
    .brand-sub.closed .status-dot { background: #f59e0b; }
    .brand-sub.closed .status-copy { color: #fde68a; }
    .head-actions { display: flex; align-items: center; gap: 6px; flex: 0 0 auto; }
    .icon-btn {
      width: 32px;
      height: 32px;
      display: grid;
      place-items: center;
      border: 1px solid rgba(255, 255, 255, 0.18);
      background: rgba(255, 255, 255, 0.06);
      color: #e6ecff;
      border-radius: 5px;
      cursor: pointer;
      padding: 0;
      transition: background 0.15s, border-color 0.15s;
    }
    .icon-btn:hover { background: rgba(37, 99, 235, 0.45); border-color: rgba(147, 197, 253, 0.6); }
    .icon-btn:focus-visible, .btn-call:focus-visible, .btn-ghost:focus-visible, .dock-quote:focus-visible,
    .chip:focus-visible, .send-btn:focus-visible, .launcher:focus-visible, .composer input:focus-visible {
      outline: 2px solid #60a5fa;
      outline-offset: 2px;
    }
    .icon-btn svg { width: 16px; height: 16px; display: block; }
    .shell.inline .close-btn { display: none; }

    /* Call dock - always visible: fastest service is a phone call */
    .dock {
      flex: 0 0 auto;
      padding: 11px 14px 10px;
      background: #fff;
      border-bottom: 1px solid var(--line);
      display: grid;
      gap: 8px;
      transition: background 0.2s, color 0.2s;
    }
    .dock-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
    .dock-label {
      font-family: var(--mono);
      font-size: 9px;
      font-weight: 600;
      letter-spacing: 0.13em;
      text-transform: uppercase;
      color: var(--blue-dark);
      display: inline-flex;
      align-items: center;
      gap: 6px;
      white-space: nowrap;
    }
    .dock-label::before {
      content: "";
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--blue);
      display: inline-block;
    }
    .dock-title {
      font-family: var(--display);
      font-weight: 700;
      font-size: 16px;
      line-height: 1.05;
      letter-spacing: 0.02em;
      text-transform: uppercase;
      color: var(--ink);
      text-align: right;
    }
    .dock-actions { display: flex; gap: 6px; align-items: stretch; }
    .btn-call {
      flex: 1 1 auto;
      min-height: 42px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      padding: 0 10px;
      background: var(--blue);
      color: #fff;
      border: 1px solid var(--blue);
      border-radius: 5px;
      font-family: var(--display);
      font-weight: 800;
      font-size: 17px;
      letter-spacing: 0.035em;
      text-transform: uppercase;
      text-decoration: none;
      white-space: nowrap;
      transition: background 0.15s, transform 0.15s;
    }
    .btn-call:hover { background: var(--blue-dark); border-color: var(--blue-dark); transform: translateY(-1px); }
    .btn-call svg { width: 15px; height: 15px; flex: 0 0 15px; }
    .dock-phone-num { font-family: var(--mono); font-size: 11.5px; font-weight: 500; letter-spacing: 0; opacity: 0.92; }
    .btn-ghost {
      flex: 0 0 auto;
      min-height: 42px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 5px;
      padding: 0 10px;
      background: #fff;
      color: var(--ink);
      border: 1px solid rgba(15, 23, 42, 0.18);
      border-radius: 5px;
      font-family: var(--mono);
      font-size: 10px;
      font-weight: 600;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      text-decoration: none;
      transition: background 0.15s, border-color 0.15s;
    }
    .btn-ghost:hover { background: var(--bg); border-color: var(--blue); color: var(--blue-dark); }
    .dock-quote {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-family: var(--mono);
      font-size: 9.5px;
      letter-spacing: 0.01em;
      color: var(--gray);
      text-decoration: none;
      line-height: 1.35;
    }
    .dock-quote:hover { color: var(--blue-dark); text-decoration: underline; text-underline-offset: 2px; }
    .dock-quote span { font-family: var(--display); font-size: 15px; line-height: 1; color: var(--blue); flex: 0 0 auto; }
    .hours-note {
      font-family: var(--mono);
      font-size: 9px;
      line-height: 1.45;
      color: var(--ink);
      background: #fffbeb;
      border-left: 2px solid #f59e0b;
      padding: 5px 7px;
      border-radius: 2px;
    }
    .dock.hot .hours-note { background: rgba(255, 255, 255, 0.08); color: #fde68a; border-left-color: #fbbf24; }

    .dock.hot {
      background-color: var(--ink);
      background-image:
        linear-gradient(rgba(37, 99, 235, 0.14) 1px, transparent 1px),
        linear-gradient(90deg, rgba(37, 99, 235, 0.14) 1px, transparent 1px);
      background-size: 22px 22px;
      color: #fff;
      border-bottom: 2px solid var(--blue);
    }
    .dock.hot .dock-label { color: #93c5fd; }
    .dock.hot .dock-label::before { background: #60a5fa; animation: mc-pulse 1.6s ease-in-out infinite; }
    .dock.hot .dock-title { color: #fff; }
    .dock.hot .btn-call { background: #3b82f6; border-color: #60a5fa; animation: mc-pulse 1.9s ease-in-out infinite; }
    .dock.hot .btn-call:hover { background: var(--blue); }
    .dock.hot .btn-ghost { background: transparent; color: #fff; border-color: rgba(255, 255, 255, 0.24); }
    .dock.hot .btn-ghost:hover { background: rgba(37, 99, 235, 0.35); border-color: #93c5fd; }
    .dock.hot .dock-quote { color: #bfdbfe; }
    .dock.hot .dock-quote span { color: #93c5fd; }

    /* Conversation */
    .log {
      flex: 1 1 auto;
      min-height: 0;
      overflow-y: auto;
      overscroll-behavior: contain;
      padding: 14px 12px 10px;
      background-color: var(--bg);
      background-image:
        linear-gradient(rgba(37, 99, 235, 0.035) 1px, transparent 1px),
        linear-gradient(90deg, rgba(37, 99, 235, 0.035) 1px, transparent 1px);
      background-size: 24px 24px;
      display: flex;
      flex-direction: column;
      gap: 11px;
      scrollbar-width: thin;
      scrollbar-color: rgba(15, 23, 42, 0.22) transparent;
    }
    .log::-webkit-scrollbar { width: 7px; }
    .log::-webkit-scrollbar-thumb { background: rgba(15, 23, 42, 0.2); border-radius: 8px; }
    .row { display: flex; align-items: flex-start; gap: 7px; max-width: 100%; }
    .row.visitor { justify-content: flex-end; }
    .avatar {
      flex: 0 0 26px;
      width: 26px;
      height: 26px;
      display: grid;
      place-items: center;
      margin-top: 1px;
      background: var(--blue);
      color: #fff;
      border-radius: 4px;
      font-family: var(--display);
      font-weight: 900;
      font-size: 16px;
      line-height: 1;
      box-shadow: 0 2px 6px rgba(37, 99, 235, 0.24);
    }
    .bubble-wrap { min-width: 0; max-width: calc(100% - 33px); display: flex; flex-direction: column; align-items: flex-start; }
    .row.visitor .bubble-wrap { max-width: 84%; align-items: flex-end; }
    .bubble {
      padding: 9px 11px;
      font-size: 14px;
      line-height: 1.48;
      color: var(--ink);
      background: #fff;
      border: 1px solid rgba(15, 23, 42, 0.09);
      border-radius: 4px;
      border-top-left-radius: 1px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
      white-space: pre-wrap;
      overflow-wrap: anywhere;
      word-break: break-word;
    }
    .row.visitor .bubble {
      background: var(--ink);
      color: #fff;
      border-color: var(--ink);
      border-radius: 4px;
      border-bottom-right-radius: 1px;
      max-width: 100%;
    }
    .bubble a { color: var(--blue-dark); font-weight: 500; text-decoration: underline; text-underline-offset: 2px; }
    .row.visitor .bubble a { color: #bfdbfe; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 7px; }
    .chip {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 6px 10px;
      background: #fff;
      color: var(--blue-dark);
      border: 1px solid rgba(37, 99, 235, 0.34);
      border-radius: 4px;
      font-family: var(--body);
      font-weight: 600;
      font-size: 12.5px;
      line-height: 1.2;
      text-decoration: none;
      cursor: pointer;
      transition: background 0.14s, border-color 0.14s, color 0.14s;
    }
    .chip:hover { background: var(--blue-soft); border-color: var(--blue); }
    .chip.primary { background: var(--blue); color: #fff; border-color: var(--blue); }
    .chip.primary:hover { background: var(--blue-dark); }
    .chip.link::after { content: "\\2197"; font-size: 12px; opacity: 0.7; }
    .chip:disabled { opacity: 0.45; cursor: default; }
    .typing .bubble { display: inline-flex; align-items: center; gap: 4px; min-width: 52px; min-height: 34px; }
    .typing .dot { width: 5px; height: 5px; border-radius: 50%; background: var(--blue); animation: mc-blink 1.2s infinite; }
    .typing .dot:nth-child(2) { animation-delay: 0.16s; }
    .typing .dot:nth-child(3) { animation-delay: 0.32s; }
    .system-note {
      align-self: center;
      margin: 2px 0;
      font-family: var(--mono);
      font-size: 8.5px;
      font-weight: 500;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: var(--gray-2);
      text-align: center;
    }

    /* Composer */
    .composer {
      flex: 0 0 auto;
      display: flex;
      align-items: center;
      gap: 7px;
      padding: 9px 11px 8px;
      background: #fff;
      border-top: 1px solid var(--line);
    }
    .composer input {
      flex: 1 1 auto;
      min-width: 0;
      height: 42px;
      padding: 0 11px;
      background: #fff;
      color: var(--ink);
      border: 1px solid rgba(15, 23, 42, 0.2);
      border-radius: 5px;
      font-family: var(--body);
      font-size: 14.5px;
      outline: none;
      appearance: none;
    }
    .composer input::placeholder { color: #9299a9; }
    .composer input:focus { border-color: var(--blue); outline: 2px solid rgba(37, 99, 235, 0.25); outline-offset: 0; }
    .send-btn {
      flex: 0 0 42px;
      width: 42px;
      height: 42px;
      display: grid;
      place-items: center;
      padding: 0;
      background: var(--blue);
      color: #fff;
      border: 1px solid var(--blue);
      border-radius: 5px;
      cursor: pointer;
      transition: background 0.15s, opacity 0.15s;
    }
    .send-btn:hover { background: var(--blue-dark); }
    .send-btn:disabled { opacity: 0.5; cursor: default; }
    .send-btn svg { width: 17px; height: 17px; display: block; }
    .fine-print {
      flex: 0 0 auto;
      padding: 0 13px calc(8px + env(safe-area-inset-bottom, 0px));
      background: #fff;
      font-family: var(--mono);
      font-size: 8.5px;
      line-height: 1.5;
      letter-spacing: 0.01em;
      color: var(--gray-2);
    }

    /* Floating launcher */
    .launcher {
      position: fixed;
      right: 20px;
      bottom: 20px;
      z-index: 2147483000;
      width: 62px;
      height: 62px;
      display: grid;
      place-items: center;
      padding: 0;
      background: var(--blue);
      color: #fff;
      border: 1px solid rgba(255, 255, 255, 0.3);
      border-radius: 18px;
      box-shadow: 0 16px 38px rgba(37, 99, 235, 0.42), 0 2px 0 rgba(255, 255, 255, 0.25) inset;
      cursor: pointer;
      transition: transform 0.18s ease, background 0.18s ease;
    }
    .launcher:hover { background: var(--blue-dark); transform: translateY(-2px); }
    .launcher svg { width: 27px; height: 27px; display: block; }
    .launcher::after {
      content: "";
      position: absolute;
      top: 5px;
      right: 5px;
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: #4ade80;
      border: 2px solid var(--ink);
    }
    .launcher-tip {
      position: fixed;
      right: 92px;
      bottom: 35px;
      z-index: 2147482999;
      padding: 7px 10px;
      background: var(--ink);
      color: #fff;
      border: 1px solid rgba(255, 255, 255, 0.14);
      border-radius: 4px;
      font-family: var(--display);
      font-weight: 700;
      font-size: 15px;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      white-space: nowrap;
      box-shadow: 0 8px 20px rgba(9, 15, 35, 0.22);
      pointer-events: none;
    }
    .launcher-tip::after {
      content: "";
      position: absolute;
      right: -5px;
      top: 50%;
      width: 9px;
      height: 9px;
      background: var(--ink);
      border-right: 1px solid rgba(255, 255, 255, 0.14);
      border-top: 1px solid rgba(255, 255, 255, 0.14);
      transform: translateY(-50%) rotate(45deg);
    }
    .launcher-tip b { color: #93c5fd; font-weight: 800; }

    @media (max-width: 640px) {
      .shell.floating {
        right: 0;
        bottom: 0;
        width: 100%;
        height: 100vh;
        height: 100dvh;
        max-height: none;
        border-radius: 0;
        border: 0;
      }
      .shell.inline { min-height: 560px; border-radius: 12px; }
      .head { padding: 11px 12px 11px 13px; }
      .brand-name { font-size: 18px; }
      .brand-sub { font-size: 8px; }
      .dock { padding: 9px 11px 9px; gap: 7px; }
      .dock-head { gap: 6px; }
      .dock-label { font-size: 8px; letter-spacing: 0.08em; }
      .dock-title { font-size: 14px; }
      .btn-call { font-size: 15.5px; }
      .dock-phone-num { display: none; }
      .btn-ghost { padding: 0 9px; font-size: 9.5px; }
      .log { padding: 12px 10px 9px; }
      .fine-print { font-size: 8px; }
      .launcher { right: 14px; bottom: 14px; }
      .launcher-tip { display: none; }
    }
    @media (max-width: 370px) {
      .dock-actions { flex-wrap: wrap; }
      .btn-call { flex-basis: 100%; }
      .btn-ghost { flex: 1 1 0; }
    }
    @media (prefers-reduced-motion: reduce) {
      .shell.floating { animation: none; }
      .dock.hot .btn-call, .dock.hot .dock-label::before { animation: none; }
      .typing .dot { animation: none; opacity: 0.7; }
      .launcher, .btn-call, .chip { transition: none; }
      .log { scroll-behavior: auto; }
    }
  `;

  function buildMarkup() {
    return `
      <style>${CSS}</style>
      <div class="mc-root">
        <button type="button" class="launcher" data-launcher aria-label="Open MadCraft assistant chat" title="Chat with MadCraft">
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8A2.5 2.5 0 0 1 17.5 16H10l-4.6 4.1c-.5.4-1.4.1-1.4-.6V16A2.5 2.5 0 0 1 4 13.5v-8Z" fill="currentColor"/>
            <path d="M8 8.2h8M8 11.3h5" stroke="#2563eb" stroke-width="1.8" stroke-linecap="round"/>
          </svg>
        </button>
        <div class="launcher-tip" data-tip>Need parts made? <b>Chat with MadCraft</b></div>

        <section class="shell inline" data-shell role="dialog" aria-modal="false" aria-label="MadCraft assistant chat" hidden>
          <header class="head">
            <div class="brand">
              <div class="brand-mark" aria-hidden="true">
                <svg viewBox="0 0 32 32" fill="none">
                  <path d="M4.5 27V5h5.4L16 15.4 22.1 5h5.4v22h-5V12.7L16 23.1 10.5 12.7V27h-6Z" fill="#ffffff"/>
                </svg>
              </div>
              <div class="brand-copy">
                <div class="brand-name">Madcraft <span class="tag">Assistant</span></div>
                <div class="brand-sub" data-status-line>
                  <span class="status-dot" data-status-dot aria-hidden="true"></span>
                  <span class="status-copy" data-status-text>Design &middot; Fabrication &middot; Denver, CO</span>
                </div>
              </div>
            </div>
            <div class="head-actions">
              <button type="button" class="icon-btn" data-new aria-label="Start a new chat" title="New chat">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/>
                </svg>
              </button>
              <button type="button" class="icon-btn close-btn" data-close aria-label="Close chat" title="Close chat">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true">
                  <path d="M6 6l12 12M18 6 6 18"/>
                </svg>
              </button>
            </div>
          </header>

          <div class="dock" data-dock>
            <div class="dock-head">
              <span class="dock-label" data-dock-label>Fastest service</span>
              <span class="dock-title" data-dock-title>Talk to a MadCraft pro now</span>
            </div>
            <div class="dock-actions">
              <a class="btn-call" href="tel:${PHONE_TEL}" data-track="phone">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.2a2 2 0 0 1 2.1-.5c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2Z"/>
                </svg>
                <span>Call</span><span class="dock-phone-num">${PHONE_DISPLAY}</span>
              </a>
              <a class="btn-ghost" href="${SMS_HREF}" data-track="sms" aria-label="Text MadCraft at ${PHONE_DISPLAY}">Text</a>
              <a class="btn-ghost" href="${EMAIL_HREF}" data-track="email" aria-label="Email MadCraft at sales@madcraftfab.com">Email</a>
            </div>
            <a class="dock-quote" href="${QUOTE_URL}" target="_blank" rel="noopener" data-track="quote" aria-label="Open the MadCraft quote page to upload a file">
              <span>Have a file? Get a price at madcraftfab.com/quote</span><span aria-hidden="true">&rarr;</span>
            </a>
            <div class="hours-note" data-hours-note hidden></div>
          </div>

          <div class="log" data-log role="log" aria-live="polite" aria-label="Chat messages"></div>

          <form class="composer" data-form autocomplete="off">
            <input data-input type="text" maxlength="2000" placeholder="Tell us what you need made..." aria-label="Message MadCraft assistant" enterkeyhint="send" autocomplete="off">
            <button class="send-btn" data-send type="submit" aria-label="Send message">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M5 12h14M13 6l6 6-6 6"/>
              </svg>
            </button>
          </form>
          <div class="fine-print">MadCraft uses your details only to quote this job. For urgent work, call ${PHONE_DISPLAY}.</div>
        </section>
      </div>
    `;
  }

  // ------------------------------------------------------------------ mount
  var mount;
  if (INLINE) {
    mount = document.querySelector(TARGET);
    if (!mount) {
      mount = document.createElement("div");
      mount.id = TARGET.replace(/^#/, "") || "madcraft-chat";
      document.body.appendChild(mount);
    }
    mount.style.width = "100%";
  } else {
    mount = document.createElement("div");
    mount.id = "madcraft-assistant-widget";
    mount.style.position = "fixed";
    mount.style.top = "0";
    mount.style.left = "0";
    mount.style.width = "0";
    mount.style.height = "0";
    mount.style.zIndex = "2147483000";
    document.body.appendChild(mount);
  }

  var host = document.createElement("div");
  host.style.display = "block";
  host.style.width = "100%";
  host.style.height = "100%";
  mount.appendChild(host);

  var shadow = host.attachShadow({ mode: "open" });
  shadow.innerHTML = buildMarkup();

  var $ = function (sel) { return shadow.querySelector(sel); };
  var shell = $("[data-shell]");
  var launcher = $("[data-launcher]");
  var tip = $("[data-tip]");
  var logEl = $("[data-log]");
  var form = $("[data-form]");
  var input = $("[data-input]");
  var sendBtn = $("[data-send]");
  var dock = $("[data-dock]");
  var dockLabel = $("[data-dock-label]");
  var dockTitle = $("[data-dock-title]");
  var statusLine = $("[data-status-line]");
  var statusText = $("[data-status-text]");
  var hoursNote = $("[data-hours-note]");

  if (INLINE) {
    shell.classList.remove("floating");
    shell.classList.add("inline");
    shell.hidden = false;
    shell.setAttribute("aria-modal", "false");
    launcher.style.display = "none";
    tip.style.display = "none";
  } else {
    shell.classList.add("floating");
    shell.classList.remove("inline");
    shell.hidden = true;
    shell.setAttribute("aria-modal", "true");
  }

  var MIN_TYPING_MS = 450;
  var sessionId = null;
  var recordNo = "";
  var businessStatus = null;
  var hot = false;
  var chatEnded = false;
  var opened = false;
  var historyLoaded = false;
  var busy = false;
  var leadTracked = false;
  var openTracked = false;
  var typingEl = null;
  var typingShownAt = 0;
  var failedText = "";
  var failedRow = null;

  function scrollToBottom() {
    window.requestAnimationFrame(function () {
      try { logEl.scrollTop = logEl.scrollHeight; } catch (e) {}
    });
  }

  function renderRichText(el, text) {
    var value = String(text || "");
    var re = /(https?:\/\/[^\s<>"']+)/g;
    var last = 0;
    var m;
    while ((m = re.exec(value)) !== null) {
      if (m.index > last) el.appendChild(document.createTextNode(value.slice(last, m.index)));
      var raw = m[0];
      var tail = "";
      while (/[.,;:!?)\]]$/.test(raw)) {
        tail = raw.slice(-1) + tail;
        raw = raw.slice(0, -1);
      }
      if (raw.length > 8) {
        var a = document.createElement("a");
        a.href = raw;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = raw;
        el.appendChild(a);
      } else {
        el.appendChild(document.createTextNode(raw));
      }
      if (tail) el.appendChild(document.createTextNode(tail));
      last = m.index + m[0].length;
    }
    if (last < value.length) el.appendChild(document.createTextNode(value.slice(last)));
  }

  function clearChips() {
    // Use up the suggestions for the old message so the chat stays clean.
    var chips = logEl.querySelectorAll(".chips");
    for (var i = 0; i < chips.length; i++) {
      if (chips[i].parentNode) chips[i].parentNode.removeChild(chips[i]);
    }
  }

  function appendMessage(role, text, quickReplies, isTyping) {
    var row = document.createElement("div");
    row.className = "row " + (role === "visitor" ? "visitor" : "assistant");
    var bubbleWrap = document.createElement("div");
    bubbleWrap.className = "bubble-wrap";
    var bubble = document.createElement("div");
    bubble.className = "bubble";

    if (role === "visitor") {
      bubble.textContent = text || "";
      bubbleWrap.appendChild(bubble);
      row.appendChild(bubbleWrap);
    } else {
      var avatar = document.createElement("div");
      avatar.className = "avatar";
      avatar.setAttribute("aria-hidden", "true");
      avatar.textContent = "M";
      row.appendChild(avatar);
      if (isTyping) {
        row.classList.add("typing");
        bubble.setAttribute("aria-label", "MadCraft assistant is typing");
        for (var d = 0; d < 3; d++) {
          var dot = document.createElement("span");
          dot.className = "dot";
          bubble.appendChild(dot);
        }
      } else {
        renderRichText(bubble, text || "");
      }
      bubbleWrap.appendChild(bubble);

      if (quickReplies && quickReplies.length && !isTyping) {
        var chips = document.createElement("div");
        chips.className = "chips";
        quickReplies.forEach(function (q) {
          if (!q) return;
          var label = q.label || q.text || "";
          var el;
          if (q.href) {
            el = document.createElement("a");
            var isCall = q.kind === "call" || q.href.indexOf("tel:") === 0;
            var isHttp = q.href.indexOf("http") === 0;
            el.className = "chip" + (isCall ? " primary" : "") + (isHttp || q.kind === "link" ? " link" : "");
            el.href = q.href;
            if (q.href.indexOf("http") === 0) {
              el.target = "_blank";
              el.rel = "noopener noreferrer";
            }
            el.textContent = label;
          } else {
            el = document.createElement("button");
            el.type = "button";
            el.className = "chip" + (q.kind === "call" ? " primary" : "");
            el.textContent = label;
            el.addEventListener("click", function () {
              if (busy) return;
              clearChips();
              sendMessage(q.text || label);
            });
          }
          chips.appendChild(el);
        });
        bubbleWrap.appendChild(chips);
      }
      row.appendChild(bubbleWrap);
    }
    logEl.appendChild(row);
    if (!isTyping) scrollToBottom();
    return row;
  }

  function addSystemNote(text) {
    var note = document.createElement("div");
    note.className = "system-note";
    note.textContent = text;
    logEl.appendChild(note);
    scrollToBottom();
  }

  function showTyping() {
    if (typingEl) return;
    typingShownAt = Date.now();
    typingEl = appendMessage("assistant", "", null, true);
    scrollToBottom();
  }

  function showReply(fn) {
    // Keep the typing dots on screen for a short beat so replies do not flash.
    var wait = Math.max(0, MIN_TYPING_MS - (Date.now() - typingShownAt));
    window.setTimeout(function () {
      hideTyping();
      fn();
    }, wait);
  }
  function hideTyping() {
    if (typingEl && typingEl.parentNode) typingEl.parentNode.removeChild(typingEl);
    typingEl = null;
  }

  function introText() {
    if (businessStatus && !businessStatus.open) {
      return INTRO + "\n\nClosed now - the team returns " + (businessStatus.next_open || "the next business day") + ". Leave your details and MadCraft will follow up.";
    }
    return INTRO;
  }

  function renderIntro() {
    logEl.innerHTML = "";
    appendMessage("assistant", introText(), INTRO_QUICK);
  }

  function applyStatus(info) {
    if (!info || typeof info.open !== "boolean") return;
    businessStatus = info;
    if (statusLine && statusText) {
      statusLine.classList.remove("has-status", "open", "closed");
      statusLine.classList.add("has-status", info.open ? "open" : "closed");
      statusText.textContent = (info.open ? "Open now" : "Closed now") + " · Denver, CO";
    }
    if (hoursNote) {
      if (info.open) {
        hoursNote.hidden = true;
        hoursNote.textContent = "";
      } else {
        hoursNote.hidden = false;
        hoursNote.textContent = "Closed now. Team returns " + (info.next_open || "the next business day") + ". Leave your details here.";
      }
    }
    // If the intro is the only message on screen, refresh its after-hours note.
    var rows = logEl.querySelectorAll(".row");
    var visitorRows = logEl.querySelectorAll(".row.visitor");
    if (rows.length === 1 && visitorRows.length === 0) {
      renderIntro();
    }
  }

  function fetchStatus() {
    fetch(API + "/api/status", { headers: { "Accept": "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { if (data) applyStatus(data); })
      .catch(function () {});
  }

  function renderHistoryMessages(messages) {
    logEl.innerHTML = "";
    var list = messages || [];
    list.forEach(function (m, idx) {
      var qr = m.role === "assistant" ? (m.quick_replies || null) : null;
      var lastAssistant = m.role === "assistant" && idx === list.length - 1;
      appendMessage(m.role === "visitor" ? "visitor" : "assistant", m.text, lastAssistant && !chatEnded ? qr : null);
    });
  }

  function setHot(value) {
    var next = !!value;
    if (next && !hot) {
      // Fresh transition into a hot lead: announce once through the site analytics.
      if (!leadTracked) {
        leadTracked = true;
        track("generate_lead", { lead_source: "chat_widget" });
      }
    }
    hot = next;
    dock.classList.toggle("hot", hot);
    if (hot) {
      dockLabel.textContent = "Hot lead - call now";
      dockTitle.textContent = "Call for fastest service";
    } else {
      dockLabel.textContent = "Fastest service";
      dockTitle.textContent = "Talk to a MadCraft pro now";
    }
  }

  function resetChatUI(showIntro) {
    sessionId = null;
    recordNo = "";
    failedText = "";
    failedRow = null;
    hot = false;
    chatEnded = false;
    leadTracked = false;
    hideTyping();
    removeStorage(STORAGE_KEY);
    setHot(false);
    if (showIntro !== false) renderIntro();
    else logEl.innerHTML = "";
  }

  function loadHistory() {
    if (historyLoaded) return Promise.resolve();
    historyLoaded = true;
    var saved = getStorage(STORAGE_KEY);
    if (!saved) {
      renderIntro();
      return Promise.resolve();
    }
    return fetch(API + "/api/chat/" + encodeURIComponent(saved), { headers: { "Accept": "application/json" } })
      .then(function (r) {
        if (!r.ok) throw new Error("history " + r.status);
        return r.json();
      })
      .then(function (data) {
        sessionId = data.session_id || saved;
        recordNo = data.record_no || "";
        chatEnded = !!data.ended;
        var list = data.messages || [];
        if (!list.length) {
          removeStorage(STORAGE_KEY);
          sessionId = null;
          renderIntro();
          return;
        }
        setHot(!!data.hot);
        renderHistoryMessages(list);
        scrollToBottom();
      })
      .catch(function () {
        removeStorage(STORAGE_KEY);
        sessionId = null;
        renderIntro();
      });
  }

  function openChat() {
    if (INLINE) return;
    if (opened) return;
    opened = true;
    shell.hidden = false;
    launcher.style.display = "none";
    if (tip) tip.style.display = "none";
    if (!openTracked) {
      openTracked = true;
      track("chat_open", {});
    }
    loadHistory().then(function () {
      scrollToBottom();
      try { input.focus({ preventScroll: true }); } catch (e) { input.focus(); }
    });
  }

  function closeChat() {
    if (INLINE) return;
    opened = false;
    shell.hidden = true;
    launcher.style.display = "grid";
    if (tip) tip.style.display = "";
    try { launcher.focus(); } catch (e) {}
  }

  function sendMessage(rawText) {
    var text = String(rawText || "").trim();
    if (!text || busy) return;
    if (chatEnded) {
      // Previous record was closed. Start a fresh record and UI.
      resetChatUI(false);
    }
    if (!opened && !INLINE) openChat();
    busy = true;
    sendBtn.disabled = true;
    input.value = "";
    clearChips();
    if (failedRow && failedRow.parentNode) failedRow.parentNode.removeChild(failedRow);
    failedRow = appendMessage("visitor", text, null);
    failedText = "";
    showTyping();

    var controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    var timer = controller ? window.setTimeout(function () { controller.abort(); }, 25000) : null;
    var payload = {
      message: text,
      page_url: window.location.href,
      referrer: document.referrer || "",
      lead_source: ""
    };
    if (sessionId) payload.session_id = sessionId;
    try {
      if (typeof window.mcLeadSource === "function") payload.lead_source = window.mcLeadSource() || "";
    } catch (e) {}

    fetch(API + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(payload),
      signal: controller ? controller.signal : undefined
    })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (data) {
          if (!r.ok) throw new Error(data.error || "The chat server returned an error.");
          return data;
        });
      })
      .then(function (data) {
        if (data.session_id && data.session_id !== sessionId) {
          sessionId = data.session_id;
          setStorage(STORAGE_KEY, sessionId);
        }
        recordNo = data.record_no || recordNo;
        chatEnded = !!data.ended;
        failedRow = null;
        setHot(!!data.hot);
        return new Promise(function (resolve) {
          showReply(function () {
            appendMessage("assistant", data.reply || "Sorry, I did not get a reply. Call or text " + PHONE_DISPLAY + ".", data.quick_replies || []);
            if (chatEnded) {
              addSystemNote(recordNo
                ? "Chat record saved (" + recordNo + ") - send a new message to start again"
                : "Chat record saved - send a new message to start again");
            }
            resolve();
          });
        });
      })
      .catch(function (err) {
        hideTyping();
        var msg = (err && err.name === "AbortError")
          ? "The chat server took too long to answer. Please call or text " + PHONE_DISPLAY + " for the fastest service."
          : ((err && err.message && err.message !== "Failed to fetch") ? err.message : "I could not reach the chat server. Please call or text " + PHONE_DISPLAY + " for the fastest service.");
        failedText = text;
        appendMessage("assistant", msg, [
          { label: "Try again", text: failedText, kind: "retry" },
          { label: "Call " + PHONE_DISPLAY, href: "tel:" + PHONE_TEL, kind: "call" }
        ]);
      })
      .then(function () {
        busy = false;
        sendBtn.disabled = false;
        if (timer) window.clearTimeout(timer);
        if ((opened || INLINE) && text) {
          try { input.focus({ preventScroll: true }); } catch (e) {}
        }
      });
  }

  // ----------------------------------------------------------------- events
  if (launcher) {
    launcher.addEventListener("click", openChat);
  }
  var closeBtn = $("[data-close]");
  if (closeBtn) closeBtn.addEventListener("click", closeChat);
  var newBtn = $("[data-new]");
  if (newBtn) {
    newBtn.addEventListener("click", function () {
      if (busy) return;
      resetChatUI(true);
      try { input.focus(); } catch (e) {}
    });
  }
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    sendMessage(input.value);
  });
  input.addEventListener("input", function () {
    if (input.value.length > 2000) input.value = input.value.slice(0, 2000);
  });

  shadow.addEventListener("click", function (e) {
    var target = e.target && e.target.closest ? e.target.closest("a[data-track], .chips a, .dock a") : null;
    if (!target) return;
    var href = target.getAttribute("href") || "";
    if (href.indexOf("tel:") === 0) track("phone_click", { link_location: "chat_widget" });
    else if (href.indexOf("mailto:") === 0) track("email_click", { link_location: "chat_widget" });
    else if (href.indexOf("sms:") === 0) track("sms_click", { link_location: "chat_widget" });
  });

  function trapFocus(e) {
    if (e.key !== "Tab" || !opened || INLINE) return;
    var nodes = shell.querySelectorAll('a[href], button:not([disabled]), input:not([disabled])');
    var items = [];
    for (var i = 0; i < nodes.length; i++) {
      if (nodes[i].getClientRects().length) items.push(nodes[i]);
    }
    if (!items.length) return;
    var first = items[0];
    var last = items[items.length - 1];
    var active = shadow.activeElement;
    if (e.shiftKey && (active === first || active === shell)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && active === last) {
      e.preventDefault();
      first.focus();
    }
  }

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && opened) closeChat();
    trapFocus(e);
  });

  // Initialize
  fetchStatus();
  window.setInterval(fetchStatus, 300000);
  if (INLINE) {
    opened = true;
    shell.hidden = false;
    loadHistory().then(function () {
      if (!sessionId && !logEl.children.length) renderIntro();
    });
  } else {
    if (AUTO_OPEN) openChat();
  }
})();
