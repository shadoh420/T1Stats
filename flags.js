// Player pages: flag a name that isn't this player, or report this player as someone else's smurf. Each report is an
// answer line like the review page's, kept in this browser with that page's answers and downloaded the same way:
// review.py reads the file from answers/. "Not this player" splits the name from the player's main name; a smurf
// report joins the player with the other player's name (and is marked "smurf").
"use strict";
(function () {
  const box = document.getElementById("report"); if (!box) return;
  const STORE = "t1review.answers.v1", SENT = "t1review.downloaded.v1";
  const $ = id => document.getElementById(id);
  const mine = () => JSON.parse(localStorage.getItem(STORE) || "[]");
  const main = box.dataset.main, second = box.dataset.second, own = new Set(JSON.parse(box.dataset.names));
  $("report-by").value = localStorage.getItem("reviewBy") || "";

  function refresh() {
    const n = mine().length, unsent = n - +(localStorage.getItem(SENT) || 0);
    $("report-sent").hidden = unsent <= 0;
    $("report-count").textContent = `${unsent} report${unsent === 1 ? "" : "s"} or answer${unsent === 1 ? "" : "s"} not sent yet.`;
  }
  function save(line, done) {
    const by = $("report-by").value.trim();
    if (!by) { $("report-status").textContent = "Type your name first: it's saved with each report."; $("report-by").focus(); return; }
    localStorage.setItem("reviewBy", by);
    localStorage.setItem(STORE, JSON.stringify([...mine(), {...line, unsure: [], by, note: $("report-note").value.trim(), at: new Date().toISOString()}]));
    $("report-status").textContent = done; $("report-note").value = ""; refresh();
  }

  document.querySelectorAll("button.flag").forEach(b => b.onclick = () => {
    const name = b.dataset.name, other = name === main ? second : main;
    save({people: [[name], [other]]}, `Saved: "${name}" isn't the same player as "${other}". Download it below to send it in.`);
    b.disabled = true; b.textContent = "flagged";
  });

  let everyone = null;  // names.json: [shown name, page, games, names]
  $("smurf-open").onclick = () => {
    $("smurf-form").hidden = false; $("smurf-name").focus();
    if (!everyone) fetch("../names.json").then(r => r.json()).then(p => { everyone = p; });
  };
  $("smurf-name").oninput = () => {
    const q = $("smurf-name").value.trim().toLowerCase(); if (!everyone || q.length < 2) return;
    const hits = [];
    for (const p of everyone) { for (const n of p[3]) if (!own.has(n) && n.toLowerCase().includes(q)) hits.push(n); if (hits.length >= 30) break; }
    $("smurf-names").replaceChildren(...hits.map(n => Object.assign(document.createElement("option"), {value: n})));
  };
  $("smurf-save").onclick = () => {
    const other = $("smurf-name").value;
    if (own.has(other)) { $("report-status").textContent = "That's one of this player's own names."; return; }
    if (!everyone || !everyone.some(p => p[3].includes(other))) {
      $("report-status").textContent = "Pick their name from the list, exactly as it appears in these stats."; return;
    }
    save({people: [[main, other]], smurf: true}, `Saved: "${main}" is a smurf of "${other}". Download it below to send it in.`);
    $("smurf-name").value = ""; $("smurf-form").hidden = true;
  };
  $("report-download").onclick = () => {
    const by = ($("report-by").value.trim() || "someone").replace(/[^A-Za-z0-9_-]+/g, "_"), answers = mine();
    const blob = new Blob(answers.map(a => JSON.stringify(a) + "\n"), {type: "application/x-ndjson"});
    const a = Object.assign(document.createElement("a"), {href: URL.createObjectURL(blob), download: `t1-answers-${by}-${new Date().toISOString().slice(0, 10)}.jsonl`});
    document.body.append(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
    localStorage.setItem(SENT, String(answers.length)); refresh();
  };
  refresh();
})();
