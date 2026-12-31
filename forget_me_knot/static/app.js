const STAMP = new URL(document.currentScript.src).search;      // ?v=…, so pictures can be cached for good
const app = document.getElementById("app");
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
const CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;
const BLUE = "#4169e8", AIR = "#c93312", YARN = ["#ff4b2b", "#ffc21f", "#ff8fbe", "#7fe0bd", "#ff9a3d", "#c9a8ff", "#f4f1e8", "#9fd4ff"];
const CODE = "https://github.com/CarlosBarreto/forget-me-knot";
let lang = store.get("fmk-lang") === "es" ? "es" : "en";
let w = WORDS[lang];
let health = {};

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "vars") for (const [name, value] of Object.entries(v)) node.style.setProperty(name, value);
    else if (k in node && k !== "list") node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.flat(3).filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
function drawn(box, paths, props = {}) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", box); svg.setAttribute("aria-hidden", "true");
  for (const [k, v] of Object.entries(props)) svg.setAttribute(k, v);
  for (const attrs of paths) { const p = document.createElementNS(ns, "path"); for (const [k, v] of Object.entries(attrs)) p.setAttribute(k, v); svg.append(p); }
  return svg;
}
const PLAY = () => drawn("0 0 20 20", [{ d: "M5 2.800v14.400L17 10z" }], { class: "icon i-play" });
const PAUSE = () => drawn("0 0 20 20", [{ d: "M4 3h4v14H4zM12 3h4v14h-4z" }], { class: "icon i-pause" });
const time = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const names = list => new Intl.ListFormat(lang).format(list);
const media = (id, name) => `/media/${id}/${name}`;
const coverOf = (name, small) => `/static/cover-${name}${small ? "-s" : ""}.jpg${STAMP}`;

let toastTimer;
function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text; box.className = "on";
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { box.className = ""; }, 6000);
}
const fail = error => toast(w.errors[error.code] || w.errors.default);

const wait = seconds => new Promise(done => setTimeout(done, seconds * 1000));
async function api(method, path, body, headers = {}, limit = 20, again = method === "GET") {
  const raw = body instanceof Blob, stop = new AbortController(), timer = setTimeout(() => stop.abort(), limit * 1000);
  let response, data;
  try {
    response = await fetch(path, { method, headers, signal: stop.signal, body: raw || body === undefined ? body : JSON.stringify(body) });
    data = await response.json();
  } catch {
    if (again) { await wait(1.5); return api(method, path, body, headers, limit, false); }   // reading twice is harmless
    throw { code: stop.signal.aborted ? "slow" : response ? "default" : "offline" };
  } finally { clearTimeout(timer); }
  if (!response.ok) throw { code: data.error };
  return data;
}
async function busy(button, text, work, limit = 130) {
  const before = [...button.childNodes];
  button.disabled = true; button.classList.add("busy"); button.replaceChildren(text);
  try { return await within(work(), limit); }
  catch (error) { fail(error); }
  finally { button.disabled = false; button.classList.remove("busy"); button.replaceChildren(...before); }
}
const field = (label, input) => el("label", { className: "field" }, el("span", {}, label), input);
async function copy(text) {
  try { await within(navigator.clipboard.writeText(text), 2); return toast(w.copied); } catch {}
  const box = el("textarea", { value: text, readOnly: true, className: "sr" });
  document.body.append(box); box.select(); box.setSelectionRange(0, text.length);
  const done = document.execCommand("copy"); box.remove();
  if (done) toast(w.copied); else prompt("", text);
}
// Checked by hand: the browsers inside other apps stop the form and never say why.
function check(rules) {
  let first = null;
  for (const [input, fine, text, near] of rules) {
    const clean = () => { input.tip?.remove(); input.tip = null; input.removeAttribute("aria-invalid"); input.removeAttribute("aria-describedby"); };
    clean();
    if (fine) continue;
    const tip = input.tip = el("p", { className: "miss", id: `miss-${Math.random().toString(36).slice(2)}`, role: "alert" }, text);
    if (near) near.append(tip); else input.closest("label").after(tip);
    input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", tip.id);
    input.addEventListener("input", clean, { once: true });
    first ||= input;
  }
  first?.focus({ preventScroll: true }); first?.scrollIntoView({ block: "center", behavior: CALM ? "auto" : "smooth" });
  return !first;
}
// WhatsApp, Instagram and others open links in a browser of their own, where the microphone often does nothing.
const AGENT = navigator.userAgent, ANDROID = /Android/i.test(AGENT);
const INSIDE = /; wv\)|\bFB(AN|AV|_IAB)|Instagram|WhatsApp|LinkedInApp|Twitter|TikTok|Bytedance|musical_ly|Snapchat|\bLine\/|Pinterest|MicroMessenger|\bGSA\//i.test(AGENT) || (/iPhone|iPad|iPod/.test(AGENT) && !/Safari\//.test(AGENT));
const elsewhere = () => INSIDE && el("section", { className: "elsewhere" }, el("p", {}, el("b", {}, w.insideTitle), " ", ANDROID ? w.insideAndroid : w.insideIphone),
  el("div", { className: "row" }, ANDROID && !location.pathname.startsWith("/o/") && el("a", { className: "button", href: `intent://${location.host}${location.pathname}#Intent;scheme=https;end` }, w.openOut),
    el("button", { type: "button", className: "quiet", onclick: () => copy(location.href) }, w.copyLink)));
// What this phone needs to delete a story after the page was closed.
const mine = {
  list(id) { try { return JSON.parse(store.get(`fmk-mine-${id}`)) || []; } catch { return []; } },
  add(id, story) { store.set(`fmk-mine-${id}`, JSON.stringify([...mine.list(id).filter(s => s.id !== story.id), story])); },
  drop(id, story) { store.set(`fmk-mine-${id}`, JSON.stringify(mine.list(id).filter(s => s.id !== story.id))); },
};
function eraser(id, story, gone) {
  const zone = el("div", { className: "row" });
  const erase = async () => {
    try {
      const r = await api("DELETE", `/api/events/${id}/stories/${story.id}`, undefined, { "X-Story-Token": story.token });
      mine.drop(id, story); zone.replaceChildren(el("span", {}, r.in_box ? w.removedBox : w.removed)); gone?.();
    } catch (error) {
      if (error.code !== "no_story") return fail(error);
      mine.drop(id, story); zone.replaceChildren(el("span", {}, w.removed));
    }
  };
  const ask = () => zone.replaceChildren(el("button", { type: "button", className: "quiet", onclick: () => {
    const yes = el("button", { type: "button", className: "danger", onclick: () => busy(yes, "…", erase, 25) }, w.yes);
    zone.replaceChildren(el("span", {}, w.sure), yes, el("button", { type: "button", className: "quiet", onclick: ask }, w.no));
  } }, w.remove));
  ask();
  return zone;
}

