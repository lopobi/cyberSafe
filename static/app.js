/* ==========================================================
   CyberSafe AI - frontend
   Talks to the Python backend:  POST /api/chat  { message }
   Features: chat, news cards, video strip, history, new chat, speech in/out
   ========================================================== */

const VIDEO_ID = "XLvPpirlmEs";
const VIDEO_TITLE = "WHAT IS HACKING?";
const VIDEO_DESC =
  "Hacking means getting into a computer, phone, account or network without permission, " +
  "or using it in a way its owner never intended. Some hackers are criminals who steal " +
  "passwords, money and personal data. Others are 'ethical' hackers who are hired to find " +
  "weak spots first so they can be fixed. Most attacks do not need clever code. They trick " +
  "people into clicking a bad link or sharing a password. Watch the short video, then ask " +
  "me how to stay safe.";

const STORE_KEY = "cybersafe.chats.v1";
const $ = s => document.querySelector(s);
const chatEl = $("#chat");

let chats = [];
let currentId = null;
let voiceOn = false;
let busy = false;

/* ---------------- Storage ---------------- */
function loadChats() {
  try { chats = JSON.parse(localStorage.getItem(STORE_KEY)) || []; } catch { chats = []; }
}
function saveChats() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(chats)); } catch { /* blocked or full */ }
}
const current = () => chats.find(c => c.id === currentId);

function newChat(silent) {
  const cur = current();
  if (cur && cur.messages.length === 0 && !silent) { renderChat(); return; }
  const chat = { id: Date.now().toString(36), title: "New chat", messages: [], ts: Date.now() };
  chats.unshift(chat);
  currentId = chat.id;
  saveChats();
  renderHistory();
  renderChat();
  if (!silent) askServerSilently("hello");
}

/* ---------------- Rendering ---------------- */
function scrollDown() { chatEl.scrollTop = chatEl.scrollHeight; }

function makeMsg(role, contentNode, plainText) {
  const m = document.createElement("div");
  m.className = "msg " + role;
  const av = document.createElement("div");
  av.className = "avatar";
  av.textContent = role === "user" ? "YOU" : "AI";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.appendChild(contentNode);
  if (role === "bot") {
    const tools = document.createElement("div");
    tools.className = "tools";
    const sp = document.createElement("button");
    sp.textContent = "🔊 Listen";
    sp.onclick = () => speak(plainText || bubble.innerText);
    tools.appendChild(sp);
    bubble.appendChild(tools);
  }
  m.append(av, bubble);
  return m;
}

function renderChat() {
  chatEl.innerHTML = "";
  const c = current();
  if (!c) return;
  c.messages.forEach(msg => {
    const node = document.createElement("div");
    if (msg.role === "user") node.textContent = msg.text;
    else node.innerHTML = msg.html;
    chatEl.appendChild(makeMsg(msg.role, node, msg.text));
  });
  scrollDown();
}

function renderHistory() {
  const ul = $("#history");
  ul.innerHTML = "";
  const list = chats.filter(c => c.messages.length > 0);
  if (!list.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = "No conversations yet";
    ul.appendChild(li);
    return;
  }
  list.forEach(c => {
    const li = document.createElement("li");
    if (c.id === currentId) li.classList.add("active");
    const t = document.createElement("span");
    t.className = "t"; t.textContent = c.title;
    const del = document.createElement("button");
    del.textContent = "✕"; del.title = "Delete";
    del.onclick = e => { e.stopPropagation(); deleteChat(c.id); };
    li.append(t, del);
    li.onclick = () => { currentId = c.id; renderHistory(); renderChat(); closeMenu(); };
    ul.appendChild(li);
  });
}

function deleteChat(id) {
  chats = chats.filter(c => c.id !== id);
  if (currentId === id) currentId = null;
  saveChats();
  if (!currentId) newChat(); else { renderHistory(); renderChat(); }
}

function pushMessage(msg) {
  const c = current();
  c.messages.push(msg);
  if (msg.role === "user" && c.title === "New chat") c.title = msg.text.slice(0, 36);
  c.ts = Date.now();
  saveChats();
  renderHistory();
}

function userSay(text) {
  pushMessage({ role: "user", text });
  const node = document.createElement("div");
  node.textContent = text;
  chatEl.appendChild(makeMsg("user", node, text));
  scrollDown();
}

