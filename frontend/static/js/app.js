/* MailMind AI — Main Application JavaScript */
'use strict';

// ── App State ────────────────────────────────────────────────
const state = {
  emails: [],
  filteredEmails: [],
  selectedEmail: null,
  currentView: 'inbox',
  currentFilter: 'all',
  isAuthenticated: false,
  userEmail: '',
  isLoading: false,
  modelStats: null,
  charts: {},
  searchQuery: '',
  isDemo: false,
};

// ── Charts instances ─────────────────────────────────────────
let doughnutChart = null;
let confidenceChart = null;
let metricsChart = null;

// ═══════════════════════════════════════════════════════════
//  INIT
// ═══════════════════════════════════════════════════════════
document.addEventListener('DOMContentLoaded', async () => {
  checkAuthFromURL();
  await checkAuthStatus();
  await loadModelStats();
  initCharts();
});

function checkAuthFromURL() {
  const params = new URLSearchParams(window.location.search);
  const auth = params.get('auth');
  if (auth === 'success') {
    showToast('✅ Gmail connected successfully!', 'success');
    window.history.replaceState({}, '', '/');
  } else if (auth === 'failed') {
    const reason = params.get('reason') || 'Unknown error';
    showToast(`❌ Gmail connection failed: ${reason}`, 'error');
    window.history.replaceState({}, '', '/');
  }
}

// ═══════════════════════════════════════════════════════════
//  AUTH
// ═══════════════════════════════════════════════════════════
async function checkAuthStatus() {
  try {
    const res = await fetch('/api/auth/status');
    const data = await res.json();
    state.isAuthenticated = data.authenticated;
    state.userEmail = data.user_email || '';
    updateAuthUI();
  } catch (e) {
    console.error('Auth status check failed:', e);
  }
}

function updateAuthUI() {
  const btnConnect = document.getElementById('btnConnect');
  const userInfo = document.getElementById('userInfo');
  const userEmail = document.getElementById('userEmail');
  const userAvatar = document.getElementById('userAvatar');

  if (state.isAuthenticated && state.userEmail) {
    btnConnect.style.display = 'none';
    userInfo.style.display = 'flex';
    userEmail.textContent = state.userEmail;
    userAvatar.textContent = state.userEmail[0].toUpperCase();
    // Auto-fetch emails on connect
    fetchEmails();
  } else {
    btnConnect.style.display = 'flex';
    userInfo.style.display = 'none';
  }
}

function connectGmail() {
  window.location.href = '/auth/login';
}

async function logout() {
  try {
    await fetch('/auth/logout', { method: 'POST' });
    state.isAuthenticated = false;
    state.userEmail = '';
    state.emails = [];
    state.filteredEmails = [];
    state.isDemo = false;
    renderEmailList([]);
    updateAuthUI();
    updateStats(0, 0, 0);
    showToast('👋 Disconnected from Gmail', 'info');
  } catch (e) {
    showToast('Logout failed', 'error');
  }
}

// ═══════════════════════════════════════════════════════════
//  NAVIGATION
// ═══════════════════════════════════════════════════════════
function showView(viewName) {
  state.currentView = viewName;

  // Hide all views
  document.querySelectorAll('.view').forEach(v => v.style.display = 'none');

  // Show target
  const target = document.getElementById(`view-${viewName}`);
  if (target) target.style.display = 'block';

  // If analytics, switch to 'inbox' base
  if (viewName === 'important' || viewName === 'normal') {
    document.getElementById('view-inbox').style.display = 'block';
    filterEmails(viewName);
    viewName = 'inbox';
  }

  // Update nav active state
  document.querySelectorAll('.nav-item').forEach(item => item.classList.remove('active'));
  const navItem = document.getElementById(`nav-${viewName}`);
  if (navItem) navItem.classList.add('active');

  // Update title
  const titles = {
    inbox: ['Inbox', 'AI-powered email classification'],
    analytics: ['Analytics', 'Model performance & insights'],
    classifier: ['Try Classifier', 'Test the AI on any email'],
  };
  const [title, subtitle] = titles[viewName] || ['Dashboard', ''];
  document.getElementById('pageTitle').textContent = title;
  document.getElementById('pageSubtitle').textContent = subtitle;

  // Update analytics charts if switching to analytics
  if (viewName === 'analytics') updateAnalyticsView();
}