const TOUCH = matchMedia("(pointer: coarse)").matches;
// Phones have a menu with every app; on a computer a copied link is quicker.
async function send(title, text, url) {
  if (!TOUCH || !navigator.share) return copy(url);
  try { await navigator.share({ title, text, url }); } catch (error) { if (error.name !== "AbortError") copy(url); }
}
const sendAlbum = (event, className) => el("button", { type: "button", className, onclick: () => send(event.title, w.albumText(event.title), `${location.origin}/a/${event.id}`) }, w.sendAlbum);

function catalogue(chosen, pick) {
  return el("fieldset", { className: "catalogue" }, el("legend", {}, w.coverTitle), el("div", {}, health.covers.map(name => el("label", {},
    el("input", { type: "radio", name: "cover", value: name, checked: name === chosen, className: "sr", onchange: () => pick(name) }),
    el("img", { src: coverOf(name, true), alt: "", width: 400, height: 300, loading: "lazy", decoding: "async" }), el("span", {}, w.covers[name])))));
}

// The note a guest posts. Its link opens /n/…, which cannot be turned into the album's.
function notice(event) {
  const url = `${location.origin}/n/${event.note}`, text = w.noteText(event.title), post = (base, fields) => `${base}?${new URLSearchParams(fields)}`;
  const picture = el("img", { alt: w.notePicture, width: 1080, height: 1920, hidden: true });
  let card, drawing;                                 // drawn before the tap: Safari only opens its menu right after one
  const draw = () => drawing ||= within(noteCard(event, w.noteCard), 12, "card").then(file => { card = file; picture.src = URL.createObjectURL(file); picture.hidden = false; }).finally(() => { drawing = null; });
  const insta = el("button", { type: "button", className: "quiet", onclick: async () => {
    if (!card) { await busy(insta, w.noteDrawing, draw, 14); if (!card) return; if (TOUCH) return toast(w.noteReady); }
    if (TOUCH && navigator.canShare?.({ files: [card] })) {
      try { return await navigator.share({ files: [card] }); } catch (error) { if (error.name === "AbortError") return; }
    }
    if (INSIDE) return toast(w.noteHold);              // their browsers do not download
    el("a", { href: picture.src, download: card.name }).click(); toast(w.noteSaved);
  } }, LOGO.instagram(), "Instagram");
  draw().catch(error => console.warn(error));
  const to = (name, logo, href) => el("a", { className: "button quiet", href, target: "_blank", rel: "noopener" }, logo(), name);
  return el("section", { className: "notice" }, el("div", {}, el("h2", {}, w.noteTitle), el("div", { className: "row" }, insta,
    to("Facebook", LOGO.facebook, post("https://www.facebook.com/sharer/sharer.php", { u: url })), to("X", LOGO.x, post("https://x.com/intent/post", { text, url }))),
    el("p", { className: "note" }, w.noteMore)), picture);
}
const LOGO = {
  instagram: () => drawn("0 0 24 24", [{ d: "M7 2h10a5 5 0 0 1 5 5v10a5 5 0 0 1-5 5H7a5 5 0 0 1-5-5V7a5 5 0 0 1 5-5zm0 2a3 3 0 0 0-3 3v10a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3V7a3 3 0 0 0-3-3zm5 3a5 5 0 1 1 0 10 5 5 0 0 1 0-10zm0 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm5.300-3.500a1.200 1.200 0 1 1 0 2.400 1.200 1.200 0 0 1 0-2.400z", "fill-rule": "evenodd" }], { class: "icon" }),
  facebook: () => drawn("0 0 24 24", [{ d: "M13.700 22v-8.200h2.900l.5-3.500h-3.400V8.100c0-1 .4-1.700 1.800-1.700h1.700V3.200A20 20 0 0 0 14.700 3c-2.700 0-4.500 1.600-4.500 4.600v2.700H7.200v3.500h3V22z" }], { class: "icon" }),
  x: () => drawn("0 0 24 24", [{ d: "M2.500 3h5.900l4.500 6.300L18.300 3h2.600l-6.800 8L21.800 21h-5.900l-4.900-6.700L5.200 21H2.600l7.200-8.500zM6.300 4.800 16.800 19.200h1.500L7.800 4.800z", "fill-rule": "evenodd" }], { class: "icon" }),
};

// ---------------------------------------------------------------- threads
let scenes = [], cleanups = [];
// Call before building a view: the new one registers its own scenes while it is built.
function clear() { scenes.forEach(s => s.stop()); cleanups.forEach(f => f()); scenes = []; cleanups = []; }
function show(...nodes) {
  app.replaceChildren(...nodes.flat(3).filter(Boolean));
  observe();
}
async function weave(canvas, options) {
  let scene = { stop() {}, dye() {}, speaking: -1 };   // the page works the same without the threads
  try { scene = new Thread.Scene(canvas, options); scenes.push(scene); await scene.start(); canvas.classList.add("ready"); }
  catch (error) { console.warn(error); canvas.classList.add("flat"); }
  return scene;
}
// The strands of an album: two guests who share a moment get the knot, the rest just cross.
function cast(data) {
  const color = Object.fromEntries(data.stories.map((s, i) => [s.id, YARN[i % YARN.length]]));
  const tied = data.knots[0]?.story_ids.slice(0, 2) || [], loose = data.stories.map(s => s.id).filter(id => !tied.includes(id));
  const strands = tied.map((id, i) => ({ id, path: "AB"[i], color: color[id] }));
  loose.slice(0, 3).forEach((id, i) => strands.push({ id, path: (innerWidth < innerHeight ? tied.length ? "FGI" : "FGE" : tied.length ? "CDH" : "CDE")[i], color: color[id] }));
  if (!strands.length) strands.push({ id: "", path: "solo", color: YARN[1] });
  return { color, strands };
}

