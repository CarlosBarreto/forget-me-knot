const app = document.getElementById("app");
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch {} } };
let lang = store.get("fmk-lang") === "es" ? "es" : "en";
let w = WORDS[lang];
let health = {};

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k in node && k !== "list") node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.flat().filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
const show = (...nodes) => { app.replaceChildren(...nodes.flat().filter(Boolean)); };
const time = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const names = list => new Intl.ListFormat(lang).format(list);

let toastTimer;
function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.className = "on";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.className = ""; }, 6000);
}
const fail = error => toast(w.errors[error.code] || w.errors.default);

async function api(method, path, body, headers = {}) {
  const raw = body instanceof Blob;
  let response, data;
  try {
    response = await fetch(path, { method, headers, body: raw || body === undefined ? body : JSON.stringify(body) });
    data = await response.json();
  } catch { throw { code: "default" }; }
  if (!response.ok) throw { code: data.error };
  return data;
}
async function busy(button, text, work) {
  const label = button.textContent;
  button.disabled = true;
  button.textContent = text;
  try { return await work(); }
  catch (error) { fail(error); }
  finally { button.disabled = false; button.textContent = label; }
}
const field = (label, input) => el("label", { className: "field" }, el("span", {}, label), input);
async function copy(text) { try { await navigator.clipboard.writeText(text); toast(w.copied); } catch { prompt("", text); } }

// ---------------------------------------------------------------- landing
function landing() {
  const kind = el("select", {}, Object.entries(w.kinds).map(([value, text]) => el("option", { value }, text)));
  const title = el("input", { required: true, maxLength: 80, placeholder: w.titleHint });
  const who = el("input", { required: true, maxLength: 200, placeholder: w.whoHint });
  const speak = el("select", {}, el("option", { value: "en" }, "English"), el("option", { value: "es" }, "Español"));
  speak.value = lang;
  const go = el("button", { type: "submit" }, w.create);
  const form = el("form", { className: "sheet", id: "new", onsubmit: event => {
    event.preventDefault();
    busy(go, w.create, async () => {
      const honorees = who.value.split(/,|&|\s(?:y|e|and)\s/i).map(n => n.trim()).filter(Boolean);
      const made = await api("POST", "/api/events", { kind: kind.value, title: title.value, honorees, lang: speak.value });
      location.href = `/o/${made.id}#${made.key}`;
    });
  } }, el("h2", {}, w.makeOne), field(w.kind, kind), field(w.titleLabel, title), field(w.who, who), field(w.langLabel, speak), go);
  show(el("section", { className: "hero" }, el("div", {}, el("h1", {}, w.headline), el("p", { className: "lead" }, w.lead),
    health.demo && el("a", { className: "button", href: `/a/${health.demo}` }, w.seeDemo)), form));
}

// ---------------------------------------------------------------- guest
function recorder(onReady) {
  const box = el("div", { className: "recorder" });
  let machine, timer, url;
  const file = el("input", { type: "file", accept: "audio/*", className: "sr", onchange: () => file.files[0] && ready(file.files[0]) });
  const idle = again => {
    box.replaceChildren(el("button", { type: "button", className: "record", onclick: start }, again ? w.recordAgain : w.record),
      el("p", { className: "note" }, w.upTo), el("label", { className: "link" }, w.useFile, file));
  };
  async function start() {
    onReady(null);
    machine = new Recorder();
    const clock = el("span", { className: "clock" }, "0:00"), bar = el("i", {});
    try { await machine.start(v => { bar.style.transform = `scaleX(${0.04 + v * 0.96})`; }); }
    catch { return fail({ code: "mic" }); }
    let left = 0;
    timer = setInterval(() => { left += 1; clock.textContent = time(left); if (left >= 120) stop(); }, 1000);
    box.replaceChildren(el("button", { type: "button", className: "record on", onclick: stop }, w.stop), clock, el("div", { className: "meter" }, bar));
  }
  async function stop() { clearInterval(timer); ready(await machine.stop()); }
  async function ready(blob) {
    try {
      const { wav, seconds } = await toWav(blob);
      if (seconds < 1 || seconds > 124) { idle(true); return fail({ code: "bad_length" }); }
      URL.revokeObjectURL(url);
      url = URL.createObjectURL(wav);
      idle(true);
      box.prepend(el("audio", { controls: true, src: url }));
      onReady(wav);
    } catch { idle(false); fail({ code: "audio" }); }
  }
  idle(false);
  return box;
}

