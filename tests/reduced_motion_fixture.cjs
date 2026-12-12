const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

for (const page of ['index', 'progress']) {
  const script = fs.readFileSync('templates/' + page + '.html', 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
  for (const reduced of [true, false]) {
    let stars = 0;
    vm.runInNewContext(script, {
      document: {
        createElement() { return {style: {}}; },
        getElementById(id) {
          if (id === 'starContainer') return {appendChild() { stars += 1; }};
          return {value: 'video', addEventListener() {}, hasAttribute() { return false; }};
        },
      },
      window: {
        addEventListener() {},
        matchMedia(query) {
          assert.equal(query, '(prefers-reduced-motion: reduce)');
          return {matches: reduced};
        },
      },
    });
    assert.equal(stars, reduced ? 0 : 50, page + ' reduced motion=' + reduced);
  }
}
