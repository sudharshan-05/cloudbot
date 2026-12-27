// Cloud Chatbot frontend.
// Talks to the Flask API with fetch(). The API key never reaches the browser:
// the browser only calls our own /api/* endpoints.
"use strict";

const $ = (id) => document.getElementById(id);
const els = {
  sidebar: $("sidebar"),
  backdrop: $("backdrop"),
  openSidebar: $("open-sidebar"),
  closeSidebar: $("close-sidebar"),
  newChat: $("new-chat"),
  list: $("conversation-list"),
  historyEmpty: $("history-empty"),
  title: $("chat-title"),
  messages: $("messages"),
  welcome: $("welcome"),
  form: $("composer"),
  input: $("input"),
  send: $("send"),
  themeToggle: $("theme-toggle"),
  themeLabel: $("theme-label"),
  toast: $("toast"),
};

const state = {
  currentId: null, // id of the open conversation, null for a new chat
  sending: false,
  viewToken: 0, // bumps whenever the user switches chats, to ignore stale responses
};

// Static SVG icons (constants, never user data).
const ICON = {
  bot: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 18a5 5 0 0 1-.9-9.9A6.5 6.5 0 0 1 18.6 9 4.5 4.5 0 0 1 17.5 18z"/></svg>',
  alert: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/></svg>',
  copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>',
  check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5L20 7"/></svg>',
  trash: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
};

// ---------------------------------------------------------------------------
// API helper
// ---------------------------------------------------------------------------

async function api(path, { method = "GET", body, timeoutMs = 20000 } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res;
  try {
    res = await fetch(path, {
      method,
      body: body === undefined ? undefined : JSON.stringify(body),
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      credentials: "same-origin",
      signal: controller.signal,
    });
  } catch (err) {
    throw new Error(err.name === "AbortError"
      ? "The request timed out. Please try again."
      : "Network error: could not reach the server.");
  } finally {
    clearTimeout(timer);
  }

  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* response was not JSON */ }
  if (!res.ok) throw new Error((data && data.error) || `Request failed (HTTP ${res.status}).`);
  return data;
}

// ---------------------------------------------------------------------------
// Markdown rendering: marked turns Markdown into HTML, then DOMPurify removes
// anything dangerous (scripts, event handlers, javascript: links) before the
// HTML touches the page. AI output is untrusted input.
// ---------------------------------------------------------------------------

const canRenderMarkdown = Boolean(window.marked && window.DOMPurify);

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

if (canRenderMarkdown) {
  window.marked.use({
    gfm: true,
    breaks: true,
    // Layer 1: raw HTML inside Markdown is shown as text, never rendered.
    renderer: { html: (token) => escapeHtml(token.text) },
  });
  // Layer 2: DOMPurify cleans whatever HTML marked produced.
  window.DOMPurify.addHook("afterSanitizeAttributes", (node) => {
    if (node.tagName === "A") {
      node.setAttribute("target", "_blank");
      node.setAttribute("rel", "noopener noreferrer");
    }
  });
}

function renderMarkdown(container, text) {
  if (!canRenderMarkdown) {
    container.textContent = text; // safe fallback: plain text
    return;
  }
  const html = window.marked.parse(text);
  container.innerHTML = window.DOMPurify.sanitize(html, { USE_PROFILES: { html: true } });
  decorateCodeBlocks(container);
}

function decorateCodeBlocks(container) {
  container.querySelectorAll("pre").forEach((pre) => {
    const code = pre.querySelector("code");
    const langClass = code ? [...code.classList].find((c) => c.startsWith("language-")) : null;
    const wrapper = document.createElement("div");
    wrapper.className = "code-block";
    const header = document.createElement("div");
    header.className = "code-header";
    const label = document.createElement("span");
    label.textContent = langClass ? langClass.slice("language-".length) : "code";
    header.append(label, makeCopyButton(() => (code || pre).textContent, "Copy code"));
    pre.replaceWith(wrapper);
    wrapper.append(header, pre);
  });
}

// ---------------------------------------------------------------------------
// Clipboard (navigator.clipboard only works on HTTPS or localhost, so plain
// http://EC2-IP needs the older execCommand fallback)
// ---------------------------------------------------------------------------