/* Show a bot message from a DOM node (server HTML or built news cards). */
function botSayNode(node) {
  const text = node.innerText || node.textContent;
  pushMessage({ role: "bot", html: node.innerHTML, text });
  chatEl.appendChild(makeMsg("bot", node, text));
  scrollDown();
  if (voiceOn) speak(text);
}

function botSayHtml(html) {
  const node = document.createElement("div");
  node.innerHTML = html;         // html comes from our own knowledge base
  botSayNode(node);
}

function botSayText(text) {
  const node = document.createElement("div");
  node.textContent = text;
  botSayNode(node);
}

function showTyping() {
  const t = document.createElement("div");
  t.className = "typing";
  t.innerHTML = "<span></span><span></span><span></span>";
  const m = makeMsg("bot", t, "");
  m.querySelector(".tools").remove();
  m.id = "typing";
  chatEl.appendChild(m);
  scrollDown();
}
const hideTyping = () => { const t = $("#typing"); if (t) t.remove(); };

/* ---------------- News cards (built with textContent = XSS-safe) ---------------- */
function labelled(label, text) {
  const d = document.createElement("div");
  d.className = "simple";
  const b = document.createElement("b");
  b.textContent = label;
  d.append(b, document.createTextNode(text));
  return d;
}

function renderNews(data) {
  const wrap = document.createElement("div");
  const h = document.createElement("h4");
  h.textContent = data.topic ? "NEWS: " + data.topic.toUpperCase() : "LATEST CYBERSECURITY NEWS";
  wrap.appendChild(h);

  const say = msg => { const p = document.createElement("div"); p.textContent = msg; wrap.appendChild(p); };

  if (!data.total) {
    say("I couldn't reach the news sources right now. Check that this computer is online and try again in a moment. Meanwhile I can still help with tips and device protection.");
    return wrap;
  }
  if (!data.items.length) {
    say(`I searched ${data.total} fresh articles but none matched "${data.topic}". Try a broader word such as "ransomware", "phishing" or "breach".`);
    return wrap;
  }

  data.items.forEach(it => {
    const row = document.createElement("div");
    row.className = "news-item";

    const a = document.createElement("a");
    a.href = it.link; a.target = "_blank"; a.rel = "noopener noreferrer";
    a.textContent = it.title;
    row.appendChild(a);

    const src = document.createElement("div");
    src.className = "src";
    src.textContent = it.source + (it.date ? " · " + it.date : "");
    row.appendChild(src);

    row.appendChild(labelled("In plain words: ", it.plain));
    row.appendChild(labelled("What you can do: ", it.tip));
    wrap.appendChild(row);
  });
  return wrap;
}

/* ---------------- Backend calls ---------------- */
async function callChat(message) {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message })
  });
  if (!res.ok) throw new Error("server " + res.status);
  return res.json();
}

function showReply(data) {
  if (data.type === "news") botSayNode(renderNews(data));
  else botSayHtml(data.html);
}

async function respond(text) {
  const q = text.trim();
  if (!q || busy) return;
  busy = true;
  userSay(q);
  showTyping();
  try {
    showReply(await callChat(q).finally(hideTyping));
  } catch {
    botSayText("I can't reach my brain (the Python server). Make sure it is running with: python server.py");
  }
  busy = false;
}

async function askServerSilently(text) {   // used for the welcome message
  try { showReply(await callChat(text)); }
  catch { botSayText("The Python server isn't running yet. Start it with: python server.py"); }
}

/* ---------------- Speech ---------------- */
let synthVoice = null;
function speak(text) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(String(text).replace(/\s+/g, " ").slice(0, 1200));
  if (synthVoice) u.voice = synthVoice;
  speechSynthesis.speak(u);
}
if ("speechSynthesis" in window) {
  const pick = () => {
    const v = speechSynthesis.getVoices();
    synthVoice = v.find(x => /en[-_](US|GB|ZA)/i.test(x.lang)) || v[0] || null;
  };
  pick();
  speechSynthesis.onvoiceschanged = pick;
}

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const micBtn = $("#mic");
const PLACEHOLDER = "Ask about cybersecurity, or say 'latest news'...";

