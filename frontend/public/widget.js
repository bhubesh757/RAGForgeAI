/*!
 * RAGForge chat widget (v0.5). Usage:
 *   <script src="https://<host>/<base>/widget.js" data-chat="PUBLIC_ID" async></script>
 * Optional: data-color="#4f46e5" (button color), data-position="left" (default right),
 *           data-label="Chat with us" (button tooltip / accessible name).
 *
 * The chat runs in an iframe of the hosted page `<base>/c/<PUBLIC_ID>?embed=1`, so the host page
 * never talks to the RAGForge API directly and no credentials are involved. Styles live in a
 * shadow root so they cannot clash with the host page.
 */
(function () {
  "use strict";

  var script = document.currentScript;
  if (!script || !script.src) return;
  var publicId = script.getAttribute("data-chat") || "";
  if (!/^[A-Za-z0-9_-]{8,64}$/.test(publicId)) {
    if (window.console) window.console.warn("RAGForge widget: missing or invalid data-chat id");
    return;
  }
  var registry = (window.__ragforgeWidgets = window.__ragforgeWidgets || {});
  if (registry[publicId]) return;
  registry[publicId] = true;

  var base = new URL(".", script.src).href;
  var chatUrl = base + "c/" + encodeURIComponent(publicId) + "?embed=1";
  var color = script.getAttribute("data-color") || "";
  if (!/^#[0-9a-fA-F]{6}$/.test(color)) color = "#4f46e5";
  var side = script.getAttribute("data-position") === "left" ? "left" : "right";
  var label = (script.getAttribute("data-label") || "Open chat").slice(0, 60);
  var panelId = "ragforge-chat-" + publicId;

  var host = document.createElement("div");
  host.setAttribute("data-ragforge-widget", publicId);
  var root = host.attachShadow ? host.attachShadow({ mode: "open" }) : host;

  var style = document.createElement("style");
  style.textContent =
    ":host{all:initial}" +
    ".rf-btn{position:fixed;bottom:20px;" +
    side +
    ":20px;z-index:2147483646;width:56px;height:56px;" +
    "border-radius:50%;border:0;cursor:pointer;background:" +
    color +
    ";color:#fff;" +
    "box-shadow:0 6px 20px rgba(0,0,0,.25);display:flex;align-items:center;justify-content:center}" +
    ".rf-btn:focus-visible{outline:3px solid #fff;outline-offset:2px;box-shadow:0 0 0 6px " +
    color +
    "}" +
    ".rf-btn svg{width:26px;height:26px}" +
    ".rf-panel{position:fixed;bottom:88px;" +
    side +
    ":20px;z-index:2147483647;width:380px;height:600px;" +
    "max-height:calc(100vh - 108px);border-radius:14px;overflow:hidden;background:#fff;" +
    "box-shadow:0 12px 40px rgba(0,0,0,.3);display:none}" +
    ".rf-panel.rf-open{display:block}" +
    ".rf-panel iframe{width:100%;height:100%;border:0;display:block}" +
    "@media (max-width:480px){.rf-panel{inset:0;width:100%;height:100%;max-height:none;border-radius:0}" +
    ".rf-btn.rf-btn-open{bottom:auto;top:12px;width:44px;height:44px}}";
  root.appendChild(style);

  var chatIcon =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">' +
    '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
  var closeIcon =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">' +
    '<path d="M18 6 6 18M6 6l12 12"/></svg>';

  var button = document.createElement("button");
  button.type = "button";
  button.className = "rf-btn";
  button.setAttribute("aria-label", label);
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", panelId);
  button.title = label;
  button.innerHTML = chatIcon;

  var panel = document.createElement("div");
  panel.className = "rf-panel";
  panel.id = panelId;
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", "Chat");

  var frame = null;
  function ensureFrame() {
    if (frame) return;
    frame = document.createElement("iframe");
    frame.src = chatUrl;
    frame.title = "Chat assistant";
    frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups");
    frame.setAttribute("referrerpolicy", "no-referrer");
    frame.setAttribute("allow", "clipboard-write");
    panel.appendChild(frame);
  }

  function setOpen(open) {
    if (open) ensureFrame();
    panel.className = open ? "rf-panel rf-open" : "rf-panel";
    button.className = open ? "rf-btn rf-btn-open" : "rf-btn";
    button.setAttribute("aria-expanded", open ? "true" : "false");
    button.setAttribute("aria-label", open ? "Close chat" : label);
    button.innerHTML = open ? closeIcon : chatIcon;
  }

  button.addEventListener("click", function () {
    setOpen(panel.className.indexOf("rf-open") === -1);
  });
  // Start loading (and wake a sleeping server) as soon as the visitor shows intent.
  button.addEventListener("pointerenter", ensureFrame);
  button.addEventListener("focus", ensureFrame);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && panel.className.indexOf("rf-open") !== -1) {
      setOpen(false);
      button.focus();
    }
  });

  root.appendChild(panel);
  root.appendChild(button);

  function mount() {
    document.body.appendChild(host);
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);
})();
