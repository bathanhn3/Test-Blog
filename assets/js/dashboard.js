/* Bản tin SEO – đọc data/news.json, data/status.json, data/kb.json rồi vẽ giao diện.
   Không thư viện ngoài. Mọi chuỗi từ dữ liệu đều đi qua esc() trước khi chèn vào HTML. */
(function () {
"use strict";
const TZ = "Asia/Bangkok", PAGE = 30, HOT_HOURS = 72;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const safeUrl = u => /^https?:\/\//i.test(u || "") ? u : "#";
const ext = u => `href="${esc(safeUrl(u))}" target="_blank" rel="noopener noreferrer"`;
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- Chế độ sáng/tối (nhớ trong localStorage) ---------- */
const ICON = {
  auto: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/></svg>',
  light: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg>',
  dark: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>'
};
const TNAME = {auto: "theo hệ thống", light: "sáng", dark: "tối"};
let theme = "auto";
try { theme = localStorage.getItem("seo-theme") || "auto"; } catch (e) {}
if (!ICON[theme]) theme = "auto";
function applyTheme() {
  if (theme === "auto") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.dataset.theme = theme;
  const b = $("theme");
  if (!b) return;
  b.innerHTML = ICON[theme];
  b.title = "Chế độ: " + TNAME[theme] + " (bấm để đổi)";
  b.setAttribute("aria-label", "Chế độ hiển thị: " + TNAME[theme] + ". Bấm để đổi");
}
applyTheme(); // chạy sớm để giảm nháy màu

/* ---------- Tải dữ liệu ---------- */
async function getJSON(url, fallback) {
  try {
    const r = await fetch(url, {cache: "no-cache"});
    if (!r.ok) throw new Error("HTTP " + r.status);
    return await r.json();
  } catch (e) {
    if (fallback !== undefined) return fallback;
    throw e;
  }
}

async function init() {
  applyTheme();
  $("theme").addEventListener("click", () => {
    theme = {auto: "light", light: "dark", dark: "auto"}[theme];
    try { localStorage.setItem("seo-theme", theme); } catch (e) {}
    applyTheme();
  });
  const d = document.body.dataset;
  let NEWS, STATUS, KB;
  try {
    [NEWS, STATUS, KB] = await Promise.all([getJSON(d.news), getJSON(d.status, {sources: {}}), getJSON(d.kb, [])]);
  } catch (e) {
    $("updated").textContent = "Không tải được dữ liệu.";
    $("lead").innerHTML = "";
    $("feed").innerHTML = `<div class="empty"><p>Không tải được dữ liệu tin (${esc(e.message)}).</p><button type="button" class="chip" id="retry">Thử lại</button></div>`;
    $("retry").addEventListener("click", () => location.reload());
    return;
  }
  start(NEWS || {}, STATUS || {sources: {}}, Array.isArray(KB) ? KB : []);
}

function start(NEWS, STATUS, KB) {
  const NOW = Date.now();
  const SRC = NEWS.sources || {}, TOPICS = NEWS.topics || [];
  const ALL = (NEWS.items || []).slice().sort((a, b) => b.published.localeCompare(a.published));
  ALL.forEach(n => { n.tags = n.tags || []; });
  const BY_ID = new Map(ALL.map(n => [n.id, n]));
  const SRC_STATUS = STATUS.sources || {};

  const hrs = iso => (NOW - Date.parse(iso)) / 36e5;
  const fDM = new Intl.DateTimeFormat("en-GB", {timeZone: TZ, day: "2-digit", month: "2-digit"});
  const fDay = t => { const p = Object.fromEntries(fDM.formatToParts(t).map(x => [x.type, x.value])); return p.day + "/" + p.month; };
  const fFull = new Intl.DateTimeFormat("vi-VN", {timeZone: TZ, hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric"});
  const fKey = new Intl.DateTimeFormat("en-CA", {timeZone: TZ});
  const dayKey = t => Date.parse(fKey.format(t));
  function rel(iso) {
    const h = hrs(iso);
    if (h < 1) return Math.max(1, Math.round(h * 60)) + " phút trước";
    if (h < 24) return Math.round(h) + " giờ trước";
    const dd = Math.round((dayKey(NOW) - dayKey(Date.parse(iso))) / 864e5);
    return dd <= 1 ? "Hôm qua" : dd + " ngày trước";
  }
  const isHot = n => !!n.hot && hrs(n.published) <= HOT_HOURS;
  const srcName = k => SRC[k]?.name || k;
  const srcOk = k => { const s = SRC_STATUS[k]; return !s || (s.ok && !s.stale); };

  /* Trạng thái lọc, đọc từ URL để chia sẻ link */
  const P = new URLSearchParams(location.search);
  const st = {
    tag: TOPICS.includes(P.get("tag")) ? P.get("tag") : "",
    q: P.get("q") || "",
    lang: ["vi", "en"].includes(P.get("lang")) ? P.get("lang") : "",
    srcs: new Set(P.get("src") ? P.get("src").split(",").filter(k => SRC[k]) : Object.keys(SRC)),
    sort: P.get("sort") === "hot" ? "hot" : "new",
    shown: PAGE
  };
  $("q").value = st.q; $("sort").value = st.sort;
  function saveUrl() {
    const p = new URLSearchParams();
    if (st.tag) p.set("tag", st.tag);
    if (st.q) p.set("q", st.q);
    if (st.lang) p.set("lang", st.lang);
    if (st.srcs.size !== Object.keys(SRC).length) p.set("src", [...st.srcs].join(","));
    if (st.sort !== "new") p.set("sort", st.sort);
    try { history.replaceState(null, "", (p.toString() ? "?" + p : location.pathname) + location.hash); } catch (e) {}
  }

  /* Bài phụ trong cụm (dup_of) bị ẩn, trừ khi nguồn của bài đại diện đang bị bỏ chọn */
  const visible = n => {
    if (!n.dup_of) return true;
    const rep = BY_ID.get(n.dup_of);
    return !rep || !st.srcs.has(rep.source);
  };
  const MAIN = ALL.filter(n => !n.dup_of);

  /* Dòng cập nhật */
  const errs = Object.keys(SRC).filter(k => !srcOk(k)).length;
  const last = STATUS.last_run || NEWS.updated_at;
  $("updated").innerHTML = `<span class="dot" aria-hidden="true"></span>` +
    (last ? `Cập nhật lúc ${esc(fFull.format(Date.parse(last)))} (giờ VN)` : "Chưa có lần cập nhật nào") +
    (errs ? ` · ${errs} nguồn đang lỗi` : "");

  /* Tin nổi bật: bài hot mới nhất trong 72 giờ, nếu không có thì bài mới nhất từ nguồn chính thức */
  const lead = MAIN.find(isHot) || MAIN.find(n => SRC[n.source]?.kind === "official" && hrs(n.published) < 168) || MAIN[0];
  if (lead) {
    const others = MAIN.filter(n => isHot(n) && n !== lead).slice(0, 2);
    const leadAlso = (lead.also || []).slice(0, 3);
    $("lead").innerHTML = `<span class="kicker"><span class="pulse"></span>${isHot(lead) ? "Tin quan trọng" : "Tin mới"} · ${esc(lead.tags[0] || srcName(lead.source))}</span>
<h1><a ${ext(lead.url)}>${esc(lead.title)}</a></h1>
${lead.summary ? `<p>${esc(lead.summary)}</p>` : ""}
<div class="meta"><a class="btn" ${ext(lead.url)}>Đọc bài gốc ↗</a><span>${esc(srcName(lead.source))} · ${esc(rel(lead.published))}</span></div>
${leadAlso.length ? `<div class="also"><b>Cùng tin này từ</b>${leadAlso.map(a => `<a ${ext(a.url)}>${esc(a.title)}<small>${esc(srcName(a.source))}</small></a>`).join("")}</div>` : ""}
${others.length ? `<div class="also"><b>Tin quan trọng khác</b>${others.map(n => `<a ${ext(n.url)}>${esc(n.title)}<small>${esc(srcName(n.source))}</small></a>`).join("")}</div>` : ""}`;
  } else {
    $("lead").innerHTML = `<span class="kicker">Chưa có tin</span><h1>Dữ liệu đang được lấy lần đầu</h1><p>Tin sẽ xuất hiện sau lần chạy tự động kế tiếp (mỗi 2 giờ).</p>`;
  }

  const week = MAIN.filter(n => hrs(n.published) < 168);
  const cnt = t => week.filter(n => n.tags.includes(t)).length;
  const tallyTopics = TOPICS.filter(cnt).sort((a, b) => cnt(b) - cnt(a));
  const maxC = Math.max(1, ...tallyTopics.map(cnt));

  function hl(s) {
    s = esc(s);
    if (!st.q) return s;
    const q = esc(st.q).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return s.replace(new RegExp(q, "gi"), m => `<mark>${m}</mark>`);
  }
  function card(n) {
    const s = SRC[n.source] || {}, forum = s.kind === "forum" || s.kind === "community", hot = isHot(n), t = Date.parse(n.published);
    return `<article class="item${hot ? " hot" : ""}">
<div class="date"><b>${esc(fDay(t))}</b>${esc(rel(n.published))}</div>
<div><div class="tags">${hot ? '<span class="tag flag">Quan trọng</span>' : ""}${forum ? '<span class="tag forum">Diễn đàn</span>' : ""}${n.tags.map(x => `<button type="button" class="tag" data-tag="${esc(x)}" aria-pressed="${st.tag === x}">${esc(x)}</button>`).join("")}</div>
<h3><a ${ext(n.url)}>${hl(n.title)}</a></h3>
${n.summary ? `<p>${hl(n.summary)}</p>` : ""}
<div class="by"><strong>${esc(srcName(n.source))}</strong><span class="lang">${n.lang === "vi" ? "Tiếng Việt" : "English"}</span><a ${ext(n.url)}>Đọc bài gốc ↗</a>${n.also?.length ? `<span class="alson">+${n.also.length} nguồn khác</span>` : ""}</div>
${n.also?.length ? `<details class="more-src"><summary>+${n.also.length} nguồn khác cùng đưa tin</summary><ul>${n.also.map(a => `<li><a ${ext(a.url)}>${esc(a.title)}</a><small>${esc(srcName(a.source))}</small></li>`).join("")}</ul></details>` : ""}
</div></article>`;
  }

  function render() {
    $("tally").innerHTML = tallyTopics.length
      ? tallyTopics.map(t => `<button type="button" class="trow${st.tag === t ? " on" : ""}" data-tag="${esc(t)}" aria-pressed="${st.tag === t}"><span>${esc(t)}</span><i data-w="${Math.max(4, cnt(t) / maxC * 100)}"></i><b>${cnt(t)}</b></button>`).join("")
      : `<p class="sub">Chưa có tin trong 7 ngày qua.</p>`;
    // Đặt độ rộng thanh qua CSSOM (CSP không cho thuộc tính style nội tuyến)
    document.querySelectorAll("#tally i[data-w]").forEach(i => { i.style.width = i.dataset.w + "%"; });
    $("chips").innerHTML = ["", ...TOPICS].map(t => `<button type="button" class="chip${st.tag === t ? " on" : ""}" data-tag="${esc(t)}" data-chip="1" aria-pressed="${st.tag === t}">${t ? esc(t) : "Tất cả"}</button>`).join("");
    $("langs").innerHTML = [["", "Tất cả"], ["vi", "Tiếng Việt"], ["en", "Tiếng Anh"]].map(([v, l]) => `<button type="button" class="chip${st.lang === v ? " on" : ""}" data-lang="${v}" aria-pressed="${st.lang === v}">${l}</button>`).join("");
    const q = st.q.toLowerCase();
    const list = ALL.filter(n => visible(n) && (!st.tag || n.tags.includes(st.tag)) && st.srcs.has(n.source) && (!st.lang || n.lang === st.lang)
      && (!q || (n.title + " " + (n.summary || "")).toLowerCase().includes(q)));
    if (st.sort === "hot") list.sort((a, b) => (isHot(b) - isHot(a)) || b.published.localeCompare(a.published));
    $("fh").textContent = st.tag ? `Tin về ${st.tag}` : "Tin mới nhất";
    $("count").textContent = `${list.length} tin` + (st.q ? ` khớp “${st.q}”` : "") + ` · từ ${st.srcs.size}/${Object.keys(SRC).length} nguồn`;
    $("feed").innerHTML = list.length ? list.slice(0, st.shown).map(card).join("")
      : `<div class="empty"><p>${ALL.length ? "Không có tin nào khớp bộ lọc hiện tại." : "Chưa có tin nào."}</p>${ALL.length ? '<button type="button" class="chip" id="reset">Xoá bộ lọc</button>' : ""}</div>`;
    const left = list.length - st.shown;
    $("more").innerHTML = left > 0 ? `<button type="button" id="moreBtn">Xem thêm ${Math.min(PAGE, left)} tin (còn ${left})</button>` : "";
    saveUrl();
  }

  $("srcs").innerHTML = Object.entries(SRC).map(([k, v]) => {
    const s = SRC_STATUS[k] || {}, ok = srcOk(k);
    const tip = ok ? "Hoạt động bình thường" : "Lỗi: " + (s.last_error || "không rõ");
    return `<label title="${esc(tip)}"><input type="checkbox" value="${esc(k)}"${st.srcs.has(k) ? " checked" : ""}><span><i class="sdot${ok ? "" : " err"}" aria-hidden="true"></i>${esc(v.name)}${ok ? "" : '<span class="sr">(đang lỗi)</span>'}</span><em>${ALL.filter(n => n.source === k).length}</em></label>`;
  }).join("");
  $("kgrid").innerHTML = KB.map(c => `<div class="kcard"><h3><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${esc(c.icon)}"/></svg>${esc(c.name)}</h3><p class="cnt">${(c.articles || []).length} bài</p><ol>${(c.articles || []).map(a => `<li><a ${ext(a[2])}>${esc(a[0])}<small>${esc(a[1])}</small></a></li>`).join("")}</ol></div>`).join("");

  const setSrcs = all => { st.srcs = new Set(all ? Object.keys(SRC) : []); document.querySelectorAll("#srcs input").forEach(i => { i.checked = all; }); st.shown = PAGE; render(); };
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-tag]");
    if (b) {
      const t = b.dataset.tag;
      st.tag = (st.tag === t && !b.dataset.chip) ? "" : t; st.shown = PAGE; render();
      if (!b.closest("aside")) $("tin-moi").scrollIntoView({behavior: reduceMotion() ? "auto" : "smooth"});
      return;
    }
    const l = e.target.closest("[data-lang]");
    if (l) { st.lang = l.dataset.lang; st.shown = PAGE; render(); return; }
    if (e.target.id === "moreBtn") { st.shown += PAGE; render(); return; }
    if (e.target.id === "srcAll") return setSrcs(true);
    if (e.target.id === "srcNone") return setSrcs(false);
    if (e.target.id === "reset") { st.tag = ""; st.q = ""; st.lang = ""; $("q").value = ""; setSrcs(true); }
  });
  $("srcs").addEventListener("change", e => { e.target.checked ? st.srcs.add(e.target.value) : st.srcs.delete(e.target.value); st.shown = PAGE; render(); });
  /* Kiểu hiển thị Gọn / Đầy đủ, nhớ trong localStorage */
  let view = "full";
  try { view = localStorage.getItem("seo-view") === "compact" ? "compact" : "full"; } catch (e) {}
  const applyView = () => {
    $("feed").classList.toggle("compact", view === "compact");
    document.querySelectorAll("[data-view]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.view === view)));
  };
  document.querySelectorAll("[data-view]").forEach(b => b.addEventListener("click", () => {
    view = b.dataset.view;
    try { localStorage.setItem("seo-view", view); } catch (e) {}
    applyView();
  }));
  applyView();
  $("q").addEventListener("input", e => { st.q = e.target.value.trim(); st.shown = PAGE; render(); });
  $("sort").addEventListener("change", e => { st.sort = e.target.value; render(); });
  const navs = [...document.querySelectorAll("nav a[href^='#']")];
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver(es => es.forEach(en => { if (en.isIntersecting) navs.forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + en.target.id)); }), {rootMargin: "-40% 0px -55% 0px"});
    io.observe($("tin-moi")); io.observe($("kien-thuc"));
  }
  render();
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
})();
