/* Support chat widget. Add it to any page with one line:
   <script src="https://YOUR-SERVER/widget.js" defer></script> */
(() => {
  if (window.SupportChat) return;
  const server = new URL(document.currentScript.src).origin;
  const newId = () => crypto.randomUUID?.() ??
    "10000000-1000-4000-8000-100000000000".replace(/[018]/g, c =>
      (+c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> +c / 4).toString(16));
  const session = newId();
  const suggestions = ["How much is a visit?", "Are you open on Saturday?", "My pipe burst, what do I do?"];

  // The pixel font has to be loaded by the page itself, also when the widget is on another website.
  if (![...document.querySelectorAll("link")].some(l => l.href.includes("Jersey+15"))) {
    const fonts = document.createElement("link");
    fonts.rel = "stylesheet";
    fonts.href = "https://fonts.googleapis.com/css2?family=Jersey+15&family=Press+Start+2P&display=swap";
    document.head.append(fonts);
  }

  // Tappy, the pixel tap. One letter is one pixel.
  const colors = { k: "#0e1348", p: "#ff5fb0", b: "#2db7cc", w: "#ffffff", d: "#6d28d9" };
  const pixels = [
    "...kkkkkkkk.....", "...kppppppk.....", "...kkkkkkkk.....", "......kk........",
    "...kkkkkkkkkk...", "..kbbbbbbbbbbk..", "..kbwwbbbwwbbbk.", "..kbwkbbbwkbbbbk",
    "..kbbbbbbbbbbbbk", "..kbbbkkkbbbbbbk", "..kkkkkkkkkbbbbk", "..........kbbbbk",
    "..........kkkkkk", "............dd..", "...........dddd.", "............dd..",
  ];
  const draw = (rows, top) => rows.map((row, y) => [...row].map((c, x) =>
    colors[c] ? `<path fill="${colors[c]}" d="M${x} ${y + top}h1v1h-1z"/>` : "").join("")).join("");
  const mascot = `<svg viewBox="0 0 16 17" aria-hidden="true">${draw(pixels.slice(0, 13), 0)}<g class="drip">${draw(pixels.slice(13), 13)}</g></svg>`;

  const host = document.createElement("div");
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
<style>
:host { all:initial; }
* { box-sizing:border-box; }
.chat { --navy:#0e1348; --lime:#cfe94b; --violet:#6d28d9; --pink:#ff5fb0; --sun:#ffe45c;
  --big:"Press Start 2P", "Courier New", monospace;
  --edge:0 -4px var(--navy), 0 4px var(--navy), -4px 0 var(--navy), 4px 0 var(--navy);
  letter-spacing:.02em; font-synthesis:none; font:400 23px/1.25 "Jersey 15", "Noto Sans Bengali", "Nirmala UI", "Segoe UI", sans-serif; color:var(--navy); }
button, input, textarea { font:inherit; color:inherit; border-radius:0; }
button { cursor:pointer; }
svg { display:block; shape-rendering:crispEdges; }
:focus-visible { outline:4px solid var(--violet); outline-offset:4px; }
[hidden] { display:none !important; }
.launch { position:fixed; right:28px; bottom:28px; z-index:2147483000; display:flex; align-items:center; gap:14px; background:var(--navy); color:var(--lime); border:0; padding:10px 18px 10px 12px; font-size:25px; box-shadow:0 -4px #fff, 0 4px #fff, -4px 0 #fff, 4px 0 #fff, 8px 8px var(--pink); }
.launch svg { width:52px; background:var(--lime); padding:4px; }
.launch:hover { background:var(--violet); color:#fff; }
.panel { position:fixed; right:28px; bottom:28px; z-index:2147483000; width:390px; height:min(640px, calc(100dvh - 56px)); display:flex; flex-direction:column; background:#fff; box-shadow:var(--edge), 12px 12px var(--violet); }
.head { display:flex; align-items:center; gap:12px; background:var(--navy); color:#fff; padding:10px 6px 10px 14px; }
.head svg { width:44px; background:var(--lime); padding:4px; }
.head strong { flex:1; font:400 14px/1.4 var(--big); color:var(--lime); }
.head button { background:none; border:0; color:#fff; padding:8px 12px; }
.head button:hover { background:var(--violet); }
.head button:focus-visible { outline-color:#fff; outline-offset:-4px; }
.log { flex:1; overflow-y:auto; padding:20px 18px; display:flex; flex-direction:column; gap:18px; }
.log:focus-visible { outline-offset:-4px; }
.msg { max-width:88%; padding:8px 12px; margin:0 4px; white-space:pre-wrap; overflow-wrap:anywhere; box-shadow:var(--edge); }
.bot { align-self:flex-start; background:#fff; }
.me { align-self:flex-end; background:var(--lime); }
.sources { display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; font-size:21px; margin-top:-4px; }
.sources a { color:var(--navy); background:var(--sun); padding:3px 8px; text-decoration:underline; text-underline-offset:3px; }
.sources a:hover { background:var(--pink); }
.wait { display:flex; gap:8px; padding:15px 14px; }
.wait i { width:10px; height:10px; background:var(--violet); animation:blink 1.2s steps(2) infinite; }
.wait i:nth-child(2) { animation-delay:.2s } .wait i:nth-child(3) { animation-delay:.4s }
@keyframes blink { 0%, 60%, 100% { opacity:.25 } 30% { opacity:1 } }
.ideas { display:flex; flex-direction:column; align-items:flex-start; gap:18px; padding:0 4px; }
.ideas button { background:var(--sun); border:0; box-shadow:var(--edge); padding:6px 12px; text-align:left; }
.ideas button:hover { background:var(--pink); }
form.details { background:#eef6c4; box-shadow:var(--edge); margin:0 4px; padding:16px; display:grid; gap:12px; }
label { display:grid; gap:5px; }
input, textarea { width:100%; border:3px solid var(--navy); padding:7px 9px; background:#fff; }
textarea { resize:none; }
textarea::placeholder { color:#3d4680; opacity:1; }
.primary { background:var(--violet); color:#fff; border:0; padding:12px 14px; font:400 13px/1.4 var(--big); }
.primary:hover { background:#5b1fbb; }
.primary:disabled { opacity:.55; cursor:default; }
.error { color:#a3123f; margin:0; }
form.ask { display:flex; gap:10px; padding:12px; border-top:4px solid var(--navy); }
form.ask textarea { flex:1; height:50px; padding:7px 9px; scrollbar-width:none; }
.mode { font-size:19px; color:#3d4680; padding:0 14px 10px; margin:0; }
@media (max-width:480px) { .panel { inset:0; width:auto; height:100dvh; box-shadow:none; } .launch { right:20px; bottom:20px; padding:8px; } .launch span { display:none; } }
@media (prefers-reduced-motion:reduce) { .wait i { animation:none; opacity:.6 } }
</style>
<div class="chat">
  <button class="launch" type="button" aria-label="Ask me anything">${mascot}<span>Ask me anything</span></button>
  <section class="panel" role="dialog" aria-label="Chat with Tidewell" hidden>
    <div class="head">${mascot}<strong>Tappy</strong><button type="button" class="close">Close</button></div>
    <div class="log" role="log" aria-live="polite" tabindex="0" aria-label="Conversation"></div>
    <form class="ask">
      <textarea rows="1" maxlength="1000" aria-label="Your question" placeholder="Type your question"></textarea>
      <button class="primary">Send</button>
    </form>
    <p class="mode" hidden>AI is off. Replies are quoted from the help pages.</p>
  </section>
</div>`;

  const $ = s => root.querySelector(s);
  const log = $(".log"), box = $("form.ask textarea"), send = $("form.ask .primary");
  const add = (tag, className, text) => {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    log.append(node);
    log.scrollTop = log.scrollHeight;
    return node;
  };

  async function post(path, body) {
    const response = await fetch(server + path, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body), signal: AbortSignal.timeout(75000),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw Object.assign(new Error(), { shown: typeof data.detail === "string" ? data.detail : "" });
    return data;
  }

  function showSources(sources) {
    if (!sources.length) return;
    const row = add("div", "sources", "From: ");
    for (const s of sources) {
      const link = document.createElement("a");
      const onThisPage = Boolean(document.getElementById(s.id));
      link.href = `${onThisPage ? "" : server + "/"}#${encodeURIComponent(s.id)}`;
      link.textContent = s.label;
      if (onThisPage) {
        link.addEventListener("click", () => {
          if (innerWidth <= 1000) close();  // the chat would cover the text; it keeps its messages
          if (location.hash === link.hash) dispatchEvent(new HashChangeEvent("hashchange"));
        });
      } else {
        link.target = "_blank";  // never navigate away and lose the conversation
        link.rel = "noopener";
      }
      row.append(link);
    }
    log.scrollTop = log.scrollHeight;
  }

  function showForm(question) {
    if ($("form.details")) { $("form.details").scrollIntoView({ block: "end" }); return; }
    const id = newId();  // the same id is reused on retry, so an enquiry is never saved twice
    const form = add("form", "details");
    form.noValidate = true;
    form.innerHTML = `
      <label>Name<input name="name" maxlength="100" autocomplete="name"></label>
      <label>Phone or email<input name="contact" maxlength="200"></label>
      <label>How can we help?<textarea name="details" rows="2" maxlength="1000"></textarea></label>
      <p class="error" role="alert" hidden></p>
      <button class="primary">Send details</button>`;
    form.elements.details.value = question;
    const error = form.querySelector(".error"), button = form.querySelector("button");
    const fail = (text, field) => { error.textContent = text; error.hidden = false; field?.focus(); };
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const { name, contact, details } = form.elements;
      if (!name.value.trim()) return fail("Enter your name.", name);
      if (!/\S@\S|(\d\D*){7}/.test(contact.value)) return fail("Enter a phone number or an email address.", contact);
      button.disabled = true;
      error.hidden = true;
      try {
        await post("/api/enquiry", { enquiry_id: id, session_id: session, name: name.value, contact: contact.value, details: details.value });
        const sentTo = contact.value.trim();
        form.remove();
        add("div", "msg bot", `Details sent. Our team will contact you at ${sentTo}.`);
        box.focus();
      } catch (problem) {
        button.disabled = false;
        fail(problem.shown || "Your details weren't sent. Try again, or call 555-0142.");
      }
    });
    log.scrollTop = log.scrollHeight;
  }

  let busy = false;
  async function ask(question) {
    question = question.trim();
    if (!question || busy) return;
    busy = send.disabled = true;
    $(".ideas")?.remove();
    box.value = "";
    add("div", "msg me", question);
    const wait = add("div", "msg bot wait");
    wait.setAttribute("aria-label", "Writing a reply");
    wait.innerHTML = "<i></i><i></i><i></i>";
    try {
      const data = await post("/api/chat", { session_id: session, message: question });
      wait.remove();
      add("div", "msg bot", data.reply);
      showSources(data.sources);
      if (data.handoff) showForm(question);
    } catch (problem) {
      wait.remove();
      add("div", "msg bot", problem.shown || "Your message didn't go through. Send it again, or call 555-0142.");
      if (!problem.shown) box.value = question;
    } finally {
      busy = send.disabled = false;
    }
  }

  function open(question) {
    $(".panel").hidden = false;
    $(".launch").hidden = true;
    if (!log.childElementCount) {
      add("div", "msg bot", "Hi! Ask me about prices, opening hours or a plumbing problem.");
      const ideas = add("div", "ideas");
      for (const text of suggestions) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = text;
        button.addEventListener("click", () => { ask(text); box.focus(); });
        ideas.append(button);
      }
      fetch(server + "/api/info").then(r => r.json()).then(i => { $(".mode").hidden = i.mode === "ai"; }).catch(() => {});
    }
    box.focus();
    if (typeof question === "string") ask(question);
  }
  function close() {
    $(".panel").hidden = true;
    $(".launch").hidden = false;
    $(".launch").focus();
  }

  $(".launch").addEventListener("click", () => open());
  $(".close").addEventListener("click", close);
  root.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
  $("form.ask").addEventListener("submit", e => { e.preventDefault(); ask(box.value); });
  box.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(box.value); }
  });
  document.body.append(host);
  window.SupportChat = { open, close, mascot };
})();