async function guest(id) {
  const event = await api("GET", `/api/events/${id}`);
  setLang(event.lang, false);
  const top = el("section", { className: "ask" }, el("p", { className: "event" }, event.title), el("h1", {}, event.question),
    event.voices > 0 && el("p", { className: "note" }, w.voices(event.voices)));
  if (event.read_only) return show(top, el("p", {}, w.readonly), el("a", { className: "button", href: `/a/${id}` }, w.openAlbum));

  let photo = null;
  const name = el("input", { required: true, maxLength: 40, autocomplete: "given-name", value: store.get("fmk-name") || "" });
  const preview = el("img", { alt: "", hidden: true });
  const pick = el("span", {}, w.photo);
  const picker = el("input", { type: "file", accept: "image/*", className: "sr", onchange: async () => {
    if (!picker.files[0]) return;
    try { photo = await toJpeg(picker.files[0]); preview.src = URL.createObjectURL(photo); preview.hidden = false; pick.textContent = w.photoChange; caption.hidden = false; }
    catch { fail({ code: "photo" }); }
  } });
  const captionInput = el("input", { maxLength: 120 });
  const caption = field(w.caption, captionInput);
  caption.hidden = true;
  const yes = el("input", { type: "checkbox", required: true });
  const go = el("button", { type: "submit" }, w.goRecord);
  const form = el("form", { className: "sheet", onsubmit: e => { e.preventDefault(); store.set("fmk-name", name.value); tell(); } },
    event.threads.map(t => el("p", { className: "thread" }, w.loose(t.word, t.guest))),
    field(w.name, name), el("label", { className: "print pick" }, preview, pick, picker), caption,
    el("label", { className: "check" }, yes, el("span", {}, w.consent(names(event.honorees)))), el("p", { className: "note" }, event.box ? w.consentBox : w.consentMore), go);
  show(top, form);

  let story = null;
  const headers = () => ({ "X-Story-Token": story.token });
  const base = () => `/api/events/${id}/stories/${story.id}`;

  function tell() {
    let wav = null;
    const send = el("button", { type: "button", disabled: true, onclick: () => busy(send, w.sending, async () => {
      if (!story) story = await api("POST", `/api/events/${id}/stories`, { guest: name.value, caption: captionInput.value, consent: yes.checked });
      if (photo) { await api("PUT", base() + "/photo", photo, headers()); photo = null; }
      more(await api("POST", base() + "/takes", wav, headers()));
    }) }, w.send);
    show(top, el("section", { className: "sheet" }, recorder(v => { wav = v; send.disabled = !v; }), send));
    app.focus();
  }
  function more(reply) {
    let wav = null;
    const send = el("button", { type: "button", disabled: true, onclick: () => busy(send, w.sending, async () => {
      await api("POST", base() + "/takes", wav, headers());
      done();
    }) }, w.answer);
    show(el("section", { className: "ask" }, el("p", { className: "event" }, w.oneMore), el("h1", {}, reply.question)),
      el("section", { className: "sheet" }, recorder(v => { wav = v; send.disabled = !v; }), send, el("button", { type: "button", className: "quiet", onclick: done }, w.skip)),
      el("section", { className: "heard" }, el("h2", {}, w.heard), el("blockquote", {}, reply.transcript)));
    app.focus();
  }
  function done() {
    const zone = el("div", { className: "row" });
    const ask = () => zone.replaceChildren(el("button", { type: "button", className: "quiet", onclick: () => zone.replaceChildren(el("span", {}, w.sure),
      el("button", { type: "button", className: "danger", onclick: async () => {
        try { const r = await api("DELETE", base(), undefined, headers()); zone.replaceChildren(el("span", {}, r.in_box ? w.removedBox : w.removed)); }
        catch (error) { fail(error); }
      } }, w.yes), el("button", { type: "button", className: "quiet", onclick: ask }, w.no)) }, w.remove));
    ask();
    show(el("section", { className: "ask" }, el("p", { className: "event" }, event.title), el("h1", {}, w.thanks), el("p", { className: "lead" }, w.thanksMore)),
      el("div", { className: "row" }, el("a", { className: "button", href: `/a/${id}` }, w.openAlbum), el("button", { type: "button", className: "quiet", onclick: () => guest(id).catch(fail) }, w.another)), zone);
    app.focus();
  }
}

