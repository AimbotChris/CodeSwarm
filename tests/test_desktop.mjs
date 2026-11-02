import assert from 'node:assert/strict';
import { textKeysyms } from '../product/desktop/keys.mjs';
assert.deepEqual(textKeysyms('A z!@#$é'), [65,32,122,33,64,35,36,233]);
assert.deepEqual(textKeysyms('中🙂'), [0x01004e2d,0x0101f642]);
assert.equal(textKeysyms('x'.repeat(1024)).length,1024);
for (const value of ['', 'x'.repeat(4097), 'a\nb', 'a\tb', '\x1b', '\ud800']) {
  assert.throws(() => textKeysyms(value));
}
console.log('Desktop paste keys: passed');
