// Общая логика страниц: язык, подключение к серверу, синхронный плеер, лента событий.

// Цвета берутся из темы (style.css, :root)
const THEME = (() => { const cs = getComputedStyle(document.documentElement);
  return { red: cs.getPropertyValue("--red").trim(), accent: cs.getPropertyValue("--accent").trim() }; })();
const CAT_COLORS = (() => {
  const cs = getComputedStyle(document.documentElement), v = (n) => cs.getPropertyValue("--" + n).trim();
  return { women: v("women"), men: v("men"), kids: v("kids"), general: v("general"), unknown: v("unknown") };
})();

// ------------------------------------------------------------------ Языки
const I18N = {
  en: {
    live: "LIVE", nav_live: "Live", nav_analytics: "Analytics", open_screen: "Screen ↗",
    camera: "Camera", screen: "On screen", events: "Events", library: "Ads",
    ai_decision: "Decision", people: "In front", target: "Audience", now_showing: "Playing",
    visitors_today: "Today", unique: "visitors",
    sound_on: "🔊 Sound", sound_off: "🔇 Muted", source: "Source", apply: "Apply",
    custom_ph: "rtsp://… or file path", videos: "", shown_today: "today",
    put_videos: "Add videos to", show_now: "Play now", s: "s", ad_word: "ad",
    privacy: "Faces are processed on-device and never stored", sample: "Demo ads",
    starting: "Starting…", no_one: "No one", weights: "Weights", manual_sel: "Manual",
    no_events: "No events yet", analyzing: "Analyzing…", connecting: "Connecting…",
    ev_in: (e) => `#${e.vid} ${T.cat1[e.category]}`, ev_in_sub: (e) => (e.category === "kids" ? "" : e.age),
    ev_out: (e) => `#${e.vid} left`, ev_out_sub: (e) => `${e.dwell} s · ${e.served ? "saw own ad" : "no own ad"}`,
    ev_source: (e) => `Source: ${e.source}`, ev_error: (e) => `Can't open: ${e.source}`,
    cat: { women: "Women", men: "Men", kids: "Kids", general: "General", unknown: "Unknown" },
    cat1: { women: "woman", men: "man", kids: "child", unknown: "unknown" },
    short: { women: "W", men: "M", kids: "K", unknown: "?" },
    reason: { nobody: "no one", kids: "kids majority", kids_tie: "half kids", women: "women majority",
              men: "men majority", mixed: "mixed", unknown: "unrecognized", random_general: "random",
              manual: "manual", start: "start" },
    today: "Today", all_time: "All time", updated: "Updated",
    k_visitors: "Visitors", k_visitors_sub: "unique", k_dwell: "Avg. time", k_dwell_sub: "in front",
    k_imps: "Impressions", k_imps_sub: "played", k_targeted: "Targeted", k_targeted_sub: "for audience",
    k_reach: "Reach", k_reach_sub: "saw own ad",
    flow_min: "Visitors / min", flow_hour: "Visitors / hour", now: "Now", flow_hint: "Drag or ◀ ▶ to scroll",
    by_group: "By group", by_age: "By age", by_video: "By video", by_reason: "Why chosen",
    dwell_group: "Time by group, s", total: "Total",
    u_visitors: " visitors", u_imps: " plays", u_s: " s",
    ages: { kids: "Kids", young: "13-25", adult: "26-40", senior: "41+" },
    start_screen: "Click to start", start_hint: "then F11 for full screen",
  },
  ru: {
    live: "LIVE", nav_live: "Онлайн", nav_analytics: "Аналитика", open_screen: "Экран ↗",
    camera: "Камера", screen: "На экране", events: "События", library: "Ролики",
    ai_decision: "Решение", people: "Перед экраном", target: "Аудитория", now_showing: "Сейчас",
    visitors_today: "Сегодня", unique: "посетителей",
    sound_on: "🔊 Звук", sound_off: "🔇 Без звука", source: "Источник", apply: "Применить",
    custom_ph: "rtsp://… или путь к файлу", videos: "", shown_today: "сегодня",
    put_videos: "Добавьте в", show_now: "Показать", s: "с", ad_word: "ролик",
    privacy: "Лица обрабатываются на устройстве и не сохраняются", sample: "Демо-ролики",
    starting: "Запуск…", no_one: "Никого", weights: "Вес", manual_sel: "Вручную",
    no_events: "Пока нет событий", analyzing: "Анализ…", connecting: "Подключение…",
    ev_in: (e) => `#${e.vid} ${T.cat1[e.category]}`, ev_in_sub: (e) => (e.category === "kids" ? "" : e.age),
    ev_out: (e) => `#${e.vid} ушёл`, ev_out_sub: (e) => `${e.dwell} с · ${e.served ? "видел свою" : "не видел свою"}`,
    ev_source: (e) => `Источник: ${e.source}`, ev_error: (e) => `Не открылся: ${e.source}`,
    cat: { women: "Женщины", men: "Мужчины", kids: "Дети", general: "Общая", unknown: "Не определён" },
    cat1: { women: "женщина", men: "мужчина", kids: "ребёнок", unknown: "не определён" },
    short: { women: "Ж", men: "М", kids: "Д", unknown: "?" },
    reason: { nobody: "никого", kids: "детей больше", kids_tie: "половина — дети", women: "женщин больше",
              men: "мужчин больше", mixed: "смешанная", unknown: "не распознана", random_general: "случайно",
              manual: "вручную", start: "старт" },
    today: "Сегодня", all_time: "Всё время", updated: "Обновлено",
    k_visitors: "Посетители", k_visitors_sub: "уникальных", k_dwell: "Время", k_dwell_sub: "у экрана",
    k_imps: "Показы", k_imps_sub: "роликов", k_targeted: "Целевые", k_targeted_sub: "под аудиторию",
    k_reach: "Охват", k_reach_sub: "видели свою",
    flow_min: "Посетители / мин", flow_hour: "Посетители / час", now: "Сейчас", flow_hint: "Тяните или ◀ ▶",
    by_group: "По группам", by_age: "По возрасту", by_video: "По роликам", by_reason: "Причины",
    dwell_group: "Время по группам, с", total: "Всего",
    u_visitors: " посетит.", u_imps: " показов", u_s: " с",
    ages: { kids: "Дети", young: "13-25", adult: "26-40", senior: "41+" },
    start_screen: "Нажмите, чтобы начать", start_hint: "затем F11 — полный экран",
  },
};

