const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {changes, diffRows, renderComparison} = require('../../docs/javascripts/page-versions.js');

function version(source, label = '2026-01-01') { return {source, label}; }

test('diff operations reconstruct both original inputs, including repeats', () => {
  for (const [before, after] of [
    [[], []], [[], ['new']], [['old'], []], [['a', 'b', 'a'], ['b', 'a', 'b']],
    [['a', 'b'], ['c', 'd']], [['same'], ['same']]
  ]) {
    const parts = changes(before, after);
    assert.deepEqual(parts.filter(p => p.kind !== 'insert').flatMap(p => p.values), before);
    assert.deepEqual(parts.filter(p => p.kind !== 'delete').flatMap(p => p.values), after);
  }
});

test('line numbers survive replacements, blank lines and unequal lengths', () => {
  const rows = diffRows('same\nold\n\ntail\n', 'same\nnew\nextra\n\ntail\n');
  assert.deepEqual(rows.filter(r => r.before).map(r => r.before.number), [1, 2, 3, 4]);
  assert.deepEqual(rows.filter(r => r.after).map(r => r.after.number), [1, 2, 3, 4, 5]);
  assert.equal(rows.filter(r => r.changed).length, 2);
});

test('renderer produces both modes and escapes source, labels and paths', () => {
  const html = renderComparison(version('same\nold <script>\n', '<img>'), version('same\nnew <script>\n'), '<svg>');
  assert.match(html, /diff diff-split/);
  assert.match(html, /diff diff-unified/);
  assert.match(html, /data-diff-panel="unified" hidden/);
  assert.match(html, /diff_sub/);
  assert.match(html, /diff_add/);
  assert.match(html, /diff-word/);
  assert.match(html, /&lt;script&gt;/);
  assert.match(html, /&lt;img&gt;/);
  assert.match(html, /&lt;svg&gt;/);
  assert.doesNotMatch(html, /<script>|<img>|<svg>/);
});

test('identical versions show no changes, including empty files', () => {
  for (const text of ['', 'same\n', '\n']) {
    assert.match(renderComparison(version(text), version(text), 'process.md'), /no source changes/);
  }
});

test('insertion/deletion hunks and context ranges are accurate', () => {
  assert.match(renderComparison(version(''), version('added\n'), 'p.md'), /@@ −0,0 \+1,1 @@/);
  assert.match(renderComparison(version('removed\n'), version(''), 'p.md'), /@@ −1,1 \+0,0 @@/);
  const base = Array.from({length: 30}, (_, i) => 'line ' + i);
  const next = base.slice();
  next[15] = 'changed';
  const html = renderComparison(version(base.join('\n')), version(next.join('\n')), 'p.md');
  assert.match(html, /@@ −13,7 \+13,7 @@/);
  assert.doesNotMatch(html, />line 0</);
});

