(function () {
  "use strict";

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, function (character) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[character];
    });
  }

  // Longest common subsequence for the two selected documents, not all releases.
  function changes(before, after) {
    var lengths = Array.from({length: before.length + 1}, function () {
      return new Uint32Array(after.length + 1);
    });
    for (var a = before.length - 1; a >= 0; a--) {
      for (var b = after.length - 1; b >= 0; b--) {
        lengths[a][b] = before[a] === after[b] ? lengths[a + 1][b + 1] + 1 :
          Math.max(lengths[a + 1][b], lengths[a][b + 1]);
      }
    }
    var result = [];
    a = 0;
    b = 0;
    while (a < before.length || b < after.length) {
      var kind;
      var value;
      if (a < before.length && b < after.length && before[a] === after[b]) {
        kind = "equal";
        value = before[a++];
        b++;
      } else if (b === after.length || (a < before.length && lengths[a + 1][b] >= lengths[a][b + 1])) {
        kind = "delete";
        value = before[a++];
      } else {
        kind = "insert";
        value = after[b++];
      }
      var previous = result[result.length - 1];
      if (!previous || previous.kind !== kind) {
        previous = {kind: kind, values: []};
        result.push(previous);
      }
      previous.values.push(value);
    }
    return result;
  }

  function lines(text) {
    if (!text) return [];
    var result = text.replace(/\r\n/g, "\n").split("\n");
    if (result[result.length - 1] === "") result.pop();
    return result;
  }

  function inlineChanges(before, after) {
    var left = "";
    var right = "";
    changes(Array.from(before), Array.from(after)).forEach(function (part) {
      var text = escapeHtml(part.values.join(""));
      if (part.kind !== "equal") text = '<span class="diff-word">' + text + "</span>";
      if (part.kind !== "insert") left += text;
      if (part.kind !== "delete") right += text;
    });
    return [left, right];
  }

  function diffRows(before, after) {
    var parts = changes(lines(before), lines(after));
    var rows = [];
    var oldNumber = 1;
    var newNumber = 1;
    for (var index = 0; index < parts.length;) {
      var part = parts[index];
      if (part.kind === "equal") {
        part.values.forEach(function (text) {
          rows.push({before: {number: oldNumber++, text: escapeHtml(text)},
            after: {number: newNumber++, text: escapeHtml(text)}, changed: false});
        });
        index++;
        continue;
      }
      var removed = [];
      var added = [];
      while (index < parts.length && parts[index].kind !== "equal") {
        part = parts[index++];
        if (part.kind === "delete") removed.push.apply(removed, part.values);
        else added.push.apply(added, part.values);
      }
      for (var offset = 0; offset < Math.max(removed.length, added.length); offset++) {
        var oldText = removed[offset];
        var newText = added[offset];
        var highlighted = oldText !== undefined && newText !== undefined ?
          inlineChanges(oldText, newText) : [escapeHtml(oldText || ""), escapeHtml(newText || "")];
        rows.push({
          before: oldText === undefined ? null : {number: oldNumber++, text: highlighted[0]},
          after: newText === undefined ? null : {number: newNumber++, text: highlighted[1]},
          changed: true
        });
      }
    }
    return rows;
  }

  function splitCell(line, kind) {
    if (!line) kind = "diff-empty";
    var marker = kind === "diff_sub" ? "−" : kind === "diff_add" ? "+" : "";
    return '<td class="diff-line-number ' + kind + '">' + (line ? line.number : "") + '</td>' +
      '<td class="diff-marker ' + kind + '">' + marker + '</td>' +
      '<td class="diff-code ' + kind + '">' + (line ? line.text : "") + '</td>';
  }

  function unifiedRow(row, kind) {
    var line = kind === "diff_sub" ? row.before : row.after;
    var marker = kind === "diff_sub" ? "−" : kind === "diff_add" ? "+" : "";
    return '<tr class="' + kind + '"><td class="diff-line-number">' +
      (kind !== "diff_add" && row.before ? row.before.number : "") + '</td>' +
      '<td class="diff-line-number">' + (kind !== "diff_sub" && row.after ? row.after.number : "") + '</td>' +
      '<td class="diff-marker">' + marker + '</td><td class="diff-code">' + line.text + '</td></tr>';
  }

  function renderComparison(before, after, path) {
    var rows = diffRows(before.source, after.source);
    if (!rows.some(function (row) { return row.changed; })) {
      return '<p class="page-diff-empty">These versions have no source changes.</p>';
    }
    var visible = new Set();
    rows.forEach(function (row, index) {
      if (!row.changed) return;
      for (var i = Math.max(0, index - 3); i <= Math.min(rows.length - 1, index + 3); i++) visible.add(i);
    });
    var split = "";
    var unified = "";
    var oldCount = 0;
    var newCount = 0;
    for (var start = 0; start < rows.length;) {
      if (!visible.has(start)) {
        if (rows[start].before) oldCount++;
        if (rows[start].after) newCount++;
        start++;
        continue;
      }
      var end = start;
      var oldStart = oldCount;
      var newStart = newCount;
      while (end < rows.length && visible.has(end)) {
        if (rows[end].before) oldCount++;
        if (rows[end].after) newCount++;
        end++;
      }
      var oldLength = oldCount - oldStart;
      var newLength = newCount - newStart;
      var hunk = "@@ −" + (oldStart + (oldLength ? 1 : 0)) + "," + oldLength +
        " +" + (newStart + (newLength ? 1 : 0)) + "," + newLength + " @@";
      split += '<tr class="diff-hunk"><td colspan="6">' + hunk + '</td></tr>';
      unified += '<tr class="diff-hunk"><td colspan="4">' + hunk + '</td></tr>';
      var removed = "";
      var added = "";
      for (var n = start; n < end; n++) {
        var row = rows[n];
        split += "<tr>" + splitCell(row.before, row.changed ? "diff_sub" : "") +
          splitCell(row.after, row.changed ? "diff_add" : "") + "</tr>";
        if (row.changed) {
          if (row.before) removed += unifiedRow(row, "diff_sub");
          if (row.after) added += unifiedRow(row, "diff_add");
        } else {
          unified += removed + added + unifiedRow(row, "");
          removed = "";
          added = "";
        }
      }
      unified += removed + added;
      start = end;
    }
    var number = '<col class="diff-number-col">';
    var marker = '<col class="diff-marker-col">';
    return '<section class="page-diff" data-page-diff><div class="page-diff-toolbar"><strong>' + escapeHtml(path) +
      '</strong><label>View <select data-diff-view><option value="split">Split</option>' +
      '<option value="unified">Unified</option></select></label></div>' +
      '<div class="page-version-diff" data-diff-panel="split" tabindex="0" role="region" aria-label="Split diff">' +
      '<table class="diff diff-split"><colgroup>' + number + marker + '<col>' + number + marker + '<col></colgroup>' +
      '<thead><tr><th colspan="3">' + escapeHtml(before.label) + '</th><th colspan="3">' + escapeHtml(after.label) +
      '</th></tr></thead><tbody>' + split + '</tbody></table></div>' +
      '<div class="page-version-diff" data-diff-panel="unified" hidden tabindex="0" role="region" aria-label="Unified diff">' +
      '<table class="diff diff-unified"><colgroup>' + number + number + marker + '<col></colgroup><thead><tr><th colspan="4">' +
      escapeHtml(before.label) + ' → ' + escapeHtml(after.label) + '</th></tr></thead><tbody>' + unified +
      '</tbody></table></div></section>';
  }

  function versionLinks(entry, name) {
    return '<span class="page-comparison-revision">' + name + ': ' +
      '<a href="' + escapeHtml(entry.source_url) + '">' + escapeHtml(entry.tag || "Current") + '</a> · ' +
      '<a href="' + escapeHtml(entry.commit_url) + '">Commit ' + escapeHtml(entry.commit.slice(0, 8)) + '</a></span>';
  }

  async function loadComparison(output) {
    try {
      var response = await fetch(output.dataset.manifest, {cache: "no-store"});
      if (!response.ok) throw new Error("Could not load versions. Reload to try again.");
      var manifest = await response.json();
      var params = new URLSearchParams(window.location.search);
      var beforeId = params.get("base") || "current";
      var afterId = params.get("compare") || manifest.versions[Math.min(1, manifest.versions.length - 1)].id;
      var before = manifest.versions.find(function (entry) { return entry.id === beforeId; });
      var after = manifest.versions.find(function (entry) { return entry.id === afterId; });
      if (!before || !after) throw new Error("The selected version is unavailable. Choose another version above.");
      var article = output.closest("article");
      article.querySelector('select[name="base"]').value = before.id;
      article.querySelector('select[name="compare"]').value = after.id;
      var summary = article.querySelector(".page-versions > summary");
      summary.innerHTML = '<span>Version · </span><span class="page-version-ref">' + escapeHtml(before.display_ref) +
        '</span><span aria-hidden="true">→</span><span class="page-version-ref">' + escapeHtml(after.display_ref) + '</span>';
      output.innerHTML = '<nav class="page-comparison-revisions" aria-label="Compared revisions">' +
        versionLinks(before, "Baseline") + versionLinks(after, "Comparison") + '</nav>' +
        renderComparison(before, after, manifest.path);
    } catch (error) {
      output.setAttribute("role", "alert");
      output.textContent = error.message;
    }
  }

  function initialize() {
    document.querySelectorAll("[data-comparison-output]").forEach(function (output) {
      if (output.dataset.loaded) return;
      output.dataset.loaded = "true";
      loadComparison(output);
    });
  }

  if (typeof document !== "undefined") {
    // Delegation and document$ also support Material's instant navigation.
    document.addEventListener("change", function (event) {
      if (event.target.matches("select[data-read-version]")) window.location.assign(event.target.value);
      if (event.target.matches("select[data-diff-view]")) {
        event.target.closest("[data-page-diff]").querySelectorAll("[data-diff-panel]").forEach(function (panel) {
          panel.hidden = panel.dataset.diffPanel !== event.target.value;
        });
      }
    });
    document.addEventListener("click", function (event) {
      var button = event.target.closest("[data-open-comparison], [data-cancel-comparison]");
      if (!button) return;
      var nav = button.closest('nav[aria-label="Page versions"]');
      var comparing = button.hasAttribute("data-open-comparison");
      nav.querySelector("[data-version-reading]").hidden = comparing;
      nav.querySelector("[data-page-compare]").hidden = !comparing;
      nav.querySelector(comparing ? "[data-page-compare]" : "[data-version-reading]")
        .querySelector("select").focus();
    });
    if (typeof document$ !== "undefined") document$.subscribe(initialize);
    else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initialize);
    else initialize();
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = {changes: changes, diffRows: diffRows, renderComparison: renderComparison};
  }
})();
