const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const script = fs.readFileSync('templates/progress.html', 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];

function fixture() {
  const elements = new Map();
  const node = () => ({
    style: {}, children: [], attributes: {}, textWrites: 0,
    setAttribute(name, value) { this.attributes[name] = String(value); },
    set innerText(value) { this.text = value; this.textWrites += 1; },
    get innerText() { return this.text; },
    appendChild(child) { this.children.push(child); },
    set textContent(value) { if (value === '') this.children = []; },
    removeAttribute(name) { delete this[name]; },
  });
  const requests = [];
  const intervals = new Map();
  const timeouts = new Map();
  let nextId = 1;
  let load;
  vm.runInNewContext(script, {
    document: {
      createElement: node,
      getElementById(id) {
        if (!elements.has(id)) elements.set(id, node());
        return elements.get(id);
      },
    },
    fetch(url, {signal} = {}) {
      assert.equal(url, '/progress');
      return new Promise((resolve, reject) => {
        signal?.addEventListener('abort', () => reject(signal.reason), {once: true});
        requests.push(resolve);
      });
    },
    AbortController,
    setInterval(fn, ms) { intervals.set(nextId, {fn, ms}); return nextId++; },
    clearInterval(id) { intervals.delete(id); },
    setTimeout(fn, ms) { timeouts.set(nextId, {fn, ms}); return nextId++; },
    clearTimeout(id) { timeouts.delete(id); },
    window: {addEventListener(type, fn) { if (type === 'load') load = fn; }},
    console: {error() {}},
  });
  return {
    elements, requests, runLoad: () => load?.(),
    tick(ms) {
      for (const {fn, ms: delay} of [...intervals.values()]) {
        if (delay === ms) fn();
      }
      for (const [id, {fn, ms: delay}] of [...timeouts]) {
        if (delay === ms && timeouts.delete(id)) fn();
      }
    },
    async respond(index, data, ok = true) {
      requests[index]({ok, status: ok ? 200 : 503, json: async () => data});
      await flush();
    },
  };
}

function flush() {
  return new Promise(resolve => setImmediate(resolve));
}

async function serializedPolling() {
  const f = fixture();
  f.runLoad();
  f.tick(300);
  f.tick(300);
  assert.equal(f.requests.length, 1, 'a slow poll must not overlap another');
  await f.respond(0, {percent: 34, status: 'Downloading', done: false});
  assert.equal(f.elements.get('percent').innerText, '34%');
  f.tick(300);
  assert.equal(f.requests.length, 2);
  await f.respond(1, {percent: 100, status: 'Completed!', done: true});
  f.tick(300);
  assert.equal(f.requests.length, 2, 'terminal response ends polling');
  assert.equal(f.elements.get('percent').innerText, '100%');
}

async function recoversAfterTimeout() {
  const f = fixture();
  f.runLoad();
  f.tick(5000);
  await flush();
  f.tick(300);
  assert.equal(f.requests.length, 2, 'a timed-out poll must allow a retry');
  await f.respond(1, {percent: 100, status: 'Completed!', done: true});
  await f.respond(0, {percent: 18, status: 'Downloading', done: false});
  assert.equal(f.elements.get('percent').innerText, '100%');
}

async function ignoresUnsuccessfulSnapshot() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {percent: 100, status: 'Gateway unavailable', done: true}, false);
  f.tick(300);
  assert.equal(f.requests.length, 2, 'unsuccessful status must not end polling');
  await f.respond(1, {percent: 35, status: 'Downloading', done: false});
  assert.equal(f.elements.get('percent').innerText, '35%');
}

async function unavailableOutputNeverAppears() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {percent: 100, done: false, filenames: ['pending.mp4']});
  assert.equal(f.elements.get('dl').style.display, 'none');
  assert.deepEqual(f.elements.get('fileList').children, []);
  f.tick(300);
  await f.respond(1, {percent: 100, done: true, error: 'Could not complete', filenames: ['pending.mp4']});
  assert.equal(f.elements.get('dl').style.display, 'none');
  assert.deepEqual(f.elements.get('fileList').children, []);
  assert.equal(f.elements.get('fname').innerText, 'No files available.');
}

async function singleOutputHasOneLink() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {percent: 100, done: true, filenames: ['Sample clip.mp4']});
  assert.equal(f.elements.get('dl').style.display, 'block');
  assert.equal(f.elements.get('dl').href, '/download/Sample%20clip.mp4');
  assert.deepEqual(f.elements.get('fileList').children, []);
  assert.equal(f.elements.get('fname').innerText, 'Sample clip.mp4');
}

