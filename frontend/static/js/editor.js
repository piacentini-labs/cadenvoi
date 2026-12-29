/* ═══════════════════════════════════════════════════
   Pli Volant — Éditeur riche (WYSIWYG) + pièces jointes
   Chargé avant app.js. Utilise state, $, esc, toast, api (définis dans app.js).
   ═══════════════════════════════════════════════════ */
'use strict';

// ═══════════════════════════════════════════════════════════
//  ASSAINISSEMENT HTML (collage, chargement de modèles)
// ═══════════════════════════════════════════════════════════
const RTE_DROP_TAGS  = new Set(['SCRIPT', 'STYLE', 'IFRAME', 'OBJECT', 'EMBED', 'FORM', 'INPUT', 'BUTTON', 'TEXTAREA', 'SELECT', 'META', 'LINK', 'TITLE', 'HEAD', 'NOSCRIPT', 'SVG', 'VIDEO', 'AUDIO', 'CANVAS']);
const RTE_KEEP_TAGS  = new Set(['A', 'B', 'STRONG', 'I', 'EM', 'U', 'S', 'STRIKE', 'DEL', 'P', 'DIV', 'SPAN', 'BR', 'UL', 'OL', 'LI', 'H1', 'H2', 'H3', 'H4', 'FONT', 'IMG', 'HR', 'BLOCKQUOTE', 'TABLE', 'THEAD', 'TBODY', 'TFOOT', 'TR', 'TD', 'TH', 'SUB', 'SUP', 'CENTER', 'PRE', 'CODE']);
const RTE_ATTRS_OK   = new Set(['href', 'src', 'alt', 'style', 'size', 'color', 'face', 'width', 'height', 'align', 'valign', 'bgcolor', 'border', 'cellpadding', 'cellspacing', 'colspan', 'rowspan', 'target', 'title', 'data-pli-volant']);
const RTE_STYLE_BAD  = /expression|javascript:|behavior|binding|position\s*:|@import/i;