// ---------------------------------------------------------------- organizer
async function desk(id) {
  const key = { "X-Organizer-Key": location.hash.slice(1) };
  const data = await api("GET", `/api/events/${id}/desk`, undefined, key);
  setLang(data.lang, false);
  const again = () => desk(id).catch(fail);
  const link = `${location.origin}/g/${id}`;
  const act = (path, body) => api("POST", `/api/events/${id}${path}`, body, key);
  const ready = data.stories.some(s => s.approved);

  const cards = data.stories.map(s => {
    const swap = el("button", { type: "button", className: s.approved ? "quiet" : "", disabled: data.read_only, onclick: () => busy(swap, "…", async () => { await act(`/stories/${s.id}/approve`, { approved: !s.approved }); await again(); }) }, s.approved ? w.unapprove : w.approve);
    return el("article", { className: "story" }, s.photo && el("img", { className: "thumb", src: `/media/${id}/${s.photo}`, alt: s.caption }),
      el("div", {}, el("h3", {}, s.guest), el("p", { className: s.approved ? "state yes" : "state" }, s.approved ? w.included : w.waiting),
        s.takes.map((t, i) => [i > 0 && el("p", { className: "note" }, s.question), el("blockquote", {}, t.transcript), el("audio", { controls: true, preload: "none", src: `/media/${id}/${t.media}` })]).flat(), swap));
  });
  const cut = el("button", { type: "button", disabled: !ready || data.read_only, onclick: () => busy(cut, w.cutting, async () => { await act("/episode", {}); await again(); }) }, data.episode.media ? w.recut : w.cut);
  const box = el("button", { type: "button", className: "quiet", disabled: !ready || data.read_only, onclick: () => busy(box, w.boxing, async () => { await act("/archive", {}); await again(); }) }, w.box);
  show(el("section", { className: "ask" }, el("p", { className: "event" }, w.kinds[data.kind]), el("h1", {}, data.title), el("p", { className: "keep" }, w.saveLink, " ", el("button", { type: "button", className: "quiet", onclick: () => copy(location.href) }, w.copyKey))),
    el("div", { className: "desk" },
      el("section", { className: "sheet invite" }, el("h2", {}, w.invite), el("a", { href: `/g/${id}` }, el("img", { src: `/qr/${id}.svg`, alt: link, className: "qr" })), el("p", { className: "note" }, w.inviteMore), el("button", { type: "button", onclick: () => copy(link) }, w.copy)),
      el("section", {}, el("h2", {}, w.stories), cards.length ? cards : el("p", {}, w.none), el("button", { type: "button", className: "quiet", onclick: again }, w.refresh)),
      el("section", { className: "sheet" }, el("h2", {}, w.episode), data.episode.media ? el("audio", { controls: true, src: `/media/${id}/${data.episode.media}` }) : !ready && el("p", { className: "note" }, w.needOne), cut,
        el("a", { className: "button quiet", href: `/a/${id}` }, w.openAlbum), data.box && box, data.box && el("p", { className: "note" }, data.archive.files ? w.boxed(data.archive.files) + ". " : "", w.boxNote))));
}

