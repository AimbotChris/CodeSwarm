'use strict';
const $ = id => document.getElementById(id);

let inspectData = null;
let currentStep = 1;
let csrfToken = '';
let codexAuthJson = '';
let lastResult = null;
let assembling = false;
let generation = 0;
const targetFields = ['target-arch', 'target-ram', 'target-disk'];

function destination() {
  const specs = { architecture: $('target-arch').value };
  if ($('target-ram').value) specs.ram_gib = $('target-ram').valueAsNumber;
  if ($('target-disk').value) specs.disk_gb = $('target-disk').valueAsNumber;
  return specs;
}

function destinationLabel() {
  const d = destination();
  const label = d.architecture === 'amd64' ? 'Intel / AMD 64-bit · amd64' :
    d.architecture === 'arm64' ? 'ARM64 · unavailable' : 'Choose a processor';
  return [label, d.ram_gib && d.ram_gib + ' GiB RAM', d.disk_gb && d.disk_gb + ' GB disk'].filter(Boolean).join(' · ');
}

function destinationReady() {
  return $('target-arch').value === 'amd64' && targetFields.every(id => $(id).validity.valid);
}

const cpuHelp = $('target-note').textContent;
function renderDestination() {
  const arch = $('target-arch').value;
  const ready = destinationReady();
  const note = $('target-note');
  note.dataset.state = ready ? 'supported' : (arch ? 'blocked' : '');
  if (arch === 'arm64') {
    note.textContent = 'Debian supports ARM64. CodeSwarm’s installer and bundled tools currently require an Intel or AMD processor. An amd64 ISO won’t boot on this target computer.';
  } else if (ready) {
    note.textContent = 'Output · Debian 13 amd64 for a 64-bit Intel or AMD PC. Apple Silicon Macs build this image through emulation.';
  } else {
    note.textContent = arch ? 'Enter positive whole numbers for memory and storage, or leave them blank.' : cpuHelp;
  }
  $('destination-next').disabled = !ready;
  $('destination-summary').hidden = currentStep === 1;
  $('destination-label').textContent = 'Target computer · ' + destinationLabel();
  $('assemble-btn').disabled = !ready || assembling;
  const canBuild = ready && inspectData?.host?.can_mac_build;
  for (const id of ['btn-build-clean', 'btn-personalize']) {
    const assembled = id === 'btn-build-clean' ? lastResult?.recipe_path : lastResult?.bundle_path;
    $(id).disabled = !canBuild || !assembled;
    $(id).title = !canBuild ? 'Requires a supported target computer and a Mac with Lima and QEMU' :
      !assembled ? 'Assemble your selection in Step 4 first' : '';
  }
  renderFlashCommand();
}

function invalidateDestination() {
  generation++;
  lastResult = null;
  $('job-status').textContent = 'Idle';
  $('job-status').className = 'pill';
  $('job-console').textContent = 'Assemble the recipe for this target computer in Step 4.';
  $('bundle-result').hidden = true;
  toast('');
  $('personalize-confirm').value = '';
  renderDestination();
}

for (const id of targetFields) $(id).addEventListener('input', invalidateDestination);
$('edit-destination').onclick = () => goStep(1);


function toast(msg, isError = false) {
  const el = $('toast');
  el.textContent = msg;
  el.className = 'toast' + (isError ? ' error' : '');
  el.hidden = !msg;
}

async function apiPost(url, payload) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CodeSwarm-CSRF': csrfToken },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
  return data;
}

function goStep(step) {
  if (step > 1 && !destinationReady()) {
    step = 1;
  }
  currentStep = step;
  document.querySelectorAll('.step').forEach(btn => {
    const n = Number(btn.dataset.step);
    if (n === step) btn.setAttribute('aria-current', 'step');
    else btn.removeAttribute('aria-current');
  });
  document.querySelectorAll('.panel').forEach(panel => {
    panel.hidden = Number(panel.dataset.panel) !== step;
  });
  const blocked = step === 1 && !destinationReady();
  if (step === 4) renderPlan();
  renderDestination();
  if (blocked) {
    $('target-arch').focus();
    return;
  }
  const title = document.querySelector('.panel:not([hidden]) h1');
  window.scrollTo({ top: 0 });
  if (title) {
    title.tabIndex = -1;
    title.focus();
  }
}