test('long lines stay intact and unicode survives inline highlighting', () => {
  const long = 'a'.repeat(300);
  const html = renderComparison(version(long + '🧠'), version(long + '🧠!'), 'p.md');
  assert.ok(html.includes(long));
  assert.ok(html.includes('🧠'));
  assert.match(html, /diff-word">!<\/span>/);
});

test('reading navigation, comparison controls and mode toggles work after navigation', () => {
  const handlers = {};
  let destination;
  vm.runInNewContext(fs.readFileSync('docs/javascripts/page-versions.js', 'utf8'), {
    document: {readyState: 'loading', addEventListener(name, callback) {handlers[name] = callback;}},
    window: {location: {assign(value) {destination = value;}}}
  });
  handlers.change({target: {value: 'archive.html', matches: query => query === 'select[data-read-version]'}});
  assert.equal(destination, 'archive.html');
  let focused;
  const reader = {hidden: false, querySelector: () => ({focus() {focused = 'read';}})};
  const comparer = {hidden: true, querySelector: () => ({focus() {focused = 'compare';}})};
  for (const comparing of [true, false]) {
    const button = {
      hasAttribute: () => comparing,
      closest: () => ({querySelector: query => query === '[data-version-reading]' ? reader : comparer})
    };
    handlers.click({target: {closest: () => button}});
    assert.equal(reader.hidden, comparing);
    assert.equal(comparer.hidden, !comparing);
    assert.equal(focused, comparing ? 'compare' : 'read');
  }
  const panels = ['split', 'unified'].map(mode => ({dataset: {diffPanel: mode}}));
  for (const mode of ['unified', 'split']) {
    handlers.change({target: {
      value: mode, matches: query => query === 'select[data-diff-view]',
      closest: () => ({querySelectorAll: () => panels})
    }});
    assert.equal(panels.find(p => !p.hidden).dataset.diffPanel, mode);
    assert.equal(panels.filter(p => !p.hidden).length, 1);
  }
});

test('manifest loading renders selected revisions, and reports unavailable data', async () => {
  for (const scenario of ['success', 'default', 'missing-version', 'fetch-failure']) {
    const output = {
      dataset: {manifest: 'process-versions.json'},
      setAttribute(name, value) {this[name] = value;}
    };
    const base = {};
    const comparison = {value: '2026-01-01'};
    const summary = {};
    output.closest = () => ({querySelector: query => {
      if (query === 'select[name="base"]') return base;
      if (query === 'select[name="compare"]') return comparison;
      return summary;
    }});
    let initialize;
    const versions = [
      {id: 'current', label: 'Current', display_ref: '1234abcd', source: 'new\n', commit: 'a'.repeat(40), commit_url: '/commit/a', source_url: '/blob/a/docs/process.md', url: 'process.html'},
      {id: '2026-01-02', unchanged: true},
      {id: '2026-01-01', tag: '2026-01-01', label: '2026-01-01', display_ref: '2026-01-01', source: 'old\n', commit: 'b'.repeat(40), commit_url: '/commit/b', source_url: '/blob/b/docs/process.md', url: 'archive.html'}
    ];
    const search = {success: '?base=2026-01-01&compare=current', 'missing-version': '?base=missing'};
    vm.runInNewContext(fs.readFileSync('docs/javascripts/page-versions.js', 'utf8'), {
      document: {addEventListener() {}, querySelectorAll: () => [output]},
      document$: {subscribe(callback) {initialize = callback;}},
      window: {location: {search: search[scenario] || ''}},
      URLSearchParams,
      fetch: async () => ({ok: scenario !== 'fetch-failure', json: async () => ({path: 'process.md', versions})})
    });
    initialize();
    await new Promise(resolve => setImmediate(resolve));
    if (scenario === 'success') {
      assert.equal(base.value, '2026-01-01');
      assert.equal(comparison.value, 'current');
      assert.match(output.innerHTML, /diff diff-split/);
      assert.doesNotMatch(output.innerHTML, /Read baseline|Read comparison/);
      assert.match(output.innerHTML, /href="\/blob\/b\/docs\/process.md">2026-01-01<\/a>/);
      assert.match(output.innerHTML, /href="\/commit\/b">Commit bbbbbbbb<\/a>/);
      assert.match(output.innerHTML, /href="\/commit\/a">Commit aaaaaaaa<\/a>/);
      assert.ok(output.innerHTML.indexOf('aria-label="Compared revisions"') < output.innerHTML.indexOf('class="page-diff"'));
      assert.match(summary.innerHTML, /2026-01-01/);
      assert.match(summary.innerHTML, /1234abcd/);
    } else if (scenario === 'default') {
      assert.equal(base.value, 'current');
      assert.equal(comparison.value, '2026-01-01');
      assert.match(output.innerHTML, /diff diff-split/);
      assert.match(summary.innerHTML, /2026-01-01/);
    } else {
      assert.equal(output.role, 'alert');
      assert.match(output.textContent, scenario === 'missing-version' ? /unavailable/ : /Could not load/);
      assert.equal(output.innerHTML, undefined);
    }
  }
});
