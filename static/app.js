const $ = (id) => document.getElementById(id);

const form = $("form");
const input = $("url");
const submitBtn = $("submit");
const errorBox = $("error");
const result = $("result");
const optionsBox = $("options");
const PLATFORMS = window.PLATFORMS || [];
const LINK_ICON = $("detected").innerHTML;

let currentUrl = "";

$("year").textContent = new Date().getFullYear();

// ---------- platform logos ----------
function logoSVG(p, color) {
  return `<span class="plogo"><svg viewBox="0 0 24 24" fill="${color || p.hex}" role="img" aria-label="${p.name}"><path d="${p.path}"/></svg></span>`;
}

function detectPlatform(url) {
  let host = "";
  try { host = new URL(url).hostname.toLowerCase(); } catch (_) { return null; }
  return PLATFORMS.find((p) => p.hosts.some((h) => host === h || host.endsWith("." + h))) || null;
}

function renderLogos() {
  const hero = $("hero-logos");
  const featured = ["facebook", "instagram", "tiktok", "youtube", "x", "threads", "snapchat", "pinterest", "reddit", "vimeo"];
  featured.forEach((key) => {
    const p = PLATFORMS.find((x) => x.key === key);
    if (!p) return;
    const el = document.createElement("span");
    el.className = "hero-logo";
    el.title = p.name;
    el.innerHTML = logoSVG(p);
    hero.appendChild(el);
  });
  const more = document.createElement("a");
  more.className = "hero-logo hero-more";
  more.href = "#platforms";
  more.textContent = "+1000";
  hero.appendChild(more);

  const grid = $("platform-grid");
  PLATFORMS.forEach((p) => {
    const card = document.createElement("div");
    card.className = "pf";
    card.style.setProperty("--pf-color", p.hex);
    card.innerHTML = `<span class="pf-icon" style="background:${p.hex}14">${logoSVG(p)}</span>`;
    const text = document.createElement("div");
    const name = document.createElement("b");
    name.textContent = p.name;
    const desc = document.createElement("span");
    desc.textContent = p.desc;
    text.append(name, desc);
    card.appendChild(text);
    grid.appendChild(card);
  });
}
renderLogos();

// show the detected platform's logo inside the input
let lastDetected = null;
function updateDetected() {
  const p = detectPlatform(input.value.trim());
  const box = $("detected");
  if ((p && p.key) === (lastDetected && lastDetected.key)) return;
  lastDetected = p;
  box.innerHTML = p ? logoSVG(p) : LINK_ICON;
  box.title = p ? p.name : "Paste a link";
  box.classList.remove("pop");
  void box.offsetWidth;
  if (p) box.classList.add("pop");
}
input.addEventListener("input", updateDetected);

// ---------- helpers ----------
function setLoading(on) {
  submitBtn.disabled = on;
  submitBtn.querySelector(".spinner").hidden = !on;
  submitBtn.querySelector(".btn-text").textContent = on ? "Processing..." : "Download";
}

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.hidden = false;
}

function formatDuration(sec) {
  if (!sec) return "";
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

function formatSize(bytes) {
  if (!bytes) return "—";
  const mb = bytes / (1024 * 1024);
  return mb >= 1024 ? `${(mb / 1024).toFixed(2)} GB` : `${mb.toFixed(1)} MB`;
}

async function postJSON(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data = {};
  try { data = await res.json(); } catch (_) {}
  if (!res.ok) throw new Error(data.error || `Server error (${res.status})`);
  return data;
}

// ---------- paste button ----------
$("paste").addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    if (text) input.value = text.trim();
    updateDetected();
  } catch (_) {}
  input.focus();
});

// ---------- fetch video info ----------
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const url = input.value.trim();
  if (!url) return;

  errorBox.hidden = true;
  result.hidden = true;
  setLoading(true);

  try {
    const data = await postJSON("/api/info", { url });
    currentUrl = data.url || url;
    renderResult(data, detectPlatform(url) || detectPlatform(currentUrl));
  } catch (err) {
    showError(err.message);
  } finally {
    setLoading(false);
  }
});

function addTag(el, text, cls) {
  const t = document.createElement("span");
  t.className = "tag " + (cls || "");
  t.textContent = text;
  el.appendChild(t);
}

function renderResult(data, platform) {
  const thumb = $("thumb");
  if (data.thumbnail) {
    thumb.src = data.thumbnail;
    thumb.hidden = false;
  } else {
    thumb.removeAttribute("src");
    thumb.hidden = true;
  }

  const dur = formatDuration(data.duration);
  $("duration").textContent = dur;
  $("duration").hidden = !dur;

  const badge = $("platform");
  badge.innerHTML = platform ? logoSVG(platform) : "";
  badge.appendChild(document.createTextNode(platform ? platform.name : (data.platform || "Video")));

  $("title").textContent = data.title;
  $("uploader").textContent = data.uploader ? `By ${data.uploader}` : "";

  optionsBox.innerHTML = "";
  if (!data.options || !data.options.length) {
    showError("No downloadable formats found for this link.");
    return;
  }

  data.options.forEach((opt) => {
    const row = document.createElement("div");
    row.className = "row";

    const q = document.createElement("span");
    q.className = "q";
    q.appendChild(document.createTextNode(opt.label + (opt.fps && opt.fps > 30 ? ` ${Math.round(opt.fps)}fps` : "")));
    if (opt.type === "audio") addTag(q, "MP3", "audio");
    else if (/4K|8K/.test(opt.label)) addTag(q, opt.label.includes("8K") ? "8K" : "4K", "k4");
    else if (/HD|2K/.test(opt.label)) addTag(q, "HD");
    if (opt.best) addTag(q, "BEST", "best");

    const fmt = document.createElement("span");
    fmt.textContent = (opt.ext || "mp4").toUpperCase();

    const size = document.createElement("span");
    size.textContent = (opt.size ? "~" : "") + formatSize(opt.size);

    const cell = document.createElement("span");
    const btn = document.createElement("button");
    btn.className = "btn-dl";
    btn.type = "button";
    btn.innerHTML = downloadIcon() + "<span>Download</span>";
    btn.addEventListener("click", () => startDownload(btn, opt.id));
    cell.appendChild(btn);

    row.append(q, fmt, size, cell);
    optionsBox.appendChild(row);
  });

  result.hidden = false;
  result.scrollIntoView({ behavior: "smooth", block: "start" });
}

function downloadIcon() {
  return '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11m0 0l-4-4m4 4l4-4M5 20h14"/></svg>';
}

// ---------- prepare + download file ----------
async function startDownload(btn, option) {
  btn.disabled = true;
  btn.classList.remove("done", "fail");
  btn.innerHTML = '<span class="spinner"></span><span>Preparing...</span>';
  errorBox.hidden = true;

  try {
    const data = await postJSON("/api/prepare", { url: currentUrl, option });
    const a = document.createElement("a");
    a.href = `/api/file/${data.token}`;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
    btn.classList.add("done");
    btn.innerHTML = "<span>&#10003; Downloaded</span>";
  } catch (err) {
    btn.classList.add("fail");
    btn.innerHTML = "<span>Retry</span>";
    showError(err.message);
  } finally {
    btn.disabled = false;
  }
}