function selectedTools() {
  return [...document.querySelectorAll('#tool-grid input:checked')].map(i => i.value);
}

function collectAuthorizedKeys() {
  const checked = [...document.querySelectorAll('#ssh-pubkey-list input:checked')].map(i => i.value);
  const extra = $('extra_ssh_keys').value.split('\n').map(s => s.trim()).filter(Boolean);
  return [...new Set([...checked, ...extra])];
}

function gatherPayload() {
  return {
    destination: destination(),
    computer_name: $('computer_name').value.trim(),
    hostname: $('hostname').value.trim(),
    timezone: $('timezone').value.trim(),
    username: $('username').value.trim(),
    linux_password: $('linux_password').value,
    git_name: $('git_name').value.trim(),
    git_email: $('git_email').value.trim(),
    generate_ssh_host_key: $('generate_ssh_host_key').checked,
    authorized_keys: collectAuthorizedKeys(),
    tools: selectedTools(),
    startup: $('startup').value,
    agent_mode: $('agent_mode').checked,
    passwordless_sudo: $('agent_mode').checked || $('passwordless_sudo').checked,
    unattended_single_disk: $('unattended_single_disk').checked,
    single_disk_confirm: $('single_disk_confirm').value.trim(),
    web_password: $('web_password').value,
    wifi_ssid: $('wifi_ssid').value,
    wifi_password: $('wifi_password').value,
    tailscale_key: $('tailscale_key').value.trim(),
    tailscale_tags: $('tailscale_tags').value.trim(),
    claude_kind: document.querySelector('input[name="claude_kind"]:checked')?.value || 'oauth',
    claude_token: $('claude_token').value.trim(),
    openai_api_key: $('openai_api_key').value.trim(),
    codex_auth_json: codexAuthJson,
    opencode_auth_json: $('opencode_auth_json').value.trim(),
    generate_github_key: $('generate_github_key').checked,
    add_github_key: $('add_github_key').checked,
    github_pat: $('github_pat').value.trim(),
    output_base: $('output_base').value.trim(),
  };
}

function addSummaryRow(dl, label, value) {
  const dt = document.createElement('dt');
  dt.textContent = label;
  const dd = document.createElement('dd');
  dd.textContent = value;
  dl.append(dt, dd);
}

function renderPlan() {
  const p = gatherPayload();
  const sysDl = $('plan-system');
  sysDl.replaceChildren();
  addSummaryRow(sysDl, 'Target computer', destinationLabel());
  addSummaryRow(sysDl, 'Image', 'Debian 13 amd64');
  addSummaryRow(sysDl, 'Computer name', p.computer_name || '(set after install)');
  addSummaryRow(sysDl, 'Hostname', p.hostname || '(auto-generated)');
  addSummaryRow(sysDl, 'Linux user', p.username ? (p.linux_password ? `${p.username} (preseeded hash)` : `${p.username} (interactive password)`) : 'Interactive');
  addSummaryRow(sysDl, 'Timezone', p.timezone || 'UTC');
  addSummaryRow(sysDl, 'Tools', p.tools.join(', ') || 'base only');
  addSummaryRow(sysDl, 'Open at login', p.startup);
  addSummaryRow(sysDl, 'Agent Mode', p.agent_mode ? 'ON (no sleep, performance, firewall, linger, security patches)' : 'OFF');
  addSummaryRow(sysDl, 'Passwordless sudo', p.passwordless_sudo ? 'ON (/etc/sudoers.d/20-code-swarm-agent)' : 'OFF (passworded)');
  addSummaryRow(sysDl, 'Disk install', p.unattended_single_disk ? 'Unattended ONLY if 1 internal disk (fail-closed)' : 'Interactive disk selection');

  const itemDl = $('plan-items');
  itemDl.replaceChildren();
  addSummaryRow(itemDl, 'SSH host key', p.generate_ssh_host_key ? 'Unique ed25519 key' : 'Default install');
  addSummaryRow(itemDl, 'Owner SSH keys', p.authorized_keys.length ? `${p.authorized_keys.length} public key(s)` : 'Skipped');
  addSummaryRow(itemDl, 'Web Settings & Desktop', p.web_password ? 'Hashed web.htpasswd (live on boot)' : 'Set up later');
  addSummaryRow(itemDl, 'Wi-Fi', p.wifi_ssid ? `SSID "${p.wifi_ssid}" (hidden passphrase)` : 'Ethernet / later');
  addSummaryRow(itemDl, 'Tailscale', p.tailscale_key ? (p.tailscale_key.startsWith('tskey-client-') ? 'OAuth client secret' : 'Auth key') + (p.tailscale_tags ? ` (${p.tailscale_tags})` : '') : 'Enroll later');
  addSummaryRow(itemDl, 'Claude Code', p.claude_token ? (p.claude_kind === 'oauth' ? 'Baked setup-token' : 'Baked API key') : 'Sign in later');
  addSummaryRow(itemDl, 'Codex CLI', p.codex_auth_json ? 'Throwaway device-auth mint' : (p.openai_api_key ? 'Baked OpenAI API key' : 'Sign in later'));
  addSummaryRow(itemDl, 'OpenCode', p.opencode_auth_json ? 'Baked provider auth JSON' : 'Sign in later');
  addSummaryRow(itemDl, 'GitHub', p.generate_github_key ? ('Unique ed25519 key' + (p.add_github_key ? ' + gh ssh-key add' : '')) : 'Skipped');
  if (p.github_pat) addSummaryRow(itemDl, 'GitHub PAT', 'Baked fine-grained PAT');
}