async function multipleOutputsHaveDistinctLinks() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {percent: 100, done: true, filenames: ['first.mp4', 'next clip.mp4']});
  assert.equal(f.elements.get('dl').style.display, 'none');
  assert.equal(f.elements.get('dl').href, undefined);
  assert.deepEqual(f.elements.get('fileList').children.map(link => link.href), [
    '/download/first.mp4', '/download/next%20clip.mp4',
  ]);
}

async function audioDoesNotDisplayVideoResolution() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {mode: 'audio', quality_requested: '2160', quality_used: 'Best Available'});
  assert.equal(f.elements.get('req').innerText, 'Audio only');
  assert.equal(f.elements.get('used').innerText, 'Best available audio');
}

async function videoQualityDistinguishesMaximumAndAutomatic() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {mode: 'video', quality_requested: '1080', quality_used: '720'});
  assert.equal(f.elements.get('req').innerText, '1080p');
  assert.equal(f.elements.get('used').innerText, 'Up to 720p');
  f.tick(300);
  await f.respond(1, {mode: 'video', quality_requested: '1080', quality_used: 'best'});
  assert.equal(f.elements.get('used').innerText, 'Automatic');
}

async function progressSemanticsDoNotAnnounceEveryPoll() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {percent: 12, status: 'Downloading 12%', done: false});
  const summary = f.elements.get('statusVal');
  const progress = f.elements.get('progress-meter');
  assert.ok(progress, 'named progress bar updated');
  assert.equal(progress.attributes['aria-valuenow'], '12');
  assert.equal(summary.innerText, 'Processing');
  assert.equal(summary.textWrites, 1);
  f.tick(300);
  await f.respond(1, {percent: 41, status: 'Downloading 41%', done: false});
  assert.equal(progress.attributes['aria-valuenow'], '41');
  assert.equal(summary.textWrites, 1, 'unchanged summary is not rewritten');
  f.tick(300);
  await f.respond(2, {percent: 100, done: true});
  assert.equal(progress.attributes['aria-valuenow'], '100');
  assert.equal(summary.innerText, 'Download complete');
  assert.equal(summary.textWrites, 2);
}

async function failureSummaryChangesOnceAndPreservesErrorDetail() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {percent: 25, done: true, error: 'Could not create a file.'});
  assert.equal(f.elements.get('statusVal').innerText, 'Download failed');
  assert.equal(f.elements.get('statusVal').textWrites, 1);
  assert.equal(f.elements.get('err').innerText, 'Could not create a file.');
}

async function repeatedFailuresBackOffAndRecover() {
  const f = fixture();
  f.runLoad();
  await f.respond(0, {percent: 42, done: false});
  f.tick(300);
  await f.respond(1, {}, false);
  f.tick(300);
  await f.respond(2, {}, false);
  const summary = f.elements.get('statusVal');
  assert.equal(summary.innerText, 'Reconnecting…');
  assert.equal(f.elements.get('percent').innerText, '42%');
  f.tick(300);
  assert.equal(f.requests.length, 3, 'repeated failures delay the next request');
  f.tick(600);
  await f.respond(3, {percent: 58, done: false});
  assert.equal(summary.innerText, 'Processing');
  assert.equal(f.elements.get('percent').innerText, '58%');
  f.tick(300);
  assert.equal(f.requests.length, 5, 'successful snapshot restores normal polling');
  await f.respond(4, {percent: 100, done: true});
  assert.equal(summary.innerText, 'Download complete');
}

async function repeatedFailuresCapDelayAndDoNotRewriteSummary() {
  const f = fixture();
  f.runLoad();
  for (const [index, delay] of [300, 600, 1200, 2400, 4800, 4800, 4800].entries()) {
    await f.respond(index, {}, false);
    assert.equal(f.requests.length, index + 1);
    f.tick(delay);
    assert.equal(f.requests.length, index + 2, 'retry delay should be capped at 4800 ms');
  }
  const summary = f.elements.get('statusVal');
  assert.equal(summary.innerText, 'Reconnecting…');
  assert.equal(summary.textWrites, 1);
}

const scenarios = {
  serializedPolling, recoversAfterTimeout, ignoresUnsuccessfulSnapshot,
  unavailableOutputNeverAppears, singleOutputHasOneLink, multipleOutputsHaveDistinctLinks,
  audioDoesNotDisplayVideoResolution, videoQualityDistinguishesMaximumAndAutomatic,
  progressSemanticsDoNotAnnounceEveryPoll, failureSummaryChangesOnceAndPreservesErrorDetail,
  repeatedFailuresBackOffAndRecover, repeatedFailuresCapDelayAndDoNotRewriteSummary,
};
scenarios[process.argv[2]]().catch(error => { console.error(error); process.exitCode = 1; });