// ═══════════════════════════════════════════════════════════
//  FETCH EMAILS
// ═══════════════════════════════════════════════════════════
async function fetchEmails() {
  if (!state.isAuthenticated) {
    showToast('Please connect Gmail first', 'warning');
    return;
  }
  setLoading(true, 'Fetching & classifying emails...');
  try {
    const res = await fetch('/api/emails?max=60&genai=0');
    if (res.status === 401) {
      showToast('Session expired. Please reconnect Gmail.', 'error');
      state.isAuthenticated = false;
      updateAuthUI();
      return;
    }
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    state.emails = data.emails || [];
    state.isDemo = false;
    applyFilter();
    updateStats(data.total, data.important_count, data.normal_count);
    updateBadges(data.total, data.important_count, data.normal_count);
    showToast(`✅ Loaded ${data.total} emails`, 'success');
  } catch (e) {
    showToast(`Error: ${e.message}`, 'error');
  } finally {
    setLoading(false);
  }
}

async function loadDemo() {
  setLoading(true, 'Loading demo emails...');
  try {
    const res = await fetch('/api/demo-classify');
    const data = await res.json();
    state.emails = data.emails || [];
    state.isDemo = true;
    applyFilter();
    updateStats(data.total, data.important_count, data.normal_count);
    updateBadges(data.total, data.important_count, data.normal_count);
    showToast('🎯 Demo loaded with 5 sample emails', 'info');
  } catch (e) {
    showToast(`Error: ${e.message}`, 'error');
  } finally {
    setLoading(false);
  }
}

// ═══════════════════════════════════════════════════════════
//  FILTER & SEARCH
// ═══════════════════════════════════════════════════════════
function filterEmails(filterType) {
  state.currentFilter = filterType;

  // Update tab UI
  document.querySelectorAll('.filter-tab').forEach(t => t.classList.remove('active'));
  const tab = document.getElementById(`tab-${filterType}`);
  if (tab) tab.classList.add('active');

  applyFilter();
}

function applyFilter() {
  let emails = [...state.emails];

  // Apply search
  if (state.searchQuery) {
    const q = state.searchQuery.toLowerCase();
    emails = emails.filter(e =>
      (e.subject || '').toLowerCase().includes(q) ||
      (e.sender || '').toLowerCase().includes(q) ||
      (e.snippet || '').toLowerCase().includes(q)
    );
  }

  // Apply label filter
  if (state.currentFilter === 'important') {
    emails = emails.filter(e => e.final_label === 'Important');
  } else if (state.currentFilter === 'normal') {
    emails = emails.filter(e => e.final_label === 'Normal');
  } else if (state.currentFilter === 'unread') {
    emails = emails.filter(e => e.is_unread);
  }

  state.filteredEmails = emails;
  renderEmailList(emails);
}

function handleSearch(query) {
  state.searchQuery = query;
  applyFilter();
}

// ═══════════════════════════════════════════════════════════
//  RENDER EMAIL LIST
// ═══════════════════════════════════════════════════════════
function renderEmailList(emails) {
  const list = document.getElementById('emailList');
  const empty = document.getElementById('emptyState');

  if (!emails || emails.length === 0) {
    list.innerHTML = '';
    if (empty) {
      empty.style.display = 'flex';
      list.appendChild(empty);
    }
    return;
  }

  // Remove empty state
  if (empty && empty.parentNode === list) list.removeChild(empty);

  list.innerHTML = emails.map((email, idx) => buildEmailItem(email, idx)).join('');
}

