/* GrowthLens dashboard. Reads window.GROWTHLENS (dashboard/data.js, built by growthlens/pipeline.py). */
(function () {
  'use strict';
  const D = window.GROWTHLENS;
  const S = window.GLStats;
  if (!D) { document.querySelector('main').innerHTML = '<p>Data file missing: run <code>python -m growthlens.pipeline</code>.</p>'; return; }

  // ---------- helpers ----------
  const COLORS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
  const CH_COLOR = {}; D.channels.filter(c => c !== 'All').forEach((c, i) => { CH_COLOR[c] = COLORS[i]; });
  const GREY = '#9aa0a8', GRID = '#eceef1', INK2 = '#555b65';
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (v, d = 0) => v == null || Number.isNaN(v) ? '–' : Number(v).toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d });
  const pct = (v, d = 1) => v == null || Number.isNaN(v) ? '–' : (v * 100).toFixed(d) + '%';
  const pp = (v, d = 1) => v == null ? '–' : (v >= 0 ? '+' : '−') + Math.abs(v * 100).toFixed(d) + ' pp';
  const inr = (v, d = 0) => v == null ? '–' : '₹' + num(v, d);
  const fmtDate = s => new Date(s + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  const pval = p => p < 0.001 ? '< 0.001' : p.toFixed(3);
  const charts = {};
  const state = { tab: 'overview', channel: 'All', from: D.meta.observation_start, to: D.meta.observation_end };

  if (window.Chart) {
    Chart.defaults.font.family = getComputedStyle(document.documentElement).fontFamily;
    Chart.defaults.font.size = 12;
    Chart.defaults.color = INK2;
    Chart.defaults.plugins.legend.labels.boxWidth = 12;
    Chart.defaults.plugins.tooltip.backgroundColor = '#ffffff';
    Chart.defaults.plugins.tooltip.titleColor = '#191919';
    Chart.defaults.plugins.tooltip.bodyColor = '#191919';
    Chart.defaults.plugins.tooltip.borderColor = '#d0d3d8';
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.maintainAspectRatio = false;
  }

  function chart(id, config) {
    if (charts[id]) charts[id].destroy();
    const el = document.getElementById(id);
    if (!el || !window.Chart) return null;
    charts[id] = new Chart(el, config);
    return charts[id];
  }
  const axis = (extra = {}) => ({ grid: { color: GRID }, border: { display: false }, ...extra });

  function csv(rows, cols) {
    const head = cols.map(c => c.label).join(',');
    const body = rows.map(r => cols.map(c => {
      const v = typeof c.get === 'function' ? c.get(r) : r[c.key];
      const s = v == null ? '' : String(v);
      return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    }).join(','));
    return [head, ...body].join('\n');
  }
  function download(name, text) {
    const blob = new Blob([text], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name; a.style.display = 'none';
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
  }
  const dlBtn = (id, label = 'Download CSV') => `<button class="btn" id="${id}" type="button">${esc(label)}</button>`;
  const kpi = (label, value, foot = '', id = '') => `<div class="kpi"${id ? ` data-kpi="${id}"` : ''}><div class="label">${esc(label)}</div><div class="value">${value}</div>${foot ? `<div class="foot">${foot}</div>` : ''}</div>`;
  const cur = () => D.by_channel[state.channel];

  // ---------- filters ----------
  const fCh = document.getElementById('f-channel');
  fCh.innerHTML = D.channels.map(c => `<option value="${esc(c)}">${c === 'All' ? 'All channels' : esc(c)}</option>`).join('');
  const fFrom = document.getElementById('f-from'), fTo = document.getElementById('f-to');
  [fFrom, fTo].forEach(el => { el.min = D.meta.observation_start; el.max = D.meta.observation_end; });
  fFrom.value = state.from; fTo.value = state.to;
  fCh.addEventListener('change', () => { state.channel = fCh.value; render(); });
  function onDate() {
    let a = fFrom.value || D.meta.observation_start, b = fTo.value || D.meta.observation_end;
    if (a > b) { [a, b] = [b, a]; fFrom.value = a; fTo.value = b; }
    state.from = a; state.to = b; render();
  }
  fFrom.addEventListener('change', onDate); fTo.addEventListener('change', onDate);

  function updateFilterUi() {
    const note = document.getElementById('filter-note');
    const usesChannel = ['overview', 'activation', 'retention'].includes(state.tab);
    const usesDate = state.tab === 'overview';
    fCh.disabled = !usesChannel;
    fFrom.disabled = fTo.disabled = !usesDate;
    document.querySelectorAll('.f-date').forEach(el => { el.style.opacity = usesDate ? 1 : 0.45; });
    note.textContent = state.tab === 'channels' ? 'This section always compares all channels.'
      : state.tab === 'experiment' ? 'Experiment results use every assigned user (intent-to-treat); filters do not apply.'
      : state.tab === 'planner' ? 'The planner uses only the inputs below.'
      : usesDate ? 'Date range applies to the daily charts.' : 'Channel filter applies to this section.';
  }

  // ---------- tabs ----------
  const tabs = [...document.querySelectorAll('.tabs button')];
  function show(tab) {
    if (!document.getElementById('tab-' + tab)) tab = 'overview';
    state.tab = tab;
    tabs.forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
    document.querySelectorAll('[data-panel]').forEach(p => { p.hidden = p.dataset.panel !== tab; });
    if (location.hash.slice(1) !== tab) history.replaceState(null, '', '#' + tab);
    render();
  }
  tabs.forEach(b => b.addEventListener('click', () => show(b.dataset.tab)));
  window.addEventListener('hashchange', () => show(location.hash.slice(1)));

  function render() {
    updateFilterUi();
    ({ overview, activation, retention, channels, experiment, planner })[state.tab]();
  }

  // ---------- 1. Growth Overview ----------
  function overview() {
    const C = cur(), k = C.kpis;
    const days = C.daily.filter(d => d.date >= state.from && d.date <= state.to);
    const avgDau = days.length ? days.reduce((s, d) => s + d.dau, 0) / days.length : null;
    const el = document.getElementById('tab-overview');
    const dec = D.decisions, obs = dec.observations;
    el.innerHTML = `
      <h2 class="section-title">Growth Overview${state.channel !== 'All' ? ' · ' + esc(state.channel) : ''}</h2>
      <p class="section-desc">${fmtDate(D.meta.observation_start)} – ${fmtDate(D.meta.observation_end)} 2026, 16 weeks. A user is <b>active</b> on a day if they started at least one quiz that day.</p>
      <div class="kpis">
        ${kpi('Installs', num(k.installs), `${num(k.signups)} signed up`, 'installs')}
        ${kpi('Activation rate', pct(k.activation_rate), `completed a quiz ≤ 7 days after install · n = ${num(k.activation_eligible)}`, 'activation')}
        ${kpi('D7 retention', pct(k.d7), `active on day 7 · n = ${num(k.d7_eligible)}`, 'd7')}
        ${kpi('Avg DAU, last 28 days', num(k.avg_dau_last28, 0), `MAU on ${fmtDate(D.meta.observation_end)}: ${num(k.mau_end)}`, 'dau')}
        ${kpi('Stickiness (DAU / MAU)', pct(k.stickiness_last28), 'avg DAU last 28 days ÷ MAU', 'stickiness')}
        ${kpi('Quiz completion rate', pct(k.quiz_completion_rate), 'attempt-level: completed ÷ started attempts', 'completion')}
        ${kpi('Quizzes per weekly active user', num(k.quizzes_per_wau, 2), 'completed quizzes ÷ WAU, per week', 'qpu')}
      </div>
      <div class="grid">
        <div class="card span-8"><div class="card-head"><div><h2>Active users</h2>
          <p class="desc">DAU, WAU (trailing 7 days) and MAU (trailing 28 days). WAU/MAU start once their window is fully inside the data.
          Selected period: avg DAU <b data-test="period-dau">${num(avgDau, 1)}</b> over ${days.length} days.</p></div>${dlBtn('dl-daily')}</div>
          <div class="chart"><canvas id="c-active" aria-label="DAU, WAU and MAU over time" role="img"></canvas></div></div>
        <div class="card span-4"><h2>New vs returning daily actives</h2>
          <p class="desc">New = active on their install day. Returning = active on a later day.</p>
          <div class="chart"><canvas id="c-newret" aria-label="New and returning daily active users" role="img"></canvas></div></div>
        <div class="card span-6"><h2>Daily installs</h2><p class="desc">Bars: installs per day. Line: 7-day average.</p>
          <div class="chart short"><canvas id="c-installs" aria-label="Daily installs" role="img"></canvas></div></div>
        <div class="card span-6"><h2>Weekly engagement</h2><p class="desc">Completed quizzes per weekly active user (Monday-start weeks).</p>
          <div class="chart short"><canvas id="c-eng" aria-label="Quizzes per weekly active user" role="img"></canvas></div></div>
        <div class="card span-12" id="decisions"><h2>Product decisions</h2>
          <p class="desc">What the simulated data shows, what we recommend, and which numbers are assumptions. All channels.</p>
          <div class="grid">
            <div class="span-12"><h3>Observed in the (simulated) data</h3><ul class="tight">
              <li>Largest absolute loss: <b>${esc(dec.bottlenecks[0].from)} → ${esc(dec.bottlenecks[0].to)}</b> (${num(dec.bottlenecks[0].lost_users)} of eligible installs lost, ${pct(dec.bottlenecks[0].conversion)} convert).</li>
              <li>Weakest conversion: <b>${esc(obs.weakest_conversion_stage.from)} → ${esc(obs.weakest_conversion_stage.to)}</b>: only ${pct(obs.weakest_conversion_stage.conversion)} of signups ever start a quiz within 7 days.</li>
              <li>Retention falls from ${pct(obs.d1)} on day 1 to ${pct(obs.d7)} on day 7 and ${pct(obs.d30)} on day 30: most loss happens in week 1.</li>
              <li>${pct(obs.second_quiz_rate_among_activated)} of activated users complete a second quiz within 7 days of install.</li>
              <li>The simulated "mock exam week" push (week of ${fmtDate(obs.campaign_week.week)}) brought back ${num(obs.campaign_week.resurrected)} resurrected users vs ${num(obs.campaign_week.avg_resurrected_prior_4_weeks, 0)} a week on average before it.</li>
              <li>Personalised first-quiz test: <b>${esc(D.experiment.decision.decision)}</b> (see A/B Experiment).</li>
            </ul></div>
            <div class="span-12"><h3>Recommended next experiments, ranked by RICE</h3>
              <div class="table-wrap"><table><thead><tr><th class="wrap-text">Experiment</th><th>Reach / qtr</th><th>Impact*</th><th>Confidence*</th><th>Effort* (wks)</th><th>RICE</th></tr></thead>
              <tbody>${dec.experiments.map(e => `<tr><td class="wrap-text">${esc(e.name)}</td><td>${num(e.reach_per_quarter)}</td><td>${e.impact}</td><td>${pct(e.confidence, 0)}</td><td>${e.effort_weeks}</td><td><b>${num(e.rice)}</b></td></tr>`).join('')}</tbody></table></div>
              <p class="desc" style="margin-top:6px">* Assumptions. ${esc(dec.rice_assumptions)}</p>
            </div>
            ${dec.experiments.map((e, i) => `<div class="span-4 card" style="background:#fafbfc"><h3 style="margin-top:0">${i + 1}. ${esc(e.name)}</h3>
              <p class="desc" style="margin-bottom:6px"><b>Targets:</b> ${esc(e.target_stage)}</p>
              <p style="margin:0 0 6px;font-size:13px">${esc(e.hypothesis)}</p>
              <p class="desc" style="margin:0"><b>Primary KPI:</b> ${esc(e.primary_kpi)}<br><b>Guardrails:</b> ${e.guardrails.map(esc).join('; ')}</p></div>`).join('')}
          </div></div>
      </div>`;
    const labels = days.map(d => fmtDate(d.date));
    const line = (label, data, color, dash) => ({ label, data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.2, borderDash: dash || [], spanGaps: false });
    chart('c-active', { type: 'line', data: { labels, datasets: [line('DAU', days.map(d => d.dau), COLORS[0]), line('WAU', days.map(d => d.wau), COLORS[1]), line('MAU', days.map(d => d.mau), COLORS[2])] },
      options: { interaction: { mode: 'index', intersect: false }, scales: { x: axis({ ticks: { maxTicksLimit: 8 } }), y: axis({ beginAtZero: true }) } } });
    chart('c-newret', { type: 'bar', data: { labels, datasets: [
        { label: 'Returning', data: days.map(d => d.dau_returning), backgroundColor: COLORS[0], borderRadius: 2 },
        { label: 'New', data: days.map(d => d.dau_new), backgroundColor: COLORS[3], borderRadius: 2 }] },
      options: { interaction: { mode: 'index', intersect: false }, scales: { x: axis({ stacked: true, ticks: { maxTicksLimit: 6 } }), y: axis({ stacked: true, beginAtZero: true }) } } });
    chart('c-installs', { data: { labels, datasets: [
        { type: 'bar', label: 'Installs', data: days.map(d => d.installs), backgroundColor: '#cce3fd', borderRadius: 2, order: 2 },
        { type: 'line', label: '7-day average', data: days.map(d => d.installs_7d_avg), borderColor: COLORS[0], borderWidth: 2, pointRadius: 0, order: 1 }] },
      options: { interaction: { mode: 'index', intersect: false }, scales: { x: axis({ ticks: { maxTicksLimit: 8 } }), y: axis({ beginAtZero: true }) } } });
    const eng = C.weekly_engagement;
    chart('c-eng', { type: 'line', data: { labels: eng.map(w => fmtDate(w.week)), datasets: [line('Quizzes per weekly active user', eng.map(w => w.quizzes_per_active_user), COLORS[0])] },
      options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => ` ${c.parsed.y.toFixed(2)} quizzes per active user (WAU ${num(eng[c.dataIndex].weekly_active)})` } } },
        elements: { point: { radius: 3 } }, scales: { x: axis(), y: axis({ beginAtZero: true }) } } });
    document.getElementById('dl-daily').onclick = () => download(`growthlens_daily_${state.channel.replace(/\W+/g, '_')}.csv`, csv(days, [
      { label: 'date', key: 'date' }, { label: 'installs', key: 'installs' }, { label: 'dau', key: 'dau' }, { label: 'dau_new', key: 'dau_new' },
      { label: 'dau_returning', key: 'dau_returning' }, { label: 'wau', key: 'wau' }, { label: 'mau', key: 'mau' }, { label: 'dau_over_mau', key: 'stickiness' }]));
  }

  // ---------- 2. Activation & Funnels ----------
  function activation() {
    const C = cur(), k = C.kpis, f = C.funnel, t = C.time_to_activation;
    const el = document.getElementById('tab-activation');
    el.innerHTML = `
      <h2 class="section-title">Activation &amp; Funnels${state.channel !== 'All' ? ' · ' + esc(state.channel) : ''}</h2>
      <p class="section-desc">Activation = completing a quiz within 7 days (168 h) of install, after signing up and starting a quiz. Funnel stages must happen in order, each after the previous one, within 7 days of install. Only installs with a full 7 days of observation are included.</p>
      <div class="kpis">
        ${kpi('Activation rate', pct(k.activation_rate), `${num(f[3].users)} of ${num(f[0].users)} eligible installs`, 'act')}
        ${kpi('Onboarding completion', pct(k.onboarding_rate), 'exam selected ≤ 24 h after signup (signups)')}
        ${kpi('Median time to activation', num(t.median_hours, 1) + ' h', `75th percentile: ${num(t.p75_hours, 1)} h (from signup)`)}
        ${kpi('Second quiz (habit)', pct(f[4].users / f[3].users), 'of activated users, within 7 days of install')}
      </div>
      <div class="grid">
        <div class="card span-8"><div class="card-head"><div><h2>Signup-to-activation funnel</h2>
          <p class="desc">Bar length = share of installs. Red figures = users lost at that step.</p></div>${dlBtn('dl-funnel')}</div>
          <div id="funnel">${f.map((s, i) => `<div class="funnel-row" data-stage="${i}">
              <div class="name">${esc(s.stage)}<small>${i === 0 ? 'eligible installs' : pct(s.pct_of_previous) + ' of previous step'}</small></div>
              <div class="funnel-bar" title="${pct(s.pct_of_installs)} of installs"><i style="width:${(s.pct_of_installs * 100).toFixed(2)}%"></i></div>
              <div class="num"><b>${num(s.users)}</b> · ${pct(s.pct_of_installs)}${s.dropped != null ? `<small>−${num(s.dropped)} dropped</small>` : ''}</div></div>`).join('')}
          </div></div>
        <div class="card span-4"><h2>Time to activation</h2><p class="desc">Hours from signup to first completed quiz, activated users (n = ${num(t.activated_users)}).</p>
          <div class="chart short"><canvas id="c-tta" aria-label="Time to activation distribution" role="img"></canvas></div></div>
        <div class="card span-12"><h2>Metric definitions</h2>
          <dl class="defs">
            <dt>Eligible install</dt><dd>Installed at least 7 days (168 h) before the end of the data, so every user had the same chance to convert.</dd>
            <dt>Signed up</dt><dd>First <code>signup</code> event at or after install and within 168 h.</dd>
            <dt>Started first quiz</dt><dd>First <code>quiz_start</code> at or after signup, within 168 h of install. Quiz events logged before signup are ignored (out of order).</dd>
            <dt>Activated</dt><dd>First <code>quiz_complete</code> at or after the user's first recorded <code>quiz_start</code>, within 168 h of install. Each user is counted once.</dd>
            <dt>Second quiz</dt><dd>A second, later <code>quiz_complete</code> within the same 168 h.</dd>
            <dt>User-level, not attempt-level</dt><dd>The funnel tracks users: the completed quiz need not be the same attempt as the first quiz started (a user may abandon one quiz and finish another). Attempt-level completion is a separate metric: <b>quiz completion rate</b> = completed ÷ started attempts, matched by <code>attempt_id</code> (Growth Overview).</dd>
            <dt>Onboarding</dt><dd>Tracked separately (exam selected within 24 h of signup) because users can skip it and still take a quiz.</dd>
            <dt>Data quality</dt><dd>${num(D.meta.data_quality.duplicate_rows_removed)} duplicated events removed; ${num(D.meta.data_quality.completes_without_start)} quiz completions have no matching start event (lost tracking); the ordered funnel only counts a completion that follows a recorded start.</dd>
          </dl></div>
      </div>`;
    chart('c-tta', { type: 'bar', data: { labels: t.buckets.map(b => b.bucket), datasets: [{ label: 'Activated users', data: t.buckets.map(b => b.users), backgroundColor: COLORS[0], borderRadius: 3 }] },
      options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => ` ${num(c.parsed.y)} users (${pct(t.buckets[c.dataIndex].share)})` } } }, scales: { x: axis({ grid: { display: false } }), y: axis({ beginAtZero: true }) } } });
    document.getElementById('dl-funnel').onclick = () => download(`growthlens_funnel_${state.channel.replace(/\W+/g, '_')}.csv`, csv(f, [
      { label: 'stage', key: 'stage' }, { label: 'users', key: 'users' }, { label: 'share_of_installs', key: 'pct_of_installs' },
      { label: 'conversion_from_previous', key: 'pct_of_previous' }, { label: 'dropped', key: 'dropped' }]));
  }

  // ---------- 3. Retention & Engagement ----------
  function retention() {
    const C = cur(), k = C.kpis, all = D.by_channel.All;
    const el = document.getElementById('tab-retention');
    const maxW = 12;
    const heat = v => v == null ? '' : `background: rgba(37,125,224,${(0.08 + Math.min(v / 0.35, 1) * 0.85).toFixed(3)}); color: ${v > 0.17 ? '#fff' : '#191919'}`;
    el.innerHTML = `
      <h2 class="section-title">Retention &amp; Engagement${state.channel !== 'All' ? ' · ' + esc(state.channel) : ''}</h2>
      <p class="section-desc"><b>Active</b> = started a quiz that day. <b>Returning</b> = active on a day after the install day. <b>Retained (Day N)</b> = active on exactly day N after install, measured only for users whose day N has been observed. Users not yet at day N are excluded, never counted as inactive.</p>
      <div class="kpis">
        ${kpi('D1 retention', pct(k.d1), `n = ${num(k.d1_eligible)} eligible installs`, 'd1')}
        ${kpi('D7 retention', pct(k.d7), `n = ${num(k.d7_eligible)}`, 'd7r')}
        ${kpi('D30 retention', pct(k.d30), `n = ${num(k.d30_eligible)} (installs ≤ 21 Aug)`, 'd30')}
        ${kpi('Stickiness (DAU / MAU)', pct(k.stickiness_last28), 'last 28 days')}
      </div>
      <div class="grid">
        <div class="card span-6"><h2>Day-N retention curve</h2><p class="desc">Share of eligible installs active on day N. ${state.channel !== 'All' ? 'Grey line: all channels.' : ''}</p>
          <div class="chart"><canvas id="c-curve" aria-label="Retention curve" role="img"></canvas></div></div>
        <div class="card span-6"><h2>Weekly growth accounting</h2><p class="desc">Active users split into new, retained (active last week too) and resurrected (back after a gap). Churned = active last week, not this week (shown below zero).</p>
          <div class="chart"><canvas id="c-life" aria-label="Weekly new, retained, resurrected and churned users" role="img"></canvas></div></div>
        <div class="card span-12"><div class="card-head"><div><h2>Weekly install cohorts</h2>
          <p class="desc">Week k = active on any day 7k to 7k+6 after install. Grey cells are not yet fully observed for every user in the cohort, so they are left blank rather than shown as 0.</p></div>${dlBtn('dl-cohort')}</div>
          <div class="table-wrap"><table class="heat" id="cohort-table"><thead><tr><th>Install week</th><th>Users</th>${Array.from({ length: maxW }, (_, i) => `<th>W${i + 1}</th>`).join('')}</tr></thead>
          <tbody>${C.cohorts.map(c => `<tr><td>${fmtDate(c.cohort_week)}</td><td>${num(c.size)}</td>${c.cells.slice(1, maxW + 1).map((v, i) => v == null
            ? `<td class="na" title="Week ${i + 1} not yet observable for every user">·</td>`
            : `<td style="${heat(v)}" title="${pct(v)} of ${num(c.size)} users active in week ${i + 1}">${(v * 100).toFixed(1)}</td>`).join('')}</tr>`).join('')}</tbody></table></div></div>
        <div class="card span-6"><h2>Engagement segments</h2><p class="desc">Users installed 28+ days before the end who were ever active, grouped by active days in the last 28 days: Power ≥ 10, Core 4–9, Casual 1–3, Dormant 0.</p>
          <div class="table-wrap"><table><thead><tr><th>Segment</th><th>Users</th><th>Share</th><th>Avg active days</th><th>Avg quizzes</th></tr></thead>
          <tbody>${C.segments.map(s => `<tr><td>${esc(s.segment)}</td><td>${num(s.users)}</td><td>${pct(s.share)}</td><td>${num(s.avg_active_days_28, 1)}</td><td>${num(s.avg_quizzes_28, 1)}</td></tr>`).join('')}</tbody></table></div></div>
        <div class="card span-6"><h2>Quick ratio</h2><p class="desc">(new + resurrected) ÷ churned, per week. Above 1, the active base grows.</p>
          <div class="chart short"><canvas id="c-quick" aria-label="Weekly quick ratio" role="img"></canvas></div></div>
      </div>`;
    const curve = C.retention_curve.filter(r => r.day_n >= 1 && r.day_n <= 60);
    const ds = [{ label: state.channel === 'All' ? 'All channels' : state.channel, data: curve.map(r => r.retention), borderColor: state.channel === 'All' ? COLORS[0] : CH_COLOR[state.channel], borderWidth: 2, pointRadius: 0, tension: 0.15 }];
    if (state.channel !== 'All') ds.push({ label: 'All channels', data: all.retention_curve.filter(r => r.day_n >= 1 && r.day_n <= 60).map(r => r.retention), borderColor: GREY, borderWidth: 1.5, borderDash: [4, 3], pointRadius: 0 });
    chart('c-curve', { type: 'line', data: { labels: curve.map(r => 'D' + r.day_n), datasets: ds },
      options: { interaction: { mode: 'index', intersect: false },
        plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}: ${pct(c.parsed.y)}${c.datasetIndex === 0 ? ` (n = ${num(curve[c.dataIndex].eligible_users)})` : ''}` } } },
        scales: { x: axis({ ticks: { maxTicksLimit: 10, maxRotation: 0 } }), y: axis({ beginAtZero: true, ticks: { callback: v => (v * 100).toFixed(0) + '%' } }) } } });
    const lf = C.lifecycle;
    chart('c-life', { type: 'bar', data: { labels: lf.map(w => fmtDate(w.week)), datasets: [
        { label: 'New', data: lf.map(w => w.new_users), backgroundColor: COLORS[3] },
        { label: 'Retained', data: lf.map(w => w.retained_users), backgroundColor: COLORS[0] },
        { label: 'Resurrected', data: lf.map(w => w.resurrected_users), backgroundColor: COLORS[2] },
        { label: 'Churned', data: lf.map(w => -w.churned_users), backgroundColor: COLORS[7] }] },
      options: { interaction: { mode: 'index', intersect: false }, plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}: ${num(Math.abs(c.parsed.y))}` } } },
        scales: { x: axis({ stacked: true, ticks: { maxTicksLimit: 8 } }), y: axis({ stacked: true, ticks: { callback: v => num(Math.abs(v)) } }) } } });
    const qr = lf.filter(w => w.quick_ratio != null);
    chart('c-quick', { type: 'line', data: { labels: qr.map(w => fmtDate(w.week)), datasets: [{ label: 'Quick ratio', data: qr.map(w => w.quick_ratio), borderColor: COLORS[0], borderWidth: 2, pointRadius: 3 }] },
      options: { plugins: { legend: { display: false } }, scales: { x: axis(), y: axis({ beginAtZero: true }) } } });
    document.getElementById('dl-cohort').onclick = () => {
      const cols = [{ label: 'install_week', key: 'cohort_week' }, { label: 'users', key: 'size' }];
      for (let i = 0; i <= 15; i++) cols.push({ label: 'week_' + i, get: r => r.cells[i] });
      download(`growthlens_cohorts_${state.channel.replace(/\W+/g, '_')}.csv`, csv(C.cohorts, cols));
    };
  }

  // ---------- 4. Acquisition Channels ----------
  function channels() {
    const rows = D.acquisition.channels, sc = D.acquisition.scenarios;
    const el = document.getElementById('tab-channels');
    el.innerHTML = `
      <h2 class="section-title">Acquisition Channels</h2>
      <p class="section-desc">Which channels bring users who activate and stay? <span class="tag tag-warn">Costs are simulated assumptions</span> Cost per install: ${Object.entries(D.meta.channel_costs_assumed).map(([k, v]) => `${esc(k)} ₹${v}`).join(' · ')}.</p>
      <div class="grid">
        <div class="card span-12"><div class="card-head"><div><h2>Channel comparison</h2>
          <p class="desc">Sorted by cost per activated user. Activation and costs use installs with 7 full days observed; D30 uses installs with day 30 observed (D30-retained counts are small, so treat their costs as indicative).</p></div>${dlBtn('dl-channels')}</div>
          <div class="table-wrap"><table id="channel-table"><thead><tr><th>Channel</th><th>Installs</th><th>Spend*</th><th>Activation</th><th>D7</th><th>D30</th><th>D30-retained users</th><th>Cost / install*</th><th>Cost / activated*</th><th>Cost / D30-retained*</th></tr></thead>
          <tbody>${rows.map(r => `<tr><td><span style="color:${CH_COLOR[r.channel]}">■</span> ${esc(r.channel)}</td><td>${num(r.installs)}</td><td>${inr(r.spend_inr)}</td><td>${pct(r.activation_rate)}</td><td>${pct(r.d7_retention)}</td><td>${pct(r.d30_retention)}</td><td>${num(r.d30_retained_users)} / ${num(r.d30_eligible)}</td><td>${inr(r.cpi_inr)}</td><td><b>${inr(r.cost_per_activated_inr)}</b></td><td>${inr(r.cost_per_d30_retained_inr)}</td></tr>`).join('')}</tbody></table></div></div>
        <div class="card span-6"><h2>Activation and D7 retention by channel</h2><p class="desc">Share of eligible installs.</p>
          <div class="chart"><canvas id="c-ch-rates" aria-label="Activation and D7 retention by channel" role="img"></canvas></div></div>
        <div class="card span-6"><h2>Cost per activated user</h2><p class="desc">Assumed spend on eligible installs ÷ activated users.</p>
          <div class="chart"><canvas id="c-ch-cost" aria-label="Cost per activated user by channel" role="img"></canvas></div></div>
        <div class="card span-12"><h2>Budget scenarios <span class="tag tag-warn">Scenario, not a forecast</span></h2>
          <p class="desc">Each scenario re-spends the same simulated budget and applies each channel's observed cost per install and conversion rates. Real channels saturate as spend grows, so these are optimistic upper bounds to compare options, not promised outcomes.</p>
          <div class="table-wrap"><table id="scenario-table"><thead><tr><th>Scenario</th><th>Spend*</th><th>Installs</th><th>Activated</th><th>D30-retained</th><th>Cost / activated</th><th class="wrap-text">Assumption</th></tr></thead>
          <tbody>${sc.map(s => `<tr><td>${esc(s.scenario)}</td><td>${inr(s.spend_inr)}</td><td>${num(s.projected_installs)}</td><td>${num(s.projected_activated)}</td><td>${num(s.projected_d30_retained)}</td><td>${inr(s.cost_per_activated_inr)}</td><td class="wrap-text">${esc(s.note)}</td></tr>`).join('')}</tbody></table></div>
          <div class="callout info">Recommendation (scenario-based): ${esc(sc[1].scenario)} gives ${num(sc[1].projected_activated - sc[0].projected_activated)} more activated users for the same spend under these assumptions. Validate with a time-boxed budget test before moving more money, and treat referral growth as a product question (invite flow), not a spend lever.</div>
          <p class="desc">* Spend and costs are in rupees and are simulated assumptions.</p></div>
      </div>`;
    chart('c-ch-rates', { type: 'bar', data: { labels: rows.map(r => r.channel), datasets: [
        { label: 'Activation', data: rows.map(r => r.activation_rate), backgroundColor: COLORS[0], borderRadius: 3 },
        { label: 'D7 retention', data: rows.map(r => r.d7_retention), backgroundColor: COLORS[1], borderRadius: 3 }] },
      options: { plugins: { tooltip: { callbacks: { label: c => ` ${c.dataset.label}: ${pct(c.parsed.y)}` } } },
        scales: { x: axis({ grid: { display: false } }), y: axis({ beginAtZero: true, ticks: { callback: v => (v * 100).toFixed(0) + '%' } }) } } });
    chart('c-ch-cost', { type: 'bar', data: { labels: rows.map(r => r.channel), datasets: [{ label: 'Cost per activated user (₹)', data: rows.map(r => r.cost_per_activated_inr), backgroundColor: rows.map(r => CH_COLOR[r.channel]), borderRadius: 3 }] },
      options: { indexAxis: 'y', plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => ` ${inr(c.parsed.x)} per activated user` } } },
        scales: { x: axis({ beginAtZero: true, ticks: { callback: v => '₹' + v } }), y: axis({ grid: { display: false } }) } } });
    document.getElementById('dl-channels').onclick = () => download('growthlens_channels.csv', csv(rows, [
      { label: 'channel', key: 'channel' }, { label: 'installs', key: 'installs' }, { label: 'assumed_cpi_inr', key: 'cpi_inr' },
      { label: 'assumed_spend_inr', key: 'spend_inr' }, { label: 'eligible_installs', key: 'eligible_installs' }, { label: 'activated', key: 'activated' },
      { label: 'activation_rate', key: 'activation_rate' }, { label: 'd7_retention', key: 'd7_retention' }, { label: 'd30_retention', key: 'd30_retention' },
      { label: 'd30_retained_users', key: 'd30_retained_users' }, { label: 'd30_eligible', key: 'd30_eligible' },
      { label: 'cost_per_activated_inr', key: 'cost_per_activated_inr' }, { label: 'cost_per_d30_retained_inr', key: 'cost_per_d30_retained_inr' }]));
  }

  // ---------- 5. A/B Experiment ----------
  function forest(rows, mde) {
    const W = 1000, rowH = 44, top = 30, H = top + rows.length * rowH + 30, left = 190, right = 250;
    const vals = rows.flatMap(r => [r.ci_low, r.ci_high]).concat([0, mde || 0]);
    const lo = Math.min(...vals) - 0.01, hi = Math.max(...vals) + 0.01;
    const x = v => left + (v - lo) / (hi - lo) * (W - left - right);
    const ticks = []; for (let t = Math.ceil(lo * 100); t <= Math.floor(hi * 100); t += 2) ticks.push(t / 100);
    const base = H - 26;
    return `<svg class="forest" viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px" role="img" aria-label="Effect estimates with 95% confidence intervals">
      ${ticks.map(t => `<line x1="${x(t)}" x2="${x(t)}" y1="${top - 8}" y2="${base}" stroke="#eceef1"/><text x="${x(t)}" y="${H - 8}" text-anchor="middle">${t > 0 ? '+' : ''}${(t * 100).toFixed(0)} pp</text>`).join('')}
      <line x1="${x(0)}" x2="${x(0)}" y1="${top - 12}" y2="${base}" stroke="#80868f" stroke-width="1.5"/>
      ${mde ? `<line x1="${x(mde)}" x2="${x(mde)}" y1="${top - 12}" y2="${base}" stroke="#f47230" stroke-dasharray="4 3"/><text x="${x(mde)}" y="${top - 16}" text-anchor="middle" style="fill:#b3501c">planned MDE +${(mde * 100).toFixed(0)} pp</text>` : ''}
      <text x="${W - right + 20}" y="${top - 16}" style="font-weight:600">Δ [95% CI]</text>
      ${rows.map((r, i) => { const y = top + i * rowH + rowH / 2; const sig = r.ci_low > 0 || r.ci_high < 0;
        return `<text x="0" y="${y + 4}" style="font-size:13px;fill:#191919;font-weight:600">${esc(r.label)}</text>
          <line x1="${x(r.ci_low)}" x2="${x(r.ci_high)}" y1="${y}" y2="${y}" stroke="${COLORS[0]}" stroke-width="2.5" stroke-linecap="round"/>
          <circle cx="${x(r.diff)}" cy="${y}" r="6" fill="${sig ? COLORS[0] : '#fff'}" stroke="${COLORS[0]}" stroke-width="2.5"/>
          <text x="${W - right + 20}" y="${y + 4}" style="font-size:12.5px;fill:#191919">${pp(r.diff)} [${pp(r.ci_low)}, ${pp(r.ci_high)}]</text>`; }).join('')}
    </svg>`;
  }

  function experiment() {
    const E = D.experiment, P = E.plan, pr = E.primary, srm = E.srm, dec = E.decision, pc = E.power_check, tr = E.simulation_truth;
    const g = E.guardrails;
    const cls = { SHIP: 'good', ITERATE: 'warn', REJECT: 'bad', INVALID: 'bad' }[dec.decision];
    const el = document.getElementById('tab-experiment');
    el.innerHTML = `
      <h2 class="section-title">A/B Experiment: personalised first quiz</h2>
      <p class="section-desc"><span class="tag tag-warn">Simulated experiment</span> This demonstrates the analysis workflow on simulated data. It is not causal evidence about a real product.</p>
      <div class="grid">
        <div class="card span-6"><h2>Design (predefined experiment plan)</h2>
          <dl class="defs">
            <dt>Hypothesis</dt><dd>${esc(P.hypothesis)}</dd>
            <dt>Randomisation</dt><dd>${esc(P.unit)}; signups ${fmtDate(E.window.start)} – ${fmtDate(E.window.end)} 2026.</dd>
            <dt>Analysis</dt><dd>Intent-to-treat: every assigned user counts in their assigned arm, whatever they did next. No post-assignment filtering.</dd>
            <dt>Primary metric</dt><dd>${esc(P.primary_metric)}</dd>
            <dt>Guardrails</dt><dd>${Object.entries(P.guardrails).map(([k, v]) => `<b>${esc(k)}</b>: ${esc(v)}`).join('<br>')}</dd>
            <dt>Test</dt><dd>Two-sided two-proportion z-test, α = ${P.alpha}; 95% CI for the difference (Wald); SRM chi-square check at p &lt; ${P.srm_alpha}.</dd>
            <dt>Sample size plan</dt><dd>${num(E.planned_n_per_group)} per arm to detect +${P.planned_mde_pp} pp from an assumed ${pct(P.planned_baseline, 0)} baseline with ${pct(P.planned_power, 0)} power.</dd>
          </dl>
          <h3>Decision rule (from the predefined experiment plan)</h3>
          <ul class="tight">${Object.entries(P.decision_rule).map(([k, v]) => `<li><b>${esc(k.toUpperCase())}</b>: ${esc(v)}</li>`).join('')}</ul></div>
        <div class="card span-6"><div class="card-head"><h2>Result</h2>${dlBtn('dl-exp')}</div>
          <div class="callout ${cls}"><div class="decision" data-test="decision">${esc(dec.decision)}</div>${esc(dec.reason)}</div>
          <div class="kpis kpis-2" style="margin:10px 0">
            ${kpi('Control activation', pct(pr.rate_c), `${num(pr.x_c)} / ${num(pr.n_c)}`)}
            ${kpi('Treatment activation', pct(pr.rate_t), `${num(pr.x_t)} / ${num(pr.n_t)}`)}
            ${kpi('Absolute lift', pp(pr.diff), `95% CI ${pp(pr.ci_low)} to ${pp(pr.ci_high)}`, 'lift')}
            ${kpi('Relative lift', (pr.rel_lift >= 0 ? '+' : '') + (pr.rel_lift * 100).toFixed(1) + '%', `z = ${pr.z.toFixed(2)}, p = ${pval(pr.p_value)}`)}
          </div>
          <div class="callout ${srm.srm_detected ? 'bad' : 'good'}"><b>SRM check:</b> ${num(srm.n_control)} control vs ${num(srm.n_treatment)} treatment (${pct(srm.share_treatment)} treatment), χ² = ${srm.chi2.toFixed(3)}, p = ${srm.p_value.toFixed(3)}. ${srm.srm_detected ? 'Mismatch: do not trust the results.' : 'No sample ratio mismatch.'}</div></div>
        <div class="card span-12"><h2>Effects with 95% confidence intervals</h2>
          <p class="desc">Treatment − control, in percentage points. Filled dot: interval excludes zero. Dashed line: the planned minimum detectable effect for the primary metric.</p>
          ${forest([{ label: 'Activation (primary)', ...pr }, { label: 'D7 retention', ...g[0] }, { label: 'D14 retention', ...g[1] }], P.planned_mde_pp / 100)}
          <div class="table-wrap"><table><thead><tr><th>Metric</th><th>Control</th><th>Treatment</th><th>Δ (pp)</th><th>95% CI</th><th>Relative</th><th>p-value</th><th>Status</th></tr></thead><tbody>
            ${[{ m: 'Activation (primary)', r: pr, role: 'primary' }, { m: 'D7 retention (guardrail)', r: g[0], role: 'guard' }, { m: 'D14 retention (guardrail)', r: g[1], role: 'guard' }].map(({ m, r, role }) => `<tr><td>${m}</td><td>${pct(r.rate_c)} <small>(${num(r.x_c)}/${num(r.n_c)})</small></td><td>${pct(r.rate_t)} <small>(${num(r.x_t)}/${num(r.n_t)})</small></td><td>${pp(r.diff)}</td><td>${pp(r.ci_low)} to ${pp(r.ci_high)}</td><td>${(r.rel_lift * 100).toFixed(1)}%</td><td>${pval(r.p_value)}</td><td>${role === 'guard' ? (r.ci_high < 0 ? '<span class="tag tag-bad">Breached</span>' : '<span class="tag tag-good">No significant harm detected</span>') : (r.p_value < P.alpha ? '<span class="tag tag-good">Significant</span>' : '<span class="tag tag-warn">Not significant</span>')}</td></tr>`).join('')}
          </tbody></table></div></div>
        <div class="card span-6"><h2>Power was lower than planned</h2>
          <p style="margin-top:0">The plan assumed a ${pct(pc.planned_baseline, 0)} baseline. Control actually activated at <b>${pct(pc.observed_control_rate)}</b>. At that baseline, detecting +${(pc.mde * 100).toFixed(0)} pp needs ${num(pc.n_needed_at_observed_baseline)} per arm, and the test's design power with ${num(Math.min(pr.n_c, pr.n_t))} per arm was <b>${pct(pc.power_at_achieved_n, 0)}</b> instead of the planned ${pct(P.planned_power, 0)}.</p>
          <p>Lower power raises the chance of missing a real effect, so it <b>may have contributed</b> to the inconclusive result. It cannot establish why this particular experiment missed: at any power below 100%, some tests miss a real effect by chance alone.</p>
          <p class="desc">${esc(pc.note)}</p>
          <p><b>Recommendation:</b> keep the personalised quiz as a candidate, and iterate. Re-run a stronger version (the auto-start variant in Growth Overview) sized from the observed baseline, with the same predefined decision rule.</p></div>
        <div class="card span-6"><h2>Checking the method against the simulation <span class="tag tag-info">Only possible with simulated data</span></h2>
          <p style="margin-top:0">Because every assigned user was simulated under both arms, the true effect for this sample is known: <b>${pp(tr.true_effect)}</b>. The 95% CI (${pp(pr.ci_low)} to ${pp(pr.ci_high)}) ${tr.ci_contains_truth ? '<b>contains</b>' : '<b>does not contain</b>'} it.</p>
          <p>So a real effect existed and the test did not reach significance: a <b>type II error</b> (false negative). Misses like this happen by chance in a share of tests (about 1 in 5 at 80% power). The predefined rule says ITERATE rather than declaring "no effect".</p>
          <p class="desc">${esc(tr.note)}</p></div>
      </div>`;
    document.getElementById('dl-exp').onclick = () => {
      const rows = [{ metric: 'activation_7d (primary)', ...pr }, { metric: 'd7_retention (guardrail)', ...g[0] }, { metric: 'd14_retention (guardrail)', ...g[1] }];
      download('growthlens_experiment.csv', csv(rows, [{ label: 'metric', key: 'metric' }, { label: 'n_control', key: 'n_c' }, { label: 'x_control', key: 'x_c' },
        { label: 'n_treatment', key: 'n_t' }, { label: 'x_treatment', key: 'x_t' }, { label: 'rate_control', key: 'rate_c' }, { label: 'rate_treatment', key: 'rate_t' },
        { label: 'abs_diff', key: 'diff' }, { label: 'rel_lift', key: 'rel_lift' }, { label: 'z', key: 'z' }, { label: 'p_value', key: 'p_value' },
        { label: 'ci95_low', key: 'ci_low' }, { label: 'ci95_high', key: 'ci_high' }]));
    };
  }

  // ---------- 6. Experiment Planner ----------
  const P0 = { baseline: +(D.experiment.primary.rate_c * 100).toFixed(1), mde: 5, alpha: 0.05, power: 0.8,
    daily: Math.round(D.experiment.daily_assigned_users), alloc: 100 };
  function planner() {
    const el = document.getElementById('tab-planner');
    if (!el.dataset.built) {
      el.dataset.built = '1';
      el.innerHTML = `
        <h2 class="section-title">Experiment Planner</h2>
        <p class="section-desc">Sample size per group for a two-sided test comparing two conversion rates, how long enrolment takes, and when results are mature (enrolment plus the outcome windows from the experiment plan). Defaults use the A/B test's observed control rate and enrolment rate. Formula verified against statsmodels and the Python pipeline in the automated tests.</p>
        <div class="grid">
          <div class="card span-12"><h2>Inputs</h2>
            <form class="form" id="planner-form" novalidate onsubmit="return false">
              <label>Baseline conversion (%)<input type="number" id="p-baseline" step="0.1" min="0.1" max="99.9" value="${P0.baseline}"></label>
              <label>Minimum detectable effect (pp, absolute)<input type="number" id="p-mde" step="0.1" min="0.1" value="${P0.mde}"></label>
              <label>Significance level (α)<select id="p-alpha"><option value="0.01">0.01</option><option value="0.05" selected>0.05</option><option value="0.1">0.10</option></select></label>
              <label>Statistical power<select id="p-power"><option value="0.8" selected>80%</option><option value="0.85">85%</option><option value="0.9">90%</option><option value="0.95">95%</option></select></label>
              <label>Daily eligible users<input type="number" id="p-daily" step="1" min="1" value="${P0.daily}"></label>
              <label>Traffic in experiment (%)<input type="number" id="p-alloc" step="1" min="1" max="100" value="${P0.alloc}"></label>
            </form>
            <div class="form-error" id="p-error" role="alert"></div></div>
          <div class="span-12 kpis" id="p-out"></div>
          <div class="card span-6"><h2>Smaller effects need much larger samples</h2><p class="desc">Users per group across MDEs at the current baseline, α and power. Halving the MDE roughly quadruples the sample.</p>
            <div class="chart"><canvas id="c-plan" aria-label="Sample size versus minimum detectable effect" role="img"></canvas></div></div>
          <div class="card span-6"><div class="card-head"><h2>MDE trade-off</h2>${dlBtn('dl-plan')}</div>
            <div class="table-wrap"><table id="plan-table"><thead><tr><th>MDE</th><th>Per group</th><th>Enrolment (days)</th><th>Results mature (days)</th></tr></thead><tbody></tbody></table></div></div>
          <div class="card span-12"><h2>Formula</h2><p class="desc" style="margin:0">n per group = [ z<sub>1−α/2</sub> √(2 p̄(1−p̄)) + z<sub>power</sub> √(p₁(1−p₁) + p₂(1−p₂)) ]² ÷ (p₂ − p₁)², with p₂ = p₁ + MDE and p̄ = (p₁ + p₂)/2, rounded up.
            Enrolment duration = ⌈ 2n ÷ (daily eligible users × traffic share) ⌉ days. Results are not mature when enrolment ends: the last users enrolled still need the ${WIN.primary}-day primary window and the ${WIN.guardrail}-day guardrail window, so time to mature results = enrolment + ${WIN.guardrail} days. Normal approximation; assumes independent users, a fixed horizon (no peeking) and a 50/50 split.</p></div>
        </div>`;
      el.querySelectorAll('input, select').forEach(i => i.addEventListener('input', plannerUpdate));
    }
    plannerUpdate();
  }
  let planRows = [];
  const WIN = { primary: D.experiment.plan.primary_window_days, guardrail: D.experiment.plan.guardrail_window_days };
  function plannerUpdate() {
    const v = id => document.getElementById(id).value;
    const err = document.getElementById('p-error'), out = document.getElementById('p-out');
    const baseline = parseFloat(v('p-baseline')) / 100, mde = parseFloat(v('p-mde')) / 100, alpha = parseFloat(v('p-alpha')),
      power = parseFloat(v('p-power')), daily = parseFloat(v('p-daily')), alloc = parseFloat(v('p-alloc')) / 100;
    let n, days;
    try {
      n = S.sampleSizePerGroup(baseline, mde, alpha, power);
      days = S.durationDays(n, daily, alloc);
      err.textContent = '';
    } catch (e) {
      err.textContent = e.message; out.innerHTML = ''; planRows = [];
      if (charts['c-plan']) { charts['c-plan'].destroy(); delete charts['c-plan']; }
      document.querySelector('#plan-table tbody').innerHTML = '';
      return;
    }
    out.innerHTML = kpi('Users per group', `<span data-test="n-per-group">${num(n)}</span>`, `to detect ${(baseline * 100).toFixed(1)}% → ${((baseline + mde) * 100).toFixed(1)}%`)
      + kpi('Total users', num(2 * n), 'both groups')
      + kpi('Enrolment duration', `<span data-test="days">${num(days)}</span> days`, `≈ ${(days / 7).toFixed(1)} weeks at ${num(daily * alloc, 0)} enrolled/day`)
      + kpi('Time to mature results', `<span data-test="total-days">${num(days + WIN.guardrail)}</span> days`,
            `enrolment + ${WIN.guardrail}-day guardrail window; primary readable after ${num(days + WIN.primary)} days (+${WIN.primary})`)
      + kpi('Relative effect', '+' + (mde / baseline * 100).toFixed(1) + '%', 'MDE ÷ baseline');
    const steps = [];
    for (let m = 0.5; m <= 10.001; m += 0.5) if (baseline + m / 100 < 1) steps.push(m);
    planRows = steps.map(m => {
      const k = S.sampleSizePerGroup(baseline, m / 100, alpha, power), e = S.durationDays(k, daily, alloc);
      return { mde_pp: m, n_per_group: k, days: e, primary_days: e + WIN.primary, total_days: e + WIN.guardrail };
    });
    const show = planRows.filter(r => [1, 2, 3, 4, 5, 6, 8, 10].includes(r.mde_pp));
    document.querySelector('#plan-table tbody').innerHTML = show.map(r => `<tr><td>${r.mde_pp} pp</td><td>${num(r.n_per_group)}</td><td>${num(r.days)}</td><td>${num(r.total_days)}</td></tr>`).join('');
    chart('c-plan', { type: 'line', data: { labels: planRows.map(r => r.mde_pp + ' pp'), datasets: [
        { label: 'Users per group', data: planRows.map(r => r.n_per_group), borderColor: COLORS[0], borderWidth: 2,
          pointRadius: planRows.map(r => Math.abs(r.mde_pp - mde * 100) < 1e-9 ? 6 : 2), pointBackgroundColor: planRows.map(r => Math.abs(r.mde_pp - mde * 100) < 1e-9 ? COLORS[1] : COLORS[0]) }] },
      options: { plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => ` ${num(c.parsed.y)} per group · ${num(planRows[c.dataIndex].days)} enrolment days · ${num(planRows[c.dataIndex].total_days)} to mature results` } } },
        scales: { x: axis({ title: { display: true, text: 'Minimum detectable effect (absolute)' } }), y: axis({ type: 'logarithmic', title: { display: true, text: 'Users per group (log scale)' }, ticks: { callback: v => [100, 1000, 10000, 100000, 1000000].includes(v) ? num(v) : '' } }) } } });
    document.getElementById('dl-plan').onclick = () => download('growthlens_planner.csv', csv(planRows, [
      { label: 'mde_pp', key: 'mde_pp' }, { label: 'n_per_group', key: 'n_per_group' }, { label: 'enrolment_days', key: 'days' },
      { label: 'days_to_primary_result', key: 'primary_days' }, { label: 'days_to_mature_results', key: 'total_days' },
      { label: 'baseline', get: () => baseline }, { label: 'alpha', get: () => alpha }, { label: 'power', get: () => power },
      { label: 'daily_eligible', get: () => daily }, { label: 'allocation', get: () => alloc }]));
  }

  show(location.hash.slice(1) || 'overview');
})();