function rteSafeUrl(url, isImg) {
  const u = (url || '').trim();
  if (isImg) return /^(https?:|data:image\/(png|jpe?g|gif|webp|bmp);base64,|cid:)/i.test(u) ? u : '';
  return /^(https?:|mailto:|tel:|#|\{)/i.test(u) ? u : '';
}

function rteSanitizeNode(node) {
  Array.from(node.childNodes).forEach(child => {
    if (child.nodeType === 8) { child.remove(); return; }            // commentaires
    if (child.nodeType !== 1) return;                                 // texte : on garde
    const tag = child.tagName.toUpperCase();
    if (RTE_DROP_TAGS.has(tag)) { child.remove(); return; }
    rteSanitizeNode(child);
    if (!RTE_KEEP_TAGS.has(tag)) {                                    // balise inconnue : on garde le contenu
      while (child.firstChild) node.insertBefore(child.firstChild, child);
      child.remove();
      return;
    }
    Array.from(child.attributes).forEach(attr => {
      const name = attr.name.toLowerCase();
      if (!RTE_ATTRS_OK.has(name)) { child.removeAttribute(attr.name); return; }
      if (name === 'href') {
        const ok = rteSafeUrl(attr.value, false);
        if (ok) child.setAttribute('href', ok); else child.removeAttribute('href');
      } else if (name === 'src') {
        const ok = rteSafeUrl(attr.value, true);
        if (ok) child.setAttribute('src', ok); else child.remove();
      } else if (name === 'style') {
        const kept = attr.value.split(';').map(s => s.trim()).filter(s => s && !RTE_STYLE_BAD.test(s));
        if (kept.length) child.setAttribute('style', kept.join('; ')); else child.removeAttribute('style');
      }
    });
    if (tag === 'A') { child.setAttribute('target', '_blank'); }
    if (tag === 'P' && !child.getAttribute('style')) child.setAttribute('style', 'margin:0 0 1em');
    if (tag === 'IMG') {
      const st = child.getAttribute('style') || '';
      if (!/max-width/i.test(st)) child.setAttribute('style', (st ? st.replace(/;?\s*$/, '; ') : '') + 'max-width:100%; height:auto');
    }
  });
}

function rteSanitize(html) {
  const doc = new DOMParser().parseFromString('<body>' + (html || '') + '</body>', 'text/html');
  rteSanitizeNode(doc.body);
  return doc.body.innerHTML;
}

function rteUnwrap(html) {
  const doc = new DOMParser().parseFromString('<body>' + (html || '') + '</body>', 'text/html');
  const first = doc.body.children.length === 1 ? doc.body.children[0] : null;
  if (first && first.tagName === 'DIV' && first.hasAttribute('data-pli-volant')) return first.innerHTML;
  return doc.body.innerHTML;
}

// ═══════════════════════════════════════════════════════════
//  CONVERSIONS TEXTE <-> HTML
// ═══════════════════════════════════════════════════════════
function textToHtml(text) {
  if (!text || !text.trim()) return '';
  return text.replace(/\r\n/g, '\n').split(/\n{2,}/).map(par =>
    '<p>' + esc(par).replace(/\n/g, '<br>') + '</p>'
  ).join('');
}

function htmlToText(root) {
  const BLOCK = new Set(['P', 'DIV', 'H1', 'H2', 'H3', 'H4', 'UL', 'OL', 'BLOCKQUOTE', 'TR', 'TABLE', 'PRE']);
  let out = '';
  const nl = n => { if (out && !out.endsWith('\n'.repeat(n))) out += '\n'.repeat(n - (out.match(/\n*$/)[0].length)); };
  (function walk(n) {
    if (n.nodeType === 3) { out += n.nodeValue.replace(/ /g, ' ').replace(/[\r\n]+/g, ' '); return; }
    if (n.nodeType !== 1) return;
    const t = n.tagName;
    if (t === 'BR') { out += '\n'; return; }
    if (t === 'HR') { nl(1); out += '----------\n'; return; }
    if (t === 'IMG') return;
    if (t === 'LI') {
      nl(1);
      const parent = n.parentNode;
      let prefix = '- ';
      if (parent && parent.tagName === 'OL') {
        prefix = (Array.from(parent.children).indexOf(n) + 1) + '. ';
      }
      out += prefix;
      n.childNodes.forEach(walk);
      nl(1);
      return;
    }
    const isBlock = BLOCK.has(t) || t === 'TD' || t === 'TH';
    if (isBlock) nl(1);
    n.childNodes.forEach(walk);
    if (t === 'A') {
      const href = n.getAttribute('href') || '';
      const label = (n.textContent || '').trim();
      if (href && /^https?:/i.test(href) && href !== label) out += ' (' + href + ')';
    }
    if (t === 'TD' || t === 'TH') out += ' ';
    if (isBlock) nl(/^(P|H1|H2|H3|H4|UL|OL|BLOCKQUOTE)$/.test(t) ? 2 : 1);
  })(root);
  return out.replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
}

// ═══════════════════════════════════════════════════════════
//  ÉDITEUR RICHE
// ═══════════════════════════════════════════════════════════
const RTE = { range: null, sig: null, linkRange: null };

function rteEl() { return $('rich-editor'); }

function rteSaveRange() {
  const ed = rteEl(), sel = window.getSelection();
  if (ed && sel && sel.rangeCount && ed.contains(sel.anchorNode)) RTE.range = sel.getRangeAt(0).cloneRange();
}

function rteRestoreRange() {
  const ed = rteEl();
  ed.focus();
  if (RTE.range) {
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(RTE.range);
  }
}

function rteCleanHtml() {
  const ed = rteEl();
  const inner = rteSanitize(ed.innerHTML);
  return '<div data-pli-volant="1" style="font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.6;color:#222222">' + inner + '</div>';
}

function rteIsEmpty() {
  const ed = rteEl();
  return !ed.textContent.trim() && !ed.querySelector('img,hr');
}

function rteSync() {
  const ed = rteEl();
  if (!ed) return;
  state.body_html = rteIsEmpty() ? '' : rteCleanHtml();
  setVal('body-html', state.body_html);
  if (!state._textManual) {
    state.body_text = state.body_html ? htmlToText(ed) : '';
    setVal('body-text', state.body_text);
  }
  RTE.sig = rteSignature();
  rteUpdateStatus();
  scheduleAutosave();
}

function rteSignature() {
  return state.body_html + '\u0000' + (state.body_html ? '' : state.body_text);
}

// Recharge l'éditeur depuis l'état si le contenu a été modifié ailleurs (HTML, modèle, brouillon…)
function rteLoadFromState() {
  const ed = rteEl();
  if (!ed) return;
  if (RTE.sig === rteSignature()) return;
  let src = '';
  if (state.body_html) {
    src = rteUnwrap(state.body_html);
    if (/<style|<html|<!doctype/i.test(state.body_html)) {
      toast('HTML avancé : l\'éditeur riche en affiche une version simplifiée. L\'original est conservé tant que vous ne modifiez pas le texte ici.', 'info', 7000);
    }
  } else if (state.body_text) {
    src = textToHtml(state.body_text);
  }
  ed.innerHTML = rteSanitize(src);
  RTE.range = null;
  RTE.sig = rteSignature();
  rteUpdateStatus();
}

function rteUpdateStatus() {
  const ed = rteEl();
  const el = $('rte-status');
  if (!ed || !el) return;
  const txt = ed.innerText.replace(/ /g, ' ').trim();
  const words = txt ? txt.split(/\s+/).length : 0;
  el.textContent = `${words} mot${words > 1 ? 's' : ''} · ${txt.length} caractère${txt.length > 1 ? 's' : ''}`;
}

function rteUpdateToolbar() {
  document.querySelectorAll('#rte-toolbar .rte-btn[data-cmd]').forEach(b => {
    let on = false;
    try { on = document.queryCommandState(b.dataset.cmd); } catch (e) {}
    b.classList.toggle('active', on);
  });
}

function rteCmd(cmd, value) {
  rteRestoreRange();
  try { document.execCommand('styleWithCSS', false, false); } catch (e) {}
  document.execCommand(cmd, false, value || null);
  rteSaveRange();
  rteSync();
  rteUpdateToolbar();
}

function rteFontSize(v) { if (v) rteCmd('fontSize', v); }
function rteFontName(v) { if (v) rteCmd('fontName', v); }

function rteColor(cmd, value) {
  rteRestoreRange();
  try { document.execCommand('styleWithCSS', false, true); } catch (e) {}
  document.execCommand(cmd, false, value);
  try { document.execCommand('styleWithCSS', false, false); } catch (e) {}
  rteSaveRange();
  rteSync();
}

function rteInsertText(text) {
  rteRestoreRange();
  document.execCommand('insertText', false, text);
  rteSaveRange();
  rteSync();
}

// ─── Liens (barre intégrée : window.prompt n'existe pas dans toutes les fenêtres natives) ───
function rteOpenLink() {
  rteSaveRange();
  RTE.linkRange = RTE.range;
  let existing = '';
  const sel = window.getSelection();
  if (sel && sel.anchorNode) {
    const a = (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement).closest('a');
    if (a && rteEl().contains(a)) existing = a.getAttribute('href') || '';
  }
  const bar = $('rte-linkbar');
  bar.style.display = '';
  const inp = $('rte-link-url');
  inp.value = existing;
  inp.focus();
  inp.select();
}

function rteCloseLink() {
  $('rte-linkbar').style.display = 'none';
  RTE.range = RTE.linkRange || RTE.range;
  rteRestoreRange();
}

function rteApplyLink() {
  let url = $('rte-link-url').value.trim();
  if (!url) { rteRemoveLink(); return; }
  if (!/^(https?:|mailto:|tel:|#)/i.test(url)) {
    url = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(url) ? 'mailto:' + url : 'https://' + url;
  }
  RTE.range = RTE.linkRange || RTE.range;
  rteRestoreRange();
  const sel = window.getSelection();
  if (sel.isCollapsed) {
    document.execCommand('insertHTML', false, `<a href="${esc(url)}">${esc(url.replace(/^mailto:|^tel:/i, ''))}</a>&nbsp;`);
  } else {
    document.execCommand('createLink', false, url);
  }
  $('rte-linkbar').style.display = 'none';
  rteSaveRange();
  rteSync();
}

function rteRemoveLink() {
  RTE.range = RTE.linkRange || RTE.range;
  rteRestoreRange();
  document.execCommand('unlink');
  $('rte-linkbar').style.display = 'none';
  rteSaveRange();
  rteSync();
}

// ─── Images insérées dans le message (converties en images "inline" à l'envoi) ───
function rteReadImage(file, maxW) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = reject;
    reader.onload = () => {
      const original = reader.result;
      if (file.type === 'image/gif' || file.type === 'image/svg+xml') { resolve(original); return; }
      const img = new Image();
      img.onerror = () => resolve(original);
      img.onload = () => {
        if (img.width <= maxW && file.size < 800 * 1024) { resolve(original); return; }
        const ratio = Math.min(1, maxW / img.width);
        const c = document.createElement('canvas');
        c.width = Math.round(img.width * ratio);
        c.height = Math.round(img.height * ratio);
        const ctx = c.getContext('2d');
        if (file.type !== 'image/png') { ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height); }
        ctx.drawImage(img, 0, 0, c.width, c.height);
        resolve(file.type === 'image/png' ? c.toDataURL('image/png') : c.toDataURL('image/jpeg', 0.86));
      };
      img.src = original;
    };
    reader.readAsDataURL(file);
  });
}

