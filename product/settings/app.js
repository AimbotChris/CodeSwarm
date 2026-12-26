'use strict';
const $ = id => document.getElementById(id);
let state = null;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}

function notify(msg, failed = false) {
  const b = $('banner');
  b.classList.toggle('error', failed);
  b.textContent = msg;
  b.hidden = !msg;
}

async function postJson(endpoint, payload) {
  const res = await fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CodeSwarm-CSRF': state?.csrf_token || '' },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
  return data;
}

function render() {
  if (!state) return;
  const id = state.identity || {};
  $('box-title').textContent = id.computer_name || id.hostname || 'This computer';
  const mode = state.agent_mode?.enabled;
  const modeLabel = mode === true ? 'on' : mode === false ? 'off' : 'unknown';
  $('box-subtitle').textContent = `Host: ${id.hostname || 'unknown'} · Timezone: ${id.timezone || 'unknown'} · Agent Mode: ${modeLabel}`;

  // T3 pair hand-back
  const pair = state.t3_pair;
  $('t3-pair-box').hidden = !pair;
  if (pair) {
    $('t3-pair-url').textContent = pair.url;
    $('t3-pair-ttl').textContent = `Expires in ~${pair.expires_in} seconds.`;
  }

  // Doctor checks
  const docList = $('doctor-list');
  docList.replaceChildren();
  for (const c of (state.doctor?.checks || [])) {
    const row = el('div', '', 'item-row');
    row.append(el('span', `${c.name}: ${c.detail}`), el('span', c.status, 'badge ' + c.status));
    docList.append(row);
  }

  // Enrollment summary
  const enrBox = $('enrollment-list');
  enrBox.replaceChildren();
  if (state.enrollment?.items) {
    for (const [k, v] of Object.entries(state.enrollment.items)) {
      const row = el('div', '', 'item-row');
      const cls = ['installed', 'connected', 'installer-applied'].includes(v) ? 'ok' : 'warn';
      row.append(el('span', k), el('span', v, 'badge ' + cls));
      enrBox.append(row);
    }
  } else {
    enrBox.textContent = 'No baked enrollment bundle recorded.';
  }

  // Workflow & tools
  const select = $('startup-select');
  select.replaceChildren();
  const options = [...new Set([...(state.installed_tools || []), 'terminal', 'none'])];
  for (const opt of options) {
    const o = el('option', opt);
    o.value = opt;
    if (opt === state.workflow?.startup) o.selected = true;
    select.append(o);
  }
  const toggles = $('tool-toggles');
  toggles.replaceChildren();
  const disabled = new Set(state.workflow?.disabled_tools || []);
  for (const tool of (state.installed_tools || [])) {
    const lbl = el('label', '', 'check');
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.value = tool;
    cb.checked = !disabled.has(tool);
    lbl.append(cb, document.createTextNode('Enable ' + tool));
    toggles.append(lbl);
  }

  // Credentials presence
  const credList = $('cred-list');
  credList.replaceChildren();
  for (const [provider, present] of Object.entries(state.credentials || {})) {
    const row = el('div', '', 'item-row');
    row.append(el('span', `${provider}: ${present ? 'configured' : 'not set'}`));
    if (present) {
      const btn = el('button', 'Sign out / clear', 'danger');
      btn.onclick = async () => {
        try {
          await postJson('api/credentials/clear', { provider });
          notify(`Cleared local credentials for ${provider}.`);
          await load();
        } catch (e) { notify(e.message, true); }
      };
      row.append(btn);
    }
    credList.append(row);
  }

  // Agent mode & screens
  $('agent-mode-status').textContent = 'Agent Mode is ' + modeLabel + '.';
  $('enable-agent-mode').disabled = mode === true;
  $('disable-agent-mode').disabled = mode === false;

  const screens = $('screens-list');
  screens.replaceChildren();
  if (state.screens?.length) {
    for (const s of state.screens) {
      const row = el('div', '', 'item-row');
      const info = `${s.id} · ${s.display} · ${s.geometry} · ${s.label}` + (s.vnc_port ? ` · VNC 127.0.0.1:${s.vnc_port}` : '');
      const actions = el('div', '', 'actions');
      const watch = el('button', 'Watch (read-only)');
      watch.onclick = async () => {
        try {
          const r = await postJson('api/screens/watch', { id: s.id, takeover: false });
          notify(`Watch bridge active on 127.0.0.1:${r.space.vnc_port} (read-only). Use ${r.space.vnc_password_file} with your local VNC viewer.`);
          await load();
        } catch (e) { notify(e.message, true); }
      };
      const closeBtn = el('button', 'Close', 'danger');
      closeBtn.onclick = async () => {
        try {
          await postJson('api/screens/close', { id: s.id });
          notify(`Closed virtual screen ${s.id}.`);
          await load();
        } catch (e) { notify(e.message, true); }
      };
      actions.append(watch, closeBtn);
      row.append(el('span', info), actions);
      screens.append(row);
    }
  } else {
    screens.textContent = 'No active virtual screens.';
  }

  // Identity & SSH keys
  $('identity-detail').textContent = `Friendly name: ${id.computer_name || '(not set)'} · Hostname: ${id.hostname || 'unknown'} · Timezone: ${id.timezone || 'unknown'}`;
  if ($('computer-name-input') && !$('computer-name-input').value && id.computer_name) {
    $('computer-name-input').value = id.computer_name;
  }
  $('ssh-keys').value = (state.authorized_keys || []).join('\n');

  // History
  const hist = $('history-list');
  hist.replaceChildren();
  if (state.history?.length) {
    for (const ev of [...state.history].reverse()) {
      const row = el('div', '', 'item-row');
      const when = new Date((ev.ts || 0) * 1000).toLocaleString();
      row.append(el('span', `${when} — ${ev.event}`), el('span', ev.overall || ev.action || '', 'badge'));
      hist.append(row);
    }
  } else {
    hist.textContent = 'No history events recorded yet.';
  }
}

