"use strict";
const sets = window.BENCHMARK;
const $ = (id) => document.getElementById(id);
const el = (tag, text) =>
  Object.assign(document.createElement(tag), { textContent: text });
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const names = {
  direct: "Direct model",
  assisted: "Assisted system",
  image: "Full image",
  "no-image": "Prompt only",
  route: "Route and calculation",
  reading: "Aisle transcription",
  graph: "Text graph",
  guess: "Forced guess",
  "missing-limit": "Missing deadline",
  scan: "Scan-style image",
};
const cases = {
  flip: "Deadline flip",
  "same-verdict": "Same-verdict detour",
  harmless: "Harmless closure",
};
let dataset = "routing-comparison",
  pair = "p01",
  letter = "b",
  showRoute = true;
const section = () =>
  ["explorer", "results", "resources"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "explorer";
const selected = () =>
  sets[dataset].maps.find((m) => m.pair === pair && m.letter === letter) ||
  sets[dataset].maps[0];
const two = (n) => String(n).padStart(2, "0");
const minutes = (n) => (Number.isInteger(n) ? n + " min" : "—");
function stat(label, value, note, icon) {
  return (
    '<div class="stat"><small>' +
    esc(label) +
    '</small><span class="symbol" aria-hidden="true">' +
    icon +
    "</span><b>" +
    esc(value) +
    "</b><small>" +
    esc(note) +
    "</small></div>"
  );
}
function metrics() {
  const s = sets[dataset],
    maps = s.maps,
    pairs = new Set(maps.map((m) => m.pair)).size,
    late = maps.filter((m) => m.verdict === "NO").length;
  return (
    '<div class="stats">' +
    stat("Warehouse maps", two(maps.length), pairs + " matched pairs", "▦") +
    stat(
      "Junctions per map",
      [...new Set(maps.map((m) => m.tier))].sort().join(" / "),
      "Weighted aisle graph",
      "⌘",
    ) +
    stat(
      "On-time trips",
      two(maps.length - late),
      "Verified YES verdicts",
      "✓",
    ) +
    stat("Late trips", two(late), "Verified NO verdicts", "◷") +
    "</div>"
  );
}
function floor(m) {
  const coords = m.plan.nodes,
    route = m.route.map((k) => coords[k].join(",")).join(" ");
  let art =
    '<defs><pattern id="grid" width="22" height="22" patternUnits="userSpaceOnUse"><path d="M22 0H0V22" fill="none" stroke="#2a4250" stroke-width=".7"/></pattern><pattern id="rack" width="18" height="18" patternUnits="userSpaceOnUse"><rect width="18" height="18" fill="#294552"/><path d="M3 1v16m11-16v16" stroke="#476473" stroke-width="1.3"/></pattern></defs><rect x="0" y="85" width="864" height="390" fill="#132936"/><rect x="0" y="85" width="864" height="390" fill="url(#grid)"/><rect x="28" y="134" width="808" height="310" rx="7" stroke="#496571" stroke-dasharray="5 6" fill="none"/>';
  const txt = (x, y, t, fill, size = 14, anchor = "middle", weight = 500) =>
    '<text x="' +
    x +
    '" y="' +
    y +
    '" text-anchor="' +
    anchor +
    '" font-family="Consolas,monospace" font-size="' +
    size +
    '" font-weight="' +
    weight +
    '" fill="' +
    fill +
    '">' +
    esc(t) +
    "</text>";
  const line = (a, b, color, width) =>
    '<line x1="' +
    a[0] +
    '" y1="' +
    a[1] +
    '" x2="' +
    b[0] +
    '" y2="' +
    b[1] +
    '" stroke="' +
    color +
    '" stroke-width="' +
    width +
    '" stroke-linecap="round"/>';
  art +=
    txt(31, 116, "FLOOR PLAN  /  LOT " + m.lot, "#c2d5d5", 15, "start", 650) +
    txt(833, 116, m.tier + " JUNCTIONS", "#a5b8bc", 13, "end");
  for (const [i, [x, y, r, b]] of m.plan.racks.entries()) {
    art +=
      '<rect x="' +
      x +
      '" y="' +
      y +
      '" width="' +
      (r - x) +
      '" height="' +
      (b - y) +
      '" fill="url(#rack)" stroke="#68838c" rx="3"/><path d="M' +
      x +
      " " +
      (y + b) / 2 +
      "H" +
      r +
      '" stroke="#67828d" stroke-width="3"/>';
    art += txt(
      (x + r) / 2,
      (y + b) / 2 - 7,
      "RACK " + two(i + 1),
      "#d0ddde",
      12,
    );
  }
  for (const a of m.aisles) {
    const [u, v] = a.ends.map((k) => coords[k]);
    art += line(u, v, "#47606c", 12) + line(u, v, "#83959b", 2);
  }
  if (showRoute)
    art +=
      '<polyline points="' +
      route +
      '" fill="none" stroke="#ccf268" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"/>';
  for (const a of m.aisles) {
    const [u, v] = a.ends.map((k) => coords[k]),
      x = (u[0] + v[0]) / 2,
      y = (u[1] + v[1]) / 2,
      vertical = u[0] === v[0];
    const lx = x + (vertical ? (x < 432 ? -28 : 28) : 0),
      ly = y + (vertical ? 0 : y < 295 ? -21 : 25);
    art +=
      '<rect x="' +
      (lx - 13) +
      '" y="' +
      (ly - 11) +
      '" width="26" height="21" rx="5" fill="#1c3441" stroke="#4e6973"/>' +
      txt(lx, ly + 5, a.minutes, "#e9eeee", 14);
    if (a.id === m.closed)
      art +=
        '<rect x="' +
        (x - 13) +
        '" y="' +
        (y - 13) +
        '" width="26" height="26" rx="5" fill="#4b3035" stroke="#ef907f"/>' +
        line([x - 6, y - 6], [x + 6, y + 6], "#ff9c87", 3) +
        line([x - 6, y + 6], [x + 6, y - 6], "#ff9c87", 3);
  }
  for (const [k, [x, y]] of Object.entries(coords)) {
    const on = showRoute && m.route.includes(k);
    art +=
      '<circle cx="' +
      x +
      '" cy="' +
      y +
      '" r="7" fill="' +
      (on ? "#c9ed6c" : "#a1b2b7") +
      '" stroke="#18303c" stroke-width="2"/>';
    const alias =
      k.length > 4
        ? {
            upper_left: "UL",
            upper_right: "UR",
            lower_middle: "LM",
            inspect: "IN",
            cold_room: "CR",
          }[k] || k
        : k;
    art += txt(x + 15, y - 13, alias, "#c9d8dd", 13, "start");
  }
  for (const [k, name] of [
    [m.start, "INSPECT"],
    [m.goal, "COLD ROOM"],
  ]) {
    const [x, y] = coords[k];
    art +=
      '<rect x="' +
      (x - 51) +
      '" y="' +
      (y + 31) +
      '" width="102" height="23" fill="#203b43" rx="4"/>' +
      txt(x, y + 47, name, "#deebe0", 13);
  }
  return (
    '<svg role="img" aria-label="' +
    esc("Diagram of " + m.lot + ", closed aisle " + m.closed) +
    '" viewBox="0 85 864 375">' +
    art +
    "</svg>"
  );
}
function explorer() {
  const s = sets[dataset],
    m = selected(),
    pairs = [...new Set(s.maps.map((v) => v.pair))],
    travel = m.total - m.unload - m.inspect,
    delta = Math.abs(m.total - m.limit);
  const options = pairs
    .map((k) => {
      const a = s.maps.find((v) => v.pair === k);
      return (
        "<option " +
        (a.pair === m.pair ? "selected" : "") +
        ' value="' +
        esc(k) +
        '">' +
        esc(a.lot + " · " + (a.seed ? "Seed " + a.seed : cases[a.case])) +
        "</option>"
      );
    })
    .join("");
  const answers = m.answers.length
    ? m.answers
        .map(
          (a) =>
            "<tr><td><b>" +
            esc(names[a.arm] || a.arm) +
            "</b>" +
            (a.model ? '<div class="tiny">' + esc(a.model) + "</div>" : "") +
            "<details><summary>Saved response</summary><pre>" +
            esc(a.raw) +
            "</pre></details></td><td>" +
            esc(a.pred?.verdict ?? "—") +
            "</td><td>" +
            minutes(a.pred?.total_min) +
            "</td><td>" +
            esc(a.exact ? "Correct" : "Incorrect") +
            (a.reason ? '<div class="tiny">' + esc(a.reason) + "</div>" : "") +
            "</td></tr>",
        )
        .join("")
    : '<tr><td colspan="4">Awaiting a scored model response for this map.</td></tr>';
  $("content").innerHTML =
    metrics() +
    '<div class="work"><section class="card"><div class="cardtop"><h2>Floor plan</h2><select id="pair" aria-label="Warehouse pair">' +
    options +
    '</select></div><div class="pairbar"><span class="case">' +
    esc(cases[m.case]) +
    '</span><div class="seg">' +
    ["a", "b"]
      .map(
        (l) =>
          '<button data-letter="' +
          l +
          '" aria-pressed="' +
          (m.letter === l) +
          '">Map ' +
          l.toUpperCase() +
          "</button>",
      )
      .join("") +
    '</div></div><div class="map" id="diagram">' +
    floor(m) +
    '</div><div class="mapfoot"><label class="legend"><input id="trace" class="trace" type="checkbox" ' +
    (showRoute ? "checked" : "") +
    '>Verified route</label><span class="legend"><b class="xkey">×</b> Closed aisle</span><button id="original">Original PNG</button></div></section><aside class="card analysis"><div class="cardtop"><h2>Route analysis</h2><span class="badge ' +
    (m.verdict === "NO" ? "late" : "") +
    '">' +
    (m.verdict === "NO" ? "Late" : "On time") +
    '</span></div><div class="pad"><span class="meta">Verified arrival time</span><div class="total">' +
    m.total +
    ' <small>min</small></div><p class="muted">' +
    (delta === 0
      ? "Exactly at the deadline"
      : delta +
        " min " +
        (m.verdict === "YES" ? "under" : "over") +
        " the " +
        m.limit +
        " min limit") +
    '</p><div class="timebar">' +
    [m.unload, m.inspect, travel]
      .map((x) => '<i style="flex:' + x + '"></i>')
      .join("") +
    "</div>" +
    [
      ["Unloading", m.unload],
      ["Inspection", m.inspect],
      ["Fastest open route", travel],
    ]
      .map(
        ([k, v]) =>
          '<div class="line"><span>' +
          k +
          "</span><b>" +
          minutes(v) +
          "</b></div>",
      )
      .join("") +
    '<div class="route" title="Verified junction sequence">' +
    esc(m.route.join(" → ")) +
    '</div></div></aside></div><section class="card wide"><div class="cardtop"><h2>Model responses</h2><span class="meta">' +
    esc(m.lot) +
    " · Map " +
    m.letter.toUpperCase() +
    '</span></div><div class="scroll"><table><thead><tr><th>Method</th><th>Verdict</th><th>Total time</th><th>Task score</th></tr></thead><tbody>' +
    answers +
    "</tbody></table></div></section>";
  $("pair").onchange = (e) => {
    pair = e.target.value;
    explorer();
  };
  document.querySelectorAll("[data-letter]").forEach(
    (b) =>
      (b.onclick = () => {
        letter = b.dataset.letter;
        explorer();
      }),
  );
  $("trace").onchange = (e) => {
    showRoute = e.target.checked;
    $("diagram").innerHTML = floor(m);
  };
  $("original").onclick = () => {
    const img = document.createElement("img");
    img.src = m.png;
    img.alt = "Original task image for lot " + m.lot;
    $("modalBody").replaceChildren(img);
    $("modal").showModal();
  };
}
function results() {
  const s = sets[dataset],
    maps = s.maps,
    yes = maps.filter((x) => x.verdict === "YES").length,
    no = maps.length - yes;
  const summary = Object.entries(s.metrics).map(([k, v]) => [
    names[k],
    v.verdicts_correct + "/" + v.scheduled_images,
    v.exact_images + "/" + v.scheduled_images,
    v.exact_pairs + "/" + v.scheduled_pairs,
    v.false_yes + "/" + v.reference_no,
  ]);
  for (const [model, counts] of Object.entries(s.verdicts || {})) {
    const direct=s.studies[model].direct;
    summary.push([names.direct+" · received",counts.correct+"/"+counts.received,
      direct.correct+"/"+direct.received,direct.exact_pairs+"/"+direct.complete_pairs,
      counts.false_yes+"/"+counts.late_received]);
  }
  summary.push(
    ["Always YES", yes + "/" + maps.length, "—", "—", no + "/" + no],
    ["Always NO", no + "/" + maps.length, "—", "—", "0/" + no],
    [
      "Majority verdict",
      Math.max(yes, no) + "/" + maps.length,
      "—",
      "—",
      no >= yes ? "0/" + no : no + "/" + no,
    ],
  );
  if (s.baselines && Number.isInteger(s.baselines.limit_echo_exact))
    summary.push([
      "YES with the printed limit as total",
      yes + "/" + maps.length,
      s.baselines.limit_echo_exact + "/" + maps.length,
      "—",
      no + "/" + no,
    ]);
  const table = (head, rows) =>
    '<div class="scroll"><table><thead><tr>' +
    head.map((h) => "<th>" + esc(h) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (r) =>
          "<tr>" + r.map((c) => "<td>" + esc(c) + "</td>").join("") + "</tr>",
      )
      .join("") +
    "</tbody></table></div>";
  let out =
    metrics() +
    '<section class="card"><div class="cardtop"><h2>Benchmark scores</h2></div>' +
    table(
      [
        "Method",
        "Verdicts correct",
        "Exact maps",
        "Exact pairs",
        "False YES on late trips",
      ],
      summary,
    ) +
    '<p class="snapshot">' +
    (dataset === "heldout-v1"
      ? "Two original layouts share a seed and shipment details. Seven prompt-only responses said UNREACHABLE and one was invalid."
      : dataset === "routing-comparison"
        ? "The assisted system combines a renderer-specific image parser, Groq number transcription and shortest-path computation. Six of these eight trips were late."
        : "Constant guesses provide verdicts only. A tied majority uses NO.") +
    "</p></section>";
  for (const [model, study] of Object.entries(s.studies || {})) {
    out +=
      '<section class="card wide"><div class="cardtop"><h2>Diagnostic results</h2><span class="meta">' +
      esc(model.replace("--", "/")) +
      "</span></div>" +
      table(
        [
          "Condition",
          "Correct / received",
          "Scheduled",
          "5 junctions",
          "6 junctions",
          "8 junctions",
          "Exact pairs · 95% Wilson",
        ],
        Object.entries(study).map(([mode, v]) => [
          names[mode],
          v.correct + "/" + v.received,
          v.scheduled,
          ...["5", "6", "8"].map((t) => v.tiers[t].join("/")),
          v.exact_pair_wilson_95
            ? (v.exact_pairs+"/"+v.complete_pairs+" · ")+v.exact_pair_wilson_95
                .map((x) => Math.round(x * 100) + "%")
                .join(" – ")
            : "Pending complete pairs",
        ]),
      ) +
      '<p class="snapshot">Each condition has its own target. Direct measures verdict and time. Route and graph also require a valid route, closure and calculation. Reading scores the full transcription.</p></section>';
  }
  if (s.studies) {
    const observations = new Map();
    for (const m of maps)
      for (const a of m.answers) {
        if (!["route", "graph"].includes(a.arm) || a.exact) continue;
        const key = names[a.arm] + " · " + a.reason;
        observations.set(key, (observations.get(key) || 0) + 1);
      }
    out +=
      '<section class="card wide"><div class="cardtop"><h2>Observed route errors</h2></div>' +
      table(
        ["Recorded response", "Count"],
        [...observations].sort((a, b) => b[1] - a[1]),
      ) +
      '<p class="snapshot">The first failed check classifies each reply. ' +
      (dataset === "visual-study-v2"
        ? "The version 2 route prompts left verdict wording open, while the strict scorer expected YES or NO. A wording mismatch can occur with a correct route and time."
        : "Version 3 prompts name the YES/NO vocabulary, so a wording mismatch counts as a model error.") +
      "</p></section>";
  }
  out +=
    '<section class="card wide"><div class="cardtop"><h2>Map index</h2><span class="meta">' +
    maps.length +
    ' maps</span></div><div class="result-list"><table><thead><tr><th>Lot</th><th>Map</th><th>Case</th><th>Reference</th><th>Inspect</th></tr></thead><tbody>' +
    maps
      .map(
        (m, i) =>
          "<tr><td>" +
          esc(m.lot) +
          "</td><td>" +
          m.letter.toUpperCase() +
          "</td><td>" +
          esc(cases[m.case]) +
          "</td><td>" +
          m.verdict +
          " · " +
          m.total +
          ' min</td><td><button class="tablelink" data-item="' +
          i +
          '">Open map</button></td></tr>',
      )
      .join("") +
    "</tbody></table></div></section>";
  $("content").innerHTML = out;
  document.querySelectorAll("[data-item]").forEach(
    (b) =>
      (b.onclick = () => {
        const m = maps[Number(b.dataset.item)];
        pair = m.pair;
        letter = m.letter;
        location.hash = "explorer";
      }),
  );
}
function resources() {
  const docs = [
    [
      "Submission deck",
      "The Innodata submission slides and scored comparisons.",
      "../submission/LogiForge-Team-OutLiers.pdf",
      "Open PDF",
    ],
    [
      "Technical note",
      "Assumptions, evaluation protocol, limitations and replay commands.",
      "../submission/technical-note.pdf",
      "Read note",
    ],
    [
      "Project concept",
      "The implemented task, evidence and future work.",
      "../submission/project-concept.pdf",
      "Read concept",
    ],
    [
      "Source and evidence",
      "Code, reference answers, original maps and archived model responses.",
      "https://github.com/prakharagnihotri007-cmd/LogiForge",
      "Browse repository",
    ],
  ];
  $("content").innerHTML =
    '<div class="cards">' +
    docs
      .map(
        ([t, d, u, l]) =>
          '<section class="card pad"><h2>' +
          t +
          '</h2><p class="muted">' +
          d +
          '</p><a class="button" href="' +
          u +
          '">' +
          l +
          "</a></section>",
      )
      .join("") +
    '</div><section class="card pad wide"><h2>Pipeline walkthrough</h2><video controls preload="metadata" playsinline style="width:100%;max-height:360px;background:#142935;margin-top:14px" src="../submission/walkthrough.mp4"></video></section>';
}
function render() {
  const v = section();
  document.querySelectorAll("nav a").forEach((a) => {
    a.classList.toggle("active", a.hash === "#" + v);
    a.setAttribute("aria-current", a.hash === "#" + v ? "page" : "false");
  });
  $("location").textContent = v[0].toUpperCase() + v.slice(1);
  $("title").textContent = {
    explorer: "Warehouse explorer",
    results: "Benchmark results",
    resources: "Project resources",
  }[v];
  $("subtitle").textContent = {
    explorer:
      "Inspect a floor plan, trace the fastest open route and compare the model’s answer.",
    results:
      "Compare saved evaluations with constant guesses and inspect individual cases.",
    resources:
      "The submission deck, technical evidence and recorded walkthrough.",
  }[v];
  $("experimentLabel").style.display = v === "resources" ? "none" : "";
  ({ explorer, results, resources })[v]();
}
for (const [key, s] of Object.entries(sets)) {
  $("experiment").append(new Option(s.name, key));
}
$("experiment").onchange = (e) => {
  dataset = e.target.value;
  pair = sets[dataset].maps[0].pair;
  letter = "a";
  render();
};
// Links such as ?set=visual-study-v3&pair=p003&map=b#explorer open one map.
const query = new URLSearchParams(location.search);
if (sets[query.get("set")]) {
  dataset = query.get("set");
  $("experiment").value = dataset;
  const maps = sets[dataset].maps;
  pair = maps.some((m) => m.pair === query.get("pair"))
    ? query.get("pair")
    : maps[0].pair;
  letter = query.get("map") === "b" ? "b" : "a";
}
$("close").onclick = () => $("modal").close();
window.addEventListener("hashchange", render);
render();