async function rteInsertImages(files) {
  const list = Array.from(files || []).filter(f => f.type.startsWith('image/'));
  if (!list.length) { toast('Sélectionnez un fichier image.', 'warning'); return; }
  for (const f of list) {
    try {
      const url = await rteReadImage(f, 1000);
      rteRestoreRange();
      document.execCommand('insertImage', false, url);
      rteSaveRange();
    } catch (e) { toast('Image illisible : ' + f.name, 'error'); }
  }
  rteEl().querySelectorAll('img').forEach(im => {
    if (!/max-width/i.test(im.getAttribute('style') || '')) im.setAttribute('style', 'max-width:100%;height:auto');
  });
  rteSync();
}

// ─── Collage : on nettoie le HTML (Word, web…) et on gère les images collées ───
function rtePaste(e) {
  const cd = e.clipboardData;
  if (!cd) return;
  const files = Array.from(cd.files || []).filter(f => f.type.startsWith('image/'));
  if (files.length) { e.preventDefault(); rteInsertImages(files); return; }
  const html = cd.getData('text/html');
  if (html) {
    e.preventDefault();
    document.execCommand('insertHTML', false, rteSanitize(html));
    rteSync();
  }
}

function rteInit() {
  const ed = rteEl();
  if (!ed) return;
  try { document.execCommand('defaultParagraphSeparator', false, 'p'); } catch (e) {}
  const keep = () => { rteSaveRange(); rteUpdateToolbar(); };
  ed.addEventListener('input', rteSync);
  ed.addEventListener('keyup', keep);
  ed.addEventListener('mouseup', keep);
  ed.addEventListener('focus', () => { state._lastFocusEl = ed; });
  ed.addEventListener('paste', rtePaste);
  ed.addEventListener('dragover', e => {
    if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files')) { e.preventDefault(); ed.classList.add('drag-over'); }
  });
  ed.addEventListener('dragleave', () => ed.classList.remove('drag-over'));
  ed.addEventListener('drop', async e => {
    if (!e.dataTransfer || !e.dataTransfer.files.length) return;
    e.preventDefault();
    ed.classList.remove('drag-over');
    const dropped = await collectDropped(e.dataTransfer);
    const images = dropped.files.filter(f => f.type.startsWith('image/') && !dropped.fromFolder.has(f));
    const others = dropped.files.filter(f => !images.includes(f) && !dropped.fromFolder.has(f));
    if (images.length) await rteInsertImages(images);
    if (others.length || dropped.folders.length) { await uploadFiles(others, dropped.folders); }
  });
  document.addEventListener('selectionchange', () => { if (document.activeElement === ed) keep(); });
  // Raccourcis explicites (certains navigateurs embarqués ne les gèrent pas)
  ed.addEventListener('keydown', e => {
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
    const k = e.key.toLowerCase();
    const map = { b: 'bold', i: 'italic', u: 'underline' };
    if (map[k]) { e.preventDefault(); rteCmd(map[k]); }
    if (k === 'k') { e.preventDefault(); rteOpenLink(); }
  });
  // État actif des boutons de la barre
  const cmds = { 0: 'bold', 1: 'italic', 2: 'underline', 3: 'strikeThrough' };
  document.querySelectorAll('#rte-toolbar .rte-group:first-child .rte-btn').forEach((b, i) => { b.dataset.cmd = cmds[i]; });
  document.querySelectorAll('#rte-toolbar .rte-btn').forEach(b => {
    const m = (b.getAttribute('onclick') || '').match(/rteCmd\('(insertUnorderedList|insertOrderedList)'\)/);
    if (m) b.dataset.cmd = m[1];
  });
  rteLoadFromState();
}