async function load() {
  try {
    const res = await fetch('api/state', { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    state = await res.json();
    render();
  } catch (e) {
    notify('Could not load settings: ' + e.message, true);
  }
}

const tabs = [...document.querySelectorAll('.tabs button')];
tabs.forEach((btn, index) => {
  btn.tabIndex = index === 0 ? 0 : -1;
  btn.onclick = () => {
    for (const tab of tabs) {
      tab.setAttribute('aria-selected', String(tab === btn));
      tab.tabIndex = tab === btn ? 0 : -1;
      $('tab-' + tab.dataset.tab).hidden = tab !== btn;
    }
  };
  btn.onkeydown = event => {
    const next = { ArrowRight: (index + 1) % tabs.length, ArrowLeft: (index + tabs.length - 1) % tabs.length,
                   Home: 0, End: tabs.length - 1 }[event.key];
    if (!Number.isInteger(next)) return;
    event.preventDefault();
    tabs[next].click();
    tabs[next].focus();
  };
});

$('refresh').onclick = () => { notify(''); load(); };
$('copy-share').onclick = async () => {
  try {
    const text = await (await fetch('api/doctor/share', { cache: 'no-store' })).text();
    await navigator.clipboard.writeText(text);
    notify('Redacted diagnostic report copied to clipboard.');
  } catch (e) { notify('Could not copy report: ' + e.message); }
};
$('save-workflow').onclick = async () => {
  const disabled = [...document.querySelectorAll('#tool-toggles input[type="checkbox"]')].filter(c => !c.checked).map(c => c.value);
  try {
    await postJson('api/workflow', { startup: $('startup-select').value, disabled_tools: disabled });
    notify('Workflow preferences saved.');
    await load();
  } catch (e) { notify(e.message, true); }
};
$('save-keys').onclick = async () => {
  const lines = $('ssh-keys').value.split('\n');
  try {
    await postJson('api/authorized-keys', { keys: lines });
    notify('SSH authorized_keys saved.');
    await load();
  } catch (e) { notify(e.message, true); }
};

async function runAdmin(passEl, payload, successMsg) {
  const password = passEl.value;
  passEl.value = '';
  const nopass = Boolean(state?.agent_mode?.passwordless_sudo);
  if (!password && !nopass) { notify('Enter your local administrator password.', true); return null; }
  notify('Applying administrator action…');
  try {
    const res = await postJson('api/admin', { password, ...payload });
    notify(successMsg);
    await load();
    return res.result;
  } catch (e) { notify(e.message, true); return null; }
}

$('enable-agent-mode').onclick = () => confirm('Enable Agent Mode and grant this account unrestricted passwordless sudo?') && runAdmin($('agent-admin-pass'), { action: 'agent-mode', mode: 'enable' }, 'Agent Mode enabled.');
$('disable-agent-mode').onclick = () => runAdmin($('agent-admin-pass'), { action: 'agent-mode', mode: 'disable' }, 'Agent Mode disabled.');
$('save-name').onclick = () => runAdmin($('name-admin-pass'), { action: 'computer-name', name: $('computer-name-input').value }, 'Computer name saved.');

async function runUpdate(subaction) {
  let confirmText = '';
  if (subaction === 'install') {
    confirmText = window.prompt('Save work and close active virtual screens first. Type INSTALL to begin:') || '';
    if (confirmText !== 'INSTALL') { notify('Upgrade canceled.'); return; }
  }
  const result = await runAdmin($('upd-admin-pass'), { action: 'updates', subaction, confirm: confirmText }, `APT ${subaction} completed.`);
  if (result && result.output) {
    $('upd-output').hidden = false;
    $('upd-output').textContent = result.output;
  }
}
$('upd-check').onclick = () => runUpdate('check');
$('upd-download').onclick = () => runUpdate('download');
$('upd-install').onclick = () => runUpdate('install');

load();