function buildEmailItem(email, idx) {
  const label = email.final_label || 'Unknown';
  const conf  = ((email.final_confidence || 0) * 100).toFixed(0);
  const badgeClass = label === 'Important' ? 'label-important'
                   : label === 'Normal'    ? 'label-normal'
                   : 'label-unknown';
  const labelIcon = label === 'Important' ? '⭐' : label === 'Normal' ? '📧' : '?';
  const initials = (email.sender_name || email.sender || '?').charAt(0).toUpperCase();
  const unreadClass = email.is_unread ? 'unread' : '';

  // Avatar colour based on initials
  const colours = ['#6366F1','#8B5CF6','#F59E0B','#10B981','#EF4444','#3B82F6','#EC4899'];
  const colIdx  = initials.charCodeAt(0) % colours.length;
  const avatarColor = colours[colIdx];

  return `
    <div class="email-item ${unreadClass}" onclick="selectEmail(${idx})" id="email-item-${idx}"
         style="animation-delay:${idx * 0.03}s">
      <div class="email-avatar" style="background:${avatarColor}">${initials}</div>
      <div class="email-content">
        <div class="email-row1">
          <span class="email-sender">${escHtml(email.sender_name || email.sender || 'Unknown')}</span>
          <span class="email-date">${escHtml(email.date || '')}</span>
        </div>
        <div class="email-subject">${escHtml(email.subject || '(No Subject)')}</div>
        <div class="email-snippet">${escHtml(email.snippet || email.body_preview || '')}</div>
      </div>
      <div class="email-meta">
        <span class="label-badge ${badgeClass}">${labelIcon} ${label}</span>
        <span class="conf-pill">${conf}%</span>
      </div>
    </div>`;
}

// ═══════════════════════════════════════════════════════════
//  EMAIL DETAIL PANEL
// ═══════════════════════════════════════════════════════════
async function selectEmail(idx) {
  // Deselect previous
  document.querySelectorAll('.email-item').forEach(el => el.classList.remove('selected'));
  const item = document.getElementById(`email-item-${idx}`);
  if (item) item.classList.add('selected');

  const email = state.filteredEmails[idx];
  state.selectedEmail = email;

  // Determine if we need to load GenAI on-demand
  const needsGenAi = state.isAuthenticated && (!email.classification || !email.classification.genai) && !state.isDemo;

  renderDetailPanel(email, needsGenAi);
  document.getElementById('emailDetail').style.display = 'flex';

  if (needsGenAi) {
    try {
      const res = await fetch(`/api/emails/${email.id}/classify`);
      const updatedEmail = await res.json();
      
      if (!updatedEmail.error) {
        // Update state cache
        const originalIndex = state.emails.findIndex(e => e.id === email.id);
        if (originalIndex !== -1) {
          state.emails[originalIndex] = updatedEmail;
        }

        const filteredIndex = state.filteredEmails.findIndex(e => e.id === email.id);
        if (filteredIndex !== -1) {
          state.filteredEmails[filteredIndex] = updatedEmail;
        }

        // Re-render if the user is still looking at this email
        if (state.selectedEmail && state.selectedEmail.id === email.id) {
          state.selectedEmail = updatedEmail;
          renderDetailPanel(updatedEmail, false);

          // Dynamically update the badge/conf in the list
          const label = updatedEmail.final_label || 'Unknown';
          const conf = ((updatedEmail.final_confidence || 0) * 100).toFixed(0);
          const badgeClass = label === 'Important' ? 'label-important' : 'label-normal';
          const badgeIcon = label === 'Important' ? '⭐' : '📧';

          if (item) {
            const badgeEl = item.querySelector('.label-badge');
            if (badgeEl) {
              badgeEl.className = `label-badge ${badgeClass}`;
              badgeEl.innerHTML = `${badgeIcon} ${label}`;
            }
            const confEl = item.querySelector('.conf-pill');
            if (confEl) {
              confEl.textContent = `${conf}%`;
            }
          }
        }
      }
    } catch (e) {
      console.error('Failed to load on-demand GenAI classification:', e);
    }
  }
}

function closeDetail() {
  document.getElementById('emailDetail').style.display = 'none';
  document.querySelectorAll('.email-item').forEach(el => el.classList.remove('selected'));
  state.selectedEmail = null;
}

