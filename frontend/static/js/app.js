/* ═══════════════════════════════════════════════════
   Pli Volant — Application JS
   ═══════════════════════════════════════════════════ */
'use strict';

// ─── État global ──────────────────────────────────────────────
const state = {
  sender_id: '',
  sender_ids: [],
  email_col: '',
  subject: '',
  body_text: '',
  body_html: '',
  delay: 5,
  rate_limit: 0,
  campaign_name: '',
  csv: null,
  attachments: [],
  campaign: null,
  pollTimer: null,
  lastLogCount: 0,
  selectedCampaignId: null,
  blacklistAll: [],
  tracking_enabled: false,
  signature_id: '',
  currentDraftId: null,
  _lastFocusEl: null,
  _lastSelStart: 0,
  _lastSelEnd: 0,
  _editorMode: 'rich',
  _textManual: false,
  // Builder
  builderBlocks: [],
  builderHistory: [],
  builderBg: '#ffffff',
  builderDragging: null,
  // Resume
  _pendingResumeId: null,
};

// ─── API helper ───────────────────────────────────────────────
async function api(method, path, body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  if (res.status === 401) { window.location.href = '/login'; throw new Error('Non authentifié'); }
  return res.json();
}

// ─── Toast ────────────────────────────────────────────────────
function toast(msg, type = 'info', duration = 4000) {
  const c = document.getElementById('toast-container');
  if (!c) return;
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 0.3s';
    setTimeout(() => el.remove(), 300);
  }, duration);
}

// ─── Helpers ──────────────────────────────────────────────────
function esc(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function $(id) { return document.getElementById(id); }
function setVal(id, val) { const e = $(id); if (e) e.value = (val !== null && val !== undefined) ? val : ''; }
function setText(id, val) { const e = $(id); if (e) e.textContent = (val !== null && val !== undefined) ? val : ''; }
function setHtml(id, val) { const e = $(id); if (e) e.innerHTML = val || ''; }
function show(id) { const e = $(id); if (e) e.style.display = ''; }
function hide(id) { const e = $(id); if (e) e.style.display = 'none'; }

function statusLabel(status) {
  const labels = {
    success: 'Succès', error: 'Erreur', auth_error: 'Auth refusée',
    rejected: 'Rejeté', invalid_email: 'Email invalide',
    pending: 'En attente', running: 'En cours',
    completed: 'Terminée', stopped: 'Arrêtée',
    started: 'Lancée', cancelled: 'Annulée', scheduled: 'Planifiée', queued: 'En file', paused: 'En pause',
    invalid: 'Format invalide', failed: 'Échec', uncertain: 'Incertain', bounced: 'Retour d\'erreur',
  };
  return labels[status] || status;
}

function formatSize(bytes) {
  if (bytes < 1024) return bytes + ' o';
  if (bytes < 1024*1024) return Math.round(bytes/1024) + ' Ko';
  return (bytes/1024/1024).toFixed(1) + ' Mo';
}

// ─── Navigation ───────────────────────────────────────────────
function showView(name) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  const v = $('view-' + name);
  if (v) v.classList.add('active');
  document.querySelectorAll('[data-view]').forEach(b => {
    b.classList.toggle('active', b.dataset.view === name);
  });
  if (name === 'senders')        loadSenders();
  if (name === 'history')        loadCampaigns();
  if (name === 'stats')          loadStats();
  if (name === 'blacklist')      loadBlacklist();
  if (name === 'settings')       loadSettings();
  if (name === 'templates-view') loadTemplates();
  if (name === 'extraction')     initExtractionView();
  if (name === 'verification')   initVerificationView();
}

// ─── Modales ──────────────────────────────────────────────────
function openModal(id) {
  const el = $(id);
  if (!el) return;
  el.style.display = 'flex';
  el.addEventListener('click', e => { if (e.target === el) closeModal(id); }, { once: true });
}
function closeModal(id) {
  const el = $(id);
  if (el) el.style.display = 'none';
}