function renderUsbList(disks) {
  const el = $('usb-list');
  el.replaceChildren();
  if (!disks || !disks.length) {
    el.textContent = 'No external physical USB drives detected. Plug in a USB stick and click Refresh USB.';
  } else {
    for (const d of disks) {
      const p = document.createElement('div');
      p.textContent = `• /dev/${d.id} — ${d.size_gib} GiB (external physical)`;
      el.append(p);
    }
  }
  renderFlashCommand();
}

function renderFlashCommand() {
  const iso = destinationReady() && (lastResult?.private_iso || (!lastResult?.bundle_path && lastResult?.clean_iso));
  $('copy-flash-cmd').disabled = !iso;
  $('flash-cmd-preview').textContent = iso
    ? "python3 builder/mac.py flash-usb --iso '" + iso.replaceAll("'", "'\\''") + "'"
    : 'The flash command appears after a successful build for this target computer.';
}

function renderPreflight(data) {
  const box = $('preflight');
  box.replaceChildren();
  const h = data.host || {};
  const pills = [
    [`${h.system || 'Host'} ${h.machine || ''}`, null],
    [h.ram_gib ? `${h.ram_gib} GiB RAM` : 'RAM unknown', h.ram_gib ? h.ram_gib >= 8 : null],
    [h.disk_free_gib ? `${h.disk_free_gib} GiB free` : 'Disk unknown', h.disk_free_gib ? h.disk_free_gib >= 45 : null],
    [h.can_mac_build ? 'Lima + QEMU ready' : 'VM tools missing', h.can_mac_build],
    [data.gh_authed ? 'gh signed in' : 'gh optional', data.gh_authed || null],
  ];
  for (const [label, ok] of pills) {
    const s = document.createElement('span');
    s.className = ok == null ? 'pill' : ok ? 'pill ok' : 'pill warn';
    s.textContent = label;
    box.append(s);
  }
}