async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.className = "visually-hidden";
  document.body.append(ta);
  ta.select();
  const ok = document.execCommand("copy");
  ta.remove();
  if (!ok) throw new Error("copy failed");
}

function setButtonContent(btn, icon, label) {
  btn.innerHTML = icon; // constant SVG
  const span = document.createElement("span");
  span.textContent = label;
  btn.append(span);
}

function makeCopyButton(getText, label = "Copy") {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "action-btn";
  setButtonContent(btn, ICON.copy, label);
  btn.addEventListener("click", async () => {
    try {
      await copyText(getText());
      setButtonContent(btn, ICON.check, "Copied!");
      setTimeout(() => setButtonContent(btn, ICON.copy, label), 1500);
    } catch {
      toast("Could not copy to the clipboard.");
    }
  });
  return btn;
}

// ---------------------------------------------------------------------------
// Messages
// ---------------------------------------------------------------------------

function scrollToBottom() {
  els.messages.scrollTop = els.messages.scrollHeight;
}

function showWelcome(show) {
  els.welcome.hidden = !show;
}

function clearMessages() {
  els.messages.querySelectorAll(".message").forEach((m) => m.remove());
}

function addMessage(role, content) {
  const row = document.createElement("div");
  row.className = `message ${role}`;

  if (role === "user") {
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = content; // user text is shown as-is, never as HTML
    row.append(bubble);
  } else {
    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.innerHTML = role === "error" ? ICON.alert : ICON.bot;
    const body = document.createElement("div");
    body.className = "body";

    if (role === "error") {
      row.setAttribute("role", "alert");
      body.textContent = content;
    } else {
      const md = document.createElement("div");
      md.className = "markdown";
      renderMarkdown(md, content);
      const actions = document.createElement("div");
      actions.className = "message-actions";
      actions.append(makeCopyButton(() => content));
      body.append(md, actions);
    }
    row.append(avatar, body);
  }

  els.messages.append(row);
  scrollToBottom();
  return row;
}

function addTyping() {
  const row = document.createElement("div");
  row.className = "message assistant";
  row.setAttribute("aria-label", "Assistant is typing");
  row.innerHTML = `<div class="avatar">${ICON.bot}</div>
    <div class="body"><div class="typing"><span></span><span></span><span></span></div></div>`;
  els.messages.append(row);
  scrollToBottom();
  return row;
}

function clearErrors() {
  els.messages.querySelectorAll(".message.error").forEach((m) => m.remove());
}

// ---------------------------------------------------------------------------
// Conversations (sidebar)
// ---------------------------------------------------------------------------

function setTitle(title) {
  els.title.textContent = title;
  document.title = title === "New chat" ? "Cloud Chatbot" : `${title} · Cloud Chatbot`;
}

function setUrl(id) {
  history.replaceState(null, "", id ? `#/c/${id}` : location.pathname);
}

function renderConversationList(conversations) {
  els.list.replaceChildren();
  els.historyEmpty.hidden = conversations.length > 0;

  for (const conv of conversations) {
    const li = document.createElement("li");
    li.className = "conversation" + (conv.id === state.currentId ? " active" : "");

    const open = document.createElement("button");
    open.type = "button";
    open.className = "conversation-open";
    open.textContent = conv.title;
    open.title = conv.title;
    open.addEventListener("click", () => openConversation(conv.id));

    const del = document.createElement("button");
    del.type = "button";
    del.className = "conversation-delete";
    del.setAttribute("aria-label", `Delete conversation: ${conv.title}`);
    del.innerHTML = ICON.trash;
    del.addEventListener("click", () => deleteConversation(conv.id, conv.title));

    li.append(open, del);
    els.list.append(li);
  }
}

async function loadConversations() {
  try {
    const data = await api("/api/conversations");
    renderConversationList(data.conversations);
  } catch (err) {
    toast(`Could not load conversations: ${err.message}`);
  }
}

