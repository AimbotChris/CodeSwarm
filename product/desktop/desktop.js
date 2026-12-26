import RFB from '/core/rfb.js';
import { textKeysyms } from './keys.mjs';
const element = id => document.getElementById(id);
let rfb;
let connected = false;
let busy = false;
let connectGeneration = 0;
function controls() {
  element('type').disabled = element('clipboard').disabled = !connected || busy;
}
async function connect() {
  const generation = ++connectGeneration;
  if (rfb) {
    const previous = rfb;
    rfb = null;
    previous.disconnect();
  }
  connected = false; controls();
  element('status').textContent = 'Connecting to your desktop…';
  try {
    const response = await fetch('/desktop-credentials', { cache: 'no-store', credentials: 'same-origin' });
    if (generation !== connectGeneration) return;
    if (!response.ok) throw new Error('Authentication failed');
    const credentials = await response.json();
    if (generation !== connectGeneration) return;
    const client = new RFB(element('screen'), `${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/websockify`, { credentials });
    rfb = client; client.scaleViewport = true;
    client.addEventListener('connect', () => {
      if (rfb !== client) return;
      connected = true; controls(); element('status').textContent = 'Connected · private desktop';
    });
    client.addEventListener('disconnect', () => {
      if (rfb !== client) return;
      connected = false; controls(); element('text').value = '';
      element('status').textContent = 'Disconnected. Check that the worker is on Tailscale, then reconnect.';
    });
    client.addEventListener('securityfailure', () => {
      if (rfb !== client) return;
      element('status').textContent = 'Desktop authentication failed. Review private desktop setup on the worker.';
    });
  } catch {
    if (generation !== connectGeneration) return;
    element('status').textContent = 'Could not connect. Reload to sign in, or check private desktop setup on the worker.';
  }
}
element('toggle').onclick = () => {
  const panel = element('paste-panel'); panel.hidden = !panel.hidden;
  element('toggle').setAttribute('aria-expanded', String(!panel.hidden));
  if (panel.hidden) element('text').value = ''; else element('text').focus();
};
element('clear').onclick = () => { element('text').value = ''; element('paste-status').textContent = 'Text cleared.'; };
element('clipboard').onclick = () => {
  if (!connected || busy) return;
  rfb.clipboardPasteFrom(element('text').value); element('text').value = '';
  element('paste-status').textContent = 'Sent to the desktop clipboard. Paste in the remote application. At the login screen, use Type into field instead.';
};
element('type').onclick = async () => {
  if (!connected || busy) return;
  let keys;
  try { keys = textKeysyms(element('text').value); }
  catch (error) { element('paste-status').textContent = error.message; return; }
  element('text').value = ''; busy = true; controls();
  const client = rfb;
  try {
    for (const key of keys) {
      if (!connected || rfb !== client) throw new Error('Connection changed. Check the field before retrying; some characters may have arrived.');
      client.sendKey(key, null, true); client.sendKey(key, null, false);
      await new Promise(resolve => setTimeout(resolve, 12));
    }
    element('paste-status').textContent = 'Text sent to the focused field. Review it before submitting; character support depends on the remote application.';
  } catch (error) { element('paste-status').textContent = error.message; }
  finally { keys.fill(0); busy = false; controls(); }
};
element('reconnect').onclick = connect;
window.addEventListener('pagehide', () => { element('text').value = ''; if (rfb) rfb.disconnect(); });
connect();
