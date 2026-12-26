'use strict';
// Drive the shipped Studio script with a synthetic Apple Silicon host.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function element() {
  return {
    value: '', textContent: '', dataset: {}, validity: { valid: true }, children: [],
    addEventListener(event, callback) { this[event] = callback; },
    append(...nodes) { this.children.push(...nodes); },
    replaceChildren() { this.children = []; },
    focus() {},
  };
}
const html = fs.readFileSync('builder/ui/index.html', 'utf8');
const ids = Object.fromEntries([...html.matchAll(/\bid="([^"]+)"/g)].map(m => [m[1], element()]));
const document = {
  getElementById: id => ids[id], createElement: element,
  querySelectorAll: () => [], querySelector: () => null,
};
const requests = [];
const host = { system: 'Darwin', machine: 'arm64', ram_gib: 64, can_mac_build: true };
const fetch = async (url, options) => {
  if (options.body) requests.push(JSON.parse(options.body));
  const data = {
    '/api/inspect': { host, tools: {}, csrf_token: 'synthetic' },
    '/api/build-bundle': { recipe_path: '/fixture/recipe.json', output_dir: '/fixture' },
    '/api/job/build-clean': { job_id: 'test', output_dir: '/fixture/clean' },
    '/api/job/test': { status: 'done' },
  };
  assert.ok(data[url]);
  return { ok: true, json: async () => data[url] };
};
let poll;
const studio = vm.createContext({
  document, fetch, window: { scrollTo() {} },
  setInterval(callback) { poll = callback; }, clearInterval() {},
});
vm.runInContext(fs.readFileSync('builder/ui/app.js', 'utf8'), studio);
function choose(value) {
  ids['target-arch'].value = value;
  ids['target-arch'].input();
}
(async () => {
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ids['target-arch'].value, '');
  assert.equal(ids['assemble-btn'].disabled, true);
  choose('arm64');
  assert.match(ids['target-note'].textContent, /ARM64/);
  assert.equal(ids['destination-next'].disabled, true);
  await ids['assemble-btn'].onclick();
  assert.equal(requests.length, 0);
  choose('amd64');
  ids['target-ram'].value = '8';
  ids['target-ram'].valueAsNumber = 8;
  ids['target-ram'].input();
  studio.goStep(4);
  assert.match(ids['destination-label'].textContent, /amd64 · 8 GiB/);
  await ids['assemble-btn'].onclick();
  assert.equal(ids['btn-build-clean'].disabled, false);
  assert.equal(ids['copy-flash-cmd'].disabled, true);
  await ids['btn-build-clean'].onclick();
  assert.deepEqual(requests[0].destination, { architecture: 'amd64', ram_gib: 8 });
  assert.deepEqual(requests[1].destination, requests[0].destination);
  await poll();
  assert.match(ids['flash-cmd-preview'].textContent, /code-swarm-amd64\.iso/);
  choose('arm64');
  assert.equal(ids['copy-flash-cmd'].disabled, true);
  assert.equal(ids['btn-build-clean'].disabled, true);
  assert.equal(ids['btn-personalize'].disabled, true);
  assert.doesNotMatch(ids['flash-cmd-preview'].textContent, /\.iso/);
  choose('amd64');
  assert.equal(ids['btn-build-clean'].disabled, true);
  console.log('PASS Studio destination selection, architecture guards and stale image invalidation');
})().catch(error => { console.error(error); process.exitCode = 1; });
