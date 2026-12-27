"use strict";
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c !== null && c !== undefined));
  return node;
};
const RESULT = {
  confirmed: ["Problem confirmed by ear", "bad"],
  heard_ok: ["Correct by ear", "ok"],
  pass: ["Pass", "ok"],
  one: ["One listener differs, not yet heard", "maybe"],
  both: ["Both listeners differ, not yet heard", "bad"],
  single: ["Only listener differs, not yet heard", "maybe"],
};

function card(c) {
  const [label, tone] = RESULT[c.result];
  const facts = el("dl");
  const fact = (name, value, lang) => {
    if (value) facts.append(el("dt", { textContent: name }), el("dd", { textContent: value, lang: lang || "en" }));
  };
  fact("Saaras heard", c.saaras, c.lang);
  fact("Whisper heard", c.whisper, c.lang);
  fact("Ear check", c.ear_note);
  for (const [who, pairs] of Object.entries(c.differs))
    fact(`Differs for ${who === "saaras" ? "Saaras" : "Whisper"}`,
      pairs.map(([want, heard]) => `${want ? `“${want}”` : "nothing"} → ${heard ? `“${heard}”` : "missing"}`).join(", "));
  fact("Sentence by", c.drafted_by);
  fact("Repeated", c.takes);
  fact("Same meaning", Math.round(c.prism * 100) + "% (Prism)");
  fact("Audio flags", c.flags.join(", "));
  const audio = el("audio", { controls: true, preload: "none", src: c.audio });
  audio.setAttribute("aria-label", "Clip: " + c.text);
  return el("article", { className: "clip" },
    el("h3", { textContent: c.text, lang: c.lang }),
    el("p", { className: "meta" }, el("span", { className: "state " + tone, textContent: label }),
      el("span", { textContent: c.model }), el("span", { textContent: c.language }), el("span", { textContent: c.category })),
    audio, facts,
    el("details", {}, el("summary", { textContent: "Repeat this clip" }),
      el("pre", { textContent: c.repro })));
}

function emotionCard(e) {
  const half = (name, v) => {
    const audio = el("audio", { controls: true, preload: "none", src: v.audio });
    audio.setAttribute("aria-label", `${name}: ${e.text}`);
    return el("div", {}, el("p", { className: "meta" }, el("b", { textContent: name }),
      el("span", { textContent: "Heard as: " + v.heard.join(", ") })), audio);
  };
  return el("article", { className: "clip" }, el("h3", { textContent: e.text, lang: e.lang }),
    el("div", { className: "pair" }, half("With the tag", e.tagged), half("Without the tag", e.untagged)));
}

function showFix(clips) {
  const fixes = clips.filter(c => ["time with पर", "time written in words"].includes(c.category));
  const find = text => clips.find(c => c.text === text && c.model !== "Bulbul v4 Flash");
  const before = find("दुकान 7:05 बजे बंद हो जाएगी।"), after = find("दुकान 7:05 पर बंद हो जाएगी।");
  if (!before || !after) return;
  document.getElementById("fix-summary").textContent = "Type “7:05 पर” instead of “7:05 बजे”, or write the time in words with “पर”. " +
    `Saaras heard the full, correct time in ${fixes.filter(c => !c.differs.saaras).length} of ${fixes.length} clips written this way, across both models.`;
  const half = c => {
    const audio = el("audio", { controls: true, preload: "none", src: c.audio });
    audio.setAttribute("aria-label", "Clip: " + c.text);
    return el("div", {}, el("p", {}, el("b", { textContent: c.text, lang: "hi-IN" })),
      el("p", { className: "meta" }, el("span", { textContent: "Saaras heard: " }), el("span", { textContent: c.saaras, lang: "hi-IN" })), audio);
  };
  document.getElementById("fix-pair").append(el("article", { className: "clip" }, el("div", { className: "pair" }, half(before), half(after))));
  document.getElementById("fix").hidden = false;
}