// ─── Expéditeurs ──────────────────────────────────────────────
async function loadSenders() {
  const senders = await api('GET', '/api/senders');

  // Dropdown principal
  const sel = $('sender-select');
  if (sel) {
    const prev = state.sender_id;
    sel.innerHTML = '<option value="">— Sélectionner un expéditeur —</option>';
    senders.forEach(s => {
      const opt = document.createElement('option');
      opt.value = s.id;
      opt.textContent = `${s.name} <${s.email}>`;
      if (s.id === prev) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  // Checkboxes multi-sender
  const msContainer = $('sender-check-list');
  if (msContainer) {
    if (!senders.length) {
      msContainer.innerHTML = '<p class="text-muted" style="font-size:0.82rem">Aucun expéditeur disponible.</p>';
    } else {
      msContainer.innerHTML = senders.map(s => `
        <label class="ms-sender-item">
          <input type="checkbox" value="${s.id}" ${state.sender_ids.includes(s.id) ? 'checked' : ''}
            onchange="toggleMultiSenderCheck('${s.id}', this.checked)">
          <span>${esc(s.name)} <span class="text-muted">&lt;${esc(s.email)}&gt;</span></span>
        </label>
      `).join('');
    }
  }

  // Liste page Expéditeurs
  const list = $('senders-list');
  if (!list) return;
  if (!senders.length) {
    list.innerHTML = '<p class="text-muted">Aucun expéditeur. Cliquez sur « + Ajouter ».</p>';
    return;
  }
  list.innerHTML = senders.map(s => `
    <div class="sender-card">
      <div class="sender-card-header">
        <div>
          <div class="sender-card-name">${esc(s.name)}</div>
          <div class="sender-card-email">${esc(s.email)}</div>
        </div>
        <span class="badge badge-neutral">${esc(s.security || 'STARTTLS')}</span>
      </div>
      <div class="sender-card-meta">${esc(s.smtp_host)}:${s.smtp_port}${s.auth ? ' · Auth ✓' : ' · Sans auth'}</div>
      <div class="sender-card-actions">
        <button class="btn btn-ghost btn-sm" onclick="openSenderModal('${s.id}')">Modifier</button>
        <button class="btn btn-danger btn-sm" onclick="deleteSender('${s.id}')">Supprimer</button>
      </div>
    </div>
  `).join('');
}

function selectSender(value) { state.sender_id = value; }

function toggleMultiSender() {
  const checkList = $('sender-check-list');
  if (!checkList) return;
  const showing = checkList.style.display !== 'none';
  checkList.style.display = showing ? 'none' : '';
  const badge = $('rotation-badge');
  if (badge) badge.style.display = showing ? 'none' : '';
  const btn = $('btn-multi-toggle');
  if (btn) btn.textContent = showing ? '+ Activer rotation' : '− Désactiver rotation';
  if (showing) state.sender_ids = [];
}

function toggleMultiSenderCheck(id, checked) {
  if (checked) { if (!state.sender_ids.includes(id)) state.sender_ids.push(id); }
  else state.sender_ids = state.sender_ids.filter(s => s !== id);
}

function openSenderModal(id = null) {
  setText('sender-modal-title', id ? 'Modifier l\'expéditeur' : 'Ajouter un expéditeur');
  setVal('s-id', id || '');
  setVal('s-imap-port', '993');
  ['s-name','s-email','s-host','s-login','s-password','s-imap'].forEach(f => setVal(f, ''));
  setVal('s-port', '587');
  setVal('s-tls', 'STARTTLS');
  const testResult = $('smtp-test-result');
  if (testResult) testResult.textContent = '';

  if (id) {
    api('GET', `/api/senders/${id}`).then(s => {
      setVal('s-name', s.name);
      setVal('s-email', s.email);
      setVal('s-host', s.smtp_host);
      setVal('s-port', s.smtp_port || 587);
      setVal('s-tls', s.security || 'STARTTLS');
      setVal('s-login', s.username);
      setVal('s-imap', s.imap_host);
      setVal('s-imap-port', s.imap_port || 993);
    });
  }
  openModal('modal-sender');
}

async function saveSender() {
  const id = $('s-id') ? $('s-id').value : '';
  const data = {
    name:      $('s-name')  ? $('s-name').value.trim()  : '',
    email:     $('s-email') ? $('s-email').value.trim() : '',
    smtp_host: $('s-host')  ? $('s-host').value.trim()  : '',
    smtp_port: $('s-port')  ? parseInt($('s-port').value) : 587,
    security:  $('s-tls')   ? $('s-tls').value          : 'STARTTLS',
    username:  $('s-login') ? $('s-login').value.trim() : '',
    auth:      true,
    imap_host: $('s-imap').value.trim(),
    imap_port: parseInt($('s-imap-port').value) || 993,
  };
  const pw = $('s-password') ? $('s-password').value : '';
  if (pw) data.password = pw;

  if (!data.name || !data.email || !data.smtp_host) {
    toast('Nom, email et serveur SMTP sont requis.', 'error'); return;
  }
  try {
    if (id) { await api('PUT', `/api/senders/${id}`, data); toast('Expéditeur mis à jour.', 'success'); }
    else     { await api('POST', '/api/senders', data);     toast('Expéditeur ajouté.', 'success'); }
    closeModal('modal-sender');
    loadSenders();
  } catch(e) { toast('Erreur lors de la sauvegarde.', 'error'); }
}

async function deleteSender(id) {
  if (!confirm('Supprimer cet expéditeur ?')) return;
  await api('DELETE', `/api/senders/${id}`);
  toast('Expéditeur supprimé.', 'info');
  loadSenders();
}

async function testSmtpConnection() {
  const id = $('s-id') ? $('s-id').value : '';
  const pw = $('s-password') ? $('s-password').value : '';
  const resultEl = $('smtp-test-result');
  if (!id) { toast('Enregistrez d\'abord l\'expéditeur avant de tester.', 'warning'); return; }
  if (resultEl) resultEl.textContent = 'Test en cours…';
  const res = await api('POST', `/api/senders/${id}/test`, pw ? { password: pw } : {});
  if (resultEl) {
    resultEl.textContent = res.message;
    resultEl.style.color = res.ok ? 'var(--success)' : 'var(--error)';
  }
  toast(res.message, res.ok ? 'success' : 'error', 6000);
}

// ─── CSV ───────────────────────────────────────────────────────
function handleDrop(e) {
  e.preventDefault();
  const file = e.dataTransfer.files[0];
  if (file) handleCsvFile(file);
}

// Fenêtre native : le fichier d'origine est connu et pourra être nettoyé. Navigateur : copie.
async function pickCsv() {
  if (!(window.pywebview && window.pywebview.api)) { $('csv-input').click(); return; }
  const data = await window.pywebview.api.pick_csv();
  if (!data) return;
  if (!data.ok) { toast(data.message, 'error'); return; }
  state.csv = data;
  state.email_col = data.email_col;
  renderCsvLoaded(data);
}

async function handleCsvFile(file) {
  if (!file) return;
  const fd = new FormData();
  fd.append('file', file);
  try {
    const res = await fetch('/api/csv/upload', { method: 'POST', body: fd });
    const data = await res.json();
    if (!data.ok) { toast(data.message, 'error'); return; }
    state.csv = data;
    state.email_col = data.email_col;
    renderCsvLoaded(data);
  } catch(e) { toast('Erreur lors de l\'import CSV.', 'error'); }
}

function renderCsvLoaded(data) {
  const origin = $('csv-origin');
  if (origin) origin.innerHTML = data.original
    ? 'Les adresses invalides seront retirées directement de votre fichier, après copie de sauvegarde.'
    : 'Travail sur une copie : après la campagne, <a href="/api/csv/download" style="color:var(--accent)">téléchargez la liste nettoyée</a>.';
  hide('drop-zone');
  show('csv-info');
  const badge = $('csv-badge');
  if (badge) { badge.style.display = 'inline-flex'; badge.textContent = `${data.count} contacts`; }

  const metaBar = $('csv-loaded-bar');
  if (metaBar) metaBar.textContent = `${data.filename} · ${data.count} lignes` + (data.encoding ? ` · ${data.encoding} · séparateur « ${data.separator} »` : '');

  const colSel = $('email-col-select');
  if (colSel) {
    colSel.innerHTML = '';
    data.columns.forEach(col => {
      const opt = document.createElement('option');
      opt.value = col; opt.textContent = col;
      opt.selected = col === data.email_col;
      colSel.appendChild(opt);
    });
  }

  refreshVariableSelect(data.columns);
  refreshVariableSelect(data.columns);
  const varChips = $('csv-variables');
  if (varChips) {
    varChips.innerHTML = '<span class="text-muted" style="font-size:0.78rem;margin-right:0.35rem">Insérer :</span>';
    data.columns.forEach(col => {
      const chip = document.createElement('span');
      chip.className = 'chip';
      chip.textContent = `{${col}}`;
      chip.onclick = () => insertVariable(col);
      varChips.appendChild(chip);
    });
  }
}

function resetCsv() {
  state.csv = null; state.email_col = '';
  show('drop-zone'); hide('csv-info');
  const badge = $('csv-badge'); if (badge) badge.style.display = 'none';
  setHtml('email-col-select', '');
  setHtml('csv-variables', '');
  const inp = $('csv-input'); if (inp) inp.value = '';
}

// ─── Focus / cursor ────────────────────────────────────────────
function trackFocus(el) { state._lastFocusEl = el; state._lastSelStart = el.selectionStart || 0; state._lastSelEnd = el.selectionEnd || 0; }
function trackBlur(el)  { state._lastSelStart = el.selectionStart || 0; state._lastSelEnd = el.selectionEnd || 0; }
function trackCursor(el){ state._lastFocusEl = el; state._lastSelStart = el.selectionStart || 0; state._lastSelEnd = el.selectionEnd || 0; }

function insertVariable(col) {
  const token = `{${col}}`;
  const el = state._lastFocusEl;
  const mode = state._editorMode || 'rich';
  if (el === $('rich-editor') || (!el && mode === 'rich')) { rteInsertText(token); return; }
  if (!el) {
    const active = $('body-text') || $('body-html');
    if (active) { active.value += token; active.dispatchEvent(new Event('input')); }
    return;
  }
  const s = state._lastSelStart, e2 = state._lastSelEnd, val = el.value;
  el.value = val.substring(0, s) + token + val.substring(e2);
  el.selectionStart = el.selectionEnd = s + token.length;
  el.dispatchEvent(new Event('input'));
  el.focus();
  state._lastSelStart = el.selectionStart;
  state._lastSelEnd   = el.selectionEnd;
}

// ─── Éditeur ──────────────────────────────────────────────────
function switchEditor(mode) {
  const tabs   = { rich: 'tab-rich', text: 'tab-text', html: 'tab-html', builder: 'tab-builder' };
  const panels = { rich: 'rich-panel', text: 'body-text', html: 'body-html', builder: 'builder-panel' };
  state._editorMode = mode;
  if (mode === 'rich') rteLoadFromState();
  Object.keys(tabs).forEach(m => {
    const tab = $(tabs[m]); if (tab) tab.classList.toggle('active', m === mode);
    const panel = $(panels[m]); if (panel) panel.style.display = m === mode ? '' : 'none';
  });
  if (mode === 'rich') state._lastFocusEl = $('rich-editor');
  if (mode === 'text') { setVal('body-text', state.body_text); state._lastFocusEl = $('body-text'); }
  if (mode === 'html') { setVal('body-html', state.body_html); state._lastFocusEl = $('body-html'); }
}

function toggleMessageFullscreen(force) {
  const card = $('message-card');
  if (!card) return;
  const on = typeof force === 'boolean' ? force : !card.classList.contains('msg-fullscreen');
  // En plein écran, la carte est déplacée sous <body> : un parent animé (transform) casserait position:fixed
  if (on && !card._placeholder) {
    card._placeholder = document.createComment('message-card');
    card.parentNode.insertBefore(card._placeholder, card);
    document.body.appendChild(card);
  } else if (!on && card._placeholder) {
    card._placeholder.parentNode.insertBefore(card, card._placeholder);
    card._placeholder.remove();
    card._placeholder = null;
  }
  card.classList.toggle('msg-fullscreen', on);
  document.body.classList.toggle('msg-fs-open', on);
  setText('btn-fullscreen-label', on ? 'Réduire' : 'Agrandir');
  if (on && (state._editorMode || 'rich') === 'rich') { const ed = $('rich-editor'); if (ed) ed.focus(); }
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    const card = $('message-card');
    if (card && card.classList.contains('msg-fullscreen')) toggleMessageFullscreen(false);
  }
});

// ─── Délivrabilité ────────────────────────────────────────────
async function checkDeliverability() {
  const subject   = state.subject   || ($('subject')   ? $('subject').value   : '');
  const body_text = state.body_text || ($('body-text') ? $('body-text').value : '');
  const body_html = state.body_html || ($('body-html') ? $('body-html').value : '');
  if (!subject && !body_text && !body_html) { toast('Rédigez d\'abord un message.', 'warning'); return; }
  setHtml('deliverability-body', '<p class="text-muted">Analyse en cours…</p>');
  openModal('modal-deliverability');
  try {
    const res = await api('POST', '/api/deliverability', { subject, body_text, body_html });
    renderDeliverability(res);
  } catch(e) { setHtml('deliverability-body', '<p class="text-muted">Erreur lors de l\'analyse.</p>'); }
}

function renderDeliverability(r) {
  const score = r.score || 0;
  const levelColor = { good: '#22c55e', medium: '#f59e0b', low: '#ef4444' };
  const color = levelColor[r.level] || '#8892a4';

  let html = `
    <div style="text-align:center;margin-bottom:1.25rem">
      <div style="font-size:3rem;font-weight:900;color:${color};line-height:1">${score}</div>
      <div style="font-size:0.85rem;font-weight:600;color:${color};margin-top:0.25rem">${esc(r.label)}</div>
      <div class="progress-track" style="margin:0.75rem auto;max-width:200px;height:8px">
        <div style="height:100%;width:${score}%;background:${color};border-radius:4px;transition:width 0.5s"></div>
      </div>
    </div>
  `;
  if (r.issues && r.issues.length) {
    html += '<div style="margin-bottom:0.75rem"><div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;color:var(--error);font-weight:700;margin-bottom:0.4rem">🔴 Problèmes</div>';
    r.issues.forEach(i => { html += `<div style="padding:0.4rem 0.6rem;background:rgba(239,68,68,0.08);border-radius:6px;margin-bottom:0.3rem;font-size:0.83rem">❌ ${esc(i)}</div>`; });
    html += '</div>';
  }
  if (r.warnings && r.warnings.length) {
    html += '<div style="margin-bottom:0.75rem"><div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;color:#f59e0b;font-weight:700;margin-bottom:0.4rem">🟡 Avertissements</div>';
    r.warnings.forEach(w => { html += `<div style="padding:0.4rem 0.6rem;background:rgba(245,158,11,0.08);border-radius:6px;margin-bottom:0.3rem;font-size:0.83rem">⚠️ ${esc(w)}</div>`; });
    html += '</div>';
  }
  if (r.ok_points && r.ok_points.length) {
    html += '<div style="margin-bottom:0.75rem"><div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;color:#22c55e;font-weight:700;margin-bottom:0.4rem">🟢 Points positifs</div>';
    r.ok_points.forEach(p => { html += `<div style="padding:0.4rem 0.6rem;background:rgba(34,197,94,0.08);border-radius:6px;margin-bottom:0.3rem;font-size:0.83rem">✓ ${esc(p)}</div>`; });
    html += '</div>';
  }
  if (r.infra_hints && r.infra_hints.length) {
    html += '<div><div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;color:var(--accent);font-weight:700;margin-bottom:0.4rem">💡 Infrastructure</div>';
    r.infra_hints.forEach(h => { html += `<div style="padding:0.5rem 0.6rem;background:rgba(91,141,239,0.06);border-radius:6px;margin-bottom:0.3rem;font-size:0.83rem"><strong>${esc(h.title)}</strong><br><span class="text-muted">${esc(h.detail)}</span></div>`; });
    html += '</div>';
  }
  setHtml('deliverability-body', html);
}

// ─── Tracking ─────────────────────────────────────────────────
async function showTrackingPanel(campaignId) {
  if (!campaignId) return;
  setHtml('tracking-modal-body', '<p class="text-muted">Chargement des données…</p>');
  openModal('modal-tracking');
  try {
    const r = await api('GET', `/api/tracking/${campaignId}`);
    renderTrackingModal(r);
  } catch(e) { setHtml('tracking-modal-body', '<p class="text-muted">Erreur lors du chargement.</p>'); }
}

function renderTrackingModal(r) {
  const openRate  = (r.open_rate  || 0).toFixed(1);
  const clickRate = (r.click_rate || 0).toFixed(1);
  const opens  = r.unique_opens    || 0;
  const clicks = r.unique_clicks   || 0;
  const total  = r.total_tracked  || 0;

  let html = `
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:1rem;margin-bottom:1.25rem">
      <div style="text-align:center;padding:1rem;background:rgba(34,197,94,0.07);border-radius:8px">
        <div style="font-size:2rem;font-weight:800;color:#22c55e">${total}</div>
        <div style="font-size:0.78rem;color:var(--text-muted)">Messages</div>
      </div>
      <div style="text-align:center;padding:1rem;background:rgba(91,141,239,0.07);border-radius:8px">
        <div style="font-size:2rem;font-weight:800;color:#5b8def">${opens}</div>
        <div style="font-size:0.78rem;color:var(--text-muted)">Ouvertures</div>
        <div style="font-size:0.85rem;font-weight:700;color:#5b8def">${openRate}%</div>
      </div>
      <div style="text-align:center;padding:1rem;background:rgba(168,85,247,0.07);border-radius:8px">
        <div style="font-size:2rem;font-weight:800;color:#a855f7">${clicks}</div>
        <div style="font-size:0.78rem;color:var(--text-muted)">Clics</div>
        <div style="font-size:0.85rem;font-weight:700;color:#a855f7">${clickRate}%</div>
      </div>
    </div>
    <div style="margin-bottom:0.75rem">
      <div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:4px"><span>Taux d'ouverture</span><strong style="color:#5b8def">${openRate}%</strong></div>
      <div style="background:rgba(255,255,255,0.06);border-radius:4px;height:6px">
        <div style="height:100%;width:${Math.min(r.open_rate||0,100)}%;background:linear-gradient(90deg,#5b8def,#a855f7);border-radius:4px;transition:width 0.6s"></div>
      </div>
    </div>
    <div style="margin-bottom:1.25rem">
      <div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:4px"><span>Taux de clic</span><strong style="color:#a855f7">${clickRate}%</strong></div>
      <div style="background:rgba(255,255,255,0.06);border-radius:4px;height:6px">
        <div style="height:100%;width:${Math.min(r.click_rate||0,100)}%;background:linear-gradient(90deg,#a855f7,#ec4899);border-radius:4px;transition:width 0.6s"></div>
      </div>
    </div>
  `;
  if (r.top_urls && r.top_urls.length) {
    html += '<div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;font-weight:700;color:var(--text-muted);margin-bottom:0.5rem">🔗 Liens les plus cliqués</div>';
    r.top_urls.slice(0, 5).forEach(u => {
      html += `<div style="display:flex;align-items:center;gap:0.5rem;padding:0.4rem 0;border-bottom:1px solid var(--border)">
        <span style="background:var(--glass);padding:2px 8px;border-radius:4px;font-weight:700;font-size:0.78rem;min-width:24px;text-align:center">${u.cnt}</span>
        <span class="text-muted" style="font-size:0.78rem;word-break:break-all">${esc((u.url||'').substring(0,80))}${(u.url||'').length>80?'…':''}</span>
      </div>`;
    });
  }
  setHtml('tracking-modal-body', html);
}

async function loadGlobalTracking() {
  const el = $('global-tracking-stats');
  if (!el) return;
  try {
    const r = await api('GET', '/api/tracking/global');
    const openRate  = (r.open_rate  || 0).toFixed(1);
    const clickRate = (r.click_rate || 0).toFixed(1);
    el.innerHTML = `
      <div class="stat-card"><div class="stat-label">Messages suivis</div><div class="stat-value">${r.total_tracked || 0}</div></div>
      <div class="stat-card"><div class="stat-label">Ouvertures uniques</div><div class="stat-value" style="color:#5b8def">${r.unique_opens || 0}</div></div>
      <div class="stat-card"><div class="stat-label">Taux d'ouverture</div><div class="stat-value" style="color:#5b8def">${openRate}%</div></div>
      <div class="stat-card"><div class="stat-label">Clics uniques</div><div class="stat-value" style="color:#a855f7">${r.unique_clicks || 0}</div></div>
      <div class="stat-card"><div class="stat-label">Taux de clic</div><div class="stat-value" style="color:#a855f7">${clickRate}%</div></div>
    `;
  } catch(e) { el.innerHTML = '<p class="text-muted text-sm">Données de tracking non disponibles.</p>'; }
}

// ─── Visual Email Builder ─────────────────────────────────────
const BLOCK_TYPES = {
  heading:  { defaultContent: 'Votre titre ici' },
  text:     { defaultContent: 'Écrivez votre texte ici…' },
  button:   { defaultContent: 'Cliquez ici', defaultUrl: 'https://example.com' },
  image:    { defaultContent: '', defaultUrl: 'https://via.placeholder.com/560x200' },
  divider:  { defaultContent: '' },
  spacer:   { defaultContent: '' },
  footer:   { defaultContent: 'Pour ne plus recevoir ces emails, répondez STOP.' },
};

function saveBuilderHistory() {
  state.builderHistory.push(JSON.stringify(state.builderBlocks));
  if (state.builderHistory.length > 20) state.builderHistory.shift();
}

function dragBlock(event, type) {
  state.builderDragging = type;
}

function builderDragOver(e) {
  e.preventDefault();
  const el = $('builder-canvas');
  if (el) el.classList.add('drag-over');
}

function builderDragLeave() {
  const el = $('builder-canvas');
  if (el) el.classList.remove('drag-over');
}

function builderDrop(e) {
  e.preventDefault();
  const el = $('builder-canvas');
  if (el) el.classList.remove('drag-over');
  if (!state.builderDragging) return;
  addBuilderBlock(state.builderDragging);
  state.builderDragging = null;
}

function addBuilderBlock(type) {
  saveBuilderHistory();
  const def = BLOCK_TYPES[type] || {};
  state.builderBlocks.push({
    id: 'b' + Date.now() + Math.random().toString(36).slice(2,6),
    type,
    content: def.defaultContent || '',
    url: def.defaultUrl || '',
  });
  renderBuilderBlocks();
}

function removeBuilderBlock(id) {
  saveBuilderHistory();
  state.builderBlocks = state.builderBlocks.filter(b => b.id !== id);
  renderBuilderBlocks();
}

function moveBuilderBlock(id, dir) {
  const idx = state.builderBlocks.findIndex(b => b.id === id);
  if (idx < 0) return;
  const newIdx = idx + dir;
  if (newIdx < 0 || newIdx >= state.builderBlocks.length) return;
  saveBuilderHistory();
  const blocks = [...state.builderBlocks];
  [blocks[idx], blocks[newIdx]] = [blocks[newIdx], blocks[idx]];
  state.builderBlocks = blocks;
  renderBuilderBlocks();
}

function editBuilderBlock(id, field, value) {
  const block = state.builderBlocks.find(b => b.id === id);
  if (block) block[field] = value;
}

function renderBuilderBlocks() {
  const container = $('builder-blocks');
  if (!container) return;

  container.style.background = state.builderBg;
  if (!state.builderBlocks.length) {
    container.innerHTML = `<div style="text-align:center;padding:2.5rem 1rem;color:var(--text-muted);border:2px dashed var(--border);border-radius:8px;margin:8px">
      <div style="font-size:2rem;margin-bottom:0.5rem">📧</div>
      <div style="font-size:0.85rem">Glissez des blocs ici pour composer votre email</div>
    </div>`;
    return;
  }

  container.innerHTML = state.builderBlocks.map((block) => {
    let inner = '';
    switch(block.type) {
      case 'heading':
        inner = `<h2 contenteditable="true" onblur="editBuilderBlock('${block.id}','content',this.innerText)"
          style="font-family:Arial,sans-serif;color:#1a1a2e;margin:0;font-size:1.4rem;font-weight:700;padding:0.5rem 0;outline:none">${esc(block.content)}</h2>`;
        break;
      case 'text':
        inner = `<p contenteditable="true" onblur="editBuilderBlock('${block.id}','content',this.innerText)"
          style="font-family:Arial,sans-serif;color:#333;margin:0;line-height:1.7;padding:0.25rem 0;outline:none">${esc(block.content)}</p>`;
        break;
      case 'button':
        inner = `<div style="text-align:center;padding:0.75rem 0">
          <a style="display:inline-block;background:linear-gradient(135deg,#5b8def,#a855f7);color:#fff;padding:11px 24px;border-radius:6px;text-decoration:none;font-family:Arial,sans-serif;font-weight:600;cursor:pointer">
            <span contenteditable="true" onblur="editBuilderBlock('${block.id}','content',this.innerText)" style="outline:none">${esc(block.content)}</span>
          </a>
          <div style="margin-top:0.4rem"><input type="text" value="${esc(block.url)}" placeholder="URL…"
            oninput="editBuilderBlock('${block.id}','url',this.value)"
            style="border:1px solid var(--border);background:rgba(255,255,255,0.05);color:var(--text);padding:3px 8px;border-radius:4px;font-size:0.75rem;width:200px"></div>
        </div>`;
        break;
      case 'image':
        inner = `<div style="text-align:center;padding:0.5rem 0">
          <img src="${esc(block.url)}" alt="" style="max-width:100%;border-radius:4px">
          <div style="margin-top:0.4rem"><input type="text" value="${esc(block.url)}" placeholder="URL de l'image"
            oninput="editBuilderBlock('${block.id}','url',this.value);this.parentNode.previousElementSibling.src=this.value"
            style="border:1px solid var(--border);background:rgba(255,255,255,0.05);color:var(--text);padding:3px 8px;border-radius:4px;font-size:0.75rem;width:260px"></div>
        </div>`;
        break;
      case 'divider':
        inner = `<hr style="border:none;border-top:1px solid #ddd;margin:0.75rem 0">`;
        break;
      case 'spacer':
        inner = `<div style="height:2rem;text-align:center;font-size:0.7rem;color:#ccc;line-height:2rem">↕ espace</div>`;
        break;
      case 'footer':
        inner = `<p contenteditable="true" onblur="editBuilderBlock('${block.id}','content',this.innerText)"
          style="font-family:Arial,sans-serif;color:#999;font-size:12px;text-align:center;margin:0;padding:0.25rem 0;outline:none">${esc(block.content)}</p>`;
        break;
    }
    return `<div class="email-block" data-id="${block.id}" style="position:relative;margin:4px 0;border:1px dashed transparent;border-radius:6px;transition:border-color 0.15s" onmouseenter="this.style.borderColor='var(--accent-20,rgba(91,141,239,0.25))'" onmouseleave="this.style.borderColor='transparent'">
      <div style="position:absolute;top:2px;right:2px;display:flex;gap:2px;z-index:10;opacity:0;transition:opacity 0.15s" class="block-ctrl-row"
        onmouseenter="this.style.opacity='1'" onmouseleave="this.style.opacity='0'">
        <button onclick="moveBuilderBlock('${block.id}',-1)" title="Monter" style="background:var(--glass);border:1px solid var(--border);border-radius:3px;padding:2px 5px;cursor:pointer;font-size:10px">↑</button>
        <button onclick="moveBuilderBlock('${block.id}',1)"  title="Descendre" style="background:var(--glass);border:1px solid var(--border);border-radius:3px;padding:2px 5px;cursor:pointer;font-size:10px">↓</button>
        <button onclick="removeBuilderBlock('${block.id}')" title="Supprimer" style="background:rgba(239,68,68,0.15);border:1px solid rgba(239,68,68,0.3);border-radius:3px;padding:2px 5px;cursor:pointer;font-size:10px;color:#ef4444">✕</button>
      </div>
      <div style="padding:8px 10px">${inner}</div>
    </div>`;
  }).join('');

  // Show block-ctrl-row on hover via CSS
  container.querySelectorAll('.email-block').forEach(block => {
    block.addEventListener('mouseenter', () => {
      const ctrlRow = block.querySelector('.block-ctrl-row');
      if (ctrlRow) ctrlRow.style.opacity = '1';
    });
    block.addEventListener('mouseleave', () => {
      const ctrlRow = block.querySelector('.block-ctrl-row');
      if (ctrlRow) ctrlRow.style.opacity = '0';
    });
  });
}

function builderUndo() {
  if (!state.builderHistory.length) { toast('Rien à annuler.', 'info'); return; }
  state.builderBlocks = JSON.parse(state.builderHistory.pop());
  renderBuilderBlocks();
  toast('Annulé.', 'info', 1500);
}

function setBuilderBg(color) {
  state.builderBg = color;
  const el = $('builder-blocks');
  if (el) el.style.background = color;
}

function previewBuilderEmail() {
  if (!state.builderBlocks.length) { toast('Ajoutez des blocs d\'abord.', 'warning'); return; }
  exportBuilderToHtml();
  setTimeout(openPreviewModal, 50);
}

function exportBuilderToHtml() {
  if (!state.builderBlocks.length) { toast('Ajoutez des blocs avant d\'exporter.', 'warning'); return; }
  let innerHtml = '';
  state.builderBlocks.forEach(block => {
    switch(block.type) {
      case 'heading': innerHtml += `<h2 style="font-family:Arial,sans-serif;color:#1a1a2e;margin:0 0 1rem;font-size:1.4rem;font-weight:700">${block.content}</h2>`; break;
      case 'text':    innerHtml += `<p style="font-family:Arial,sans-serif;color:#333;margin:0 0 1rem;line-height:1.7">${block.content}</p>`; break;
      case 'button':  innerHtml += `<div style="text-align:center;margin:1.5rem 0"><a href="${block.url}" style="display:inline-block;background:linear-gradient(135deg,#5b8def,#a855f7);color:#fff;padding:12px 28px;border-radius:6px;text-decoration:none;font-family:Arial,sans-serif;font-weight:600">${block.content}</a></div>`; break;
      case 'image':   innerHtml += `<div style="text-align:center;margin:1rem 0"><img src="${block.url}" alt="" style="max-width:100%;border-radius:4px"></div>`; break;
      case 'divider': innerHtml += `<hr style="border:none;border-top:1px solid #e0e0e0;margin:1.5rem 0">`; break;
      case 'spacer':  innerHtml += `<div style="height:2rem"></div>`; break;
      case 'footer':  innerHtml += `<p style="font-family:Arial,sans-serif;color:#999;font-size:12px;text-align:center;margin:1rem 0 0">${block.content}</p>`; break;
    }
  });
  const html = `<div style="max-width:600px;margin:0 auto;padding:24px;background:${state.builderBg};font-family:Arial,sans-serif">${innerHtml}</div>`;
  const bodyHtmlEl = $('body-html');
  if (bodyHtmlEl) {
    bodyHtmlEl.value = html;
    state.body_html = html;
    bodyHtmlEl.dispatchEvent(new Event('input'));
  }
  switchEditor('html');
  toast('HTML généré !', 'success');
}

// ─── Modèles (Templates) ──────────────────────────────────────
let _allTemplates = [];

async function loadTemplates() {
  const el = $('templates-grid');
  if (!el) return;
  el.innerHTML = '<p class="text-muted">Chargement…</p>';
  try {
    _allTemplates = (await api('GET', '/api/templates')).templates;
    renderTemplateGrid(_allTemplates);
    populateTemplateCategoryFilter(_allTemplates);
  } catch(e) { el.innerHTML = '<p class="text-muted">Erreur lors du chargement.</p>'; }
}

function populateTemplateCategoryFilter(templates) {
  const container = $('templates-filter');
  if (!container) return;
  const cats = [...new Set(templates.map(t => t.category))];
  container.innerHTML = [{ value: '', label: 'Tous' }, ...cats.map(c => ({ value: c, label: c }))]
    .map(c => `<button class="btn btn-ghost btn-sm ${c.value === '' ? 'active' : ''}" onclick="filterTemplatesByCategory('${c.value}', this)">${esc(c.label)}</button>`)
    .join('');
}

function filterTemplatesByCategory(cat, btn) {
  document.querySelectorAll('#templates-filter .btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  const filtered = cat ? _allTemplates.filter(t => t.category === cat) : _allTemplates;
  renderTemplateGrid(filtered);
}

function renderTemplateGrid(templates) {
  const el = $('templates-grid');
  if (!el) return;
  if (!templates.length) { el.innerHTML = '<p class="text-muted">Aucun modèle trouvé.</p>'; return; }
  el.innerHTML = templates.map(t => `
    <div class="template-card" onclick="useTemplate('${t.id}')">
      <div class="template-card-emoji">${t.emoji || '📧'}</div>
      <div class="template-card-name">${esc(t.name)}</div>
      <div class="template-card-cat">${esc(t.category)}</div>
      <div class="template-card-desc">${esc(t.description)}</div>
      <button class="btn btn-primary btn-sm" style="margin-top:0.75rem;width:100%">Utiliser →</button>
    </div>
  `).join('');
}

async function useTemplate(id) {
  try {
    const t = await api('GET', `/api/templates/${id}`);
    setVal('subject', t.subject || '');
    setVal('body-text', t.body_text || '');
    setVal('body-html', t.body_html || '');
    state.subject   = t.subject   || '';
    state.body_text = t.body_text || '';
    state.body_html = t.body_html || '';
    state._textManual = false;
    rteLoadFromState();
    scheduleAutosave();
    showView('dashboard');
    toast(`Modèle « ${t.name} » chargé !`, 'success');
  } catch(e) { toast('Erreur lors du chargement.', 'error'); }
}

// ─── Brouillons ───────────────────────────────────────────────
async function saveDraft() {
  const data = {
    id: state.currentDraftId || null,
    name: state.campaign_name || `Brouillon ${new Date().toLocaleDateString('fr-FR')}`,
    sender_id: state.sender_id,
    subject: state.subject,
    body_text: state.body_text,
    body_html: state.body_html,
    delay: state.delay,
    attachments: state.attachments,
    signature_id: state.signature_id,
  };
  try {
    const res = await api('POST', '/api/drafts', data);
    if (res.ok) { state.currentDraftId = res.draft.id; toast('Brouillon sauvegardé.', 'success'); }
  } catch(e) { toast('Erreur lors de la sauvegarde.', 'error'); }
}

async function openDraftsModal() {
  openModal('modal-drafts');
  const container = $('drafts-list');
  if (!container) return;
  container.innerHTML = '<p class="text-muted">Chargement…</p>';
  const drafts = await api('GET', '/api/drafts');
  if (!drafts.length) { container.innerHTML = '<p class="text-muted">Aucun brouillon.</p>'; return; }
  container.innerHTML = drafts.map(d => `
    <div style="display:flex;align-items:center;justify-content:space-between;padding:0.65rem 0;border-bottom:1px solid var(--border)">
      <div>
        <div style="font-weight:600">${esc(d.name)}</div>
        <div class="text-muted" style="font-size:0.78rem">${esc(d.subject || 'Pas d\'objet')} · ${new Date(d.updated_at).toLocaleString('fr-FR')}</div>
      </div>
      <div style="display:flex;gap:0.4rem">
        <button class="btn btn-ghost btn-sm" onclick="loadDraft('${d.id}')">Charger</button>
        <button class="btn btn-danger btn-sm" onclick="deleteDraft('${d.id}',this)">✕</button>
      </div>
    </div>
  `).join('');
}

async function loadDraft(id) {
  const d = await api('GET', `/api/drafts/${id}`);
  if (!d.id) return;
  state.currentDraftId = d.id;
  state.campaign_name  = d.name || '';
  state.sender_id      = d.sender_id || '';
  state.subject        = d.subject || '';
  state.body_text      = d.body_text || '';
  state.body_html      = d.body_html || '';
  state.delay          = d.delay || 5;
  setVal('subject', d.subject);
  setVal('body-text', d.body_text);
  setVal('body-html', d.body_html);
  state._textManual = false;
  state.attachments = Array.isArray(d.attachments) ? d.attachments : [];
  rteLoadFromState();
  syncAttachmentsWithServer();
  selectSignature(d.signature_id || '');
  setVal('delay-input', d.delay);
  setVal('campaign-name', d.name);
  setVal('sender-select', d.sender_id);
  closeModal('modal-drafts');
  toast('Brouillon chargé.', 'success');
}

async function deleteDraft(id, btn) {
  btn.disabled = true;
  await api('DELETE', `/api/drafts/${id}`);
  btn.closest('div[style]').remove();
  toast('Brouillon supprimé.', 'info');
}

// ─── Pièces jointes : voir editor.js ───────────────────────────

// ─── Prévisualisation ──────────────────────────────────────────
async function openPreviewModal() {
  const res = await api('POST', '/api/preview', { subject: state.subject, body_text: state.body_text, body_html: state.body_html, sender_id: state.sender_id, signature_id: state.signature_id });
  if (!res.ok) { toast('Aucun CSV chargé pour la prévisualisation.', 'warning'); return; }
  const subjEl = $('preview-subject'); if (subjEl) subjEl.textContent = res.subject || '(vide)';
  const iframe  = $('preview-iframe');
  if (iframe && res.body_html) { iframe.srcdoc = res.body_html; switchPreviewTab('html'); }
  else switchPreviewTab('text');
  const textEl = $('preview-text-content'); if (textEl) textEl.textContent = res.body_text || '';
  openModal('modal-preview');
}

function switchPreviewTab(tab) {
  const hp = $('preview-html-panel'), tp = $('preview-text-panel');
  if (hp) hp.style.display = tab === 'html' ? '' : 'none';
  if (tp) tp.style.display = tab === 'text' ? '' : 'none';
  document.querySelectorAll('#modal-preview .tab').forEach(b => {
    b.classList.toggle('active', b.textContent.toLowerCase().includes(tab === 'html' ? 'html' : 'texte'));
  });
}

// ─── Planification ─────────────────────────────────────────────
function openScheduleModal() {
  const dt = new Date(Date.now() + 3600000);
  const local = new Date(dt - dt.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  setVal('schedule-datetime', local);
  loadScheduled();
  openModal('modal-schedule');
}

async function scheduleCampaign() {
  const dtEl = $('schedule-datetime');
  if (!dtEl || !dtEl.value) { toast('Date requise.', 'error'); return; }
  const payload = { ...campaignPayload(), run_at: new Date(dtEl.value).toISOString() };
  const res = await api('POST', '/api/scheduled', payload);
  if (res.ok) { toast(res.message, 'success'); closeModal('modal-schedule'); }
  else toast(res.message, 'error');
}

// ─── Test email ────────────────────────────────────────────────
function openTestModal() { openModal('modal-test'); }

async function sendTestEmail() {
  const addrEl = $('test-address');
  const addr = addrEl ? addrEl.value.trim() : '';
  if (!addr) { toast('Adresse de test requise.', 'error'); return; }
  if (!state.sender_id) { toast('Veuillez sélectionner un expéditeur.', 'error'); return; }
  toast('Envoi en cours…', 'info');
  const res = await api('POST', '/api/campaign/test', {
    sender_id: state.sender_id, test_address: addr,
    subject: state.subject, body_text: state.body_text,
    body_html: state.body_html, attachments: state.attachments, signature_id: state.signature_id,
  });
  toast(res.message, res.ok ? 'success' : 'error', 6000);
  if (res.ok) closeModal('modal-test');
}

// ─── Campagne ──────────────────────────────────────────────────
async function startCampaign(checkResume = true) {
  closeModal('modal-resume');
  if (!state.sender_id) { toast('Veuillez sélectionner un expéditeur.', 'error'); return; }
  if (!state.csv)       { toast('Veuillez importer un fichier CSV.', 'error'); return; }
  if (!state.subject.trim()) { toast('L\'objet du message est vide.', 'error'); return; }
  if (!state.body_text.trim() && !state.body_html.trim()) { toast('Le message est vide : rédigez votre texte avant d\'envoyer.', 'error'); return; }

  if (checkResume) {
    const campaigns = await api('GET', '/api/campaigns');
    const incomplete = campaigns.filter(c => c.status === 'stopped');
    if (incomplete.length) {
      const last = incomplete[0];
      state._pendingResumeId = last.id;
      const infoEl = $('resume-info');
      if (infoEl) infoEl.innerHTML = `
        <div style="font-weight:600">${esc(last.name)}</div>
        <div class="text-muted" style="font-size:0.82rem;margin-top:0.25rem">
          ${last.sent || 0} envoyé(s) / ${last.total || '?'} · ${new Date(last.created_at).toLocaleString('fr-FR')}
        </div>
      `;
      openModal('modal-resume');
      return;
    }
  }
  _doStartCampaign(null);
}

function resumeCampaign() {
  closeModal('modal-resume');
  _doStartCampaign(state._pendingResumeId);
  state._pendingResumeId = null;
}

function campaignPayload() {
  const checkList = $('sender-check-list');
  const rotation = checkList && checkList.style.display !== 'none' && state.sender_ids.length > 1;
  return {
    sender_id: state.sender_id, sender_ids: rotation ? state.sender_ids : [], email_col: state.email_col,
    subject: state.subject, body_text: state.body_text, body_html: state.body_html,
    delay: state.delay, rate_limit: state.rate_limit, campaign_name: state.campaign_name,
    attachments: state.attachments, signature_id: state.signature_id, tracking_enabled: state.tracking_enabled,
  };
}

async function _doStartCampaign(resumeId) {
  const payload = { ...campaignPayload(), resume_campaign_id: resumeId };
  const res = await api('POST', '/api/campaign/start', payload);
  if (!res.ok) {
    if (res.need_verify) {
      toast(res.message, 'warning', 8000);
      showView('verification');
    } else {
      toast(res.message, 'error');
    }
    return;
  }
  toast(res.message, 'success');
  const btnSend = $('btn-send'); if (btnSend) btnSend.disabled = true;
  showProgressPanel();
  startPolling();
}

async function stopCampaign() {
  await api('POST', '/api/campaign/stop');
  toast('Arrêt demandé…', 'warning');
}

function showProgressPanel() {
  show('progress-panel');
  state.lastLogCount = 0;
  setHtml('campaign-log', '');
  const bar = $('progress-bar'); if (bar) bar.style.width = '0%';
  ['ps-current','ps-success','ps-failed','ps-total'].forEach(id => setText(id, '0'));
  show('pulse-dot');
  show('btn-stop');
}

function startPolling() {
  if (state.pollTimer) clearInterval(state.pollTimer);
  state.pollTimer = setInterval(pollCampaign, 1000);
}

async function pollCampaign() {
  try {
    const s = await api('GET', '/api/campaign/status');
    const total = s.total || 1;
    const pct   = Math.round((s.current / total) * 100);

    const bar = $('progress-bar'); if (bar) bar.style.width = pct + '%';
    setText('ps-current', s.current || 0);
    setText('ps-success',  s.success || 0);
    setText('ps-failed',   s.failed  || 0);
    setText('ps-total',    s.total   || 0);

    // Logs temps réel
    const log = $('campaign-log');
    if (log) {
      const entries = s.log || [];
      if (entries.length > state.lastLogCount) {
        for (let i = state.lastLogCount; i < entries.length; i++) {
          const e = entries[i];
          const div = document.createElement('div');
          div.className = `log-entry ${e.type}`;
          div.innerHTML = `<span class="log-time">${esc(e.time)}</span><span>${esc(e.message)}</span>`;
          log.appendChild(div);
        }
        log.scrollTop = log.scrollHeight;
        state.lastLogCount = entries.length;
      }
    }

    setText('progress-campaign-name', s.name || 'Campagne en cours');
    const note = $('progress-note');
    if (note) {
      note.style.display = s.status === 'paused' || s.status === 'error' ? '' : 'none';
      note.textContent = s.status === 'paused'
        ? `En pause : ${s.note}. Reprise automatique le ${new Date(s.resume_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}, si l'application est ouverte. ${s.pending} email(s) restant(s).`
        : (s.note || '');
    }
    const btnSend = $('btn-send'); if (btnSend) btnSend.disabled = s.running;
    // Une pause peut durer 24 h : on garde le suivi, plus lentement
    if (state.pollTimer) { clearInterval(state.pollTimer); state.pollTimer = null; }
    if (s.running || s.status === 'queued' || s.status === 'paused') {
      state.pollTimer = setInterval(pollCampaign, s.running ? 1000 : 5000);
      return;
    }
    const btnStop = $('btn-stop'); if (btnStop) btnStop.style.display = 'none';
    hide('pulse-dot');
    if (s.status === 'completed') {
      const text = `Campagne terminée : ${s.success} succès, ${s.failed} échec(s).`;
      if ('Notification' in window && Notification.permission === 'granted') new Notification('Pli Volant', { body: text, icon: '/static/icons/icon-192.png' });
      toast(text, 'success', 8000);
      openReport(s.campaign_id);
    } else if (s.note) toast(s.note, 'warning', 8000);
  } catch(e) {}
}

// ─── Historique ────────────────────────────────────────────────
async function loadCampaigns() {
  const campaigns = await api('GET', '/api/campaigns');
  const el = $('campaigns-list');
  if (!el) return;
  if (!campaigns.length) { el.innerHTML = '<p class="text-muted">Aucune campagne enregistrée.</p>'; return; }
  el.innerHTML = campaigns.map(c => {
    const pct = c.total > 0 ? Math.round((c.sent / c.total) * 100) : 0;
    return `
    <div class="campaign-row" data-id="${esc(c.id)}" data-name="${esc(c.name)}" onclick="openReport(this.dataset.id)">
      <div class="campaign-row-name">${esc(c.name)}</div>
      <div class="campaign-row-meta">${new Date(c.created_at).toLocaleString('fr-FR')}</div>
      <div class="campaign-row-stats">
        <span>✓ ${c.sent||0}</span><span>✗ ${c.failed||0}</span><span>${pct}%</span>
      </div>
      <span class="status-badge s-${c.status}" title="${esc(c.note || '')}">${statusLabel(c.status)}</span>
      <div class="campaign-row-actions" onclick="event.stopPropagation()">
        <button class="btn btn-primary btn-sm" onclick="openReport('${c.id}')">Bilan</button>
        <button class="btn btn-ghost btn-sm" onclick="const r=this.closest('.campaign-row');showCampaignLogs(r.dataset.id,r.dataset.name)">Journal</button>
        <button class="btn btn-ghost btn-sm" onclick="exportLogs('${c.id}')">CSV</button>
        <button class="btn btn-danger btn-sm" onclick="deleteCampaign('${c.id}')" aria-label="Supprimer">✕</button>
      </div>
    </div>`;
  }).join('');
}

async function showCampaignLogs(id, name) {
  state.selectedCampaignId = id;
  setText('logs-panel-title', name);
  show('logs-panel');
  const logs = await api('GET', `/api/logs?campaign_id=${id}&limit=1000`);
  const tbody = $('logs-tbody');
  if (!tbody) return;
  tbody.innerHTML = logs.map(l => `
    <tr>
      <td>${new Date(l.sent_at).toLocaleTimeString('fr-FR')}</td>
      <td>${esc(l.recipient)}</td>
      <td title="${esc(l.subject)}">${esc((l.subject||'').substring(0,40))}${(l.subject||'').length>40?'…':''}</td>
      <td>${esc(l.sender_email || '')}</td>
      <td><span class="status-badge s-${l.status}">${statusLabel(l.status)}</span></td>
      <td class="text-muted" title="${esc(l.error_message||'')}">${esc((l.error_message||'').substring(0,40))}${(l.error_message||'').length>40?'…':''}</td>
    </tr>
  `).join('');
  const panel = $('logs-panel');
  if (panel) panel.scrollIntoView({ behavior: 'smooth' });
}

function closeLogsPanel() {
  hide('logs-panel');
  state.selectedCampaignId = null;
}

async function deleteCampaign(id) {
  if (!confirm('Supprimer cette campagne et tous ses logs ?')) return;
  const res = await api('DELETE', `/api/campaigns/${id}`);
  toast(res.ok ? 'Campagne supprimée.' : res.message, res.ok ? 'info' : 'error');
  loadCampaigns();
}

function exportLogs(campaignId = null) {
  const url = '/api/logs/export' + (campaignId ? `?campaign_id=${campaignId}` : '');
  window.open(url, '_blank');
}

// ─── Statistiques ──────────────────────────────────────────────
async function loadStats() {
  const stats = await api('GET', '/api/stats');
  const cards = $('stats-cards');
  if (cards) {
    cards.innerHTML = `
      <div class="stat-card"><div class="stat-label">Campagnes</div><div class="stat-value">${stats.total_campaigns||0}</div></div>
      <div class="stat-card"><div class="stat-label">Emails envoyés</div><div class="stat-value">${stats.total_sent||0}</div></div>
      <div class="stat-card"><div class="stat-label">Succès</div><div class="stat-value text-success">${stats.total_success||0}</div></div>
      <div class="stat-card"><div class="stat-label">Échecs</div><div class="stat-value text-error">${stats.total_failed||0}</div></div>
      <div class="stat-card"><div class="stat-label">Taux de réussite</div><div class="stat-value" style="color:var(--accent)">${stats.success_rate||0}%</div></div>
    `;
  }
  drawDonut(stats.status_counts || {});
  drawBarChart(stats.recent_campaigns || []);
  loadGlobalTracking();
}

function drawDonut(counts) {
  const colors = { success: '#22c55e', error: '#ef4444', auth_error: '#ef4444', rejected: '#f97316', invalid_email: '#f59e0b', pending: '#8892a4' };
  const svg = $('donut-chart'), legend = $('donut-legend');
  if (!svg) return;
  const total = Object.values(counts).reduce((s,v) => s+v, 0);
  if (!total) { svg.innerHTML = '<text x="110" y="115" text-anchor="middle" fill="#8892a4" font-size="14">Aucune donnée</text>'; return; }
  const cx = 110, cy = 110, r = 80, ir = 50;
  let startAngle = -Math.PI / 2, paths = '', legends = [];
  Object.entries(counts).forEach(([status, count]) => {
    if (!count) return;
    const angle = (count / total) * 2 * Math.PI;
    const x1 = cx + r*Math.cos(startAngle), y1 = cy + r*Math.sin(startAngle);
    const x2 = cx + r*Math.cos(startAngle+angle), y2 = cy + r*Math.sin(startAngle+angle);
    const xi1 = cx + ir*Math.cos(startAngle), yi1 = cy + ir*Math.sin(startAngle);
    const xi2 = cx + ir*Math.cos(startAngle+angle), yi2 = cy + ir*Math.sin(startAngle+angle);
    const large = angle > Math.PI ? 1 : 0;
    const color = colors[status] || '#4f7cff';
    paths += `<path d="M${x1},${y1} A${r},${r} 0 ${large},1 ${x2},${y2} L${xi2},${yi2} A${ir},${ir} 0 ${large},0 ${xi1},${yi1} Z" fill="${color}" opacity="0.85"/>`;
    legends.push(`<div class="legend-item"><div class="legend-dot" style="background:${color}"></div>${statusLabel(status)} (${count})</div>`);
    startAngle += angle;
  });
  svg.innerHTML = paths + `<text x="${cx}" y="${cy+6}" text-anchor="middle" fill="#e8eaf0" font-size="22" font-weight="bold">${total}</text>`;
  if (legend) legend.innerHTML = legends.join('');
}

function drawBarChart(campaigns) {
  const svg = $('bar-chart'); if (!svg) return;
  if (!campaigns.length) { svg.innerHTML = '<text x="200" y="100" text-anchor="middle" fill="#8892a4" font-size="14">Aucune campagne</text>'; return; }
  const W = 400, H = 200, pad = 40;
  const bw = Math.min(40, (W - pad*2) / campaigns.length - 6);
  const max = Math.max(...campaigns.map(c => (c.sent||0) + (c.failed||0)), 1);
  const barH = H - pad * 2;
  let bars = '';
  campaigns.slice().reverse().forEach((c, i) => {
    const x = pad + i * ((W - pad*2) / campaigns.length);
    const sh = Math.round(((c.sent||0) / max) * barH);
    const fh = Math.round(((c.failed||0) / max) * barH);
    bars += `<rect x="${x}" y="${H-pad-sh}" width="${bw}" height="${sh}" fill="#22c55e" opacity="0.8" rx="3"/>`;
    if (fh) bars += `<rect x="${x}" y="${H-pad-sh-fh}" width="${bw}" height="${fh}" fill="#ef4444" opacity="0.7" rx="3"/>`;
    bars += `<text x="${x+bw/2}" y="${H-pad+14}" text-anchor="middle" fill="#8892a4" font-size="9">${esc((c.name||'').substring(0,8))}</text>`;
  });
  svg.innerHTML = bars;
}

// ─── Liste noire ───────────────────────────────────────────────
async function loadBlacklist() {
  const data = await api('GET', '/api/blacklist');
  state.blacklistAll = data.emails || [];
  setText('blacklist-count', `${data.count || 0} adresse(s) bloquée(s)`);
  renderBlacklistItems(state.blacklistAll);
}

function renderBlacklistItems(emails) {
  const tbody = $('blacklist-tbody');
  const emptyEl = $('blacklist-empty');
  if (!tbody) {
    // Fallback: simple list div
    const el = $('blacklist-list');
    if (el) {
      if (!emails.length) { el.innerHTML = '<p class="text-muted">Aucune adresse.</p>'; return; }
      el.innerHTML = emails.map(e => `<div class="bl-item"><span>${esc(e)}</span><button class="btn btn-danger btn-sm" data-email="${esc(e)}" onclick="removeFromBlacklist(this.dataset.email)">Retirer</button></div>`).join('');
    }
    return;
  }
  if (!emails.length) {
    tbody.innerHTML = '';
    if (emptyEl) emptyEl.style.display = '';
    return;
  }
  if (emptyEl) emptyEl.style.display = 'none';
  tbody.innerHTML = emails.map(e => `
    <tr>
      <td>${esc(e)}</td>
      <td><button class="btn btn-danger btn-sm" data-email="${esc(e)}" onclick="removeFromBlacklist(this.dataset.email)">Retirer</button></td>
    </tr>
  `).join('');
}

function filterBlacklist(query) {
  const filtered = state.blacklistAll.filter(e => e.toLowerCase().includes(query.toLowerCase()));
  renderBlacklistItems(filtered);
}

function openBlacklistAdd() {
  setVal('blacklist-new-email', '');
  openModal('modal-blacklist-add');
}
function openAddBlacklistModal() { openBlacklistAdd(); }

async function addToBlacklist() {
  const emailEl = $('blacklist-new-email');
  const email = emailEl ? emailEl.value.trim() : '';
  if (!email) { toast('Adresse requise.', 'error'); return; }
  const res = await api('POST', '/api/blacklist', { email });
  if (res.ok) { toast('Adresse ajoutée.', 'success'); closeModal('modal-blacklist-add'); loadBlacklist(); }
  else toast(res.message, 'error');
}
function addBlacklist() { return addToBlacklist(); }

async function removeFromBlacklist(email) {
  await api('DELETE', `/api/blacklist/${encodeURIComponent(email)}`);
  toast('Adresse retirée.', 'info');
  loadBlacklist();
}

function openBlacklistImport() {
  openModal('modal-blacklist-import');
}

async function importBlacklist(inputOrFile) {
  const file = inputOrFile instanceof HTMLInputElement ? inputOrFile.files[0] : inputOrFile;
  if (!file) return;
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch('/api/blacklist/import', { method: 'POST', body: fd });
  const data = await res.json();
  toast(`${data.added} adresse(s) importée(s). Total : ${data.total}`, 'success');
  const inp = $('blacklist-import-file'); if (inp) inp.value = '';
  closeModal('modal-blacklist-import');
  loadBlacklist();
}

// ─── Paramètres ────────────────────────────────────────────────
async function loadSettings() {
  const cfg = await api('GET', '/api/settings');
  setVal('settings-appname', cfg.app_name);
  setVal('settings-delay', cfg.default_delay || 5);
  setVal('settings-rate',  cfg.rate_limit_per_hour || 0);
  setVal('settings-daily', cfg.daily_limit || 100);
  $('settings-unsubscribe').checked = cfg.unsubscribe_enabled !== false;
  setVal('settings-relay', cfg.relay_url || '');

  const vbsCheckbox = $('settings-verify-before-send');
  if (vbsCheckbox) vbsCheckbox.checked = !!cfg.verify_before_send;

  const logoutBtn = $('btn-logout');
  if (logoutBtn) logoutBtn.style.display = cfg.auth_enabled ? '' : 'none';
  loadScheduled();
}

async function saveSettings() {
  const data = {
    app_name: $('settings-appname') ? $('settings-appname').value.trim() : '',
    default_delay: $('settings-delay') ? parseInt($('settings-delay').value) : 5,
    rate_limit_per_hour: $('settings-rate') ? parseInt($('settings-rate').value) : 0,
    daily_limit: parseInt($('settings-daily').value) || 100,
    unsubscribe_enabled: $('settings-unsubscribe').checked,
  };
  const res = await api('PUT', '/api/settings', data);
  toast(res.message || 'Paramètres enregistrés.', res.ok !== false ? 'success' : 'error');
  const delayEl = $('delay-input'), rateEl = $('rate-limit-input');
  if (delayEl) delayEl.value = data.default_delay;
  if (rateEl)  rateEl.value  = data.rate_limit_per_hour;
  state.delay      = data.default_delay;
  state.rate_limit = data.rate_limit_per_hour;
}

async function savePassword() {
  const pw  = $('settings-pw')  ? $('settings-pw').value  : '';
  const pw2 = $('settings-pw2') ? $('settings-pw2').value : '';
  if (!pw) { toast('Mot de passe requis.', 'error'); return; }
  if (pw !== pw2) { toast('Les mots de passe ne correspondent pas.', 'error'); return; }
  const res = await api('PUT', '/api/settings', { new_password: pw });
  toast(res.message || 'Mot de passe défini.', 'success');
  setVal('settings-pw', ''); setVal('settings-pw2', '');
  const logoutBtn = $('btn-logout'); if (logoutBtn) logoutBtn.style.display = '';
}

async function disableAuth() {
  if (!confirm('Désactiver la protection par mot de passe ?')) return;
  await api('PUT', '/api/settings', { disable_auth: true });
  toast('Protection désactivée.', 'info');
  const logoutBtn = $('btn-logout'); if (logoutBtn) logoutBtn.style.display = 'none';
}

async function saveVerifySettings() {
  const checked = $('settings-verify-before-send') ? $('settings-verify-before-send').checked : false;
  const res = await api('PUT', '/api/settings', { verify_before_send: checked });
  toast(res.message || 'Paramètre enregistré.', res.ok !== false ? 'success' : 'error');
}

async function logout() {
  await api('POST', '/api/auth/logout');
  window.location.href = '/login';
}

// ─── Campagnes planifiées ──────────────────────────────────────
async function loadScheduled() {
  const items = await api('GET', '/api/scheduled');
  const el    = $('scheduled-list');
  if (!el) return;
  if (!items.length) { el.innerHTML = '<p class="text-muted" style="font-size:0.85rem">Aucune campagne planifiée.</p>'; return; }
  el.innerHTML = items.map(i => `
    <div class="scheduled-row">
      <div style="flex:1;min-width:0"><strong>${esc(i.name)}</strong><br><span class="text-xs text-muted">${i.total} contact(s)</span></div>
      <input type="datetime-local" class="form-input" aria-label="Date d'envoi" style="width:auto" value="${i.run_at.slice(0, 16)}" onchange="moveScheduled('${i.id}', this.value)">
      <button class="btn btn-danger btn-sm" onclick="cancelScheduled('${i.id}')">Annuler</button>
    </div>
  `).join('');
}

async function moveScheduled(id, value) {
  if (!value) return;
  const res = await api('PUT', `/api/scheduled/${id}`, { run_at: new Date(value).toISOString() });
  toast(res.message, res.ok ? 'success' : 'error');
  loadScheduled();
}

async function cancelScheduled(id) {
  await api('DELETE', `/api/scheduled/${id}`);
  toast('Campagne planifiée annulée.', 'info');
  loadScheduled();
}

// ─── Liaison champs → état ────────────────────────────────────
function bindFields() {
  const bindings = [
    ['subject', 'subject'], ['body-text', 'body_text'], ['body-html', 'body_html'],
    ['delay-input', 'delay'], ['rate-limit-input', 'rate_limit'], ['campaign-name', 'campaign_name'],
  ];
  bindings.forEach(([id, key]) => {
    const el = $(id);
    if (el) el.addEventListener('input', () => { state[key] = el.value; });
  });
  ['subject', 'body-html', 'campaign-name'].forEach(id => { const el = $(id); if (el) el.addEventListener('input', scheduleAutosave); });
  const bt = $('body-text');
  if (bt) bt.addEventListener('input', () => { state._textManual = true; scheduleAutosave(); });
  const sel = $('sender-select');
  if (sel) sel.addEventListener('change', () => { state.sender_id = sel.value; });
  const emailCol = $('email-col-select');
  if (emailCol) emailCol.addEventListener('change', () => { state.email_col = emailCol.value; });
  const trackToggle = $('tracking-toggle');
  if (trackToggle) trackToggle.addEventListener('change', () => { state.tracking_enabled = trackToggle.checked; });
}

// ─── Initialisation ───────────────────────────────────────────
async function init() {
  if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/sw.js').catch(() => {}); }
  if ('Notification' in window && Notification.permission === 'default') { Notification.requestPermission(); }

  bindFields();
  renderBuilderBlocks();
  refreshVariableSelect();
  const restored = restoreLocalCompose();
  rteInit();
  await syncAttachmentsWithServer();
  if (restored) toast('Votre message en cours a été restauré.', 'info', 3000);
  await loadSenders();
  await loadSignatures();

  try {
    const cfg = await api('GET', '/api/settings');
    const delay = cfg.default_delay || 5, rate = cfg.rate_limit_per_hour || 0;
    setVal('delay-input', delay); setVal('rate-limit-input', rate);
    state.delay = delay; state.rate_limit = rate;
    refreshTrackingToggle(cfg.relay_enabled);
    const logoutBtn = $('btn-logout'); if (logoutBtn && cfg.auth_enabled) logoutBtn.style.display = '';
  } catch(e) {}

  try {
    const s = await api('GET', '/api/campaign/status');
    if (s.running || s.status === 'paused' || s.status === 'queued') { showProgressPanel(); startPolling(); }
  } catch(e) {}

  try {
    const csvInfo = await api('GET', '/api/csv/info');
    if (csvInfo.loaded) {
      state.csv = csvInfo;
      state.email_col = csvInfo.email_col;
      renderCsvLoaded({ ...csvInfo, encoding: csvInfo.encoding || 'UTF-8', separator: csvInfo.separator || ',' });
    }
  } catch(e) {}
}

document.addEventListener('DOMContentLoaded', init);

// ═══════════════════════════════════════════════════════════
// MODULE EXTRACTION
// ═══════════════════════════════════════════════════════════

let _extractionPollTimer = null;
let _currentExtractionSessionId = null;
let _extractionRunning = false;

// ─── Init de l'onglet ────────────────────────────────────────────────────────

async function initExtractionView() {
  await checkExtractionDeps();
  await loadExtractionSessions();
}

async function checkExtractionDeps() {
  try {
    const r = await fetch('/api/extraction/deps');
    const d = await r.json();
    const alert = document.getElementById('extraction-deps-alert');
    if (d.missing && d.missing.length > 0) {
      document.getElementById('extraction-deps-list').textContent = d.missing.join(', ');
      alert.style.display = 'block';
    } else {
      alert.style.display = 'none';
    }
  } catch(e) {}
}

async function installExtractionDeps() {
  const statusEl = document.getElementById('extraction-install-status');
  statusEl.textContent = '⏳ Installation en cours… (peut prendre 30-60 secondes)';
  try {
    const r = await fetch('/api/extraction/install', { method: 'POST' });
    const d = await r.json();
    if (d.ok) {
      statusEl.textContent = '✅ ' + d.message;
      document.getElementById('extraction-deps-alert').style.display = 'none';
    } else {
      statusEl.textContent = '❌ Erreur : ' + d.message;
    }
  } catch(e) {
    statusEl.textContent = '❌ Erreur réseau.';
  }
}

// ─── Contrôles ───────────────────────────────────────────────────────────────

function toggleCrawlOptions() {
  const checked = document.getElementById('extraction-crawl').checked;
  document.getElementById('extraction-maxpages-group').style.display = checked ? 'flex' : 'none';
}

async function startExtraction() {
  const urls = document.getElementById('extraction-urls').value.trim();
  if (!urls) { toast('Entrez au moins une URL.', 'error'); return; }

  const payload = {
    urls,
    profile:        document.getElementById('extraction-profile').value,
    min_confidence: parseInt(document.getElementById('extraction-confidence').value),
    crawl:          document.getElementById('extraction-crawl').checked,
    max_pages:      parseInt(document.getElementById('extraction-maxpages').value || 10),
    verify_mx:      document.getElementById('extraction-mx').checked,
    name:           document.getElementById('extraction-name').value.trim(),
  };

  try {
    const r = await fetch('/api/extraction/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!d.ok) {
      // Dépendances manquantes ?
      if (d.missing_deps) {
        document.getElementById('extraction-deps-list').textContent = d.missing_deps.join(', ');
        document.getElementById('extraction-deps-alert').style.display = 'block';
      }
      toast(d.message, 'error');
      return;
    }
    _currentExtractionSessionId = d.session_id;
    _extractionRunning = true;
    showExtractionProgress();
    startExtractionPoll();
    toast(d.message, 'success');
  } catch(e) {
    toast('Erreur réseau.', 'error');
  }
}

async function stopExtraction() {
  await fetch('/api/extraction/stop', { method: 'POST' });
  toast('Arrêt demandé…', 'info');
}

// ─── Polling progression ─────────────────────────────────────────────────────

function startExtractionPoll() {
  clearInterval(_extractionPollTimer);
  _extractionPollTimer = setInterval(pollExtractionState, 1000);
}

async function pollExtractionState() {
  try {
    const r = await fetch('/api/extraction/state');
    const s = await r.json();
    updateExtractionUI(s);
    if (!s.running && _extractionRunning) {
      _extractionRunning = false;
      clearInterval(_extractionPollTimer);
      onExtractionFinished();
    }
  } catch(e) {}
}

function updateExtractionUI(s) {
  const total = s.pages_total || 1;
  const done  = s.pages_done || 0;
  const pct   = Math.round((done / total) * 100);
  const bar   = document.getElementById('extraction-progress-bar');
  if (bar) bar.style.width = pct + '%';
  const txt = document.getElementById('extraction-progress-text');
  if (txt) txt.textContent = `${done} / ${total} pages (${pct}%)`;
  const statPages  = document.getElementById('ext-stat-pages');
  if (statPages) statPages.textContent = done;
  const statEmails = document.getElementById('ext-stat-emails');
  if (statEmails) statEmails.textContent = s.emails_found || 0;
  const statUrl    = document.getElementById('ext-stat-url');
  if (statUrl) statUrl.textContent = s.current_url || '—';

  // Log
  renderExtractionLog(s.log || []);

  // Boutons
  const btnStart = document.getElementById('btn-extraction-start');
  const btnStop  = document.getElementById('btn-extraction-stop');
  if (s.running) {
    if (btnStart) btnStart.style.display = 'none';
    if (btnStop)  btnStop.style.display = 'flex';
  } else {
    if (btnStart) btnStart.style.display = 'flex';
    if (btnStop)  btnStop.style.display = 'none';
  }
}

function renderExtractionLog(entries) {
  const container = document.getElementById('extraction-log');
  if (!container) return;
  const html = entries.slice(-50).reverse().map(e => {
    const cls = { success:'success', error:'error', warning:'info',
                  info:'info', muted:'' }[e.type] || '';
    return `<div class="log-entry ${cls}"><span class="log-time">${escHtml(e.time)}</span><span class="log-msg">${escHtml(e.message)}</span></div>`;
  }).join('');
  container.innerHTML = html;
}

function showExtractionProgress() {
  document.getElementById('extraction-progress-card').style.display = 'block';
  document.getElementById('extraction-results-card').style.display = 'none';
}

async function onExtractionFinished() {
  const badge = document.getElementById('extraction-status-badge');
  if (badge) { badge.textContent = 'Terminé'; badge.className = 'badge badge-success'; }
  await loadExtractionResults(_currentExtractionSessionId);
  await loadExtractionSessions();
}

// ─── Résultats ───────────────────────────────────────────────────────────────

async function loadExtractionResults(sessionId) {
  if (!sessionId) return;
  _currentExtractionSessionId = sessionId;
  const minConf = document.getElementById('extraction-filter-conf')?.value || 0;
  try {
    const r = await fetch(`/api/extraction/results/${sessionId}?min_confidence=${minConf}`);
    const d = await r.json();
    renderExtractionResults(d.emails || []);
    document.getElementById('extraction-results-card').style.display = 'block';
    document.getElementById('extraction-progress-card').style.display = 'block';
  } catch(e) {}
}

function filterExtractionResults() {
  if (_currentExtractionSessionId) loadExtractionResults(_currentExtractionSessionId);
}

function renderExtractionResults(emails) {
  const tbody = document.getElementById('extraction-results-tbody');
  const count = document.getElementById('extraction-results-count');
  if (!tbody) return;

  tbody.innerHTML = emails.map(e => {
    const score = e.confidence || 0;
    const scoreClass = score >= 75 ? 'badge-success' : score >= 50 ? 'badge-accent' : 'badge-muted';
    const mx = e.mx_valid === 1 ? '✓' : e.mx_valid === 0 ? '✗' : '—';
    const mxClass = e.mx_valid === 1 ? 'text-success' : e.mx_valid === 0 ? 'text-danger' : '';
    const srcShort = (e.source_url || '').replace(/^https?:\/\//, '').slice(0, 40);
    return `<tr>
      <td><code style="font-size:13px">${escHtml(e.email)}</code></td>
      <td><span title="${escHtml(e.source_url||'')}" style="font-size:11px;color:var(--text-muted)">${escHtml(srcShort)}</span></td>
      <td><span class="badge ${scoreClass}">${score}</span></td>
      <td class="${mxClass}" style="font-size:13px">${mx}</td>
    </tr>`;
  }).join('') || '<tr><td colspan="4" style="text-align:center;color:var(--text-muted);padding:24px">Aucun email trouvé avec ce filtre.</td></tr>';

  if (count) count.textContent = `${emails.length} adresse(s) affichée(s)`;
}

// ─── Export CSV ───────────────────────────────────────────────────────────────

function exportExtractionCSV() {
  if (!_currentExtractionSessionId) return;
  const minConf = document.getElementById('extraction-filter-conf')?.value || 0;
  const url = `/api/extraction/export/${_currentExtractionSessionId}?min_confidence=${minConf}`;
  const a = document.createElement('a');
  a.href = url;
  a.click();
}

// ─── Envoyer vers la campagne principale ────────────────────────────────────

async function sendExtractionToMain() {
  if (!_currentExtractionSessionId) return;
  const minConf = document.getElementById('extraction-filter-conf')?.value || 0;
  try {
    const r = await fetch(`/api/extraction/results/${_currentExtractionSessionId}?min_confidence=${minConf}`);
    const d = await r.json();
    const emails = (d.emails || []).map(e => e.email);
    if (!emails.length) { toast('Aucun email à transférer.', 'error'); return; }
    // Génère un CSV minimal et le charge en session
    const csvContent = 'email\n' + emails.join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv' });
    const file = new File([blob], 'extraction.csv', { type: 'text/csv' });
    const formData = new FormData();
    formData.append('file', file);
    const uploadResp = await fetch('/api/csv/upload', { method: 'POST', body: formData });
    const uploadData = await uploadResp.json();
    if (uploadData.ok) {
      toast(`✓ ${emails.length} email(s) chargés dans l'onglet Campagne`, 'success');
      showView('dashboard');
      state.csv = uploadData;
      state.email_col = uploadData.email_col;
      renderCsvLoaded(uploadData);
    } else {
      toast('Erreur lors du chargement : ' + (uploadData.message || ''), 'error');
    }
  } catch(e) {
    toast('Erreur réseau.', 'error');
  }
}

// ─── Historique des sessions ──────────────────────────────────────────────────

async function loadExtractionSessions() {
  try {
    const r = await fetch('/api/extraction/sessions');
    const d = await r.json();
    renderExtractionSessions(d.sessions || []);
  } catch(e) {}
}

function renderExtractionSessions(sessions) {
  const tbody = document.getElementById('extraction-sessions-tbody');
  if (!tbody) return;
  if (!sessions.length) {
    tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:var(--text-muted);padding:20px">Aucune session</td></tr>';
    return;
  }
  tbody.innerHTML = sessions.map(s => {
    const date = s.created_at ? s.created_at.slice(0, 16).replace('T', ' ') : '—';
    const statusMap = { completed:'✅', running:'⏳', stopped:'⏹', pending:'…' };
    const statusBadge = statusMap[s.status] || s.status;
    return `<tr>
      <td style="font-size:12px;color:var(--text-muted)">${escHtml(date)}</td>
      <td>${escHtml(s.name || '—')}</td>
      <td>${s.pages_done || 0} / ${s.pages_total || 0}</td>
      <td><strong>${s.emails_valid || s.emails_found || 0}</strong></td>
      <td>${statusBadge}</td>
      <td style="display:flex;gap:6px">
        <button class="btn btn-sm btn-outline" onclick="loadExtractionResults('${s.id}');document.getElementById('extraction-progress-card').style.display='block'">Voir</button>
        <button class="btn btn-sm btn-danger-outline" onclick="deleteExtractionSession('${s.id}')">🗑</button>
      </td>
    </tr>`;
  }).join('');
}

async function deleteExtractionSession(sessionId) {
  if (!confirm('Supprimer cette session et tous ses résultats ?')) return;
  await fetch(`/api/extraction/session/${sessionId}`, { method: 'DELETE' });
  await loadExtractionSessions();
  if (_currentExtractionSessionId === sessionId) {
    _currentExtractionSessionId = null;
    document.getElementById('extraction-results-card').style.display = 'none';
    document.getElementById('extraction-progress-card').style.display = 'none';
  }
  toast('Session supprimée.', 'success');
}

// ═══════════════════════════════════════════════════════════════════════════
// MODULE VÉRIFICATION D'EMAILS
// ═══════════════════════════════════════════════════════════════════════════

let _verifyPollTimer = null;

function initVerificationView() {
  // Afficher l'info CSV ou l'alerte
  if (state.csv && state.csv.columns && state.csv.columns.length) {
    const el = document.getElementById('verify-no-csv');
    if (el) el.style.display = 'none';
    const info = document.getElementById('verify-csv-info');
    if (info) info.style.display = 'block';
    setText('verify-csv-name', state.csv.filename || '—');
    setText('verify-csv-count', String(state.csv.count || 0));
    setText('verify-csv-col', state.email_col || '—');
    const btnStart = document.getElementById('btn-verify-start');
    if (btnStart) btnStart.disabled = false;
  } else {
    const el = document.getElementById('verify-no-csv');
    if (el) el.style.display = 'block';
    const info = document.getElementById('verify-csv-info');
    if (info) info.style.display = 'none';
    const btnStart = document.getElementById('btn-verify-start');
    if (btnStart) btnStart.disabled = true;
  }
  // Poll si déjà en cours
  _pollVerifyOnce();
}

async function startVerification() {
  const smtpCheck = document.getElementById('verify-smtp');
  const payload = {
    email_col: state.email_col,
    smtp_check: smtpCheck ? smtpCheck.checked : false,
  };
  const res = await api('POST', '/api/verify/start', payload);
  if (!res.ok) { toast(res.message, 'error'); return; }
  toast(res.message, 'success');
  document.getElementById('btn-verify-start').style.display = 'none';
  document.getElementById('btn-verify-stop').style.display = '';
  document.getElementById('verify-progress-card').style.display = 'block';
  _startVerifyPolling();
}

async function stopVerification() {
  await api('POST', '/api/verify/stop');
  toast('Arrêt demandé…', 'warning');
}

function _startVerifyPolling() {
  _stopVerifyPolling();
  _verifyPollTimer = setInterval(_pollVerifyOnce, 1000);
  _pollVerifyOnce();
}

function _stopVerifyPolling() {
  if (_verifyPollTimer) { clearInterval(_verifyPollTimer); _verifyPollTimer = null; }
}

async function _pollVerifyOnce() {
  try {
    const s = await api('GET', '/api/verify/state');
    const total = s.total || 1;
    const pct = Math.min(100, Math.round(s.progress / total * 100));

    // Barre de progression
    const bar = document.getElementById('verify-progress-bar');
    if (bar) bar.style.width = pct + '%';
    setText('verify-progress-text', `${s.progress} / ${s.total}`);
    setText('verify-progress-msg', s.message || '');

    // Stats
    if (s.stats) {
      setText('vstat-valide', String(s.stats.valide || 0));
      setText('vstat-invalide', String(s.stats.invalide || 0));
      setText('vstat-risquee', String(s.stats.risquee || 0));
      setText('vstat-inconnue', String(s.stats.inconnue || 0));
      setText('vstat-doublons', String(s.stats.doublons || 0));
    }

    if (s.running) {
      document.getElementById('verify-progress-card').style.display = 'block';
      document.getElementById('btn-verify-start').style.display = 'none';
      document.getElementById('btn-verify-stop').style.display = '';
      const badge = document.getElementById('verify-status-badge');
      if (badge) { badge.textContent = 'En cours…'; badge.className = 'badge badge-accent'; }
    } else {
      _stopVerifyPolling();
      document.getElementById('btn-verify-start').style.display = '';
      document.getElementById('btn-verify-stop').style.display = 'none';
      const badge = document.getElementById('verify-status-badge');
      if (badge && s.total > 0) { badge.textContent = 'Terminé'; badge.className = 'badge badge-success'; }

      // Afficher les résultats si disponibles
      if (s.results && s.results.length > 0) {
        _renderVerifyResults(s.results);
        document.getElementById('verify-results-card').style.display = 'block';
        document.getElementById('verify-progress-card').style.display = 'block';
      }
    }
  } catch (e) { console.error('verify poll error:', e); }
}

function _renderVerifyResults(results) {
  const filterEl = document.getElementById('verify-filter-status');
  const filter = filterEl ? filterEl.value : '';
  const filtered = filter ? results.filter(r => r.status === filter) : results;

  const tbody = document.getElementById('verify-results-tbody');
  if (!tbody) return;

  const statusBadge = (st) => {
    const map = {
      'valide': '<span class="badge" style="background:rgba(74,222,128,0.15);color:#4ade80">✅ Valide</span>',
      'invalide': '<span class="badge" style="background:rgba(239,68,68,0.15);color:#ef4444">❌ Invalide</span>',
      'risquee': '<span class="badge" style="background:rgba(251,191,36,0.15);color:#fbbf24">⚠ Risquée</span>',
      'inconnue': '<span class="badge" style="background:rgba(136,136,168,0.15);color:#8888a8">❓ Inconnue</span>',
    };
    return map[st] || st;
  };
  const yn = (v) => v ? '✅' : '❌';
  const smtpLabel = (v) => {
    if (!v || v === 'none' || v === 'skip') return '—';
    const m = { ok:'✅', fail:'❌', greylisted:'⚠', timeout:'⏳', error:'⚠', catchall:'⚠' };
    return m[v] || v;
  };

  tbody.innerHTML = filtered.map(r => `<tr>
    <td><strong>${escHtml(r.email)}</strong></td>
    <td>${statusBadge(r.status)}</td>
    <td style="font-size:12px;color:var(--text-muted)">${escHtml(r.reason)}</td>
    <td style="text-align:center">${yn(r.syntax_ok)}</td>
    <td style="text-align:center">${yn(r.domain_exists)}</td>
    <td style="text-align:center">${yn(r.mx_found)}</td>
    <td style="text-align:center">${smtpLabel(r.smtp_check)}</td>
  </tr>`).join('');

  const countEl = document.getElementById('verify-results-count');
  if (countEl) countEl.textContent = `${filtered.length} résultat(s) affiché(s) sur ${results.length} total`;
}

// Variable pour stocker les derniers résultats (filtrage côté client)
let _lastVerifyResults = [];

function filterVerifyResults() {
  // Re-poll pour rafraîchir avec le filtre
  _pollVerifyOnce();
}

function exportVerifyCSV(filter) {
  window.location.href = '/api/verify/export' + (filter ? '?filter=' + encodeURIComponent(filter) : '');
}


// ─── Utilitaire ──────────────────────────────────────────────────────────────

function escHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}