// Variables disponibles (colonnes CSV + variables système) dans la liste de l'en-tête du message
function refreshVariableSelect(columns) {
  const sel = $('msg-var-select');
  if (!sel) return;
  const cols = columns || (state.csv && state.csv.columns) || [];
  let html = '<option value="">＋ Variable</option>';
  if (cols.length) html += '<optgroup label="Colonnes du CSV">' + cols.map(c => `<option value="${esc(c)}">{${esc(c)}}</option>`).join('') + '</optgroup>';
  html += '<optgroup label="Système">' + ['date', 'heure', 'jour', 'mois', 'annee'].map(v => `<option value="${v}">{${v}}</option>`).join('') + '</optgroup>';
  sel.innerHTML = html;
}

// ═══════════════════════════════════════════════════════════
//  SAUVEGARDE AUTOMATIQUE LOCALE (rien n'est perdu en cas de fermeture)
// ═══════════════════════════════════════════════════════════
let _autosaveTimer = null;
const AUTOSAVE_KEY = 'pli_volant_compose_v1';

function scheduleAutosave() {
  clearTimeout(_autosaveTimer);
  _autosaveTimer = setTimeout(saveLocalCompose, 700);
}

function saveLocalCompose() {
  try {
    const html = state.body_html || '';
    const data = {
      subject: state.subject, body_text: state.body_text,
      body_html: html.length < 1500000 ? html : '',
      attachments: state.attachments, campaign_name: state.campaign_name,
      text_manual: !!state._textManual, signature_id: state.signature_id,
    };
    localStorage.setItem(AUTOSAVE_KEY, JSON.stringify(data));
  } catch (e) { /* quota ou stockage indisponible : on ignore */ }
}

