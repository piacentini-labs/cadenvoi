/* Signatures, relais de suivi et bilan de campagne. Utilise $, esc, api, toast, state (app.js). */
'use strict';

// ─── Signatures ───────────────────────────────────────────────
let _signatures = [], _sigEditing = null, _sigLogo = '', _sigTimer = null;
const SIG_FIELDS = ['name', 'template', 'full_name', 'role', 'company', 'phone', 'email', 'website', 'address', 'color', 'logo_width'];

async function loadSignatures() {
  const r = await api('GET', '/api/signatures');
  _signatures = r.signatures;
  $('sig-template').innerHTML = Object.entries(r.templates).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
  $('signature-select').innerHTML = '<option value="">Aucune signature</option>'
    + _signatures.map(s => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('')
    + '<option value="__new">+ Nouvelle signature…</option>';
  selectSignature(state.signature_id);
}

function selectSignature(id) {
  if (id === '__new') { openSignatureModal(null); return; }
  state.signature_id = _signatures.some(s => s.id === id) ? id : '';
  setVal('signature-select', state.signature_id);
  $('btn-edit-signature').style.display = state.signature_id ? '' : 'none';
  scheduleAutosave();
}

function openSignatureModal(id) {
  const s = _signatures.find(x => x.id === id) || { template: 'logo-gauche', color: '#2563eb', logo_width: 120 };
  _sigEditing = s.id || null;
  setText('signature-modal-title', s.id ? 'Modifier la signature' : 'Nouvelle signature');
  SIG_FIELDS.forEach(f => setVal('sig-' + f, s[f]));
  $('btn-delete-signature').style.display = s.id ? '' : 'none';
  $('btn-copy-signature').style.display = s.id ? '' : 'none';
  setSignatureLogo(s.logo || '');
  openModal('modal-signature');
}

function cancelSignature() {
  closeModal('modal-signature');
  selectSignature(state.signature_id);
}

function setSignatureLogo(dataUrl) {
  _sigLogo = dataUrl;
  $('sig-logo-remove').style.display = dataUrl ? '' : 'none';
  previewSignature();
}

async function loadSignatureLogo(file) {
  if (!file) return;
  try { setSignatureLogo(await rteReadImage(file, 600)); }
  catch (e) { toast('Image illisible.', 'error'); }
}

function signatureData() {
  const d = { logo: _sigLogo };
  SIG_FIELDS.forEach(f => { d[f] = $('sig-' + f).value; });
  return d;
}

function previewSignature() {
  clearTimeout(_sigTimer);
  _sigTimer = setTimeout(async () => {
    const r = await api('POST', '/api/signatures/preview', signatureData());
    $('signature-preview').srcdoc = r.ok ? `<body style="margin:16px">${r.html}</body>` : `<p>${esc(r.message)}</p>`;
  }, 200);
}

async function saveSignature() {
  const r = await api(_sigEditing ? 'PUT' : 'POST', '/api/signatures' + (_sigEditing ? '/' + _sigEditing : ''), signatureData());
  if (!r.ok) { toast(r.message, 'error'); return; }
  state.signature_id = r.signature.id;
  closeModal('modal-signature');
  await loadSignatures();
  toast('Signature enregistrée.', 'success');
}

// La copie n'existe qu'une fois enregistrée
function copySignature() {
  _sigEditing = null;
  $('sig-name').value += ' (copie)';
  setText('signature-modal-title', 'Nouvelle signature');
  $('btn-copy-signature').style.display = $('btn-delete-signature').style.display = 'none';
}

async function deleteSignature() {
  if (!confirm('Supprimer cette signature ? Les campagnes déjà créées la conservent.')) return;
  await api('DELETE', '/api/signatures/' + _sigEditing);
  closeModal('modal-signature');
  await loadSignatures();
}

// ─── Relais de suivi ──────────────────────────────────────────
function refreshTrackingToggle(enabled) {
  const box = $('tracking-toggle');
  box.disabled = !enabled;
  if (!enabled) { box.checked = false; state.tracking_enabled = false; }
  $('tracking-hint').innerHTML = enabled ? 'Clics fiables, ouvertures indicatives'
    : 'Indisponible : <a href="#" onclick="showView(\'settings\');return false" style="color:var(--accent)">configurez le relais en ligne</a>';
}

async function saveRelay() {
  const url = $('settings-relay').value.trim();
  const status = $('relay-status');
  status.textContent = 'Test en cours…';
  let r = await api('PUT', '/api/settings', { relay_url: url });
  if (r.ok && url) r = await api('POST', '/api/relay/test');
  else if (r.ok) r.message = 'Relais désactivé.';
  status.textContent = r.message;
  status.style.color = r.ok ? 'var(--success)' : 'var(--error)';
  // Un relais qui ne répond pas donnerait des liens morts : le suivi reste coupé
  refreshTrackingToggle(r.ok && !!url);
}

// ─── Bilan de campagne ────────────────────────────────────────
const fmtDate = v => v ? new Date(v).toLocaleString('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }) : '';
const pct = (a, b) => b ? (a / b * 100).toLocaleString('fr-FR', { maximumFractionDigits: 1 }) + ' %' : '–';

async function openReport(id) {
  const body = $('report-body');
  body.innerHTML = '<p class="text-muted">Chargement…</p>';
  $('report-actions').innerHTML = '';
  openModal('modal-report');
  const r = await api('GET', `/api/campaigns/${id}/report`);
  if (!r.ok) { body.innerHTML = `<p class="text-muted">${esc(r.message)}</p>`; return; }
  setText('report-title', 'Bilan : ' + r.name);

  const tile = (label, value, sub = '') => `<div class="report-tile"><div class="report-value">${value}</div><div class="report-label">${label}</div><div class="report-sub">${sub}</div></div>`;
  const t = r.tracking;
  const line = [statusLabel(r.status), r.sender && 'envoyé par ' + r.sender, fmtDate(r.created_at),
    r.resume_at && 'reprise le ' + fmtDate(r.resume_at), r.status === 'scheduled' && 'départ le ' + fmtDate(r.run_at)].filter(Boolean).map(esc).join(' · ');
  let h = `<p class="text-sm text-muted">${line}</p>`;
  if (r.note) h += `<div class="run-note">${esc(r.note)}</div>`;

  if (!r.complete) {
    h += `<div class="report-tiles">${tile('Prévus', r.planned)}${tile('Acceptés', r.accepted)}${tile('Échecs', r.failed)}</div>
      <p class="text-sm text-muted">Campagne d'une ancienne version : seul le journal avait été conservé.</p>`;
    body.innerHTML = h;
    $('report-actions').innerHTML = '<button class="btn btn-primary" onclick="closeModal(\'modal-report\')">Fermer</button>';
    return;
  }

  h += `<div class="report-tiles">
    ${tile('Prévus', r.planned, r.pending ? r.pending + ' en attente' : '')}
    ${tile('Envoyés', r.attempted)}
    ${tile('Délivrés (estimation)', r.delivered, pct(r.delivered, r.attempted))}
    ${tile('Ouvertures', t ? t.unique_opens : '–', t ? pct(t.unique_opens, r.delivered) : 'suivi désactivé')}
    ${tile('Clics', t ? t.unique_clicks : '–', t ? pct(t.unique_clicks, r.delivered) : 'suivi désactivé')}
    ${tile('Adresses retirées', r.removed.length, 'du fichier CSV')}
    ${tile('Désinscriptions', r.unsubscribed)}
  </div>`;

  // Une seule mesure par graphique : barres d'une couleur, valeur écrite au bout
  const steps = [['Prévus', r.planned], ['Envoyés', r.attempted], ['Acceptés par le serveur', r.accepted], ['Délivrés (estimation)', r.delivered]];
  if (t) steps.push(['Ouvertures', t.unique_opens], ['Clics', t.unique_clicks]);
  h += `<div class="report-grid"><section><h3>Parcours des emails</h3>${bars(steps)}</section>
    <section><h3>Envois dans le temps</h3>${timeline(r.timeline)}</section></div>`;

  const lost = [['Rejetés par le serveur', r.rejected], ["Retours d'erreur", r.bounced], ['Format invalide', r.invalid], ['Échecs après plusieurs essais', r.failed],
    ['Arrivée incertaine', r.uncertain], ['Doublons ignorés', r.duplicate], ['Liste noire', r.blocked], ['Lignes sans adresse', r.empty]].filter(x => x[1]);
  h += `<div class="report-grid"><section><h3>Non délivrés ou écartés</h3>${lost.length ? bars(lost) : '<p class="text-sm text-muted">Aucun.</p>'}</section>
    <section><h3>Liens les plus cliqués</h3>${t && t.top_urls.length ? bars(t.top_urls.map(u => [u.url, u.cnt])) : `<p class="text-sm text-muted">${t ? 'Aucun clic pour le moment.' : 'Suivi désactivé pour cette campagne.'}</p>`}</section></div>`;

  if (r.csv_note) h += `<div class="run-note">${esc(r.csv_note)}</div>`;
  if (r.removed.length) h += table('Adresses retirées du CSV', ['Adresse', 'Motif'], r.removed.map(x => [x.email, x.reason]), true);
  if (r.failures.length) h += table('Détail des échecs', ['Adresse', 'État', 'Réponse'], r.failures.map(x => [x.email, statusLabel(x.status), x.message]));
  h += `<details class="report-details"><summary>Message envoyé : ${esc(r.message.subject)}</summary>
    <p class="text-sm text-muted">Signature : ${esc(r.signature || 'aucune')} · Pièces jointes : ${esc((r.message.attachments || []).join(', ') || 'aucune')}</p>
    <iframe id="report-message" title="Message" sandbox="" style="width:100%;height:320px;border:0;border-radius:8px;background:#fff"></iframe></details>
    <p class="text-xs text-muted" style="margin-top:1rem">« Délivrés » = acceptés moins les erreurs reçues. Aucun outil ne peut prouver la réception, ni savoir qu'un destinataire a supprimé le message. Les ouvertures sont indicatives : certaines messageries bloquent ou préchargent les images.</p>`;
  body.innerHTML = h;
  $('report-message').srcdoc = r.message.body_html || `<pre style="white-space:pre-wrap">${esc(r.message.body_text)}</pre>`;

  const active = ['running', 'queued', 'paused'].includes(r.status), stopped = ['stopped', 'error'].includes(r.status);
  $('report-actions').innerHTML = `
    ${active ? `<button class="btn btn-danger" onclick="campaignAction('${r.id}','stop')">Arrêter</button>` : ''}
    ${stopped && r.pending ? `<button class="btn btn-primary" onclick="campaignAction('${r.id}','resume')">Reprendre</button>` : ''}
    <button class="btn btn-ghost" onclick="syncReturns('${r.id}', this)">Actualiser</button>
    <button class="btn btn-ghost" onclick="location.href='/api/campaigns/${r.id}/report.csv'">Exporter</button>
    <button class="btn btn-ghost" onclick="duplicateCampaign('${r.id}')">Dupliquer</button>
    <button class="btn btn-primary" onclick="closeModal('modal-report')">Fermer</button>`;
}

function bars(items) {
  const max = Math.max(...items.map(i => i[1]), 1);
  return `<div class="hbars">${items.map(([label, n]) => `
    <div class="hbar" title="${esc(label)} : ${n}"><span class="hbar-label">${esc(label)}</span>
      <span class="hbar-track"><i style="width:${n / max * 100}%"></i></span><b>${n}</b></div>`).join('')}</div>`;
}

function timeline(points) {
  if (!points.length) return '<p class="text-sm text-muted">Aucun envoi pour le moment.</p>';
  const max = Math.max(...points.map(p => p.count));
  const label = s => s.length > 10 ? `${s.slice(8, 10)}/${s.slice(5, 7)} ${s.slice(11, 13)} h` : `${s.slice(8, 10)}/${s.slice(5, 7)}`;
  return `<div class="cols">${points.map(p => `<div class="col" title="${label(p.slot)} : ${p.count} email(s)">
      ${p.count === max ? `<b>${p.count}</b>` : ''}<i style="height:${Math.max(2, p.count / max * 100)}px"></i></div>`).join('')}</div>
    <div class="cols-axis"><span>${label(points[0].slot)}</span>${points.length > 1 ? `<span>${label(points[points.length - 1].slot)}</span>` : ''}</div>`;
}

function table(title, head, rows, open = false) {
  return `<details class="report-details" ${open ? 'open' : ''}><summary>${esc(title)} (${rows.length})</summary><div class="table-wrap" style="max-height:260px;overflow:auto">
    <table class="table"><thead><tr>${head.map(x => `<th>${esc(x)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(r => `<tr>${r.map(x => `<td>${esc(x || '')}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
}

async function campaignAction(id, action) {
  const r = await api('POST', `/api/campaigns/${id}/${action}`);
  if (r.message) toast(r.message, r.ok ? 'success' : 'error');
  closeModal('modal-report');
  if (action === 'resume' && r.ok) { showView('dashboard'); showProgressPanel(); startPolling(); }
  else setTimeout(loadCampaigns, 1200);
}

async function syncReturns(id, btn) {
  btn.disabled = true;
  btn.textContent = 'Relève en cours…';
  const r = await api('POST', '/api/sync');
  r.messages.forEach(m => toast(m, 'info', 8000));
  openReport(id);
}

async function duplicateCampaign(id) {
  const d = await api('POST', `/api/campaigns/${id}/duplicate`);
  if (!d.ok) { toast(d.message, 'error'); return; }
  Object.assign(state, { subject: d.subject || '', body_text: d.body_text || '', body_html: d.body_html || '', campaign_name: d.name,
    attachments: d.attachments, sender_id: d.sender_ids[0] || '', delay: d.delay, rate_limit: d.rate_limit, _textManual: true, currentDraftId: null });
  setVal('subject', d.subject); setVal('body-text', d.body_text); setVal('body-html', d.body_html);
  setVal('campaign-name', d.name); setVal('sender-select', state.sender_id);
  setVal('delay-input', d.delay); setVal('rate-limit-input', d.rate_limit);
  rteLoadFromState();
  await syncAttachmentsWithServer();
  selectSignature(d.signature_id || '');
  state.csv = d.csv; state.email_col = d.csv.email_col;
  renderCsvLoaded(d.csv);
  closeModal('modal-report');
  showView('dashboard');
  toast('Campagne copiée : vérifiez puis envoyez.', 'success');
}
