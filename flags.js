// Player and clan pages: reports, kept in this browser with the review page's answers and downloaded the same way:
// review.py and build.py read the file from answers/.
// Player page: "not this player" splits a name from the player's main name; a smurf report joins the player with the
// other player's name (an answer line, marked "smurf").
// Home page: players ticked in the search, marked as one player (an answer line).
// Clan page: "not in this clan" ({clan, not_member}), "not a clan" ({clan, not_clan}), and a duplicate report: the same
// clan as another tag ({clan, same_as}).
"use strict";
(function () {
  const box = document.getElementById("report"); if (!box) return;
  const STORE = "t1review.answers.v1", SENT = "t1review.downloaded.v1";
  const $ = id => document.getElementById(id);
  const mine = () => JSON.parse(localStorage.getItem(STORE) || "[]");
  const clan = box.dataset.clan, main = box.dataset.main, second = box.dataset.second, own = new Set(JSON.parse(box.dataset.names || "[]"));
  $("report-by").value = localStorage.getItem("reviewBy") || "";

  function refresh() {
    const n = mine().length, unsent = n - +(localStorage.getItem(SENT) || 0);
    $("report-sent").hidden = unsent <= 0;
    $("report-count").textContent = `${unsent} report${unsent === 1 ? "" : "s"} or answer${unsent === 1 ? "" : "s"} not sent yet.`;
  }
  function save(line, done) {
    const by = $("report-by").value.trim();
    if (!by) { $("report-status").textContent = "Type your name first: it's saved with each report."; $("report-by").focus(); return false; }
    localStorage.setItem("reviewBy", by);
    localStorage.setItem(STORE, JSON.stringify([...mine(), {...line, unsure: [], by, note: $("report-note").value.trim(), at: new Date().toISOString()}]));
    $("report-status").textContent = done + " Download it below to send it in."; $("report-note").value = ""; refresh();
    return true;
  }

  // Home page search: tick players found, then mark them as one player (an answer line joining their shown names).
  if ("search" in box.dataset) {
    const picked = window.samePicked = new Set();
    const show = () => {
      $("same-picked").textContent = picked.size ? `Ticked: ${[...picked].join(", ")}` : "";
      $("same-save").disabled = picked.size < 2; $("same-clear").hidden = !picked.size;
    };
    $("hits").addEventListener("change", e => {
      if (e.target.matches("input.same")) { e.target.checked ? picked.add(e.target.value) : picked.delete(e.target.value); show(); }
    });
    const clear = () => { picked.clear(); document.querySelectorAll("input.same").forEach(c => c.checked = false); show(); };
    $("same-clear").onclick = clear;
    $("same-save").onclick = () => { if (save({people: [[...picked]]}, `Saved: ${[...picked].join(", ")} are one player.`)) clear(); };
    show();
  }

  document.querySelectorAll("button.flag").forEach(b => b.onclick = () => {
    const name = b.dataset.name, other = name === main ? second : main;
    const ok = clan ? save({clan, not_member: name}, `Saved: "${name}" isn't in ${box.dataset.label}.`)
                    : save({people: [[name], [other]]}, `Saved: "${name}" isn't the same player as "${other}".`);
    if (ok) { b.disabled = true; b.textContent = "flagged"; }
  });
  if ($("not-clan")) $("not-clan").onclick = () => save({clan, not_clan: true}, `Saved: ${box.dataset.label} isn't a clan.`);

  // The other player (names.json: [shown name, page, games, names]) or clan (clans.json: [tag, shown name, games]).
  let everyone = null;
  const choices = p => clan ? (p[0] === clan ? [] : [p[1]]) : p[3].filter(n => !own.has(n));
  if ($("smurf-open")) $("smurf-open").onclick = () => {
    $("smurf-form").hidden = false; $("smurf-name").focus();
    if (!everyone) fetch(clan ? "../clans.json" : "../names.json").then(r => r.json()).then(p => { everyone = p; });
  };
  if ($("smurf-name")) $("smurf-name").oninput = () => {
    const q = $("smurf-name").value.trim().toLowerCase(); if (!everyone || q.length < (clan ? 1 : 2)) return;
    const hits = [];
    for (const p of everyone) { for (const n of choices(p)) if (n.toLowerCase().includes(q)) hits.push(n); if (hits.length >= 30) break; }
    $("smurf-names").replaceChildren(...hits.map(n => Object.assign(document.createElement("option"), {value: n})));
  };
  if ($("smurf-save")) $("smurf-save").onclick = () => {
    const other = $("smurf-name").value, hit = everyone && everyone.find(p => choices(p).includes(other));
    if (!clan && own.has(other)) { $("report-status").textContent = "That's one of this player's own names."; return; }
    if (!hit) { $("report-status").textContent = `Pick ${clan ? "the clan" : "their name"} from the list, exactly as it appears in these stats.`; return; }
    const ok = clan ? save({clan, same_as: hit[0]}, `Saved: ${box.dataset.label} is the same clan as ${other}.`)
                    : save({people: [[main, other]], smurf: true}, `Saved: "${main}" is a smurf of "${other}".`);
    if (ok) { $("smurf-name").value = ""; $("smurf-form").hidden = true; }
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