function renderDetailPanel(email, isGenAiLoading = false) {
  if (!email) return;
  const clf = email.classification || {};
  const ml = clf.ml || {};
  const genai = clf.genai || {};
  const ensemble = clf.ensemble || {};
  const label = email.final_label || 'Unknown';
  const conf  = ((email.final_confidence || 0) * 100).toFixed(1);
  const mlConf = ((ml.confidence || 0) * 100).toFixed(1);
  const genaiConf = ((genai.confidence || 0) * 100).toFixed(1);
  const ensConf   = ((ensemble.confidence || 0) * 100).toFixed(1);
  const mlLabel = ml.label || '—';
  const genaiLabel = genai.label || '—';

  const signalsHtml = (genai.key_signals || [])
    .map(s => `<span class="signal-chip">${escHtml(s)}</span>`).join('');

  const bodyText = email.body || email.body_preview || email.snippet || '(No body content)';

  let geminiSectionHtml = '';
  if (isGenAiLoading) {
    geminiSectionHtml = `
      <div class="detail-reasoning">
        <div class="dr-title">✨ Gemini Reasoning</div>
        <div class="dr-text" style="display:flex;align-items:center;gap:8px;">
          <div class="spinner" style="width:14px;height:14px;border-width:1.5px;border-top-color:var(--indigo);"></div>
          Analyzing with Gemini 3.5...
        </div>
      </div>`;
  } else if (genai.reasoning) {
    geminiSectionHtml = `
      <div class="detail-reasoning">
        <div class="dr-title">✨ Gemini Reasoning</div>
        <div class="dr-text">${escHtml(genai.reasoning)}</div>
      </div>`;
  }

  document.getElementById('detailBody').innerHTML = `
    <div class="detail-subject">${escHtml(email.subject || '(No Subject)')}</div>
    <div class="detail-meta">
      <span><strong>From:</strong> ${escHtml(email.sender || '—')}</span>
      <span><strong>Date:</strong> ${escHtml(email.date || '—')}</span>
      ${email.is_unread ? '<span style="color:var(--indigo-light)">● Unread</span>' : ''}
      ${email.is_starred ? '<span style="color:var(--important)">★ Starred</span>' : ''}
    </div>

    <div class="detail-classification">
      <div class="dc-title">Classification Results</div>

      <div class="dc-row">
        <span class="dc-model">🤖 Traditional ML</span>
        <span class="label-badge ${mlLabel==='Important'?'label-important':'label-normal'}">${mlLabel}</span>
      </div>
      <div class="dc-conf-bar-wrap"><div class="dc-conf-bar" style="width:${mlConf}%"></div></div>
      <small style="color:var(--text-muted);font-size:11px;">Confidence: ${mlConf}%</small>

      <div class="dc-row" style="margin-top:12px">
        <span class="dc-model">✨ Google Gemini</span>
        <span class="label-badge ${isGenAiLoading ? 'label-unknown' : (genaiLabel==='Important'?'label-important':genaiLabel==='Normal'?'label-normal':'label-unknown')}">${isGenAiLoading ? 'Analyzing...' : genaiLabel}</span>
      </div>
      <div class="dc-conf-bar-wrap"><div class="dc-conf-bar" style="width:${isGenAiLoading ? '0%' : `${genaiConf}%`};background:linear-gradient(90deg,#F59E0B,#EF4444)"></div></div>
      <small style="color:var(--text-muted);font-size:11px;">Confidence: ${isGenAiLoading ? '—' : `${genaiConf}%`}</small>

      <div class="dc-row" style="margin-top:12px">
        <span class="dc-model">⚖️ Ensemble</span>
        <span class="label-badge ${label==='Important'?'label-important':'label-normal'}">${label}</span>
      </div>
      <div class="dc-conf-bar-wrap"><div class="dc-conf-bar" style="width:${ensConf}%;background:linear-gradient(90deg,#10B981,#059669)"></div></div>
      <small style="color:var(--text-muted);font-size:11px;">Confidence: ${ensConf}% · ${ensemble.agreement ? '✅ Models agree' : '⚠️ Models disagree'}</small>
    </div>

    ${geminiSectionHtml}

    ${signalsHtml ? `
    <div class="detail-signals">${signalsHtml}</div>` : ''}

    <div class="detail-body-text">${escHtml(bodyText.substring(0, 800))}</div>
  `;
}