function showSpeed(speed) {
  const s = n => n.toFixed(2) + " s";
  for (const r of speed.results)
    document.querySelector("#speeds tbody").append(el("tr", {}, ...[r.model, r.transport === "rest" ? "REST" : "HTTP streaming",
      r.first_audio_s ? s(r.first_audio_s.median) : "not applicable", s(r.total_s.median), r.total_s.iqr.map(s).join(" to "),
      r.total_s.range.map(s).join(" to ")].map(v => el("td", { textContent: v }))));
  const firsts = speed.results.filter(r => r.first_audio_s).map(r => `${s(r.first_audio_s.median)} on ${r.model}`);
  document.getElementById("speed-summary").textContent = `With streaming, audio starts after a median of ${firsts.join(" and ")}.`;
  document.getElementById("speed-note").textContent = `One ${speed.characters}-character English prompt, ${speed.results[0].runs} runs per row, ` +
    `taking turns, on ${speed.date}. Measured from one home connection in India; opening a connection took ${speed.round_trip_ms} ms (median, not subtracted). ` +
    "Results will differ on other networks and at other times.";
  document.getElementById("speed").hidden = false;
}

function start({ clips, emotions, latency }) {
  if (latency) showSpeed(latency);
  showFix(clips);
  const all = clips.filter(c => c.result === "confirmed");
  const firsts = [...new Set(all.map(c => c.model))].map(m => all.find(c => c.model === m));
  const confirmed = [...firsts, ...all.filter(c => !firsts.includes(c))].slice(0, 3);
  const followed = emotions.filter(e => e.tagged.heard.includes(e.tag)).length;
  document.getElementById("emotion-summary").textContent =
    `The requested emotion or sound was heard in ${followed} of ${emotions.length} tagged clips, judged without seeing the tag.`;
  document.getElementById("emotions").append(...emotions.map(emotionCard));
  document.getElementById("confirmed").append(...(confirmed.length ? confirmed.map(card)
    : [el("p", { textContent: "None confirmed yet." })]));

  const heard = clips.filter(c => c.heard).length;
  document.getElementById("summary").textContent =
    `${clips.length} clips from two models in ${new Set(clips.map(c => c.lang)).size} languages. ` +
    `${heard} have been checked by ear so far.`;
  const body = document.querySelector("#counts tbody");
  for (const model of new Set(clips.map(c => c.model)))
   for (const category of new Set(clips.map(c => c.category))) {
    const rows = clips.filter(c => c.model === model && c.category === category);
    const n = (...kinds) => rows.filter(c => kinds.includes(c.auto)).length;
    body.append(el("tr", {}, ...[model, category, rows.length, n("pass"), n("one", "single"), n("both")]
      .map(v => el("td", { textContent: v }))));
  }

  const form = document.getElementById("filters");
  for (const key of ["model", "language", "category", "result"])
    for (const value of new Set(clips.map(c => c[key])))
      form[key].append(el("option", { value, textContent: key === "result" ? RESULT[value][0] : value }));
  const show = () => {
    const q = form.q.value.trim().toLowerCase();
    const found = clips.filter(c => ["model", "language", "category", "result"].every(k => !form[k].value || c[k] === form[k].value)
      && (!q || [c.text, c.saaras, c.whisper].join(" ").toLowerCase().includes(q)));
    document.getElementById("shown").textContent = `Showing ${found.length} of ${clips.length} clips`;
    document.getElementById("clips").replaceChildren(...found.map(card));
  };
  form.addEventListener("input", show);
  form.addEventListener("submit", e => e.preventDefault());
  show();
}
// Only one clip plays at a time.
document.addEventListener("play", e => document.querySelectorAll("audio").forEach(a => a !== e.target && a.pause()), true);

// Loaded with the same version as this script, so an old cached copy is never mixed in.
fetch("results.json" + new URL(document.currentScript.src).search).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(start)
  .catch(() => { document.getElementById("summary").textContent = "The results could not be loaded. Please refresh the page."; });