// ---------------------------------------------------------------- opening: the episode is the picture
let current = null;                                   // only one voice at a time
function hush(except) {
  if (current && current !== except) current.pause();
  current = except;
  // On an iPhone the mute switch silences a page unless it says it is playing. Recording needs it back on auto.
  try { if (navigator.audioSession) navigator.audioSession.type = except ? "playback" : "auto"; } catch {}
}
// A browser can load a recording and still have no way to play it out loud. Say so instead of pretending.
function honest(audio) {
  let timer;
  const stop = code => { clearTimeout(timer); audio.pause(); fail({ code }); };
  audio.addEventListener("error", () => stop(/RENDER/i.test(audio.error?.message || "") ? "no_sound" : "no_play"));
  audio.addEventListener("play", () => {
    const from = audio.currentTime; clearTimeout(timer);
    timer = setTimeout(() => { if (!audio.paused && audio.readyState > 2 && audio.currentTime === from) stop("no_sound"); }, 4000);
  });
  return audio;
}
const sound = audio => { if (audio.error) audio.load(); return audio.play(); };
// The browser's own controls read 0:00 until the file loads. We already know how long it is.
function player(src, length, name) {
  const audio = honest(new Audio()); audio.preload = "none"; audio.src = src;
  const clock = el("span", { className: "clock" }), button = el("button", { type: "button", "aria-label": name, "aria-pressed": "false", onclick: () => audio.paused ? play() : audio.pause() }, PLAY(), PAUSE());
  const range = el("input", { type: "range", min: 0, max: length, step: .1, value: 0, "aria-label": w.seek, oninput: () => {
    const to = Number(range.value);
    if (audio.readyState) audio.currentTime = to; else { audio.addEventListener("loadedmetadata", () => { audio.currentTime = Number(range.value); }, { once: true }); audio.load(); }
    tell(to);
  } });
  const box = el("div", { className: "player" }, button, range, clock);
  const tell = t => { clock.textContent = `${time(t)} / ${time(length)}`; range.setAttribute("aria-valuetext", time(t)); range.style.setProperty("--at", `${t / length * 100}%`); };
  const play = () => { hush(audio); sound(audio).catch(() => {}); };
  const on = state => { box.classList.toggle("on", state); button.setAttribute("aria-pressed", String(state)); };
  let frame; const tick = () => { range.value = audio.currentTime; tell(Math.min(length, audio.currentTime)); if (!audio.paused) frame = requestAnimationFrame(tick); };
  audio.addEventListener("play", () => { on(true); cancelAnimationFrame(frame); tick(); });
  audio.addEventListener("pause", () => on(false));
  audio.addEventListener("ended", () => { on(false); audio.currentTime = 0; range.value = 0; tell(0); });
  cleanups.push(() => { audio.pause(); cancelAnimationFrame(frame); });
  tell(0);
  return box;
}