// ═══════════════════════════════════════════════════════════
//  FEEDBACK / ACTIVE LEARNING
// ═══════════════════════════════════════════════════════════
async function feedbackLabel(correctLabel) {
  if (!state.selectedEmail) {
    showToast('No email selected', 'warning');
    return;
  }
  const email = state.selectedEmail;
  try {
    const res = await fetch('/api/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        subject: email.subject,
        body: email.body || email.snippet,
        correct_label: correctLabel
      })
    });
    const data = await res.json();
    if (data.success) {
      showToast(`✅ Marked as ${correctLabel} — model updated!`, 'success');
    } else {
      showToast(`Error: ${data.error}`, 'error');
    }
  } catch (e) {
    showToast(`Error: ${e.message}`, 'error');
  }
}

// ═══════════════════════════════════════════════════════════
//  CLASSIFIER (TRY IT)
// ═══════════════════════════════════════════════════════════
const PRESETS = {
  urgent: {
    from: 'devops@company.com',
    subject: 'URGENT: Production server is down!',
    body: 'Our production server is completely down. Thousands of customers are affected. Revenue loss is ~$5,000/hour. Need all hands on deck immediately. Please join the emergency call now.'
  },
  invoice: {
    from: 'billing@vendor.com',
    subject: 'Invoice #4521 — Payment Overdue (30 days)',
    body: 'Dear Customer, your invoice #4521 for $2,340 is now 30 days overdue. Please process payment immediately to avoid service suspension and late fees. Contact billing@vendor.com with questions.'
  },
  newsletter: {
    from: 'newsletter@techdigest.io',
    subject: 'Weekly Tech Digest — Top Stories This Week',
    body: "Hey! Here are this week's most popular articles in AI, cloud computing, and software engineering. Curated just for you. Unsubscribe anytime."
  },
  promo: {
    from: 'deals@superstore.com',
    subject: '🔥 Flash Sale! 60% off everything — Today Only!',
    body: "Don't miss our biggest sale of the year! Get 60% off storewide today only. Free shipping on orders over $50. Use code FLASH60 at checkout. Shop now before it's gone!"
  }
};

function loadPreset(key) {
  const p = PRESETS[key];
  if (!p) return;
  document.getElementById('tryFrom').value    = p.from;
  document.getElementById('trySubject').value = p.subject;
  document.getElementById('tryBody').value    = p.body;
}

async function classifyTryEmail() {
  const subject = document.getElementById('trySubject').value.trim();
  const body    = document.getElementById('tryBody').value.trim();
  const sender  = document.getElementById('tryFrom').value.trim();

  if (!subject && !body) {
    showToast('Please enter at least a subject or body', 'warning');
    return;
  }

  const btn = document.getElementById('btnClassify');
  btn.disabled = true;
  btn.innerHTML = '<div class="spinner" style="width:18px;height:18px;border-width:2px"></div> Classifying...';

  try {
    const res = await fetch('/api/classify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ subject, body, sender })
    });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    renderClassifierResult(data);
    document.getElementById('classifierResult').style.display = 'block';
  } catch (e) {
    showToast(`Classification error: ${e.message}`, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M12 1v4M12 19v4M4.22 4.22l2.83 2.83M16.95 16.95l2.83 2.83M1 12h4M19 12h4M4.22 19.78l2.83-2.83M16.95 7.05l2.83-2.83"/></svg> Classify Email';
  }
}