function restoreLocalCompose() {
  let d = null;
  try { d = JSON.parse(localStorage.getItem(AUTOSAVE_KEY) || 'null'); } catch (e) {}
  if (!d || !(d.subject || d.body_text || d.body_html || (d.attachments || []).length)) return false;
  state.subject = d.subject || '';
  state.body_text = d.body_text || '';
  state.body_html = d.body_html || '';
  state.campaign_name = d.campaign_name || '';
  state.attachments = Array.isArray(d.attachments) ? d.attachments : [];
  state._textManual = !!d.text_manual;
  state.signature_id = d.signature_id || '';
  setVal('subject', state.subject);
  setVal('body-text', state.body_text);
  setVal('body-html', state.body_html);
  setVal('campaign-name', state.campaign_name);
  rteLoadFromState();
  return true;
}

// ═══════════════════════════════════════════════════════════
//  PIÈCES JOINTES  (state.attachments = noms de fichiers stockés sur le serveur)
// ═══════════════════════════════════════════════════════════
const ATTACH_SOFT_LIMIT = 18 * 1024 * 1024;   // ≈ 25 Mo une fois encodé en base64
let _attachSizes = {};                          // nom -> taille
let _uploading = [];                            // [{id, name, pct}]

function attachIcon(name) {
  const ext = (name.split('.').pop() || '').toLowerCase();
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg', 'heic'].includes(ext)) return '🖼️';
  if (['mp4', 'mov', 'avi', 'mkv', 'webm', 'wmv', 'm4v'].includes(ext)) return '🎞️';
  if (['mp3', 'wav', 'ogg', 'm4a', 'flac'].includes(ext)) return '🎵';
  if (ext === 'pdf') return '📕';
  if (['doc', 'docx', 'odt', 'rtf', 'txt'].includes(ext)) return '📄';
  if (['xls', 'xlsx', 'csv', 'ods'].includes(ext)) return '📊';
  if (['ppt', 'pptx', 'odp'].includes(ext)) return '📽️';
  if (['zip', 'rar', '7z', 'tar', 'gz'].includes(ext)) return '🗜️';
  return '📎';
}