function phrases(segments) {
  const out = [];
  for (const [index, s] of segments.entries()) {
    let words = s.words?.length ? s.words.map(([text, t]) => [text, s.at + .12 + t]) : null;
    if (!words) { const parts = s.text.split(" "); let n = 0; words = parts.map(p => { const t = s.at + n / s.text.length * s.seconds; n += p.length + 1; return [p, t]; }); }
    let line = [];
    words.forEach((word, i) => {
      line.push(word);
      const end = /[.?!…]["”»]?$/.test(word[0]), comma = /[,;:]$/.test(word[0]);
      if (i === words.length - 1 || (end && line.length > 3) || (comma && line.length > 6) || line.length > 13) { out.push({ index, words: line, from: line[0][1] }); line = []; }
    });
  }
  return out;
}

function opening(data, { title, extra, note, cover }) {
  const { color, strands } = data ? cast(data) : { color: {}, strands: YARN.slice(0, 4).map((c, i) => ({ path: (innerWidth < innerHeight ? "ABFG" : "ABCD")[i], color: c })) };
  const byId = Object.fromEntries((data?.stories || []).map(s => [s.id, s]));
  const canvas = el("canvas", { className: "cloth", "aria-hidden": "true" });
  const head = el("div", { className: "headline" }, el("h1", {}, title), note && el("p", { className: "note" }, note));
  const section = el("section", { className: "opening" }, canvas);
  const labels = el("div", { className: "labels", "aria-hidden": "true" });
  const tags = strands.filter(s => byId[s.id] && !"FGI".includes(s.path)).map((s, i) => { const node = el("span", { className: s.path === "C" || (cover && s.path === "B" && innerWidth < innerHeight) ? "below" : "" }, byId[s.id].guest); labels.append(node); return { node, strand: strands.indexOf(s), path: s.path }; });
  const actions = el("div", { className: "actions" });
  const foot = el("div", { className: "foot" }, head, actions);
  const pictures = el("div", { className: "speaker", "aria-hidden": "true" }, cover && el("img", { src: coverOf(cover), alt: "", className: "cover" }));
  section.append(labels, foot, pictures);
  let scene;
  const wide = ratio => Math.max(0, Math.min(1, (ratio - 1.6) / .3));
  const view = (width, height) => width / height > 1.05 ? { span: 40, x: .14 - .08 * wide(width / height), y: .15 - .035 * wide(width / height) } : { span: Math.max(58, 27 * height / width), x: .01, y: .17 };
  const ready = weave(canvas, { cloth: BLUE, view, strands }).then(s => {
    scene = s;
    const steep = strands.some(s => s.path === "H");             // two threads going up side by side: names go on their left
    const spots = { A: x => x > 700 ? [x * .2, 0] : [18, 0], B: x => [x * (x > 700 ? .90 : .80), 0], C: x => [x * .77, 0], D: x => [x * (steep ? .93 : .97), 0], E: x => [x * .3, 0], H: x => [x * .8, 0] };
    if (!s.gl || canvas.classList.contains("flat")) return labels.remove();       // no threads drawn: nothing to put the names on
    s.labels = tags.map(t => ({ node: t.node, strand: t.strand, at: spots[t.path] || spots.A, left: steep && "DH".includes(t.path) }));
    const measure = () => { s.labels.taken = [document.querySelector(".brand"), pictures.querySelector(".cover")].filter(Boolean).map(n => { const r = n.getBoundingClientRect(), up = n.className === "cover" ? section.getBoundingClientRect().top : 0; return { left: r.left, right: r.right, top: r.top - up, bottom: r.bottom - up }; }); };
    measure(); addEventListener("resize", measure); cleanups.push(() => removeEventListener("resize", measure));
    labels.classList.add("ready"); if (s.still) s.draw(0);
  });

  const episode = data?.episode;
  if (episode?.media) {
    const audio = honest(el("audio", { preload: "none", src: media(data.id, episode.media) })), { segments } = episode, lines = phrases(segments), total = episode.duration;
    const who = el("p", { className: "who" }), line = el("p", { className: "line" });
    const caption = el("div", { className: "caption", "aria-hidden": "true" }, who, line);
    const label = el("span", {}, w.play), clock = el("span", { className: "clock" }, time(total));
    const button = el("button", { type: "button", className: "white", onclick: () => audio.paused ? play() : audio.pause() }, PLAY(), PAUSE(), label, clock);
    const range = el("input", { type: "range", min: 0, max: total, step: .1, value: 0, "aria-label": w.seek, oninput: () => { audio.currentTime = Number(range.value); tick(); } });
    const head_ = el("i", { className: "playhead" });
    const track = el("div", { className: "track" }, segments.map(s => el("b", { vars: { "--w": s.seconds, "--c": s.kind === "host" ? "rgb(255 255 255 / .55)" : color[s.story_id] } })), head_, range);
    let meter, context, shown = -1, spoken = -2;
    const play = () => {
      if (!context) try {
        context = new (window.AudioContext || window.webkitAudioContext)(); meter = context.createAnalyser(); meter.fftSize = 512;
        const source = context.createMediaElementSource(audio); source.connect(meter); meter.connect(context.destination);
        const wave = new Uint8Array(512);
        if (scene) scene.level = () => { if (audio.paused) return 0; meter.getByteTimeDomainData(wave); let sum = 0; for (const v of wave) sum += (v - 128) ** 2; return Math.min(1, Math.sqrt(sum / 512) / 22); };
      } catch (error) { console.warn(error); }
      context?.resume(); hush(audio); sound(audio).catch(() => {});
    };
    let frame;
    function tick() {
      const t = audio.currentTime; let at = lines.findLastIndex(l => l.from <= t + .05); if (at < 0) at = 0;
      const l = lines[at], s = segments[l.index], story = byId[s.story_id];
      if (at !== shown) {
        shown = at; line.replaceChildren(...l.words.map(([text]) => el("span", {}, text + " ")));
        who.textContent = story ? story.guest : w.host; who.style.setProperty("--c", story ? color[story.id] : "#fff");
        line.classList.remove("in"); void line.offsetWidth; line.classList.add("in");
      }
      l.words.forEach(([, from], i) => line.children[i].classList.toggle("said", from <= t + .08));
      if (l.index !== spoken) {
        spoken = l.index;
        if (scene) scene.speaking = audio.paused ? -1 : strands.findIndex(x => x.id === s.story_id && s.story_id);
        [...pictures.children].forEach(p => p.classList.toggle("on", Boolean(p.dataset.id) && p.dataset.id === s.story_id));
        tags.forEach(g => g.node.classList.toggle("on", strands[g.strand].id === s.story_id));
      }
      range.value = t; range.setAttribute("aria-valuetext", time(t)); clock.textContent = time(Math.max(0, total - t)); head_.style.setProperty("--at", t / total);
      if (!audio.paused) frame = requestAnimationFrame(tick);
    }
    for (const s of data.stories) if (s.photo) pictures.append(el("img", { src: media(data.id, s.photo), alt: "", "data-id": s.id, decoding: "async", loading: "lazy" }));
    audio.addEventListener("play", () => { hush(audio); section.classList.add("live", "on"); label.textContent = w.pause; spoken = -2; cancelAnimationFrame(frame); tick(); });
    audio.addEventListener("pause", () => { section.classList.remove("on"); label.textContent = w.play; if (scene) scene.speaking = -1; });
    audio.addEventListener("ended", () => { section.classList.remove("live"); audio.currentTime = 0; tags.forEach(g => g.node.classList.remove("on")); tick(); });
    actions.append(button); foot.prepend(caption); section.append(audio, track); section.seek = i => { audio.currentTime = segments[i].at; play(); section.scrollIntoView({ behavior: CALM ? "auto" : "smooth" }); };
    cleanups.push(() => { audio.pause(); cancelAnimationFrame(frame); context?.close(); });
  }
  actions.append(...[extra].flat().filter(Boolean));
  return Object.assign(section, { palette: color });
}

// Two guests can tell the same moment, or only mention the same place: never say one for the other.
const same = knot => Object.keys(knot.said || {}).length > 0;
// Two pictures with the real knot lying across them. Scrolling pulls it tight.
function tieing(data, knot, color) {
  const [a, b] = knot.story_ids.map(id => data.stories.find(s => s.id === id));
  const canvas = el("canvas", { "aria-hidden": "true" });
  const box = el("div", { className: "tieing" }, picture(data, a, color), picture(data, b, color), canvas);
  const view = (width, height) => ({ span: width > 700 ? 54 : 64, x: width > 700 ? 0 : -.02, y: 0 });
  weave(canvas, { bare: true, cloth: "#8a8f9c", view, intro: false, strands: [{ path: "A", color: color[a.id] }, { path: "B", color: color[b.id] }] }).then(scene => {
    if (CALM) return;
    scene.tie = 0;
    scene.pull = () => { const r = box.getBoundingClientRect(); return Math.max(0, Math.min(1, (innerHeight * .92 - r.top) / (innerHeight * .62 + r.height * .25))); };
  });
  return box;
}
function picture(data, story, color) {
  if (story.photo) return el("img", { className: "photo", src: media(data.id, story.photo), alt: story.caption || story.guest, loading: data.stories.indexOf(story) < 6 ? "eager" : "lazy", decoding: "async" });
  return el("div", { className: "photo said", vars: { "--c": color[story.id] } }, el("p", {}, `“${(story.takes[0]?.transcript || "").split(/(?<=[.?!])\s/)[0].slice(0, 150)}”`));
}

function voice(id, story, color) {
  let i = 0;
  const audio = honest(new Audio()), text = el("span", {}, w.listenTo(story.guest));
  const button = el("button", { type: "button", className: "listen", vars: { "--c": color }, onclick: () => { if (!audio.paused) return audio.pause(); if (!audio.src) audio.src = media(id, story.takes[0].media); hush(audio); sound(audio).catch(() => {}); } }, PLAY(), PAUSE(), text);
  audio.addEventListener("play", () => button.classList.add("on"));
  audio.addEventListener("pause", () => button.classList.remove("on"));
  audio.addEventListener("ended", () => { i = (i + 1) % story.takes.length; audio.src = media(id, story.takes[i].media); if (i) audio.play().catch(() => {}); });
  cleanups.push(() => audio.pause());
  return button;
}
const whole = text => text.split(/(Forget-Me-Knot)/).map(t => t === "Forget-Me-Knot" ? el("span", { className: "whole" }, t) : t);
const caption = (title, text) => el("figcaption", {}, el("h3", {}, title), el("p", {}, text));
const words = story => el("blockquote", {}, story.takes.map(t => [t.asked && el("p", { className: "asked" }, t.asked), el("p", {}, t.transcript)]));

// ---------------------------------------------------------------- landing
function landing(data) {
  clear();
  const start = el("a", { className: "button clear", href: "#new" }, w.navStart);
  const top = opening(data, { title: w.headline, extra: start, note: data && [w.heroNote, " ", el("a", { href: `/g/${data.id}` }, w.tryLink)] });
  const under = drawn("0 0 300 22", [{ d: "M3 12C40 4 70 19 108 11s66-8 98 1 60 3 91-4", pathLength: 1 }], { class: "under", preserveAspectRatio: "none" });
  const lead = el("section", { className: "lead reveal" }, el("p", {}, whole(w.lead[0]), el("span", { className: "same" }, w.lead[1], under), w.lead[2]));
  show(top, lead, data?.knots[0] && work(data, top.palette),
    el("section", { className: "honest" }, el("h2", {}, w.honest), el("div", {}, w.rules.map(r => el("p", {}, r)))), elsewhere(), form());
}

function work(data, color) {
  const [first, second] = data.knots[0].story_ids.map(id => data.stories.find(s => s.id === id));
  const { segments } = data.episode, guest = id => data.stories.find(s => s.id === id)?.guest || w.host;
  const [tieTitle, tieText] = w.tie(first.guest, second.guest, data.knots[0].topics[0], same(data.knots[0]));
  // Written as it is heard, then the question. Better a guest who was asked again: that is what the agent is for.
  const asked = data.stories.find(s => s.takes.length > 1) || first, said = asked.takes[0].transcript.split(" ").slice(0, 34), typed = el("p", { className: "typed" }, said.map((t, i) => el("span", { vars: { "--i": i } }, t + " ")));
  const tell = el("div", { className: "tile tell reveal" }, el("p", { className: "who" }, asked.guest), typed, asked.takes[1] && el("p", { className: "asks", vars: { "--i": said.length + 6 } }, asked.takes[1].asked));
  const card = el("div", { className: "tile scan" }, el("div", { className: "tent" }, el("p", {}, data.question), el("img", { src: `/qr/${data.id}.svg`, alt: "", loading: "lazy" }), el("small", {}, data.title)));
  const strip = el("div", { className: "tile cutting" }, el("ol", {}, segments.map(s => el("li", { className: s.kind, vars: { "--w": s.seconds, "--c": s.kind === "host" ? "#1b2140" : color[s.story_id] } }, el("b", {}, guest(s.story_id)), el("span", {}, time(s.seconds))))));
  const fan = el("div", { className: "tile fan" }, data.stories.filter(s => s.photo).slice(0, 4).map((s, i) => el("img", { src: media(data.id, s.photo), alt: s.caption, decoding: "async", vars: { "--i": i } })));
  return el("section", { className: "work", id: "how" },
    el("figure", { className: "f1" }, card, caption(...w.scan)), el("figure", { className: "f2" }, tell, caption(...w.speak)),
    el("figure", { className: "f3" }, tieing(data, data.knots[0], color), caption(tieTitle, tieText)),
    el("figure", { className: "f4" }, strip, caption(...w.clip)), el("figure", { className: "f5" }, fan, caption(w.keep[0], data.in_box ? w.keep[1](data.in_box) : w.keep[2])));
}

function form() {
  const grow = input => {
    if (CSS.supports("field-sizing", "content")) return input;
    const fit = () => { input.style.width = `${Math.max((input.value || input.placeholder).length, 4) }ch`; }; input.addEventListener("input", fit); fit(); return input; };
  const kind = el("select", { "aria-label": w.formKind }, Object.entries(w.kindIn).map(([value, text]) => el("option", { value }, text)));
  const who = grow(el("input", { required: true, maxLength: 200, placeholder: w.whoHint, "aria-label": w.formWho, autocomplete: "off" }));
  const title = grow(el("input", { required: true, maxLength: 80, placeholder: w.titleHint, "aria-label": w.formTitle, autocomplete: "off" }));
  const speak = el("select", { "aria-label": w.formLang }, el("option", { value: "en" }, "English"), el("option", { value: "es" }, "español"));
  speak.value = lang;
  const ask = el("textarea", { rows: 1, maxLength: 120, placeholder: w.askHint, "aria-label": w.formAsk, oninput: () => {
    ask.value = ask.value.replace(/\n/g, " ");
    if (!CSS.supports("field-sizing", "content")) { ask.style.height = "auto"; ask.style.height = `${ask.scrollHeight}px`; }
  } });
  let picture = null;                                  // until somebody picks one, it follows the kind of event
  const usual = () => health.usual[kind.value], pictures = catalogue(usual(), name => { picture = name; });
  const go = el("button", { type: "submit" }, w.create), f = w.form, about = el("span", {}, " ", f.b, " ", who);
  kind.addEventListener("change", () => {               // an event for everyone is about nobody in particular
    const all = kind.value === "together"; about.hidden = all; who.required = !all; title.placeholder = all ? w.togetherHint : w.titleHint; title.dispatchEvent(new Event("input"));
    if (!picture) pictures.querySelector(`[value=${usual()}]`).checked = true;
  });
  const tips = el("div", { className: "tips" });
  return el("section", { className: "begin", id: "new" }, el("h2", {}, w.startTitle), el("form", { noValidate: true, onsubmit: event => {
    event.preventDefault();
    if (!check([[who, kind.value === "together" || who.value.trim(), w.miss.who, tips], [title, title.value.trim(), w.miss.title, tips]])) return;
    busy(go, w.create, async () => {
      const honorees = kind.value === "together" ? [] : who.value.split(/,|&|\s(?:y|e|and)\s/i).map(n => n.trim()).filter(Boolean);
      const made = await api("POST", "/api/events", { kind: kind.value, title: title.value, honorees, lang: speak.value, question: ask.value.trim(), cover: picture || usual() });
      location.href = `/o/${made.id}#${made.key}`;
    });
  } }, el("p", { className: "sentence" }, f.a, " ", kind, about, f.end, " ", f.c, " ", title, f.end, " ", f.d, " ", speak, f.end, " ", f.e, " ", ask), tips, el("p", { className: "ask-note" }, w.askNote), pictures, go));
}

// ---------------------------------------------------------------- guest
function recorder(scene, stage, onReady) {
  const box = el("div", { className: "recorder" });
  let machine, timer, url, asking = false;
  const file = el("input", { type: "file", accept: "audio/*", className: "sr", onchange: () => file.files[0] && ready(file.files[0]) });
  const idle = again => box.replaceChildren(el("button", { type: "button", className: again ? "clear" : "record", onclick: start }, again ? w.recordAgain : el("i", {}), !again && el("span", {}, w.record)),
    el("p", { className: "note" }, w.upTo, " · ", el("label", { className: "link" }, w.useFile, file)));
  async function start() {
    if (asking) return;
    asking = true; hush(null); onReady(null); machine = new Recorder(); let level = 0;
    const clock = el("span", { className: "clock" }, "0:00");
    box.replaceChildren(el("p", { className: "note" }, w.askMic));
    try { await machine.start(v => { level = v; }); }
    catch (error) {
      console.warn(error); idle(false); fail({ code: INSIDE ? "mic_inside" : "mic" });
      if (INSIDE && !document.querySelector(".elsewhere")) app.append(elsewhere());
      return;
    } finally { asking = false; }
    if (!box.isConnected) return machine.release();
    scene.speaking = 0; scene.level = () => Math.min(1, level * 1.5); scene.dye(AIR); stage.classList.add("air");
    let passed = 0;
    timer = setInterval(() => { passed += 1; clock.textContent = time(passed); if (passed >= 120) stop(); }, 1000);
    box.replaceChildren(el("button", { type: "button", className: "record on", onclick: stop }, el("i", {}), el("span", {}, w.stop)), el("p", { className: "note" }, w.onAir, " ", clock));
    box.querySelector("button").focus({ preventScroll: true });
  }
  const quiet = () => { clearInterval(timer); scene.speaking = -1; scene.level = () => 0; scene.dye(BLUE); stage.classList.remove("air"); };
  async function stop() { quiet(); box.replaceChildren(el("p", { className: "note" }, w.preparing)); ready(await machine.stop()); }
  async function ready(blob) {
    try {
      const { wav, seconds } = await within(toWav(blob), 30, "audio");
      if (seconds < 1 || seconds > 124) { idle(false); return fail({ code: "bad_length" }); }
      URL.revokeObjectURL(url); url = URL.createObjectURL(wav);
      idle(true); box.prepend(player(url, seconds, w.hearMine)); onReady(wav);
    } catch { idle(false); fail({ code: "audio" }); }
  }
  cleanups.push(() => { if (machine?.media?.state === "recording") machine.release(); clearInterval(timer); });
  idle(false);
  return box;
}

function stage(event, color, big, ...rest) {                 // rest: the cover, on the first and last steps
  const canvas = el("canvas", { className: "cloth", "aria-hidden": "true" });
  const section = el("section", { className: "stage" }, canvas, el("div", { className: "ask" }, el("h1", {}, big)), el("div", { className: "controls" }));
  const scene = { dye() {}, speaking: -1 };
  section.weave = async (strands = [{ path: "solo", color }], view = (width, height) => ({ span: width > height ? 30 : 46, x: 0, y: width > height ? .03 : .04 }), intro = false) => {
    const real = await weave(canvas, { cloth: BLUE, view, strands, intro });
    section.scene = real; return real;
  };
  section.append(...rest);
  return Object.assign(section, { proxy: new Proxy(scene, { get: (_, k) => { const s = section.scene || scene, v = s[k]; return typeof v === "function" ? v.bind(s) : v; }, set: (_, k, v) => { (section.scene || scene)[k] = v; return true; } }) });
}

async function guest(id) {
  const event = await api("GET", `/api/events/${id}`);
  setLang(event.lang, false); document.title = event.title;
  clear();
  const color = YARN[(event.voices + 1) % YARN.length];
  const face = () => el("img", { className: "face", src: coverOf(event.cover), alt: "" });
  const first = stage(event, color, event.question, face());
  first.classList.add("short");
  if (event.read_only) return tryout();
  let photo = null;
  const name = el("input", { required: true, maxLength: 40, autocomplete: "given-name", value: store.get("fmk-name") || "" });
  const preview = el("img", { alt: "", hidden: true }), pick = el("span", {}, w.photo);
  const picker = el("input", { type: "file", accept: "image/*", className: "sr", onchange: async () => {
    if (!picker.files[0]) return;
    try { photo = await within(toJpeg(picker.files[0]), 20, "photo"); preview.src = URL.createObjectURL(photo); preview.hidden = false; pick.textContent = w.photoChange; caption.hidden = false; }
    catch { fail({ code: "photo" }); }
  } });
  const captionInput = el("input", { maxLength: 120 }), caption = field(w.caption, captionInput);
  caption.hidden = true;
  const yes = el("input", { type: "checkbox", required: true });
  const left = mine.list(id);
  const form = el("form", { className: "sheet", noValidate: true, onsubmit: e => {
    e.preventDefault();
    if (check([[name, name.value.trim(), w.miss.name], [yes, yes.checked, w.miss.consent]])) { store.set("fmk-name", name.value); tell(); }
  } },
    event.threads.length > 0 && el("div", { className: "threads" }, event.threads.map((t, i) => el("p", { vars: { "--c": YARN[i] } }, w.loose(t.word, t.guest)))),
    field(w.name, name), el("label", { className: "pick" }, preview, pick, picker), caption,
    el("label", { className: "check" }, yes, el("span", {}, w.consent(names(event.honorees)), " ", event.reader && w.consentReader, " ", event.box ? w.consentBox : w.consentMore)),
    el("button", { type: "submit" }, w.goRecord));
  show(first, elsewhere(), form, left.length > 0 && el("section", { className: "sheet left" }, el("p", { className: "lead-in" }, w.already), left.map(s => el("div", {}, el("p", {}, s.guest), eraser(id, s))))); first.weave();

  let story = null;
  const headers = () => ({ "X-Story-Token": story.token }), base = () => `/api/events/${id}/stories/${story.id}`;

  function record(question, label, work, after) {
    clear(); let wav = null; const s = stage(event, color, question);
    const send = el("button", { type: "button", className: "white", hidden: true, onclick: () => busy(send, w.sending, () => work(wav), 210) }, label);
    s.querySelector(".controls").append(recorder(s.proxy, s, v => { wav = v; send.hidden = !v; }), send, ...(after || []));
    show(s); scrollTo(0, 0); app.focus({ preventScroll: true }); s.weave();
    return s;
  }
  function tell() {
    record(event.question, w.send, async wav => {
      if (!story) story = await api("POST", `/api/events/${id}/stories`, { guest: name.value, caption: captionInput.value, consent: yes.checked, compare: Boolean(event.reader) });
      if (photo) { await api("PUT", base() + "/photo", photo, headers(), 60); photo = null; }
      const reply = await api("POST", base() + "/takes", wav, { ...headers(), "X-Take": "1" }, 120);
      mine.add(id, { id: story.id, token: story.token, guest: name.value.trim() }); more(reply, 2);
    });
  }
  // The server decides when the interview is over: it stops asking. Four recordings at most.
  function more(reply, take) {
    if (!reply.question) return done();
    const s = record(reply.question, w.answer, async wav => more(await api("POST", base() + "/takes", wav, { ...headers(), "X-Take": String(take) }, 120), take + 1),
      [el("button", { type: "button", className: "clear", onclick: done }, w.skip)]);
    s.after(el("section", { className: "heard" }, el("h2", {}, w.heard), el("blockquote", {}, reply.transcript)));
  }
  function done() {
    clear();
    const note = notice(event), zone = eraser(id, story, () => note.remove()), s = stage(event, color, w.thanks, face()); s.classList.add("short");
    show(s, note, el("section", { className: "sheet" }, el("p", { className: "lead-in" }, w.thanksMore),
      el("div", { className: "row" }, el("a", { className: "button", href: `/a/${id}` }, w.openAlbum), sendAlbum(event, "quiet"), el("button", { type: "button", className: "quiet", onclick: () => guest(id).catch(fail) }, w.another)), zone));
    scrollTo(0, 0); app.focus({ preventScroll: true });
    knotted(s);
  }
  function knotted(s) {
    s.weave([{ path: "A", color: YARN[(event.voices) % YARN.length] }, { path: "B", color }], (width, height) => ({ span: Math.max(40, 30 * height / width), x: 0, y: width > 760 ? .16 : .02 }), true);
  }

  // The example takes no stories, but it answers: a real transcript, a real question and a real knot, and nothing is kept.
  function tryout() {
    const yes = el("input", { type: "checkbox", required: true }), back = el("a", { className: "button quiet", href: `/a/${id}` }, w.openAlbum);
    const send = (wav, said = []) => api("POST", `/api/events/${id}/try`, wav, { "X-Consent": "1", "X-Before": said.map(r => r.kind).join(",") }, 120);
    show(first, elsewhere(), el("form", { className: "sheet", noValidate: true, onsubmit: e => {
      e.preventDefault(); if (!check([[yes, yes.checked, w.miss.consent]])) return;
      record(event.question, w.trySend, async wav => question([await send(wav)]));
    } }, el("p", { className: "lead-in" }, w.tryLead(names(event.honorees))), event.hint && el("p", {}, w.tryHint(event.hint.word, names(event.hint.guests))),
      el("label", { className: "check" }, yes, el("span", {}, w.tryConsent, " ", event.reader && w.consentReader)), el("div", { className: "row" }, el("button", { type: "submit" }, w.goRecord), back)));
    first.weave();
    const question = said => {
      const last = said[said.length - 1];
      if (!last.question) return result(said);
      const s = record(last.question, w.answer, async wav => question([...said, await send(wav, said)]), [el("button", { type: "button", className: "clear", onclick: () => result(said) }, w.skip)]);
      s.after(el("section", { className: "heard" }, el("h2", {}, w.heard), el("blockquote", {}, last.transcript), el("p", {}, w.tryRead[last.kind])));
    };
    const result = said => {
      const knot = said.find(r => r.knot)?.knot; clear();
      const s = stage(event, color, knot ? knot.mine ? w.trySame(names(knot.guests)) : w.tryKnot(knot.topics[0], names(knot.guests)) : w.tryLoose, face()); s.classList.add("short");
      show(s, el("section", { className: "sheet" }, el("p", { className: "lead-in" }, knot ? knot.mine ? w.trySameWhy(knot.mine, knot.theirs[0]) : w.tryWhy(knot.topics.join(", ")) : w.tryLooseMore), said.map(r => el("blockquote", { className: "mine" }, r.transcript)), el("p", {}, w.tryNext),
        el("div", { className: "row" }, el("a", { className: "button", href: "/#new" }, w.navStart), back, el("button", { type: "button", className: "quiet", onclick: () => guest(id).catch(fail) }, w.tryAgain))));
      scrollTo(0, 0); app.focus({ preventScroll: true });
      if (knot) knotted(s); else s.weave();
    };
  }
}

// ---------------------------------------------------------------- organizer
async function desk(id) {
  const key = { "X-Organizer-Key": location.hash.slice(1) };
  const data = await api("GET", `/api/events/${id}/desk`, undefined, key);
  setLang(data.lang, false); document.title = data.title;
  clear();
  const again = () => desk(id).catch(fail), link = `${location.origin}/g/${id}`;
  const act = (path, body, limit) => api("POST", `/api/events/${id}${path}`, body, key, limit), ready = data.stories.some(s => s.approved);
  const cards = data.stories.map((s, i) => {
    const swap = el("button", { type: "button", className: s.approved ? "quiet" : "", disabled: data.read_only, onclick: () => busy(swap, "…", async () => { await act(`/stories/${s.id}/approve`, { approved: !s.approved }); await again(); }) }, s.approved ? w.unapprove : w.approve);
    return el("article", { className: "story", vars: { "--c": YARN[i % YARN.length] } }, s.photo ? el("img", { src: media(id, s.photo), alt: s.caption }) : el("div", { className: "swatch" }),
      el("div", {}, el("header", {}, el("h3", {}, s.guest), el("p", { className: s.approved ? "state yes" : "state" }, s.approved ? w.included : w.waiting)),
        s.takes.map((t, n) => [n > 0 && el("p", { className: "note" }, t.asked), el("blockquote", {}, t.transcript), player(media(id, t.media), t.duration, w.listenTo(s.guest))]), swap));
  });
  const cut = el("button", { type: "button", disabled: !ready || data.read_only, onclick: () => busy(cut, w.cutting, async () => { await act("/episode", {}, 120); await again(); }, 170) }, data.episode.media ? w.recut : w.cut);
  const box = el("button", { type: "button", className: "quiet", disabled: !ready || data.read_only, onclick: () => busy(box, w.boxing, async () => { await act("/archive", {}, 300); await again(); }, 350) }, w.box);
  const shelf = catalogue(data.cover, async cover => { try { await act("/cover", { cover }); await again(); } catch (error) { fail(error); } }); shelf.hidden = true;
  const change = el("button", { type: "button", className: "text", "aria-expanded": "false", onclick: () => { shelf.hidden = !shelf.hidden; change.setAttribute("aria-expanded", String(!shelf.hidden)); } }, w.coverChange);
  show(el("section", { className: "desk-head" }, el("figure", {}, el("img", { src: coverOf(data.cover), alt: `${w.coverName}: ${w.covers[data.cover]}` }), !data.read_only && change), el("h1", {}, data.title), el("p", {}, w.saveLink, " ", el("button", { type: "button", className: "text", onclick: () => copy(location.href) }, w.copyKey)), !data.read_only && shelf), elsewhere(),
    el("div", { className: "desk" },
      el("section", { className: "invite" }, el("h2", {}, w.invite), el("a", { href: `/g/${id}`, className: "qr" }, el("img", { src: `/qr/${id}.svg`, alt: link })), el("p", { className: "note" }, w.inviteMore), el("button", { type: "button", onclick: () => copy(link) }, w.copy)),
      el("section", { className: "list" }, el("h2", {}, w.stories), cards.length ? cards : el("p", { className: "empty" }, w.none), el("button", { type: "button", className: "quiet", onclick: again }, w.refresh)),
      el("section", { className: "episode" }, el("h2", {}, w.episode), data.episode.media ? player(media(id, data.episode.media), data.episode.duration, w.play) : !ready && el("p", { className: "note" }, w.needOne), cut,
        data.episode.media && el("a", { className: "button quiet", href: media(id, data.episode.media), download: `${data.title}.wav` }, w.download),
        el("a", { className: "button quiet", href: `/a/${id}` }, w.openAlbum), sendAlbum(data, "quiet"), el("p", { className: "note" }, w.albumNote), data.box && box, data.box && el("p", { className: "note" }, data.archive.files ? w.boxed(data.archive.files) + ". " : "", w.boxNote))));
}

// ---------------------------------------------------------------- album
async function album(id) {
  const data = await api("GET", `/api/events/${id}/album`);
  setLang(data.lang, false); document.title = data.title;
  clear();
  const byId = Object.fromEntries(data.stories.map(s => [s.id, s])), tied = new Set(data.knots.flatMap(k => k.story_ids));
  const alone = data.stories.filter(s => !tied.has(s.id)), tell = el("a", { className: "button clear", href: `/g/${id}` }, data.stories.length ? w.begin : w.notYet);
  const note = data.read_only ? w.example : data.episode.media ? null : data.stories.length ? w.noEpisode : w.emptyAlbum;
  const top = opening(data, { title: data.title, note, cover: data.cover, extra: [data.read_only ? el("a", { className: "button clear", href: `/g/${id}` }, w.tryShort) : tell, sendAlbum(data, "clear")] }), color = top.palette;
  const card = s => el("div", { className: "telling" }, el("h3", {}, s.guest), s.caption && el("p", { className: "grey" }, s.caption), words(s), voice(id, s, color[s.id]));
  show(top,
    data.knots.map((k, i) => { const list = k.story_ids.map(s => byId[s]); return el("section", { className: same(k) ? "moment same" : "moment" }, el("h2", {}, same(k) ? w.quote(k.topics[0]) : k.topics[0]), el("p", { className: "sub" }, w[same(k) ? "remember" : "mention"](names(list.map(s => s.guest)), list.length)),
      i === 0 && tieing(data, k, color), i > 0 && el("div", { className: "pair" }, list.slice(0, 2).map(s => picture(data, s, color))), el("div", { className: "pair" }, list.slice(0, 2).map(card)), list.slice(2).map(s => el("div", { className: "pair" }, picture(data, s, color), card(s)))); }),
    alone.length > 0 && el("section", { className: "alone" }, tied.size > 0 && el("h2", {}, w.alone), el("div", {}, alone.map(s => el("figure", {}, picture(data, s, color), card(s))))),
    data.episode.media && reasons(data, byId, color, top), data.filed.length > 0 && filed(data),
    !data.read_only && el("section", { className: "closing" }, el("h2", {}, data.question), el("div", { className: "row" }, el("a", { className: "button", href: `/g/${id}` }, w.begin), sendAlbum(data, "quiet"))),
    data.read_only && form());
}
function filed(data) {
  return el("section", { className: "why filed" }, el("div", {}, el("h2", {}, w.filed), el("p", {}, w.filedMore(data.in_box))),
    el("ol", {}, data.filed.map(f => el("li", { className: "out" }, el("b", {}, f.guest || w.episode), el("span", {}, f.files.join(", "))))));
}
function reasons(data, byId, color, top) {
  const why = s => s.reason.startsWith("moment:") ? w.why.moment(s.reason.slice(7)) : s.reason.startsWith("knot:") ? w.why.knot(s.reason.slice(5)) : w.why[s.reason] || w.why.solo;
  return el("section", { className: "why" }, el("div", {}, el("h2", {}, w.how), el("p", {}, w.rules[0], " ", w.rules[1])),
    el("ol", {}, data.episode.segments.map((s, i) => s.kind === "clip" && el("li", { vars: { "--c": color[s.story_id], "--w": s.seconds } }, el("button", { type: "button", onclick: () => top.seek(i) }, el("b", {}, byId[s.story_id]?.guest || ""), el("span", {}, why(s)), el("time", {}, time(s.seconds)), el("i", {})))),
      data.episode.skipped.filter(s => s.reason !== "not_approved").map(s => el("li", { className: "out" }, el("b", {}, s.guest), el("span", {}, w.out[s.reason])))));
}

// ---------------------------------------------------------------- what a stranger sees when a guest posts the note
async function posted(id) {
  const event = await api("GET", `/api/notes/${id}`);
  setLang(event.lang, false); document.title = event.title;
  clear();
  const top = stage(event, YARN[1], event.title, el("img", { className: "face", src: coverOf(event.cover), alt: "" })); top.classList.add("short");
  show(top, el("section", { className: "sheet" }, el("p", { className: "lead-in" }, w.noteSeen), el("a", { className: "button", href: "/#new" }, w.noteYours)));
  top.weave();
}

// ---------------------------------------------------------------- start
function observe() {
  const seen = new IntersectionObserver(list => list.forEach(e => { if (e.isIntersecting) { e.target.classList.add("seen"); seen.unobserve(e.target); } }), { rootMargin: "0px 0px -18% 0px" });
  app.querySelectorAll(".reveal").forEach(n => seen.observe(n));
  const bar = document.getElementById("bar"), dark = app.querySelector(".opening, .stage");
  let last = scrollY;
  const over = () => {
    const light = Boolean(dark) && dark.getBoundingClientRect().bottom > 40 && dark.getBoundingClientRect().top < 40;
    bar.classList.toggle("light", light);
    if (Math.abs(scrollY - last) > 6 || scrollY < 40) { bar.classList.toggle("away", scrollY > last && scrollY > 120); last = scrollY; }
  };
  over(); addEventListener("scroll", over, { passive: true });
  cleanups.push(() => { seen.disconnect(); removeEventListener("scroll", over); });
}
function setLang(value, keep = true) {
  lang = value; w = WORDS[value];
  if (keep) store.set("fmk-lang", value);
  document.documentElement.lang = value;
  document.getElementById("testing").textContent = w.testing;
  document.querySelector(".skip").textContent = w.skipLink;
  const inside = location.pathname !== "/";              // inside an event its own language rules
  document.getElementById("nav").replaceChildren(...[!inside && health.demo && el("a", { href: `/a/${health.demo}` }, el("span", { className: "long" }, w.navExample[0]), el("span", { className: "brief" }, w.navExample[1])), !inside && el("a", { href: CODE }, w.navCode),
    !inside && el("button", { type: "button", id: "lang", onclick: () => { setLang(lang === "es" ? "en" : "es"); landing(demo); } }, w.other)].filter(Boolean));
  document.getElementById("foot").replaceChildren(...(/^\/(g|o)\//.test(location.pathname) ? [] : [el("p", {}, w.foot), el("a", { href: CODE }, "GitHub")]));
}
let demo = null;
async function start() {
  const [, page, id] = location.pathname.split("/");
  try {
    health = await api("GET", "/api/health"); setLang(lang, false);
    document.getElementById("testing").hidden = health.speech !== "test";
    if (page === "g") return await guest(id);
    if (page === "o") return await desk(id);
    if (page === "a") return await album(id);
    if (page === "n") return await posted(id);
    if (health.demo) demo = await api("GET", `/api/events/${health.demo}/album`).catch(() => null);
    landing(demo);
    if (location.hash === "#new") document.getElementById("new").scrollIntoView();
  } catch (error) {
    if (!error.code) console.error(error);
    clear(); show(el("section", { className: "desk-head" }, el("h1", {}, w.errors[error.code] || w.errors.default), el("p", {}, el("a", { href: "/" }, "Forget-Me-Knot"))));
  }
}
addEventListener("hashchange", () => location.pathname.startsWith("/o/") && start());
start();