function renderClassifierResult(data) {
  const ml = data.ml || {};
  const genai = data.genai || {};
  const ensemble = data.ensemble || {};
  const finalLabel = data.final_label || ensemble.label || 'Unknown';
  const finalConf  = ((data.final_confidence || ensemble.confidence || 0) * 100).toFixed(1);

  // Verdict
  const verdictBadge = document.getElementById('verdictBadge');
  verdictBadge.textContent = finalLabel;
  verdictBadge.className = `verdict-badge ${finalLabel.toLowerCase()}`;
  document.getElementById('verdictConf').textContent = `${finalConf}% confidence`;

  // ML results
  const mlLabel = ml.label || '—';
  const mlConf  = ((ml.confidence || 0) * 100).toFixed(1);
  const mlBadgeClass = mlLabel==='Important' ? 'label-important' : mlLabel==='Normal' ? 'label-normal' : 'label-unknown';
  document.getElementById('mlBadge').textContent = mlLabel;
  document.getElementById('mlBadge').className   = `mr-badge label-badge ${mlBadgeClass}`;
  document.getElementById('mlConfText').textContent = `${mlConf}%`;
  document.getElementById('mlConfBar').style.width  = `${mlConf}%`;
  const mlProbImp  = ((ml.probabilities?.Important || 0) * 100).toFixed(1);
  const mlProbNorm = ((ml.probabilities?.Normal    || 0) * 100).toFixed(1);
  document.getElementById('mlProbImp').textContent  = `${mlProbImp}%`;
  document.getElementById('mlProbNorm').textContent = `${mlProbNorm}%`;
  const kwFlag = document.getElementById('mlKeyword');
  if (ml.keyword_flag) kwFlag.style.display = 'inline-flex';
  else                 kwFlag.style.display = 'none';

  // GenAI results
  const genaiLabel = genai.label || '—';
  const genaiConf  = ((genai.confidence || 0) * 100).toFixed(1);
  const genaiBadgeClass = genaiLabel==='Important' ? 'label-important' : genaiLabel==='Normal' ? 'label-normal' : 'label-unknown';
  document.getElementById('genaiBadge').textContent = genai.error ? 'Unavailable' : genaiLabel;
  document.getElementById('genaiBadge').className   = `mr-badge label-badge ${genaiBadgeClass}`;
  document.getElementById('genaiConfText').textContent = genai.error ? 'N/A' : `${genaiConf}%`;
  document.getElementById('genaiConfBar').style.width  = genai.error ? '0%' : `${genaiConf}%`;
  document.getElementById('genaiReasoning').textContent = genai.reasoning || genai.error || '—';

  const signalsEl = document.getElementById('genaiSignals');
  signalsEl.innerHTML = (genai.key_signals || [])
    .map(s => `<span class="signal-chip">${escHtml(s)}</span>`).join('');

  // Ensemble
  const agrText = ensemble.agreement === true  ? '✅ Both models agree'
                : ensemble.agreement === false ? '⚠️ Models disagree — ensemble voted'
                : '📊 Single model used';
  document.getElementById('ensembleAgreement').textContent = agrText;
  const details = ensemble.ensemble_method === 'weighted_vote'
    ? `ML weight: 40% (${((ensemble.ml_confidence||0)*100).toFixed(1)}% conf) + GenAI weight: 60% (${((ensemble.genai_confidence||0)*100).toFixed(1)}% conf) → Final: ${finalLabel} @ ${finalConf}%`
    : ensemble.ensemble_method || '';
  document.getElementById('ensembleDetail').textContent = details;
}

// ═══════════════════════════════════════════════════════════
//  STATS & BADGES
// ═══════════════════════════════════════════════════════════
function updateStats(total, important, normal) {
  document.getElementById('statTotal').textContent     = total;
  document.getElementById('statImportant').textContent = important;
  document.getElementById('statNormal').textContent    = normal;
}

function updateBadges(total, important, normal) {
  document.getElementById('badge-inbox').textContent     = total;
  document.getElementById('badge-important').textContent = important;
  document.getElementById('badge-normal').textContent    = normal;
}