function renderAttachList() {
  const el = $('attach-list');
  if (!el) return;
  const items = state.attachments.map(name => `
    <div class="attach-item">
      <span class="attach-ico">${attachIcon(name)}</span>
      <span class="attach-name" title="${esc(name)}">${esc(name)}</span>
      <span class="attach-size">${_attachSizes[name] != null ? formatSize(_attachSizes[name]) : ''}</span>
      <button class="btn-icon" data-name="${esc(name)}" onclick="removeLocalAttach(this.dataset.name)" title="Retirer du message">✕</button>
    </div>`).join('');
  const uploading = _uploading.map(u => `
    <div class="attach-item uploading" style="flex-wrap:wrap">
      <span class="attach-ico">⏳</span>
      <span class="attach-name">${esc(u.name)}</span>
      <span class="attach-size">${u.pct}%</span>
      <div class="attach-bar"><i style="width:${u.pct}%"></i></div>
    </div>`).join('');
  el.innerHTML = items + uploading;

  const badge = $('attach-badge');
  if (badge) { badge.style.display = state.attachments.length ? 'inline-flex' : 'none'; badge.textContent = state.attachments.length; }
  const total = state.attachments.reduce((s, n) => s + (_attachSizes[n] || 0), 0);
  const totEl = $('attach-total');
  if (totEl) {
    if (!state.attachments.length) totEl.innerHTML = '';
    else if (total > ATTACH_SOFT_LIMIT) totEl.innerHTML = `<span class="attach-warn">⚠ Total ${formatSize(total)} : la plupart des serveurs mail refusent plus de ~25 Mo (Gmail, Outlook…). Envisagez de compresser ou d'héberger le fichier et d'insérer un lien.</span>`;
    else totEl.textContent = `Total : ${formatSize(total)}`;
  }
  scheduleAutosave();
}

function removeLocalAttach(name) {
  state.attachments = state.attachments.filter(n => n !== name);
  renderAttachList();
  const cb = document.querySelector(`#attach-modal-list input[data-name="${CSS.escape(name)}"]`);
  if (cb) cb.checked = false;
}

function uploadWithProgress(blobOrFile, filename, onProgress) {
  return new Promise((resolve, reject) => {
    const fd = new FormData();
    fd.append('file', blobOrFile, filename);
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/attachments/upload');
    xhr.upload.onprogress = e => { if (e.lengthComputable) onProgress(Math.round(e.loaded / e.total * 100)); };
    xhr.onload = () => {
      if (xhr.status === 401) { window.location.href = '/login'; reject(new Error('Non authentifié')); return; }
      try { resolve(JSON.parse(xhr.responseText)); } catch (e) { reject(new Error('Réponse invalide du serveur (' + xhr.status + ')')); }
    };
    xhr.onerror = () => reject(new Error('Erreur réseau'));
    xhr.send(fd);
  });
}

async function uploadBlob(blob, filename) {
  const entry = { id: Math.random().toString(36).slice(2), name: filename, pct: 0 };
  _uploading.push(entry);
  renderAttachList();
  try {
    const data = await uploadWithProgress(blob, filename, pct => { entry.pct = pct; renderAttachList(); });
    if (data.ok) {
      _attachSizes[data.name] = data.size;
      if (!state.attachments.includes(data.name)) state.attachments.push(data.name);
      return true;
    }
    toast(`${filename} : ${data.message || 'échec de l\'envoi'}`, 'error', 6000);
  } catch (e) {
    toast(`${filename} : ${e.message}`, 'error', 6000);
  } finally {
    _uploading = _uploading.filter(u => u !== entry);
    renderAttachList();
  }
  return false;
}