async function inspectHost(applyDefaults = false) {
  try {
    const res = await fetch('/api/inspect', { cache: 'no-store' });
    const data = await res.json();
    inspectData = data;
    csrfToken = data.csrf_token || '';
    renderPreflight(data);
    renderDestination();
    renderUsbList(data.usb_disks || []);
    $('gh-hint').textContent = data.gh_authed
      ? 'gh CLI is signed in — ready to add the new key automatically.'
      : 'gh CLI is not signed in (optional; you can still upload the .pub manually).';
    $('add_github_key').disabled = !data.gh_authed;
    $('mint-codex-btn').disabled = !data.tools?.codex;

    if (applyDefaults) {
      const d = data.defaults || {};
      if (!$('username').value && d.username) $('username').value = d.username;
      if (!$('timezone').value && d.timezone) $('timezone').value = d.timezone;
      if (!$('git_name').value && d.git_name) $('git_name').value = d.git_name;
      if (!$('git_email').value && d.git_email) $('git_email').value = d.git_email;
      if (!$('output_base').value && d.output_base) $('output_base').value = d.output_base;

      const list = $('ssh-pubkey-list');
      list.replaceChildren();
      for (const item of (data.ssh_pubkeys || [])) {
        const lbl = document.createElement('label');
        lbl.className = 'check-item';
        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.value = item.key;
        cb.checked = true;
        const name = document.createElement('strong');
        name.textContent = item.file;
        const preview = document.createElement('code');
        preview.textContent = item.key.slice(0, 68) + '…';
        lbl.append(cb, name, preview);
        list.append(lbl);
      }
      if (!(data.ssh_pubkeys || []).length) {
        list.textContent = 'No ~/.ssh/*.pub keys found automatically. Paste a public key below if you want SSH access.';
      }
    }
  } catch (e) {
    toast('Could not inspect local host: ' + e.message, true);
  }
}

function pollJob(jobId, onLog, onDone) {
  const activeJobTimer = setInterval(async () => {
    try {
      const res = await fetch('/api/job/' + encodeURIComponent(jobId), { cache: 'no-store' });
      const job = await res.json();
      onLog(job);
      if (job.status !== 'running') {
        clearInterval(activeJobTimer);
        onDone(job);
      }
    } catch (e) {
      clearInterval(activeJobTimer);
      toast('Lost contact with local job: ' + e.message, true);
    }
  }, 600);
}

// Event wiring
document.querySelectorAll('.step').forEach(btn => {
  btn.onclick = () => goStep(Number(btn.dataset.step));
});
document.querySelectorAll('.next-btn').forEach(btn => {
  btn.onclick = () => goStep(Number(btn.dataset.next));
});
document.querySelectorAll('.toggle-vis').forEach(btn => {
  btn.onclick = () => {
    const input = $(btn.dataset.for);
    const showing = input.type === 'text';
    input.type = showing ? 'password' : 'text';
    btn.textContent = showing ? 'Show' : 'Hide';
  };
});

$('computer_name').addEventListener('input', () => {
  if ($('hostname').dataset.edited) return;
  const slug = $('computer_name').value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 32);
  $('hostname').value = slug;
});
$('hostname').addEventListener('input', () => { $('hostname').dataset.edited = '1'; });

$('agent_mode').addEventListener('change', () => {
  $('passwordless_sudo').checked = $('agent_mode').checked;
  $('passwordless_sudo').disabled = $('agent_mode').checked;
});
$('unattended_single_disk').addEventListener('change', () => {
  $('single-disk-confirm-box').hidden = !$('unattended_single_disk').checked;
});

$('mint-codex-btn').onclick = async () => {
  try {
    toast('Starting throwaway Codex device-auth mint…');
    $('codex-mint-log').hidden = false;
    $('codex-mint-log').textContent = 'Launching codex login --device-auth in an isolated temporary profile…';
    const started = await apiPost('/api/job/mint-codex', {});
    pollJob(
      started.job_id,
      job => { $('codex-mint-log').textContent = (job.logs || []).join('\n') || 'Waiting for device code…'; },
      async job => {
        if (job.status === 'done') {
          try {
            const minted = await apiPost('/api/mint-codex/read', { job_id: started.job_id });
            codexAuthJson = minted.codex_auth_json;
            $('codex-mint-status').textContent = 'Minted dedicated Codex auth.json ready for bundle!';
            toast('Throwaway Codex device-auth minted cleanly (host profile untouched).');
          } catch (err) { toast(err.message, true); }
        } else {
          toast('Codex device-auth did not finish. Check output or use an OpenAI API key.', true);
        }
      }
    );
  } catch (e) { toast(e.message, true); }
};