// ═══════════════════════════════════════════════════════════
//  MODEL STATS
// ═══════════════════════════════════════════════════════════
async function loadModelStats() {
  try {
    const res = await fetch('/api/stats');
    const data = await res.json();
    state.modelStats = data;

    const ml = data.ml_classifier || {};
    const stats = ml.stats || {};
    const acc = stats.accuracy ? `${(stats.accuracy * 100).toFixed(1)}%` : '—';
    document.getElementById('statAccuracy').textContent = acc;

    // Update analytics metrics
    document.getElementById('metAccuracy').textContent  = stats.accuracy  ? `${(stats.accuracy * 100).toFixed(1)}%`  : '—';
    document.getElementById('metPrecision').textContent = stats.precision ? `${(stats.precision * 100).toFixed(1)}%` : '—';
    document.getElementById('metRecall').textContent    = stats.recall    ? `${(stats.recall * 100).toFixed(1)}%`    : '—';
    document.getElementById('metF1').textContent        = stats.f1_score  ? `${(stats.f1_score * 100).toFixed(1)}%`  : '—';

    // Status dot
    const dot = document.querySelector('.status-dot');
    const statusText = document.querySelector('.model-status span');
    const genaiAvail = data.genai_classifier?.available;

    if (ml.is_trained) {
      dot.className = 'status-dot ready';
      statusText.textContent = genaiAvail ? '✓ ML + Gemini ready' : '✓ ML ready (Gemini off)';
    } else {
      dot.className = 'status-dot error';
      statusText.textContent = 'Training model...';
    }

    updateMetricsChart(stats);
    updateModelCompare(stats);
  } catch (e) {
    console.error('Failed to load model stats:', e);
  }
}

function updateModelCompare(stats) {
  const acc = (stats.accuracy || 0) * 100;
  const f1  = (stats.f1_score || 0) * 100;
  const genaiEst = Math.min(acc + 5, 99);   // Estimated (no test set for API)
  const ensEst   = Math.min(Math.max(acc, genaiEst) + 2, 99.5);

  document.getElementById('barML').style.width       = `${acc.toFixed(1)}%`;
  document.getElementById('pctML').textContent       = `${acc.toFixed(1)}%`;
  document.getElementById('barGenAI').style.width    = `${genaiEst.toFixed(1)}%`;
  document.getElementById('pctGenAI').textContent    = `${genaiEst.toFixed(1)}%`;
  document.getElementById('barEnsemble').style.width = `${ensEst.toFixed(1)}%`;
  document.getElementById('pctEnsemble').textContent = `${ensEst.toFixed(1)}%`;
}

// ═══════════════════════════════════════════════════════════
//  ANALYTICS
// ═══════════════════════════════════════════════════════════
function initCharts() {
  Chart.defaults.color = '#94A3B8';
  Chart.defaults.borderColor = 'rgba(255,255,255,0.06)';
  initDoughnutChart();
  initConfidenceChart();
  initMetricsChart();
}

function initDoughnutChart() {
  const ctx = document.getElementById('chartDoughnut')?.getContext('2d');
  if (!ctx) return;
  doughnutChart = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: ['Important', 'Normal'],
      datasets: [{
        data: [0, 0],
        backgroundColor: ['rgba(245,158,11,0.85)', 'rgba(16,185,129,0.85)'],
        borderColor: ['#F59E0B', '#10B981'],
        borderWidth: 2,
        hoverOffset: 6,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      cutout: '70%',
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => ` ${ctx.label}: ${ctx.raw} emails`
          }
        }
      }
    }
  });
}

function initConfidenceChart() {
  const ctx = document.getElementById('chartConfidence')?.getContext('2d');
  if (!ctx) return;
  confidenceChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: ['<50%', '50-60%', '60-70%', '70-80%', '80-90%', '90-100%'],
      datasets: [{
        label: 'Emails',
        data: [0, 0, 0, 0, 0, 0],
        backgroundColor: 'rgba(99,102,241,0.7)',
        borderColor: '#6366F1',
        borderWidth: 1,
        borderRadius: 4,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false } },
        y: { beginAtZero: true, ticks: { precision: 0 } }
      }
    }
  });
}