// files : liste de File ; folders : [{name, files:[{path, file}]}]  -> les dossiers sont compressés en .zip
async function uploadFiles(files, folders = []) {
  let ok = 0;
  for (const f of files) { if (f && await uploadBlob(f, f.name)) ok++; }
  for (const fo of folders) {
    if (!fo.files.length) { toast(`Le dossier « ${fo.name} » est vide.`, 'warning'); continue; }
    toast(`Compression du dossier « ${fo.name} »…`, 'info', 2500);
    try {
      const zip = await buildZip(fo.files);
      if (await uploadBlob(zip, fo.name + '.zip')) ok++;
    } catch (e) { toast(`Dossier « ${fo.name} » : ${e.message}`, 'error'); }
  }
  if (ok) toast(`${ok} pièce(s) jointe(s) ajoutée(s).`, 'success');
  const modalList = $('attach-modal-list');
  if (modalList && modalList.offsetParent !== null) refreshServerAttachList();
}

// Entrée depuis <input type=file> (accepte les fichiers multiples)
async function uploadAttachment(fileList) {
  const files = Array.from(fileList || []);
  const inp = $('attach-input'); if (inp) inp.value = '';
  // Sélection d'un dossier via <input webkitdirectory>
  const asFolder = files.length && files[0].webkitRelativePath;
  if (asFolder) {
    const root = files[0].webkitRelativePath.split('/')[0];
    await uploadFiles([], [{ name: root, files: files.map(f => ({ path: f.webkitRelativePath, file: f })) }]);
  } else {
    await uploadFiles(files);
  }
}

function pickAttachFolder() {
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.webkitdirectory = true;
  inp.multiple = true;
  inp.onchange = () => uploadAttachment(inp.files);
  inp.click();
}

async function handleAttachDrop(e) {
  e.preventDefault();
  e.currentTarget.classList.remove('dragover');
  const dropped = await collectDropped(e.dataTransfer);
  await uploadFiles(dropped.files.filter(f => !dropped.fromFolder.has(f)), dropped.folders);
}

// Parcourt un événement de dépôt : fichiers simples + dossiers (récursif)
async function collectDropped(dt) {
  const result = { files: [], folders: [], fromFolder: new Set() };
  const items = dt.items ? Array.from(dt.items) : [];
  const entries = items.map(it => (it.webkitGetAsEntry ? it.webkitGetAsEntry() : null));
  if (!entries.length || entries.some(en => !en)) { result.files = Array.from(dt.files || []); return result; }

  const readAll = reader => new Promise((res, rej) => {
    const all = [];
    const next = () => reader.readEntries(batch => { if (!batch.length) res(all); else { all.push(...batch); next(); } }, rej);
    next();
  });
  const fileOf = en => new Promise((res, rej) => en.file(res, rej));
  async function walk(en, prefix, out) {
    if (en.isFile) { out.push({ path: prefix + en.name, file: await fileOf(en) }); }
    else if (en.isDirectory) {
      for (const child of await readAll(en.createReader())) await walk(child, prefix + en.name + '/', out);
    }
  }
  for (const en of entries) {
    if (en.isFile) result.files.push(await fileOf(en));
    else if (en.isDirectory) {
      const out = [];
      await walk(en, '', out);
      result.folders.push({ name: en.name, files: out });
    }
  }
  return result;
}

// ─── Archive ZIP minimale (sans compression), générée dans le navigateur ───
let _crcTable = null;
function crc32(bytes) {
  if (!_crcTable) {
    _crcTable = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      _crcTable[n] = c >>> 0;
    }
  }
  let crc = 0xFFFFFFFF;
  for (let i = 0; i < bytes.length; i++) crc = _crcTable[(crc ^ bytes[i]) & 0xFF] ^ (crc >>> 8);
  return (crc ^ 0xFFFFFFFF) >>> 0;
}

