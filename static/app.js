const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)],
  content = $("main"),
  modal = $("dialog");
let data,
  page = location.hash.slice(1) || "Overview",
  synced = 0,
  previous = "",
  filters = {},
  toastId,
  selectedReport = "all";
const sections = ["Overview", "People", "Activity", "Cameras", "Reports"];
const icon = (name) => `<i data-lucide="${name}"></i>`;
const icons = () => lucide.createIcons();
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (t) =>
      ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&#39;" })[
        t
      ],
  );
const btn = (action, text, cls = "secondary") =>
  `<button type="button" class="${cls}" data-go="${action}">${text}</button>`;
const arrow = icon("arrow-up-right");
const now = () => data.now + (Date.now() - synced) / 1000;
const admin = () => data.role === "admin";
const dt = (t, opt) =>
  t
    ? new Date(t * 1000).toLocaleString("en-US", {
        timeZone: data.shift.zone,
        ...opt,
      })
    : "—";
const clock = (t) =>
  dt(t, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
const hour = (t) => dt(t, { hour: "numeric", minute: "2-digit" });
const date = (t) => dt(t, { month: "short", day: "numeric", year: "numeric" });
const duration = (n) =>
  [Math.floor(n / 3600), Math.floor(n / 60) % 60, Math.floor(n) % 60]
    .map((x) => String(Math.max(x, 0)).padStart(2, "0"))
    .join(":");
const find = (pid) => data.people.find((p) => p.pid === pid);
const photo = (p) =>
  p?.photo
    ? `<img class="avatar" alt="" src="/api/person/${data.shift.id}/${p.pid}">`
    : `<span class="avatar">${icon("user-round")}</span>`;
const person = (p) => `<span class="id">${photo(p)}${p.pid}</span>`;
const chip = (x) =>
  `<span class="chip ${x == "Exit" ? "blue" : x == "Outside" ? "grey" : ""}">${x == "Entry" || x == "Exit" ? icon(x == "Entry" ? "log-in" : "log-out") : ""}${x}</span>`;
const timer = (p, total = true) =>
  `<span ${p.status == "Inside" ? `data-start="${p.last_entry}" data-base="${total ? p.confirmed : 0}"` : ""}>${duration((total ? p.confirmed : 0) + p.ongoing)}</span>`;
const empty = (msg) => `<div class="empty">${msg}</div>`;
const table = (heads, body) =>
  body
    ? `<div class="scroll"><table><thead><tr>${heads.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`
    : empty("No matching records");
const option = (v, t, selected) =>
  `<option value="${esc(v)}" ${String(v) == String(selected) ? "selected" : ""}>${esc(t)}</option>`;
const input = (label, name, val, type = "text", attrs = "") =>
  `<label>${label}<input name="${name}" type="${type}" value="${esc(val)}" ${attrs}></label>`;
const select = (label, name, opts, val) =>
  `<label>${label}<select name="${name}">${opts.map((o) => (Array.isArray(o) ? option(...o, val) : option(o, o, val))).join("")}</select></label>`;
const check = (name, text, yes, disabled = false) =>
  `<label class="row"><input name="${name}" type="checkbox" ${yes ? "checked" : ""} ${disabled ? "disabled" : ""}>${text}</label>`;
function toast(msg) {
  clearTimeout(toastId);
  $("#toast").textContent = msg;
  $("#toast").style.display = "block";
  toastId = setTimeout(() => ($("#toast").style.display = "none"), 3400);
}
async function api(path, body) {
  const r = await fetch(
    "/api/" + path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "X-Gatewise": "1", "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  if (r.status === 401 && path !== "login") {
    login();
    throw Error("Sign in required");
  }
  if (!r.ok) {
    const detail = (await r.json().catch(() => ({}))).detail;
    throw Error(
      typeof detail == "string"
        ? detail
        : detail?.[0]?.msg || "Unable to complete request",
    );
  }
  return r.json();
}
function login() {
  modal.close();
  data = null;
  previous = "";
  $("header").innerHTML = "";
  content.innerHTML = `<form id="login" class="panel pad stack login"><h1>Gatewise</h1><p>Sign in to your monitoring station</p>${select("Access level", "role", ["admin", "viewer"])}${input("Password", "password", "", "password", 'required autocomplete="current-password"')}<button class="primary">Sign in</button><div class="error"></div></form>`;
}
async function sync(force = false) {
  const d = await api("state");
  const sig = JSON.stringify([
    d.shift,
    d.events,
    d.alerts,
    d.cameras.map((c) => [c.status, c.line, c.axis]),
    d.deliveries,
    d.role,
  ]);
  if (data && d.shift.id !== data.shift.id) {
    modal.close();
    filters = {};
  }
  data = d;
  synced = Date.now();
  if (force || previous !== sig) {
    previous = sig;
    render();
  }
  tick();
}
function tick() {
  if (!data) return;
  $$("[data-start]").forEach(
    (e) =>
      (e.textContent = duration(+e.dataset.base + now() - e.dataset.start)),
  );
  $$(".clock").forEach((e) => (e.textContent = clock(now())));
  $$("[data-age]").forEach((e) => {
    const s = now() - e.dataset.age;
    e.textContent =
      s < 60
        ? "Just now"
        : s < 3600
          ? Math.floor(s / 60) + " min ago"
          : s < 86400
            ? Math.floor(s / 3600) + " hr ago"
            : date(e.dataset.age);
  });
}
function show(title, body, cls = "") {
  modal.className = cls;
  modal.innerHTML = `<div class="between paneltitle"><h2>${title}</h2><button aria-label="Close" data-go="close">${icon("x")}</button></div><div class="pad stack">${body}<div class="error" hidden></div></div>`;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
  icons();
  tick();
}
function header() {
  const navIcons = ["layout-dashboard", "users", "activity", "video", "files"];
  $("header").innerHTML =
    `<div class="bar"><a class="brand" href="#Overview"><img src="/static/mark.svg" alt="">Gatewise</a><nav>${sections.map((name, i) => (!admin() && i >= 3 ? "" : btn(name, icon(navIcons[i]) + name, page == name ? "active" : ""))).join("")}</nav><div class="actions"><button aria-label="Alerts" data-go="Alerts">${icon("bell")}${data.alerts.length ? "<em></em>" : ""}</button>${admin() ? `<button aria-label="Settings" data-go="settings">${icon("settings")}</button>` : ""}<button class="admin" aria-label="Account" data-go="account"><span>${admin() ? "AD" : "VI"}</span>${icon("chevron-down")}</button></div></div>`;
}
function heading() {
  return `<div class="heading"><div><div class="row"><h1>${page == "Overview" ? "Live overview" : page}</h1>${data.demo ? '<span class="chip demo">Demo mode</span>' : ""}</div><div class="sub">${icon("map-pin")}Main entrance<b></b>${date(data.now)}<b></b>${data.shift.zone}</div></div><div class="row">${btn("shift", icon("calendar-days") + "Current shift " + icon("chevron-down"))}${admin() ? btn(page == "Cameras" ? "configure" : "export", page == "Cameras" ? icon("sliders-horizontal") + "Configure cameras" : icon("download") + "Export report", "primary") : ""}</div></div>`;
}
function spark(values, color, id) {
  const a = Math.min(...values),
    b = Math.max(...values);
  const pts = values.map((v, i) => [
    (i * 100) / (values.length - 1),
    33 - ((v - a) * 28) / (b - a || 1),
  ]);
  const path = pts
    .map(([x, y], i) =>
      !i ? `M0 ${y}` : `C${x - 2} ${pts[i - 1][1]} ${x - 3} ${y} ${x} ${y}`,
    )
    .join(" ");
  return `<svg class="spark" viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="g${id}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${color}" stop-opacity=".22"/><stop offset="1" stop-color="${color}" stop-opacity=".01"/></linearGradient></defs><path d="${path} L100 40 H0Z" fill="url(#g${id})"/><path d="${path}" vector-effect="non-scaling-stroke" stroke-width="2" stroke-linecap="round" fill="none" stroke="${color}"/></svg>`;
}
function metrics() {
  const values = [[], [], [], [], []],
    seen = new Set(),
    events = data.events.slice().reverse();
  let e = 0,
    x = 0,
    j = 0;
  for (let i = 0; i <= 20; i++) {
    const t = data.shift.start + ((data.now - data.shift.start) * i) / 20;
    while (j < events.length && events[j].at <= t) {
      const ev = events[j++];
      seen.add(ev.pid);
      ev.direction == "Entry" ? e++ : x++;
    }
    [data.shift.opening + e - x, seen.size, e, x, seen.size - e + x].forEach(
      (v, k) => values[k].push(v),
    );
  }
  return `<div class="metrics">${[
    [
      "Currently inside",
      data.inside,
      "users-round",
      "#00aa7b",
      "#ddf8ee",
      "inside",
    ],
    [
      "Unique people",
      data.people.length,
      "user-round-check",
      "#397fee",
      "#e8f1ff",
      "People",
    ],
    ["Total entries", data.entries, "log-in", "#00a899", "#dcf7f4", "entries"],
    ["Total exits", data.exits, "log-out", "#875ce1", "#f1ebff", "exits"],
    [
      "Currently outside",
      data.outside,
      "user-round-minus",
      "#eb8a26",
      "#fff1df",
      "outside",
    ],
  ]
    .map(
      ([label, n, ic, color, tint, to], i) =>
        `<button data-go="${to}" class="metric" title="${label} · cumulative shift history"><div class="row"><span class="symbol" style="--color:${color};--tint:${tint}">${icon(ic)}</span>${label}</div><div class="between"><strong>${n}</strong>${spark(values[i], color, i)}</div></button>`,
    )
    .join("")}</div>`;
}
function feed(i) {
  const c = data.cameras[i],
    online = ["Demo", "Online"].includes(c.status),
    name = i ? "Exit" : "Entry",
    line = i ? "#62ceff" : "#50ffc0";
  const boxes =
    data.demo && data.people.length >= 19
      ? i
        ? [[45.2, 8, 21, 82, 17]]
        : [
            [28, 22, 16, 71, 19],
            [65.6, 16.5, 9.6, 40, 18],
          ]
      : [];
  return `<div class="feed" style="--line:${line}">${online ? `<img ${data.demo ? `src="/static/${name.toLowerCase()}.png"` : `data-frame="${i}" src="/api/camera/${i}"`} alt="${name} camera">${boxes.map(([x, y, w, h, p]) => `<div class="track ${i ? "exit" : ""}" style="left:${x}%;top:${y}%;width:${w}%;height:${h}%"><span>PERSON-00${p}</span></div>`).join("")}<div class="boundary ${c.axis == "x" ? "vertical" : ""}" style="${c.axis == "x" ? "left" : "top"}:${c.line * 100}%"></div>` : empty(c.status)}<div class="between"><div class="camtitle">${online ? '<span class="dot"></span>' : ""}Cam 0${i + 1}<b></b>${name}</div><span class="clock"></span></div><div class="between bottom"><span>${icon("video")}${data.demo ? "Demo feed" : c.status}</span><button data-go="expand:${i}" aria-label="Expand ${name} camera">${icon("maximize")}</button></div></div>`;
}
function feeds() {
  const n = data.cameras.filter((c) =>
    ["Online", "Demo"].includes(c.status),
  ).length;
  return `<div class="between section"><div class="row"><h2>Camera feeds</h2><span class="state">${n ? '<i class="dot"></i>' : ""}${n} ${data.demo ? "simulated" : "online"}</span></div>${btn(page == "Cameras" ? "configure" : "Cameras", page == "Cameras" ? "Edit boundaries " + icon("sliders-horizontal") : "Manage cameras " + arrow, "text")}</div><div class="feedgrid">${feed(0)}${feed(1)}</div>`;
}
function events(rows) {
  return table(
    ["Person ID", "Event", "Camera", "Time", "Status"],
    rows
      .map(
        (e) =>
          `<tr data-go="person:${e.pid}"><td><button>${person(find(e.pid))}</button></td><td>${chip(e.direction)}</td><td>${e.source}</td><td>${clock(e.at)}</td><td>${chip(find(e.pid).status)}</td></tr>`,
      )
      .join(""),
  );
}
function issues(rows) {
  return (
    rows
      .map(
        (a) =>
          `<button class="issue" data-go="review:${a.id}"><span class="symbol" style="${/Low|Duplicate/.test(a.reason) ? "--color:#ce7909;--tint:#fff4dd" : "--color:#de524a;--tint:#ffeceb"}">${icon(a.reason.includes("confidence") ? "scan-face" : a.reason.includes("Duplicate") ? "copy" : "triangle-alert")}</span><span><strong>${esc(a.reason)}</strong><small>${a.pid || "System"} · <span data-age="${a.at}"></span></small></span>${icon("chevron-right")}</button>`,
      )
      .join("") || empty("No open alerts")
  );
}
function overview() {
  return (
    (data.demo && !data.people.length
      ? '<div class="panel pad between section"><span>New demo shift</span><button class="primary" data-go="demo">Load sample visits</button></div>'
      : "") +
    metrics() +
    (admin() ? feeds() : "") +
    `<div class="lower"><section class="panel"><div class="between paneltitle"><h2>Recent activity</h2>${btn("Activity", "View all " + icon("arrow-right"), "text")}</div>${events(data.events.slice(0, 5))}</section><section class="panel"><div class="between paneltitle"><div class="row"><h2>Active alerts</h2><span class="count">${data.alerts.length}</span></div>${btn("Alerts", "View all " + icon("arrow-right"), "text")}</div>${issues(data.alerts.slice(0, 4))}</section></div><div class="sub">Recorded occupancy includes opening balance (${data.shift.opening}). Open visits do not verify physical presence.</div>`
  );
}
function list() {
  const ppl = page == "People";
  return `<section class="panel"><form class="filters" id="filter">${input("Person ID", "id", filters.id || "", "search", 'placeholder="Search by ID"')}${select("Current status", "status", ["All", "Inside", "Outside"], filters.status)}${!ppl ? select("Event", "direction", ["All", "Entry", "Exit"], filters.direction) : ""}${input("From (local)", "from", filters.from || "", "datetime-local")}${input("Until (local)", "until", filters.until || "", "datetime-local")}${btn("reset", "Reset")}</form><div id="results">${results()}</div></section>`;
}
function results() {
  const rows = data.events.filter(
    (e) =>
      e.pid.includes((filters.id || "").toUpperCase()) &&
      (!filters.status ||
        filters.status == "All" ||
        find(e.pid).status == filters.status) &&
      (!filters.direction ||
        filters.direction == "All" ||
        e.direction == filters.direction) &&
      (!filters.from || e.at >= +new Date(filters.from) / 1000) &&
      (!filters.until || e.at <= +new Date(filters.until) / 1000 + 59),
  );
  if (page == "Activity") return events(rows);
  const ids = new Set(rows.map((e) => e.pid));
  return table(
    [
      "Person ID",
      "Status",
      "Visits",
      "First entry",
      "Last exit",
      "Total incl. open",
      "",
    ],
    data.people
      .filter((p) => ids.has(p.pid))
      .map(
        (p) =>
          `<tr data-go="person:${p.pid}"><td><button>${person(p)}</button></td><td>${chip(p.status)}</td><td>${p.visits.length}</td><td>${hour(p.visits[0].entered)}</td><td>${hour(p.last_exit)}</td><td>${timer(p)}</td><td>${icon("chevron-right")}</td></tr>`,
      )
      .join(""),
  );
}
function profile(pid) {
  const p = find(pid),
    active = p.status == "Inside";
  show(
    "Person profile",
    `<div class="between compact"><div class="row profile">${photo(p)}<div><h2>${pid}</h2>${chip(p.status)}</div></div>${admin() ? btn("movement:" + pid, "Record " + (active ? "exit" : "entry"), "secondary tiny") : ""}</div><div class="two">${[
      ["Confirmed inside", duration(p.confirmed)],
      ["Ongoing visit", active ? timer(p, false) : "—"],
      [
        "Entries / exits",
        p.visits.length + " / " + (p.visits.length - Number(active)),
      ],
      ["Total incl. open", timer(p)],
    ]
      .map(([k, v]) => `<div class="stat"><small>${k}</small><b>${v}</b></div>`)
      .join(
        "",
      )}</div><h3>Visit history · ${data.shift.zone}</h3>${table(["Visit", "Entry", "Exit", "Duration", ""], p.visits.map((v, i) => `<tr><td>${i + 1}</td><td>${date(v.entered)} ${clock(v.entered)}</td><td>${v.exited ? date(v.exited) + " " + clock(v.exited) : "Ongoing"}</td><td>${v.exited ? duration(v.exited - v.entered) : timer(p, false)}</td><td>${admin() ? btn("edit:" + pid + ":" + v.id, "Edit", "text") : ""}</td></tr>`).join(""))}<small>Only completed visits count toward confirmed time. An open visit is a recorded status and may reflect a missed exit.</small>`,
    "wide",
  );
}
function reports() {
  const shifts = [...new Set(data.reports.map((r) => r.shift))];
  return `<section class="panel"><div class="between paneltitle"><h2>Report inbox</h2><div>${select("Shift", "reportshift", [["all", "All shifts"], ...shifts.map((id) => [id, "Shift " + id])], selectedReport)}</div></div>${
    data.reports
      .filter((r) => selectedReport == "all" || r.shift == selectedReport)
      .map(
        (r) =>
          `<div class="issue report"><span class="symbol" style="--color:#007967;--tint:#e1f7ef">${icon("file-text")}</span><span><strong>Shift ${r.shift} · ${r.kind == "attendance" ? "Attendance & occupancy" : "Exception report"}</strong><small>${date(r.closed)} · ${hour(r.start)} – ${hour(r.closed)}</small><small>${r.summary}</small><small>${data.deliveries
            .filter((d) => d.report == r.id)
            .map(
              (d) =>
                d.channel +
                " · " +
                d.state +
                (d.error ? " (" + esc(d.error) + ")" : ""),
            )
            .join(
              " / ",
            )}</small></span><div class="row">${downloads("report/" + r.id)}</div></div>`,
      )
      .join("") || empty("Reports appear here when a shift closes.")
  }</section><div class="section row">${btn("end", "End current shift")}${btn("settings", "Delivery settings", "text")}</div>`;
}
function downloads(path) {
  return ["pdf", "csv"]
    .map(
      (x) =>
        `<a class="secondary tiny" href="/api/${path}/${x}" download>${icon("download")} ${x.toUpperCase()}</a>`,
    )
    .join("");
}
function render() {
  if (
    ![...sections, "Alerts"].includes(page) ||
    (!admin() && ["Cameras", "Reports"].includes(page))
  )
    page = "Overview";
  header();
  content.innerHTML =
    heading() +
    (page == "Overview"
      ? overview()
      : page == "Cameras"
        ? feeds() +
          `<div class="panel pad stack section"><div class="row compact"><h2>Connection status</h2>${data.demo ? btn("simulate", icon("play") + "Run crossing replay", "secondary tiny") : ""}</div>${data.cameras.map((c, i) => `<div class="between"><span>Camera 0${i + 1} · ${i ? "Exit" : "Entry"}</span><span>${c.status}${c.latency ? " · " + c.latency + " ms" : ""}</span></div>`).join("")}<small>${data.demo ? "These are synthetic reference stills. Live deployments use two local camera streams." : "Processing time is measured on the most recent frame."}</small></div>`
        : page == "Reports"
          ? reports()
          : page == "Alerts"
            ? `<section class="panel"><div class="paneltitle"><h2>Needs review · ${data.alerts.length}</h2></div>${issues(data.alerts)}</section>`
            : list());
  icons();
  tick();
}
function local(t) {
  if (!t) return "";
  const d = new Date(t * 1000);
  return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
}
function form(id, body, submit = "Save changes") {
  return `<form class="stack" id="${id}">${body}<button class="primary">${submit}</button></form>`;
}
let config, action;
async function settings(cameras) {
  const { settings: c, available } = await api("config");
  config = c;
  const num = (l, n, v, min, max, step = 1) =>
    input(
      l,
      n,
      v,
      "number",
      `min="${min}" max="${max}" step="${step}" required`,
    );
  const cameraBody = `<small>${data.demo ? "Demo mode isolates real streams. Adjust the reference boundaries below." : "Use a USB index, RTSP or HTTP URL, or filename in recordings/. Leave both blank to disable. Stored sources are masked."}</small>${data.demo ? "" : btn("scan", "Scan USB cameras", "secondary tiny") + '<small id="usbResults"></small>'}<div class="two forms">${c.cameras
    .map(
      (cam, i) =>
        `<div class="stack"><h3>Camera 0${i + 1} · ${i ? "Exit" : "Entry"}</h3>${feed(i)}${data.demo ? "" : input("Source", "src" + i, cam.source, "password", 'autocomplete="off"')}${select(
          "Boundary",
          "axis" + i,
          [
            ["y", "Horizontal"],
            ["x", "Vertical"],
          ],
          cam.axis,
        )}${input("Line position", "line" + i, Math.round(cam.line * 100), "range", 'min="10" max="90"')}${check("rev" + i, "Front view moves up or left", cam.reverse)}${check("mirror" + i, "Mirror lane coordinates", cam.mirror)}</div>`,
    )
    .join(
      "",
    )}</div><div class="two">${num("Pair window (seconds)", "pair_seconds", c.pair_seconds, 0.2, 6, 0.1)}${num("Cosine match threshold", "threshold", c.threshold, 0.35, 0.95, 0.01)}${num("Minimum score gap", "margin", c.margin, 0.01, 0.4, 0.01)}</div>`;
  const general = `<h3>Shift schedule</h3><div class="two">${input("Daily cutoff", "cut", c.cut, "time", "required")}${input("Time zone (IANA)", "zone", c.zone, "text", "required")}${num("Opening balance · next shift", "opening", c.opening, 0, 100000)}</div><h3>Retention after close</h3><div class="two">${num("Biometrics (hours)", "biometric_hours", c.biometric_hours, 1, 168)}${num("Review queue (days)", "review_days", c.review_days, 1, 30)}${num("Reports & audit (days)", "retention", c.retention, 1, 365)}</div><h3>Delivery channels</h3><div class="two">${["dashboard", "email", "sms", "mms", "whatsapp", "teams"].map((ch, i) => check(ch, ["Dashboard", "Email", "SMS", "MMS", "WhatsApp Business", "Teams"][i], c.channels.includes(ch), !i || !available.includes(ch))).join("")}</div><small>${data.demo ? "Demo sends only to the dashboard inbox." : "Configure disabled channels and recipients in the server environment."} Report delivery holds override the report expiry date.</small>`;
  show(
    cameras ? "Configure cameras" : "Settings",
    form(cameras ? "cameras" : "settings", cameras ? cameraBody : general),
    cameras ? "wide" : "",
  );
}
function review(id) {
  const a = data.alerts.find((x) => x.id == id),
    current = a.shift == data.shift.id,
    p = current && find(a.pid),
    entry = a.direction == "Entry";
  action = { alert: a.id, shift: a.shift };
  const img = a.photo
    ? `<img class="avatar" src="/api/evidence/${id}" alt="Observation">`
    : photo(p);
  show(
    "Review alert",
    `<div class="profile row">${img}<div><h2>${esc(a.reason)}</h2><small>${a.pid || "System"} · Shift ${a.shift}</small></div></div><div class="stack">${[
      ["Last detection", date(a.at) + " · " + clock(a.at)],
      ["Direction", a.direction || "—"],
      ["Recorded status", p?.status || a.status || "Unknown"],
      ["Last entry", clock(p?.last_entry || a.last_entry)],
      ["Last exit", clock(p?.last_exit || a.last_exit)],
      ["Confirmed time", duration(p?.confirmed || a.confirmed || 0)],
      ["Cosine similarity", a.score?.toFixed(3) ?? "Unavailable"],
    ]
      .map(
        ([k, v]) => `<div class="between"><small>${k}</small><b>${v}</b></div>`,
      )
      .join(
        "",
      )}</div>${p ? btn("person:" + p.pid, "View person profile", "text") : ""}${admin() ? form("review", `${current && a.direction ? select("Apply verified " + a.direction.toLowerCase() + " to", "pid", [["", "No change to visits"], ...(entry ? [["new", "Create temporary ID"]] : []), ...data.people.map((p) => p.pid)], "") : ""}<small>Verify the observation before resolving. Closed reports stay unchanged.</small>`, "Resolve alert") : ""}`,
  );
  action.direction = a.direction;
}
function edit(pid, vid) {
  const p = find(pid),
    v = p.visits.find((v) => v.id == vid),
    direction = p.status == "Inside" ? "Exit" : "Entry";
  action = {
    pid,
    shift: data.shift.id,
    visit: v?.id,
    direction: v ? "" : direction,
  };
  show(
    v ? "Correct visit" : "Record " + direction.toLowerCase(),
    form(
      "correct",
      `<h3>${pid}</h3><small>Use local device time. Verify the crossing before saving.</small>${input(v ? "Entry" : direction, "at", local(v ? v.entered : now()), "datetime-local", 'required step="1"')}${v ? input("Exit · leave blank for an open visit", "exited", local(v.exited), "datetime-local", 'step="1"') : ""}`,
    ),
  );
}
async function go(target) {
  let [name, id, v] = target.split(":");
  if (["inside", "outside", "entries", "exits"].includes(name)) {
    const ppl = ["inside", "outside"].includes(name);
    filters = ppl
      ? { status: name == "inside" ? "Inside" : "Outside" }
      : { direction: name == "entries" ? "Entry" : "Exit" };
    name = ppl ? "People" : "Activity";
  } else if ([...sections, "Alerts"].includes(name)) filters = {};
  if ([...sections, "Alerts"].includes(name)) {
    modal.close();
    page = name;
    history.pushState({}, "", `#${name}`);
    render();
    scrollTo(0, 0);
    return;
  }
  switch (name) {
    case "scan": {
      const output = $("#usbResults");
      output.textContent = "Checking camera indices 0–5…";
      const ids = await api("cameras/scan", {});
      output.textContent = ids.length
        ? "Available USB indices: " +
          ids.join(", ") +
          ". Enter one distinct number in each source field."
        : "No available devices. Check camera permissions and close other camera apps.";
      return;
    }
    case "simulate":
      return replay();
    case "close":
      return modal.close();
    case "reset":
      filters = {};
      return render();
    case "expand":
      return show(
        `Camera 0${+id + 1} · ${+id ? "Exit" : "Entry"}`,
        feed(+id),
        "video",
      );
    case "person":
      return profile(id);
    case "review":
      return review(id);
    case "movement":
    case "edit":
      return edit(id, v);
    case "settings":
    case "configure":
      return settings(name == "configure");
    case "account":
      return show(
        admin() ? "Administrator" : "Viewer",
        `<div class="stack menu">${admin() ? btn("settings", icon("settings") + "Settings", "") + btn("audit", icon("history") + "Audit log", "") : ""}${data.demo ? '<p class="muted">This isolated demo uses synthetic identities and still images. Only dashboard delivery is enabled.</p>' : btn("logout", icon("log-out") + "Sign out", "")}</div>`,
      );
    case "audit":
      return show(
        "System audit",
        table(
          ["Date", "Actor", "Action"],
          (await api("audit"))
            .map(
              (a) =>
                `<tr><td>${date(a.at)} ${clock(a.at)}</td><td>${a.actor}</td><td>${esc(a.action)}</td></tr>`,
            )
            .join(""),
        ),
        "wide",
      );
    case "logout":
      await api("logout", {});
      return login();
    case "export":
      return show(
        "Export report",
        `<p class="muted">Current shift · ${date(now())} · ${clock(now())} ${data.shift.zone}</p>${["attendance", "exceptions"].map((k, i) => `<div class="stack"><h3>${i ? "Exceptions & discrepancies" : "Attendance & occupancy"}</h3><div class="row">${downloads("export/" + k)}</div></div>`).join("")}<small>Interim exports include observations so far. Shift closure checks for missing exits and triggers delivery.</small>${btn("Reports", "Open report inbox " + arrow, "text")}`,
      );
    case "shift":
      return show(
        "Current shift",
        `<div class="stack"><h3>Shift ${data.shift.id} · ${data.shift.zone}</h3><p>${date(data.shift.start)} ${hour(data.shift.start)} – ${date(data.shift.stop)} ${hour(data.shift.stop)}</p><p class="muted">Opening ${data.shift.opening} + ${data.entries} entries − ${data.exits} exits = ${data.inside} recorded inside. ${data.recorded} individual visits remain open.</p>${admin() ? btn("Reports", "Previous shifts & reports") + btn("settings", "Shift settings") + btn("end", "End shift now", "danger") : ""}${data.demo && !data.people.length ? btn("demo", "Load sample visits", "primary") : ""}</div>`,
      );
    case "end":
      return show(
        "End current shift?",
        `<p>Both reports will be queued and a new shift will start. ${data.recorded} open visits will be marked uncertain. After delivery, operational data will be deleted.</p>${btn("confirm:" + data.shift.id, "End shift and generate reports", "danger")}`,
      );
    case "confirm":
      await api("close/" + id, {});
      modal.close();
      page = "Reports";
      location.hash = "Reports";
      return sync(true);
    case "demo":
      await api("demo", {});
      modal.close();
      await sync(true);
      return go("Overview");
  }
}
function error(e) {
  const el = modal.open ? $("dialog .error") : $("#login .error");
  if (el) {
    el.hidden = false;
    el.textContent = e.message;
  } else toast(e.message);
}
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-go]");
  if (el) go(el.dataset.go).catch(error);
  if (e.target == modal && e.target.getBoundingClientRect().left > e.clientX)
    modal.close();
});
window.addEventListener("hashchange", () => {
  page = location.hash.slice(1) || "Overview";
  filters = {};
  if (data) render();
});
document.addEventListener("input", (e) => {
  const form = e.target.form;
  if (form?.getAttribute("id") == "filter") {
    filters = Object.fromEntries(new FormData(form));
    $("#results").innerHTML = results();
    icons();
  }
  if (form?.id == "cameras") {
    form.querySelectorAll(".boundary").forEach((el, i) => {
      const x = form.elements["axis" + i].value == "x";
      el.classList.toggle("vertical", x);
      el.style.cssText =
        (x ? "left" : "top") + ":" + form.elements["line" + i].value + "%";
    });
  }
  if (e.target.name == "reportshift") {
    selectedReport = e.target.value;
    render();
  }
});
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target,
    obj = Object.fromEntries(new FormData(f));
  if (f.getAttribute("id") == "filter") return;
  const submit = f.querySelector("[type=submit],button.primary");
  if (submit) submit.disabled = true;
  try {
    if (f.id == "login") await api("login", obj);
    else if (f.id == "review")
      await api("action", {
        ...action,
        pid: obj.pid || "",
        direction: obj.pid ? action.direction : "",
      });
    else if (f.id == "correct")
      await api("action", {
        ...action,
        at: +new Date(obj.at) / 1000,
        exited: obj.exited ? +new Date(obj.exited) / 1000 : null,
      });
    else {
      const c = structuredClone(config);
      for (const k of Object.keys(c))
        if (k in obj) c[k] = typeof c[k] == "number" ? Number(obj[k]) : obj[k];
      if (f.id == "settings")
        c.channels = [
          "dashboard",
          ...["email", "sms", "mms", "whatsapp", "teams"].filter((k) => obj[k]),
        ];
      else
        c.cameras = c.cameras.map((cam, i) => ({
          source: obj["src" + i] ?? "",
          axis: obj["axis" + i],
          line: +obj["line" + i] / 100,
          reverse: !!obj["rev" + i],
          mirror: !!obj["mirror" + i],
        }));
      await api("config", c);
    }
    modal.close();
    await sync(true);
    if (f.id != "login") toast("Changes saved");
  } catch (err) {
    error(err);
  } finally {
    if (submit) submit.disabled = false;
  }
});
sync().catch(error);
setInterval(() => {
  if (data && !document.hidden) sync().catch(error);
}, 3000);
setInterval(tick, 1000);
setInterval(() => {
  if (!document.hidden)
    $$("img[data-frame]").forEach((img) => {
      if (img.complete)
        img.src = "/api/camera/" + img.dataset.frame + "?t=" + Date.now();
    });
}, 240);
async function replay() {
  const result = await api("simulate", {});
  show(
    "Two-camera replay",
    `<p class="muted">This isolated simulation uses scripted boxes and identity vectors with the live tracker, pairing rules and attendance ledger. It does not change your shift.</p><video muted autoplay controls playsinline src="/static/walk.webm"></video><div id="score" class="between"></div><div id="log"></div>`,
    "wide",
  );
  const player = $("video");
  player.ontimeupdate = () => {
    if (!$("#score")) return;
    const rows = result.events.filter((e) => e.at <= player.currentTime);
    const entries = rows.filter((e) => e.direction == "Entry").length;
    $("#score").innerHTML =
      `<h3>${entries} entries · ${rows.length - entries} exits</h3><b>${2 * entries - rows.length} inside</b>`;
    $("#log").innerHTML = table(
      ["At", "Person ID", "Event"],
      rows
        .map(
          (e) =>
            `<tr><td>${e.at.toFixed(2)} s</td><td>${e.pid || "Review"}</td><td>${chip(e.direction)}</td></tr>`,
        )
        .join(""),
    );
    icons();
  };
}
modal.addEventListener("close", () => {
  $("dialog video")?.pause();
  if (!modal.open) modal.replaceChildren();
});