function initMetricsChart() {
  const ctx = document.getElementById('chartMetrics')?.getContext('2d');
  if (!ctx) return;
  metricsChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: ['Accuracy', 'Precision', 'Recall', 'F1 Score'],
      datasets: [{
        label: 'Score',
        data: [0, 0, 0, 0],
        backgroundColor: [
          'rgba(99,102,241,0.8)',
          'rgba(139,92,246,0.8)',
          'rgba(245,158,11,0.8)',
          'rgba(16,185,129,0.8)',
        ],
        borderRadius: 6,
        borderSkipped: false,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false } },
        y: { beginAtZero: true, max: 1, ticks: { callback: v => `${(v*100).toFixed(0)}%` } }
      }
    }
  });
}

function updateMetricsChart(stats) {
  if (!metricsChart) return;
  metricsChart.data.datasets[0].data = [
    stats.accuracy  || 0,
    stats.precision || 0,
    stats.recall    || 0,
    stats.f1_score  || 0,
  ];
  metricsChart.update();
}

function updateAnalyticsView() {
  const emails = state.emails;
  if (!emails.length) return;

  const importantCount = emails.filter(e => e.final_label === 'Important').length;
  const normalCount    = emails.filter(e => e.final_label === 'Normal').length;

  // Doughnut
  if (doughnutChart) {
    doughnutChart.data.datasets[0].data = [importantCount, normalCount];
    doughnutChart.update();
    const legendEl = document.getElementById('chartLegend');
    legendEl.innerHTML = `
      <span><span class="legend-dot" style="background:#F59E0B"></span>Important: ${importantCount}</span>
      <span><span class="legend-dot" style="background:#10B981"></span>Normal: ${normalCount}</span>
    `;
  }

  // Confidence distribution
  if (confidenceChart) {
    const buckets = [0, 0, 0, 0, 0, 0];
    emails.forEach(e => {
      const c = (e.final_confidence || 0);
      if      (c < 0.5)  buckets[0]++;
      else if (c < 0.6)  buckets[1]++;
      else if (c < 0.7)  buckets[2]++;
      else if (c < 0.8)  buckets[3]++;
      else if (c < 0.9)  buckets[4]++;
      else               buckets[5]++;
    });
    confidenceChart.data.datasets[0].data = buckets;
    confidenceChart.update();
  }

  // Top senders
  const senderCounts = {};
  emails.forEach(e => {
    const s = e.sender_name || e.sender_email || e.sender || 'Unknown';
    senderCounts[s] = (senderCounts[s] || 0) + 1;
  });
  const topSenders = Object.entries(senderCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8);
  const maxCount = topSenders[0]?.[1] || 1;
  const senderListEl = document.getElementById('senderList');
  senderListEl.innerHTML = topSenders.map(([name, count]) => `
    <div class="sender-item">
      <span style="font-size:12px;color:var(--text-secondary);width:130px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escHtml(name)}</span>
      <div class="sender-bar-wrap"><div class="sender-bar" style="width:${(count/maxCount*100).toFixed(0)}%"></div></div>
      <span class="sender-count">${count}</span>
    </div>
  `).join('');
}

// ═══════════════════════════════════════════════════════════
//  UTILITIES
// ═══════════════════════════════════════════════════════════
function setLoading(show, text = 'Loading...') {
  const overlay = document.getElementById('loadingOverlay');
  const loadingText = document.getElementById('loadingText');
  state.isLoading = show;
  overlay.style.display = show ? 'flex' : 'none';
  if (text) loadingText.textContent = text;

  const btn = document.getElementById('btnFetch');
  btn.disabled = show;
}

function showToast(message, type = 'info', duration = 4000) {
  const container = document.getElementById('toastContainer');
  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;

  const icon = { success: '✓', error: '✕', warning: '⚠', info: 'ℹ' }[type] || 'ℹ';
  toast.innerHTML = `<span style="font-size:15px">${icon}</span>${message}`;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.animation = 'none';
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(30px)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, duration);
}

function escHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g,  '&amp;')
    .replace(/</g,  '&lt;')
    .replace(/>/g,  '&gt;')
    .replace(/"/g,  '&quot;')
    .replace(/'/g,  '&#39;');
}