let LANG = "en";
try { LANG = localStorage.getItem("lang") || "en"; } catch (e) {}
let T = I18N[LANG];

// Подставляет переводы во все элементы с data-i18n / data-i18n-ph
function applyI18n() {
  document.documentElement.lang = LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = T[el.dataset.i18n]; });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = T[el.dataset.i18nPh]; });
  document.querySelectorAll(".lang button").forEach((b) => b.classList.toggle("on", b.dataset.lang === LANG));
}

// Кнопки RU / EN в шапке. onChange — перерисовать то, что строится из кода.
function initLang(onChange) {
  document.querySelectorAll(".lang button").forEach((b) => b.onclick = () => {
    LANG = b.dataset.lang; T = I18N[LANG];
    try { localStorage.setItem("lang", LANG); } catch (e) {}
    applyI18n();
    if (onChange) onChange();
  });
  applyI18n();
}

// ------------------------------------------------------------------ Связь с сервером
function subscribe(onState) {
  let clockOffset = 0;
  const connect = () => {
    const es = new EventSource("/api/events");
    es.onmessage = (e) => {
      const st = JSON.parse(e.data);
      clockOffset = st.server_time - Date.now() / 1000;   // разница часов сервера и браузера
      st.serverNow = () => Date.now() / 1000 + clockOffset;
      onState(st);
    };
    es.onerror = () => { es.close(); setTimeout(connect, 1000); };
  };
  connect();
}

// Плеер, который показывает тот же ролик и с того же места, что и сервер.
class SyncedPlayer {
  constructor(video, curtain, { reportEnded = false } = {}) {
    this.video = video;
    this.curtain = curtain;
    this.reportEnded = reportEnded;
    this.uid = null;
    this.video.addEventListener("ended", () => {
      if (this.reportEnded && this.uid) post("/api/screen/ended", { uid: this.uid });
      this.curtain.style.opacity = 1;
    });
  }

  update(st) {
    const ad = st.ad;
    if (!ad || ad.uid === this.uid) return;
    this.uid = ad.uid;
    const fade = st.fade_ms || 0;
    this.curtain.style.transition = `opacity ${fade}ms`;
    this.curtain.style.opacity = 1;
    setTimeout(() => {
      this.video.src = ad.url;
      this.video.onloadedmetadata = () => {
        const elapsed = st.serverNow() - ad.started_at;
        if (elapsed > 0.3 && elapsed < this.video.duration - 0.5) this.video.currentTime = elapsed;
        this.video.play().catch(() => {});
        this.curtain.style.opacity = 0;
      };
    }, fade);
  }
}