if (SR) {
  const rec = new SR();
  rec.lang = "en-US";
  rec.interimResults = true;
  rec.continuous = false;
  let finalText = "";
  rec.onstart = () => { micBtn.classList.add("listening"); $("#input").placeholder = "Listening..."; finalText = ""; };
  rec.onresult = e => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const t = e.results[i][0].transcript;
      if (e.results[i].isFinal) finalText += t; else interim += t;
    }
    $("#input").value = finalText || interim;
  };
  rec.onend = () => {
    micBtn.classList.remove("listening");
    $("#input").placeholder = PLACEHOLDER;
    const v = $("#input").value.trim();
    if (v) { $("#input").value = ""; respond(v); }
  };
  rec.onerror = () => micBtn.classList.remove("listening");
  micBtn.onclick = () => {
    if (micBtn.classList.contains("listening")) rec.stop();
    else { try { rec.start(); } catch { /* already started */ } }
  };
} else {
  micBtn.title = "Speech input isn't supported in this browser (try Chrome or Edge)";
  micBtn.style.opacity = ".4";
  micBtn.onclick = () => botSayText("Speech input isn't supported in this browser. Try Chrome or Edge, or type your question.");
}

$("#voiceToggle").onclick = e => {
  voiceOn = !voiceOn;
  e.target.textContent = "VOICE: " + (voiceOn ? "ON" : "OFF");
  if (!voiceOn && "speechSynthesis" in window) speechSynthesis.cancel();
};

/* ---------------- Video strip ---------------- */
function buildVideoStrip() {
  const strip = $("#videoStrip");
  strip.innerHTML = "";

  const thumb = document.createElement("div");
  thumb.className = "thumb";
  thumb.setAttribute("role", "button");
  thumb.tabIndex = 0;
  const img = document.createElement("img");
  img.src = `https://img.youtube.com/vi/${VIDEO_ID}/hqdefault.jpg`;
  img.alt = "Video: what is hacking";
  const play = document.createElement("div");
  play.className = "play"; play.textContent = "▶";
  thumb.append(img, play);

  const loadVideo = () => {
    thumb.innerHTML = "";
    const f = document.createElement("iframe");
    f.src = `https://www.youtube-nocookie.com/embed/${VIDEO_ID}?autoplay=1&rel=0`;
    f.title = "What is hacking";
    f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    f.allowFullscreen = true;
    thumb.appendChild(f);
  };
  thumb.onclick = loadVideo;
  thumb.onkeydown = e => { if (e.key === "Enter" || e.key === " ") loadVideo(); };

  const info = document.createElement("div");
  info.className = "info";
  const h = document.createElement("h3"); h.textContent = "▶ " + VIDEO_TITLE;
  const p = document.createElement("p"); p.textContent = VIDEO_DESC;
  const more = document.createElement("button");
  more.className = "btn ghost small more"; more.textContent = "READ MORE";
  more.onclick = () => {
    strip.classList.toggle("expanded");
    more.textContent = strip.classList.contains("expanded") ? "SHOW LESS" : "READ MORE";
  };
  info.append(h, p, more);

  const hide = document.createElement("button");
  hide.className = "hide"; hide.textContent = "✕"; hide.title = "Hide video";
  hide.onclick = () => strip.remove();

  strip.append(thumb, info, hide);
}

/* ---------------- Menu & wiring ---------------- */
function closeMenu() { $("#sidebar").classList.remove("open"); }
$("#menuBtn").onclick = () => $("#sidebar").classList.toggle("open");

$("#composer").addEventListener("submit", e => {
  e.preventDefault();
  const v = $("#input").value;
  $("#input").value = "";
  respond(v);
});
$("#newChat").onclick = () => { newChat(); closeMenu(); };
$("#clearHistory").onclick = () => {
  if (!confirm("Delete all saved conversations?")) return;
  chats = []; currentId = null; saveChats(); newChat();
};
document.querySelectorAll("[data-q]").forEach(b => b.addEventListener("click", () => respond(b.dataset.q)));

/* ---------------- Init ---------------- */
loadChats();
buildVideoStrip();
const last = chats.find(c => c.messages.length > 0);
if (last) { currentId = last.id; renderHistory(); renderChat(); }
else newChat();
