const $ = (id) => document.getElementById(id);
let queue = "",
  cfg,
  rows = [],
  pos = 0,
  blind = false,
  busy = false,
  dirty = false;
const pretty = (s) =>
  s.replaceAll("_", " ").replace(/^./, (x) => x.toUpperCase());
const statusText = (t) => ($("status").textContent = t);
async function api(path, body) {
  const r = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: { "X-Lab": cfg.nonce, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    const err = await r.json();
    throw Error(
      typeof err.detail === "string"
        ? err.detail
        : "Check your choices or reload the lab.",
    );
  }
  return r.json();
}
function guard(fn) {
  return async () => {
    if (busy) return;
    busy = true;
    statusText("");
    try {
      await fn();
    } catch (e) {
      statusText(e.message);
    } finally {
      busy = false;
    }
  };
}
function leave() {
  return !dirty || confirm("Discard unsaved changes?");
}
const names = {
  en: "English",
  hi: "Hindi",
  hinglish: "Hinglish",
  other: "Other",
  unclear: "Unclear",
};
function selectedLanguage() {
  return $("language").value;
}
function chooseLanguage(code) {
  $("language").value = code;
  $("chosen").textContent =
    "Label the original review, even when reading a translation.";
}
let reviewed = 0;
function comparison(r) {
  const panel = $("comparison"),
    summary = $("breakdown");
  panel.hidden = !r?.comparison;
  summary.hidden = !["conflicts", "coverage"].includes(queue);
  panel.replaceChildren();
  summary.textContent = "";
  if (summary.hidden) return;
  const counts = new Map();
  for (const row of rows)
    for (const reason of row.comparison.reasons)
      counts.set(reason, (counts.get(reason) || 0) + 1);
  summary.textContent =
    "Remaining in this queue · " +
    rows.length +
    " (reasons can overlap)\n" +
    [...counts]
      .sort((a, b) => b[1] - a[1])
      .map(([k, n]) => k + " · " + n)
      .join("  /  ");
  if (!r) return;
  const { rules, reasons, overlap } = r.comparison;
  const title = document.createElement("strong"),
    detail = document.createElement("p"),
    table = document.createElement("table");
  title.textContent = reasons.join(" · ");
  detail.textContent =
    (r.language ? "Gemma language · " + names[r.language] + "\n" : "") +
    "Aspect + sentiment Jaccard · " +
    (overlap === null ? "unavailable" : Math.round(100 * overlap) + "%") +
    " (rule agreement only)";
  function line(values, header = false) {
    const tr = table.insertRow();
    for (const value of values) {
      const cell = document.createElement(header ? "th" : "td");
      cell.textContent = value;
      tr.append(cell);
    }
  }
  line(["Aspect", "Gemma", "Rules"], true);
  for (const key of new Set([
    ...Object.keys(r.suggestions),
    ...Object.keys(rules),
  ]))
    line([pretty(key), r.suggestions[key] || "—", rules[key] || "—"]);
  panel.append(title, detail, table);
}
let reading = 0;
async function translate() {
  const token = ++reading,
    r = rows[pos],
    target = $("readIn").value;
  $("reader").hidden = blind || !r;
  $("retryTranslation").hidden = true;
  $("translation").textContent = "";
  if (!r) return;
  $("quote").textContent = r.complaint;
  if (!target || blind) return;
  $("translation").textContent = "Translating locally…";
  try {
    const result = await api("translate", { id: r.id, target });
    if (token !== reading) return;
    $("quote").textContent = result.text;
    $("translation").textContent =
      "AI translation · " + names[target] + " · Select Original to compare.";
  } catch (e) {
    if (token !== reading) return;
    $("retryTranslation").hidden = false;
    $("translation").textContent =
      names[target] + " unavailable. Showing original. " + e.message;
  }
}
$("readIn").onchange = translate;
$("retryTranslation").onclick = translate;
function draw() {
  dirty = false;
  for (const id of [
    "train",
    "blind",
    "audit",
    "coverage",
    "conflicts",
    "priority",
  ])
    $(id).setAttribute(
      "aria-pressed",
      String(id === (queue || (blind ? "blind" : "train"))),
    );
  const r = rows[pos],
    total = queue ? rows.length + reviewed : blind ? 150 : 300,
    done = total - rows.filter((x) => !x.saved).length;
  $("count").textContent = done + " / " + total + " reviewed";
  $("progress").max = total;
  $("progress").value = done;
  $("editor").hidden = !r;
  $("prev").disabled = $("skip").disabled = !r;
  $("quote").textContent = r
    ? r.complaint
    : queue
      ? "No reviews in this queue."
      : "All blind reviews are complete.";
  $("number").textContent = r
    ? (queue ? queue.toUpperCase() + " · " : blind ? "BLIND · " : "TRAIN · ") +
      r.id.slice(0, 8) +
      (r.saved ? (r.saved.exclude ? " · EXCLUDED" : " · SAVED") : "")
    : "";
  $("hints").hidden = blind || ["audit", "priority"].includes(queue) || !r;
  $("hintTitle").textContent = queue
    ? "OLLAMA SUGGESTIONS"
    : "RULE SUGGESTIONS";
  comparison(r);
  translate();
  if (!r) return;
  chooseLanguage(r.saved?.language || "");
  $("labels").replaceChildren();
  for (const label of cfg.labels) {
    const line = document.createElement("label"),
      sel = document.createElement("select");
    line.textContent = pretty(label);
    sel.id = "a_" + label;
    sel.add(new Option("—", ""));
    for (const pol of cfg.sentiments) sel.add(new Option(pretty(pol), pol));
    sel.value = r.saved?.aspects[label] || "";
    sel.onchange = () => (dirty = true);
    line.append(sel);
    $("labels").append(line);
  }
  $("suggestions").textContent = r.failure
    ? "Manual review required · " + r.failure
    : Object.entries(r.suggestions)
        .map(([l, s]) => pretty(l) + " · " + s)
        .join("\n") || "No matching rule. Label manually.";
  $("apply").disabled = !Object.keys(r.suggestions).length;
  $("guide").textContent = blind
    ? "Blind labels are final. No model hints are shown."
    : "Use damaged for physical damage, defective for a fault. Select all issues. A missing feature is not a missing delivery.";
}
async function load(mode) {
  if (!leave()) return;
  const list = await api("reviews?blind=" + mode);
  queue = "";
  rows = list;
  blind = mode;
  $("train").setAttribute("aria-pressed", String(!blind));
  $("blind").setAttribute("aria-pressed", String(blind));
  $("rank").hidden = blind;
  pos = Math.max(
    0,
    rows.findIndex((r) => !r.saved),
  );
  draw();
}
async function submit(exclude) {
  const r = rows[pos],
    language = selectedLanguage();
  const aspects = {};
  if (!language && !exclude) throw Error("Choose the review language.");
  if (exclude && !confirm("Exclude this review from training and evaluation?"))
    return;
  if (!exclude) {
    for (const k of cfg.labels)
      if ($("a_" + k).value) aspects[k] = $("a_" + k).value;
    if (!Object.keys(aspects).length)
      throw Error("Choose at least one aspect and sentiment.");
    if (
      (aspects.other || aspects.insufficient_information) &&
      Object.keys(aspects).length > 1
    )
      throw Error("Use a fallback category alone.");
  }
  const saved = await api("save", {
    id: r.id,
    revision: r.saved?.revision || 0,
    language: language || "unclear",
    aspects,
    exclude,
  });
  if (blind || queue) {
    if (queue) reviewed++;
    rows.splice(pos, 1);
    if (pos >= rows.length) pos = 0;
  } else {
    r.saved = saved;
    for (let i = 1; i <= rows.length; i++) {
      const j = (pos + i) % rows.length;
      if (!rows[j].saved) {
        pos = j;
        break;
      }
    }
  }
  draw();
  statusText(
    exclude
      ? "Review excluded."
      : "Saved " + r.id.slice(0, 8) + " · " + names[saved.language],
  );
}
async function start() {
  cfg = await (await fetch("/config")).json();
  for (const code of cfg.languages)
    $("language").add(new Option(names[code], code));
  $("language").onchange = () => (dirty = true);
  $("train").onclick = guard(() => load(false));
  $("blind").onclick = guard(() => load(true));
  $("skip").onclick = guard(() => {
    if (leave()) {
      pos = (pos + 1) % rows.length;
      draw();
    }
  });
  $("prev").onclick = guard(() => {
    if (leave()) {
      pos = (pos + rows.length - 1) % rows.length;
      draw();
    }
  });
  $("apply").onclick = guard(() => {
    if (rows[pos].language && !selectedLanguage())
      chooseLanguage(rows[pos].language);
    for (const [l, s] of Object.entries(rows[pos].suggestions))
      $("a_" + l).value = s;
    dirty = true;
  });
  $("save").onclick = guard(() => submit(false));
  $("exclude").onclick = guard(() => submit(true));
  $("rank").onclick = guard(async () => {
    if (!leave()) return;
    const ids = await api("rank", {});
    if (!ids.length)
      throw Error(
        "Need pending reviews, 20 training labels and at least two categories with three positive and three negative examples each.",
      );
    const order = new Map(ids.map((x, i) => [x, i]));
    rows.sort((a, b) => (order.get(a.id) ?? 999) - (order.get(b.id) ?? 999));
    pos = 0;
    draw();
    statusText("Least certain examples first.");
  });
  $("freeze").onclick = guard(async () => {
    if (dirty) throw Error("Save or discard your current edits first.");
    const { version } = await api("version", {});
    $("version").textContent =
      "uv run --frozen --no-dev python -m lab.models " + version;
    statusText("Snapshot saved. Benchmark command below.");
  });
  let shown = "";
  function metrics(m) {
    shown = m.version;
    const lines = [
      "Snapshot " +
        m.version.slice(0, 8) +
        " · " +
        m.train +
        " training · " +
        m.test +
        " blind · low ratings only · " +
        (m.withheld || 0) +
        " withheld by calibration",
    ];
    for (const task of ["category", "aspect_sentiment"]) {
      const picked = m.selected[task].kind;
      lines.push(
        pretty(task) +
          " · " +
          (picked
            ? "★ selected on training folds"
            : "Selection needs 10 human training examples across two classes"),
      );
      for (const [kind, v] of Object.entries(m[task])) {
        const score = (x) => (100 * x).toFixed(1) + "%";
        lines.push(
          (kind === picked ? "★ " : "") +
            (kind === "word" ? "Logistic regression" : "Linear SVM") +
            "   ·   Precision " +
            score(v.precision) +
            "   ·   Recall " +
            score(v.recall) +
            "   ·   F1 micro " +
            score(v.micro_f1) +
            " / macro " +
            score(v.macro_f1),
        );
      }
    }
    $("metrics").textContent = lines.join("\n");
    $("download").hidden = false;
    $("download").onclick = () => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(
        new Blob([JSON.stringify(m)], { type: "application/json" }),
      );
      link.download = m.version + ".metrics.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    };
    $("version").textContent =
      "private/reviews-v1/versions/" + m.version + ".metrics.json";
  }
  async function refresh() {
    const p = await api("progress");
    const fmt = (n) => n.toLocaleString("en-IN");
    $("drafts").textContent = fmt(p.done);
    $("processed").max = p.total || 1;
    $("processed").value = p.total - p.pending;
    $("remaining").textContent = fmt(p.pending) + " remaining";
    $("examples").textContent = fmt(p.training + p.provisional);
    $("sources").textContent =
      fmt(p.training) + " human · " + fmt(p.provisional) + " provisional";
    $("diff").textContent = fmt(p.uncertain);
    $("gaps").textContent = fmt(p.coverage) + " additional rule gaps";
    $("blindCount").textContent = fmt(p.blind);
    $("assisted").disabled = p.fitting;
    if (p.report && p.report.version !== shown) metrics(p.report);
    const errors = Object.entries(p.failures || {})
      .map(([why, n]) => n + " " + why)
      .join(", ");
    $("runState").textContent =
      p.message + (errors ? " · Invalid drafts: " + errors : "");
    $("readiness").textContent =
      "Before calibration · " +
      p.training +
      " human + " +
      p.provisional +
      " provisional = " +
      (p.training + p.provisional) +
      " (minimum 20 across two categories) · " +
      p.blind +
      " blind (minimum 10)";
    $("stats").textContent =
      p.done +
      " AI drafts · " +
      p.pending +
      " remaining · " +
      p.uncertain +
      " disagreements · " +
      p.coverage +
      " rule gaps · " +
      p.legacy +
      " older matches · " +
      (p.checked
        ? p.matched +
          " of " +
          p.checked +
          " human labels match AI aspects and sentiments"
        : "No drafts checked by a person yet");
    $("run").disabled = p.running || !p.pending;
    $("pause").disabled = !p.running;
  }
  async function batch(sample, coverage = false) {
    if (!leave()) return;
    rows = await api("audit?sample=" + sample + "&coverage=" + coverage);
    reviewed = 0;
    queue = sample ? "audit" : coverage ? "coverage" : "conflicts";
    blind = false;
    pos = 0;
    $("rank").hidden = true;
    for (const id of ["train", "blind"])
      $(id).setAttribute("aria-pressed", "false");
    draw();
  }
  $("priority").onclick = guard(async () => {
    if (!leave()) return;
    const list = await api("priority");
    reviewed = 0;
    rows = list;
    pos = 0;
    blind = false;
    queue = "priority";
    $("rank").hidden = true;
    for (const id of ["train", "blind"])
      $(id).setAttribute("aria-pressed", "false");
    draw();
    statusText(
      !list.length
        ? "No uncertain drafts left."
        : list[0].ranked
          ? "Closest to the classifier decision boundary first."
          : "Showing disagreements first until the classifier has enough examples.",
    );
  });
  $("assisted").onclick = guard(async () => {
    if (dirty) throw Error("Save or discard your current edits first.");
    $("metrics").textContent = "Preparing training snapshot…";
    try {
      const m = await api("assisted", {});
      metrics(m);
    } catch (e) {
      $("metrics").textContent = e.message;
    }
  });
  $("conflicts").onclick = guard(() => batch(false));
  $("coverage").onclick = guard(() => batch(false, true));
  $("audit").onclick = guard(() => batch(true));
  $("run").onclick = guard(async () => {
    await api(
      "run?size=" + $("size").value + "&auto_fit=" + $("autoFit").checked,
      {},
    );
    await refresh();
  });
  $("pause").onclick = guard(async () => {
    await api("pause", {});
    statusText("Pausing after the current request.");
  });
  $("export").onclick = guard(async () => {
    const result = await api("export", {});
    $("version").textContent =
      result.count + " provisional rows in private/reviews-v1/" + result.file;
  });
  await load(false);
  await refresh();
  setInterval(
    () =>
      refresh().catch(() => {
        $("runState").textContent = "Reconnect to the lab";
      }),
    4000,
  );
}
guard(start)();