const post = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" },
                                         body: JSON.stringify(body) }).then((r) => r.json());

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ------------------------------------------------------------------ Лента событий
function eventHTML(e) {
  const time = new Date(e.ts * 1000).toLocaleTimeString(LANG === "ru" ? "ru-RU" : "en-GB");
  const col = e.type === "error" ? THEME.red : e.type === "source" ? THEME.accent : CAT_COLORS[e.category] || CAT_COLORS.unknown;
  let icon, main, sub = "";
  if (e.type === "ad") {
    const w = Object.entries(e.comp || {}).map(([k, v]) => `${T.short[k]}${+v.toFixed(2)}`).join(" ");
    icon = "▶"; main = `${esc(e.title)} · ${T.cat[e.category]}`;
    sub = T.reason[e.reason] + (w ? `  [${w}]` : "");
  } else if (e.type === "in") {
    icon = "+"; main = T.ev_in(e); sub = T.ev_in_sub(e);
  } else if (e.type === "out") {
    icon = "−"; main = T.ev_out(e); sub = T.ev_out_sub(e);
  } else {
    icon = e.type === "error" ? "!" : "⟳"; main = e.type === "error" ? T.ev_error(e) : T.ev_source(e);
  }
  return `<div class="ev ev-${e.type}" style="--c:${col}"><span class="ev-time">${time}</span>
            <span class="ev-icon">${icon}</span>
            <span><span class="ev-main">${main}</span>${sub ? ` <span class="ev-sub">— ${sub}</span>` : ""}</span></div>`;
}

// ------------------------------------------------------------------ Рамки лиц поверх картинки камеры
function drawFaces(img, layer, faces) {
  const nw = img.naturalWidth, nh = img.naturalHeight;
  if (!nw) { layer.innerHTML = ""; return; }
  const cw = img.clientWidth, ch = img.clientHeight, k = Math.min(cw / nw, ch / nh);
  const ox = (cw - nw * k) / 2, oy = (ch - nh * k) / 2;          // поля при object-fit: contain
  const GENDER = { women: "Woman", men: "Man", unknown: "Unknown" };
  // Рамки не пересоздаём, а двигаем: у каждого человека своя рамка (по id),
  // поэтому CSS-переход плавно ведёт её от старого места к новому.
  const alive = new Set();
  for (const f of faces || []) {
    const id = "face-" + f.id;
    alive.add(id);
    let el = layer.querySelector("#" + id);
    if (!el) {
      el = document.createElement("div");
      el.id = id;
      el.className = "face appear";
      el.innerHTML = "<span></span>";
      layer.appendChild(el);
      requestAnimationFrame(() => el.classList.remove("appear"));
    }
    const cat = f.confirmed ? f.category : null;
    const x = ox + f.x * nw * k, y = oy + f.y * nh * k, w = f.w * nw * k, h = f.h * nh * k;
    // Подпись подстраивается под размер лица, чтобы на мелких лицах не закрывать картинку:
    // крупное лицо — «Woman | 26-40», среднее — «W 26-40», мелкое — одна буква.
    const SHORT = { women: "W", men: "M", unknown: "?" };
    let label;
    if (!f.confirmed) label = w < 80 ? "" : "Analyzing...";            // мелкое неопознанное лицо — только рамка
    else if (w < 22) label = "";                                       // совсем мелкое — только рамка
    else if (cat === "kids") label = w < 50 ? "C" : "Child";
    else if (w >= 120) label = `${GENDER[cat]} | ${f.age}`;
    else if (w >= 50) label = `${SHORT[cat]} ${f.age}`;
    else label = SHORT[cat];
    const fs = Math.round(Math.max(8, Math.min(11, w * 0.14)));          // шрифт 8–11 px
    el.style.cssText = `--c:${cat ? CAT_COLORS[cat] : CAT_COLORS.unknown};--fs:${fs}px;--bw:${w < 50 ? 1.5 : 2}px;` +
                       `left:${x}px;top:${y}px;width:${w}px;height:${h}px`;
    el.classList.toggle("inside", y < 30);
    const span = el.firstChild;
    if (span.textContent !== label) span.textContent = label;
    span.style.display = label ? "" : "none";
  }
  for (const el of [...layer.children]) if (!alive.has(el.id)) el.remove();
}

// ------------------------------------------------------------------ Камера: кадр за кадром
// Браузер сам просит следующий кадр. Если источник переключается или подвис — просто ждёт,
// а потом продолжает. Рамки лиц приходят вместе с кадром, поэтому всегда совпадают с картинкой.
async function cameraLoop(img, layer) {
  let last = 0, url = null, faces = [];
  window.addEventListener("resize", () => drawFaces(img, layer, faces));
  for (;;) {
    try {
      const r = await fetch(`/camera.jpg?after=${last}`, { cache: "no-store" });
      if (r.status !== 200) continue;
      last = +r.headers.get("X-Frame-Id");
      faces = JSON.parse(r.headers.get("X-Faces") || "[]");
      const u = URL.createObjectURL(await r.blob());
      await new Promise((ok) => { img.onload = img.onerror = ok; img.src = u; });
      if (url) URL.revokeObjectURL(url);
      url = u;
      drawFaces(img, layer, faces);
    } catch (e) {
      await new Promise((ok) => setTimeout(ok, 500));     // сервер перезапускается — пробуем снова
    }
  }
}
