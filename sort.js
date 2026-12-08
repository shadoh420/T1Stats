// The "Rank by" switch on rating lists: TrueSkill (the default) or Glicko-2, remembered between pages.
(function () {
  var pick = function (r) { document.documentElement.dataset.rating = r; try { localStorage.rating = r; } catch (e) {} };
  try { if (localStorage.rating) pick(localStorage.rating); } catch (e) {}
  document.querySelectorAll("button[data-pick]").forEach(function (b) {
    b.addEventListener("click", function () { pick(b.dataset.pick); });
  });
})();

// Click a table heading to sort by that column; click again to reverse. Numbers sort as numbers (highest first),
// text and months ("2000-07") alphabetically. A team total row stays at the bottom.
document.querySelectorAll("table.data").forEach(function (table) {
  var body = table.tBodies[0], head = table.rows[0];
  if (!body || !head || head.cells[0].tagName != "TH") return;
  Array.prototype.forEach.call(head.cells, function (th, col) {
    th.classList.add("sortable");
    th.addEventListener("click", function () {
      var rows = Array.prototype.slice.call(table.rows, 1), totals = rows.filter(function (r) { return r.classList.contains("total"); });
      rows = rows.filter(function (r) { return !r.classList.contains("total"); });
      var key = function (r) {
        var s = r.cells[col] ? r.cells[col].textContent.trim() : "", n = parseFloat(s.replace(/,/g, ""));
        return isNaN(n) || /^\d{4}-\d\d/.test(s) || !/^[-−]?\d/.test(s) ? s.toLowerCase() : n;
      };
      var numeric = rows.length && typeof key(rows[0]) == "number";
      var dir = th.dataset.dir ? (th.dataset.dir == "asc" ? "desc" : "asc") : (numeric ? "desc" : "asc");
      Array.prototype.forEach.call(head.cells, function (h) { delete h.dataset.dir; });
      th.dataset.dir = dir;
      rows.sort(function (a, b) {
        var x = key(a), y = key(b);
        var c = typeof x == typeof y ? (x < y ? -1 : x > y ? 1 : 0) : (typeof x == "number" ? -1 : 1);
        return dir == "asc" ? c : -c;
      });
      rows.concat(totals).forEach(function (r) { body.appendChild(r); });
    });
  });
});