async function openConversation(id) {
  const token = ++state.viewToken;
  closeSidebar();
  try {
    const data = await api(`/api/conversations/${id}`);
    if (token !== state.viewToken) return; // user clicked something else meanwhile
    state.currentId = id;
    clearMessages();
    showWelcome(false);
    data.messages.forEach((m) => addMessage(m.role, m.content));
    setTitle(data.conversation.title);
    setUrl(id);
    loadConversations();
  } catch (err) {
    if (token !== state.viewToken) return;
    toast(err.message);
    newChat();
  }
}

function newChat() {
  state.viewToken++;
  state.currentId = null;
  clearMessages();
  showWelcome(true);
  setTitle("New chat");
  setUrl(null);
  els.list.querySelectorAll(".conversation.active").forEach((li) => li.classList.remove("active"));
  closeSidebar();
  els.input.focus();
}

async function deleteConversation(id, title) {
  if (!confirm(`Delete "${title}"? This cannot be undone.`)) return;
  try {
    await api(`/api/conversations/${id}`, { method: "DELETE" });
    if (state.currentId === id) newChat();
    await loadConversations();
    toast("Conversation deleted.");
  } catch (err) {
    toast(err.message);
  }
}

// ---------------------------------------------------------------------------
// Sending
// ---------------------------------------------------------------------------

async function sendMessage(rawText) {
  const text = rawText.trim();
  if (!text || state.sending) return;

  state.sending = true;
  updateSendButton();
  clearErrors();
  showWelcome(false);

  const token = state.viewToken;
  const userRow = addMessage("user", text);
  els.input.value = "";
  autoResize();
  const typing = addTyping();

  try {
    const data = await api("/api/chat", {
      method: "POST",
      body: { message: text, conversation_id: state.currentId },
      timeoutMs: 130000, // the AI can be slow; the server gives up before this
    });
    typing.remove();
    if (token !== state.viewToken) {
      loadConversations(); // user switched chats while waiting; just refresh the list
      return;
    }
    addMessage("assistant", data.reply);
    state.currentId = data.conversation.id;
    setTitle(data.conversation.title);
    setUrl(state.currentId);
    loadConversations();
  } catch (err) {
    typing.remove();
    if (token !== state.viewToken) return;
    // The server saved nothing, so put the text back for an easy retry.
    userRow.remove();
    addMessage("error", err.message);
    els.input.value = text;
    autoResize();
  } finally {
    state.sending = false;
    updateSendButton();
    els.input.focus();
  }
}

function updateSendButton() {
  els.send.disabled = state.sending || els.input.value.trim() === "";
}

function autoResize() {
  els.input.style.height = "auto";
  els.input.style.height = `${Math.min(els.input.scrollHeight, 200)}px`;
  updateSendButton();
}

// ---------------------------------------------------------------------------
// UI helpers: toast, theme, mobile sidebar
// ---------------------------------------------------------------------------

let toastTimer;
function toast(message) {
  els.toast.textContent = message;
  els.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { els.toast.hidden = true; }, 3000);
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  els.themeLabel.textContent = theme === "dark" ? "Light mode" : "Dark mode";
  try { localStorage.setItem("theme", theme); } catch { /* storage blocked */ }
}

function openSidebar() {
  els.sidebar.classList.add("open");
  els.backdrop.hidden = false;
}

function closeSidebar() {
  els.sidebar.classList.remove("open");
  els.backdrop.hidden = true;
}

// ---------------------------------------------------------------------------
// Wire up events
// ---------------------------------------------------------------------------

els.form.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(els.input.value);
});

els.input.addEventListener("input", autoResize);
els.input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    sendMessage(els.input.value);
  }
});

els.welcome.querySelectorAll(".suggestion").forEach((btn) => {
  btn.addEventListener("click", () => sendMessage(btn.dataset.prompt));
});

els.newChat.addEventListener("click", newChat);
els.openSidebar.addEventListener("click", openSidebar);
els.closeSidebar.addEventListener("click", closeSidebar);
els.backdrop.addEventListener("click", closeSidebar);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSidebar(); });

els.themeToggle.addEventListener("click", () => {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
});

// ---------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------

els.themeLabel.textContent = document.documentElement.dataset.theme === "dark" ? "Light mode" : "Dark mode";
loadConversations();
const match = location.hash.match(/^#\/c\/(\d+)$/);
if (match) openConversation(Number(match[1]));
els.input.focus();