async function buildZip(entries) {
  const enc = new TextEncoder();
  const parts = [], central = [];
  let offset = 0;
  for (const { path, file } of entries) {
    const data = new Uint8Array(await file.arrayBuffer());
    const name = enc.encode(path);
    const crc = crc32(data);
    const d = new Date(file.lastModified || Date.now());
    const time = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
    const date = (Math.max(0, d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();

    const lh = new DataView(new ArrayBuffer(30));
    lh.setUint32(0, 0x04034b50, true); lh.setUint16(4, 20, true); lh.setUint16(6, 0x0800, true);
    lh.setUint16(8, 0, true); lh.setUint16(10, time, true); lh.setUint16(12, date, true);
    lh.setUint32(14, crc, true); lh.setUint32(18, data.length, true); lh.setUint32(22, data.length, true);
    lh.setUint16(26, name.length, true); lh.setUint16(28, 0, true);
    parts.push(lh.buffer, name, data);

    const ch = new DataView(new ArrayBuffer(46));
    ch.setUint32(0, 0x02014b50, true); ch.setUint16(4, 20, true); ch.setUint16(6, 20, true);
    ch.setUint16(8, 0x0800, true); ch.setUint16(10, 0, true); ch.setUint16(12, time, true); ch.setUint16(14, date, true);
    ch.setUint32(16, crc, true); ch.setUint32(20, data.length, true); ch.setUint32(24, data.length, true);
    ch.setUint16(28, name.length, true); ch.setUint32(42, offset, true);
    central.push(ch.buffer, name);
    offset += 30 + name.length + data.length;
  }
  const centralSize = central.reduce((s, p) => s + (p.byteLength !== undefined ? p.byteLength : p.length), 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, entries.length, true); end.setUint16(10, entries.length, true);
  end.setUint32(12, centralSize, true); end.setUint32(16, offset, true);
  return new Blob([...parts, ...central, end.buffer], { type: 'application/zip' });
}

// ─── Bibliothèque (fichiers déjà présents sur le serveur) ───
async function openAttachModal() {
  openModal('modal-attach');
  await refreshServerAttachList();
}

async function refreshServerAttachList() {
  const files = await api('GET', '/api/attachments');
  files.forEach(f => { _attachSizes[f.name] = f.size; });
  const container = $('attach-modal-list');
  if (container) {
    if (!files.length) {
      container.innerHTML = '<p class="text-muted" style="font-size:0.85rem">Aucun fichier importé pour le moment.</p>';
    } else {
      container.innerHTML = files.map(f => `
        <div class="attach-item">
          <label style="display:flex;align-items:center;gap:0.6rem;cursor:pointer;flex:1;min-width:0">
            <input type="checkbox" data-name="${esc(f.name)}" ${state.attachments.includes(f.name) ? 'checked' : ''}
              onchange="toggleAttach(this.dataset.name, this.checked)">
            <span class="attach-ico">${attachIcon(f.name)}</span>
            <span class="attach-name" title="${esc(f.name)}">${esc(f.name)}</span>
            <span class="attach-size">${formatSize(f.size)}</span>
          </label>
          <button class="btn btn-danger btn-sm" data-name="${esc(f.name)}" onclick="deleteAttachment(this.dataset.name)" title="Supprimer définitivement ce fichier">🗑</button>
        </div>`).join('');
    }
  }
  // Retire de la sélection les fichiers qui n'existent plus
  const names = new Set(files.map(f => f.name));
  state.attachments = state.attachments.filter(n => names.has(n));
  renderAttachList();
}

function toggleAttach(name, checked) {
  if (checked) { if (!state.attachments.includes(name)) state.attachments.push(name); }
  else state.attachments = state.attachments.filter(n => n !== name);
  renderAttachList();
}

async function deleteAttachment(name) {
  if (!confirm(`Supprimer définitivement « ${name} » ?`)) return;
  await api('DELETE', `/api/attachments/${encodeURIComponent(name)}`);
  state.attachments = state.attachments.filter(n => n !== name);
  delete _attachSizes[name];
  await refreshServerAttachList();
}

// Au démarrage : synchronise la sélection avec ce qui existe réellement sur le serveur
async function syncAttachmentsWithServer() {
  try { await refreshServerAttachList(); } catch (e) { renderAttachList(); }
}