$('assemble-btn').onclick = async () => {
  if (!destinationReady() || assembling) return;
  const requested = generation;
  assembling = true;
  renderDestination();
  toast('Validating inputs and assembling Enrollment Bundle v2…');
  try {
    const res = await apiPost('/api/build-bundle', gatherPayload());
    if (requested !== generation) return;
    lastResult = res;
    $('bundle-result').hidden = false;
    $('res-box-id').textContent = res.box_id;
    $('res-paths').textContent = `Output: ${res.output_dir}\nRecipe: ${res.recipe_path}` + (res.bundle_path ? `\nBundle: ${res.bundle_path}` : '');
    $('res-revoke').textContent = res.revoke_md || 'No private credentials baked (plain public recipe).';
    renderFlashCommand();
    toast('Enrollment bundle & recipe assembled cleanly.');
  } catch (e) {
    toast(e.message, true);
  } finally {
    assembling = false;
    renderDestination();
  }
};

$('copy-revoke').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('res-revoke').textContent);
    toast('REVOKE.md copied to clipboard.');
  } catch (e) { toast('Could not copy: ' + e.message, true); }
};

$('btn-build-clean').onclick = async () => {
  const result = lastResult;
  if (!destinationReady() || !result?.recipe_path) {
    toast('Assemble your recipe on Step 4 first.', true);
    return;
  }
  try {
    $('job-status').textContent = 'Building clean ISO…';
    $('job-status').className = 'pill warn';
    const started = await apiPost('/api/job/build-clean', { destination: destination(), recipe_path: result.recipe_path });
    pollJob(
      started.job_id,
      job => { if (result !== lastResult) return; $('job-console').textContent = (job.logs || []).join('\n') || 'Starting Lima builder VM…'; $('job-console').scrollTop = $('job-console').scrollHeight; },
      job => {
        if (result !== lastResult) return;
        if (job.status === 'done') {
          result.clean_iso = started.output_dir + '/code-swarm-amd64.iso';
          renderFlashCommand();
        }
        $('job-status').textContent = job.status === 'done' ? 'Clean ISO ready' : 'Build failed';
        $('job-status').className = 'pill ' + (job.status === 'done' ? 'ok' : 'warn');
        toast(job.status === 'done' ? `Clean ISO built in ${started.output_dir}` : 'Clean ISO build failed — inspect console output.', job.status !== 'done');
      }
    );
  } catch (e) { toast(e.message, true); }
};

$('btn-personalize').onclick = async () => {
  const result = lastResult;
  if (!destinationReady() || !result?.bundle_path) {
    toast('Assemble a bundle on Step 4 first.', true);
    return;
  }
  const confirmVal = $('personalize-confirm').value.trim();
  if (confirmVal !== 'PRIVATE') {
    toast('Type PRIVATE in the confirmation box first.', true);
    return;
  }
  try {
    $('job-status').textContent = 'Personalizing ISO…';
    $('job-status').className = 'pill warn';
    const started = await apiPost('/api/job/personalize', { destination: destination(), recipe_path: result.recipe_path, bundle_path: result.bundle_path, confirm: confirmVal });
    pollJob(
      started.job_id,
      job => { if (result !== lastResult) return; $('job-console').textContent = (job.logs || []).join('\n') || 'Mapping bundle onto ISO root…'; $('job-console').scrollTop = $('job-console').scrollHeight; },
      job => {
        if (result !== lastResult) return;
        $('job-status').textContent = job.status === 'done' ? 'Private ISO ready' : 'Personalize failed';
        $('job-status').className = 'pill ' + (job.status === 'done' ? 'ok' : 'warn');
        if (job.status === 'done') {
          result.private_iso = started.output_dir + '/code-swarm-private-amd64.iso';
          renderFlashCommand();
        }
        toast(job.status === 'done' ? `Private ISO ready in ${started.output_dir}` : 'Personalization failed — make sure a clean ISO exists in the VM.', job.status !== 'done');
      }
    );
  } catch (e) { toast(e.message, true); }
};

$('refresh-usb').onclick = () => inspectHost(false);
$('copy-flash-cmd').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('flash-cmd-preview').textContent);
    toast('USB flash command copied. Run it in Terminal to confirm disk ID and flash.');
  } catch (e) { toast('Could not copy: ' + e.message, true); }
};

renderDestination();
inspectHost(true);