// ---------------------------------------------------------------- album
let playing = null;
function playStory(id, story, button) {
  if (playing) { const same = playing.button === button; playing.stop(); if (same) return; }
  let i = 0;
  const audio = new Audio();
  const stop = () => { audio.pause(); button.classList.remove("on"); playing = null; };
  const next = () => { if (i >= story.takes.length) return stop(); audio.src = `/media/${id}/${story.takes[i++].media}`; audio.play().catch(stop); };
  audio.onended = next;
  playing = { button, stop };
  button.classList.add("on");
  next();
}
function print(id, story) {
  const play = el("button", { type: "button", className: "play", "aria-label": `${w.play}: ${story.guest}`, onclick: () => playStory(id, story, play) });
  return el("figure", { className: story.photo ? "print" : "print bare" }, story.photo && el("img", { src: `/media/${id}/${story.photo}`, alt: story.caption || story.guest, loading: "lazy" }),
    el("figcaption", {}, play, el("div", {}, el("strong", {}, story.guest), story.caption && el("span", {}, story.caption))),
    el("blockquote", {}, story.takes.map(t => t.transcript).join(" ")));
}
async function album(id) {
  const data = await api("GET", `/api/events/${id}/album`);
  setLang(data.lang, false);
  const byId = Object.fromEntries(data.stories.map(s => [s.id, s]));
  const tied = new Set(data.knots.flatMap(k => k.story_ids));
  const alone = data.stories.filter(s => !tied.has(s.id));
  const episode = data.episode.media ? player(id, data, byId) : el("p", { className: "note" }, data.stories.length ? w.noEpisode : w.emptyAlbum);
  show(el("section", { className: "cover" }, el("p", { className: "event" }, w.kinds[data.kind]), el("h1", {}, data.title), data.read_only && el("p", { className: "note" }, w.example), episode),
    data.knots.map(k => el("section", { className: "knot" }, el("header", {}, el("h2", {}, k.topics[0]), el("p", {}, w.knotOf(k.story_ids.length))), el("div", { className: "prints" }, k.story_ids.map(s => print(id, byId[s]))))),
    alone.length > 0 && el("section", { className: "alone" }, el("div", { className: "prints" }, alone.map(s => print(id, s)))),
    data.episode.media && reasons(data, byId),
    !data.read_only && el("p", {}, el("a", { className: "button", href: `/g/${id}` }, w.tell)));
}
function player(id, data, byId) {
  const { segments, media } = data.episode;
  const audio = el("audio", { controls: true, preload: "metadata", src: `/media/${id}/${media}` });
  const lines = segments.map(s => el("li", { className: s.kind }, el("button", { type: "button", onclick: () => { audio.currentTime = s.at; audio.play(); } }, el("b", {}, s.kind === "host" ? w.host : byId[s.story_id]?.guest || ""), el("span", {}, s.text))));
  audio.addEventListener("play", () => playing && playing.stop());
  audio.addEventListener("timeupdate", () => segments.forEach((s, i) => lines[i].classList.toggle("now", audio.currentTime >= s.at - 0.2 && audio.currentTime < s.at + s.seconds)));
  return el("div", { className: "player" }, audio, el("ol", { className: "script" }, lines));
}
function reasons(data, byId) {
  const why = s => s.reason.startsWith("knot:") ? w.why.knot(s.reason.slice(5)) : w.why.solo;
  return el("details", {}, el("summary", {}, w.how), el("p", {}, w.howLead), el("ul", {},
    data.episode.segments.filter(s => s.kind === "clip").map(s => el("li", {}, el("b", {}, byId[s.story_id]?.guest || ""), ` ${time(s.seconds)}. ${why(s)}.`)),
    data.episode.skipped.filter(s => s.reason !== "not_approved").map(s => el("li", { className: "out" }, el("b", {}, s.guest), ` ${w.out[s.reason]}.`))));
}

// ---------------------------------------------------------------- start
function setLang(value, keep = true) {
  lang = value; w = WORDS[value];
  if (keep) store.set("fmk-lang", value);
  document.documentElement.lang = value;
  document.getElementById("lang").textContent = w.other;
  document.getElementById("testing").textContent = w.testing;
}
async function start() {
  setLang(lang, false);
  const [, page, id] = location.pathname.split("/");
  // Inside an event its own language rules; the switch belongs to the front page.
  document.getElementById("lang").hidden = Boolean(id);
  try {
    health = await api("GET", "/api/health");
    document.getElementById("testing").hidden = health.speech !== "test";
    await (page === "g" ? guest(id) : page === "o" ? desk(id) : page === "a" ? album(id) : landing());
  } catch (error) {
    if (!error.code) console.error(error);
    show(el("section", { className: "ask" }, el("h1", {}, w.errors[error.code] || w.errors.default)));
  }
}
document.getElementById("lang").addEventListener("click", () => { setLang(lang === "es" ? "en" : "es"); landing(); });
window.addEventListener("hashchange", start);
start();
