const state = { pages: { experiments: 1, incubator: 1, archive: 1 }, businessCurrent: null, lifeCoach: null, healthContext: null };

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('today-date').textContent = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' }).format(new Date());
    document.addEventListener('click', handleClick);
    bindForm('idea-form', addIdea); bindForm('experiment-form', startExperiment);
    bindForm('checkin-form', submitCheckin); bindForm('pause-form', submitPause);
    bindForm('finish-form', submitFinish); bindForm('drop-form', submitDrop);
    bindForm('business-form', submitBusiness); bindForm('business-checkin-form', submitBusinessCheckin);
    bindForm('business-review-form', submitBusinessReview);
    bindForm('life-review-form', submitLifeReview);
    loadToday();
});

function bindForm(id, handler) { document.getElementById(id).addEventListener('submit', handler); }
function handleClick(event) {
    const tab = event.target.closest('[data-tab]'); const action = event.target.closest('[data-action]'); const close = event.target.closest('[data-close]');
    if (tab) showTab(tab.dataset.tab); if (close) document.getElementById(close.dataset.close).close(); if (!action) return;
    const id = Number(action.dataset.id || 0), kind = action.dataset.action;
    if (kind === 'open-idea') openDialog('idea-dialog');
    if (kind === 'open-experiment') openExperiment();
    if (kind === 'start-idea') openExperiment(id, action.dataset.idea);
    if (kind === 'checkin') openCheckin(id, action.dataset.next);
    if (kind === 'pause') openPause(id);
    if (kind === 'resume') changeState(id, 'resume');
    if (kind === 'finish') openFinish(id);
    if (kind === 'drop') openDrop(id);
    if (kind === 'open-business') openBusiness();
    if (kind === 'edit-business') openBusiness(state.businessCurrent);
    if (kind === 'delete-business') deleteBusiness(id);
    if (kind === 'business-checkin') { reset('business-checkin-form'); set('business-checkin-id', id); openDialog('business-checkin-dialog'); }
    if (kind === 'business-review') { reset('business-review-form'); set('business-review-id', id); openDialog('business-review-dialog'); }
    if (kind === 'open-life-review') openLifeReview();
}

function showTab(name) {
    document.querySelectorAll('.tab-panel').forEach(el => el.classList.toggle('active', el.id === `${name}-tab`));
    document.querySelectorAll('.nav-tab').forEach(el => el.classList.toggle('active', el.dataset.tab === name));
    ({ today: loadToday, business: loadBusiness, experiments: loadExperiments, incubator: loadIncubator, archive: loadArchive }[name])();
    scrollTo({ top: 0, behavior: 'smooth' });
}

async function api(url, options) { const response = await fetch(url, options); const data = await response.json(); if (!response.ok || data.success === false) throw new Error(data.error || '操作失败，请稍后再试'); return data; }

async function loadToday() {
    const target = document.getElementById('today-focus'); target.innerHTML = skeleton();
    try {
        const data = await api('/api/today'), active = data.active || [];
        document.getElementById('active-count').textContent = data.active_count || 0;
        document.getElementById('focus-limit').textContent = `${data.active_count || 0} / 3`;
        document.getElementById('paused-count').textContent = `${data.paused_count || 0} 个暂停`;
        state.lifeCoach = data.life_coach || { actions: [], review: null };
        state.healthContext = data.health_context || { status: 'not_configured' };
        renderLifeCoach(state.lifeCoach, state.healthContext);
        target.innerHTML = data.focus ? focusCard(data.focus) : emptyFocus();
        document.getElementById('active-mini-list').innerHTML = active.length ? active.slice(0, 3).map(x => `<button class="mini-project" data-action="checkin" data-id="${x.id}" data-next="${attr(x.next_action)}"><span>${esc(x.idea)}</span><small>${esc(x.next_action || '还没有下一步')}</small></button>`).join('') : '<p class="muted">还没有进行中的实验。</p>';
        document.getElementById('due-paused-list').innerHTML = data.due_paused?.length ? data.due_paused.map(x => `<div class="wake-item"><span>${esc(x.idea)}</span><button class="text-button" data-action="resume" data-id="${x.id}">重新开始</button></div>`).join('') : '<p class="muted">暂时没有需要叫醒的兴趣。</p>';
    } catch (error) { target.innerHTML = errorState(error.message); }
}

const lifeCategories = [
    { key: 'world', icon: '↗', label: '走出去', prompt: '去哪里，做什么？', placeholder: '例如：下午去奥森走一圈，不以买饭为目的' },
    { key: 'relationship', icon: '◎', label: '真实关系', prompt: '和谁产生什么连接？', placeholder: '例如：给老朋友打电话，认真聊 20 分钟' },
    { key: 'business_external', icon: '◇', label: '商业外部', prompt: '今天怎样接触客户或市场？', placeholder: '例如：约一位潜在客户，询问他现在怎么解决这个问题' }
];

function renderLifeCoach(data, health = state.healthContext) {
    const actions = Object.fromEntries((data.actions || []).map(item => [item.category, item]));
    const reviewed = Boolean(data.review);
    document.getElementById('life-review-state').textContent = reviewed ? '今日已确认' : (data.actions?.length === 3 ? '等待晚间确认' : '尚未计划');
    const cards = lifeCategories.map(item => {
        const action = actions[item.key] || {};
        const status = action.status === 'completed' ? '已完成' : action.status === 'skipped' ? '未完成' : '待行动';
        return `<label class="life-action-card ${action.status || ''}"><span class="life-action-icon">${item.icon}</span><span class="life-action-copy"><b>${item.label}</b><small>${item.prompt}</small></span><span class="life-status">${status}</span><input id="life-action-${item.key}" maxlength="300" required value="${attr(action.title || '')}" placeholder="${attr(item.placeholder)}" ${reviewed ? 'disabled' : ''}></label>`;
    }).join('');
    const businessHint = data.business_experiment ? `完成商业行动后，将自动记入「${esc(data.business_experiment.name)}」的客户证据。` : '目前没有进行中的 90 天验证；行动仍会保留，但不会自动写入商业证据。';
    const calendarCount = Number(data.calendar?.event_count || 0);
    const calendarHint = calendarCount ? `日历已同步 ${calendarCount} 个今日事件` : '日历尚未同步';
    document.getElementById('life-coach').innerHTML = `<div class="life-evidence">${healthSummary(health)}<span>${calendarHint}</span></div>${weekFacts(data.week)}<form id="life-plan-form"><div class="life-action-grid">${cards}</div><div class="life-plan-footer"><p>${reviewed ? '今日计划已经锁定；如果事实记错了，可以修改晚间确认。' : businessHint}</p><div><button class="secondary-button" type="submit" ${reviewed ? 'disabled' : ''}>${reviewed ? '今日计划已锁定' : (data.actions?.length === 3 ? '更新今日行动' : '定下今日行动')}</button><button class="primary-button" type="button" data-action="open-life-review" ${data.actions?.length === 3 ? '' : 'disabled'}>${reviewed ? '修改晚间确认' : '晚间确认'}</button></div></div></form>`;
    if (!reviewed) document.getElementById('life-plan-form').addEventListener('submit', submitLifePlan);
}

function healthSummary(health) {
    if (health?.status === 'available') {
        const sleep = health.sleep || {}, movement = health.movement || {};
        const total = sleep.total_minutes ? `${Math.floor(sleep.total_minutes / 60)}小时${sleep.total_minutes % 60}分` : '时长缺失';
        const score = sleep.score == null ? '' : ` · ${sleep.score}分`;
        const activity = movement.activity_count ? `今日运动 ${movement.activity_count} 次 / ${movement.activity_minutes || 0} 分钟` : '今日暂未记录运动';
        return `<span>昨夜睡眠 ${total}${score}</span><span>${activity}</span>`;
    }
    return `<span>${health?.status === 'unavailable' ? '佳明数据暂不可用' : '佳明尚未连接'}</span>`;
}

function weekFacts(week) {
    if (!week) return '';
    return `<div class="life-week-facts"><span>近7天已确认</span><b>出门 ${Number(week.world_completed || 0)} 次</b><b>连接 ${Number(week.relationship_completed || 0)} 次</b><b>客户/市场 ${Number(week.business_external_completed || 0)} 次</b><b>走出两点一线 ${Number(week.outside_days || 0)} 天</b></div>`;
}

function openLifeReview() {
    const data = state.lifeCoach || {};
    if (data.actions?.length !== 3) { toast('请先写下今天的三个现实行动', true); return; }
    const actions = Object.fromEntries(data.actions.map(item => [item.category, item]));
    document.getElementById('life-review-actions').innerHTML = lifeCategories.map(item => {
        const action = actions[item.key];
        const pending = action.status !== 'completed' && action.status !== 'skipped';
        return `<fieldset class="life-review-row"><legend>${item.label}</legend><p>${esc(action.title)}</p><div class="review-result-fields"><label>结果<select id="life-result-${item.key}" required>${pending ? '<option value="" selected disabled>请选择</option>' : ''}<option value="completed" ${action.status === 'completed' ? 'selected' : ''}>做到了</option><option value="skipped" ${action.status === 'skipped' ? 'selected' : ''}>没做到</option></select></label><label>事实或阻碍（可选）<input id="life-note-${item.key}" maxlength="500" value="${attr(action.result_note || '')}" placeholder="发生了什么？"></label></div></fieldset>`;
    }).join('');
    set('life-location', data.review?.location_scope || 'beyond_two_points');
    set('life-stimulation', data.review?.low_stimulation_bucket || 'under_30m');
    set('life-day-note', data.review?.day_note || '');
    openDialog('life-review-dialog');
}

function focusCard(x) { return `<article class="focus-card"><div class="focus-kicker"><span class="pulse"></span>今日焦点 <span>${x.last_progress_at ? `上次推进 ${relativeDate(x.last_progress_at)}` : '这是第一步'}</span></div><h2>${esc(x.idea)}</h2><p class="goal">${esc(x.goal)}</p><div class="next-action"><small>下一步最小行动</small><strong>${esc(x.next_action || '先花 3 分钟，写下你准备怎么开始')}</strong></div><div class="focus-actions"><button class="primary-button big" data-action="checkin" data-id="${x.id}" data-next="${attr(x.next_action)}">✓ 我推进了</button><button class="secondary-button" data-action="pause" data-id="${x.id}">先放一放</button><button class="ghost-button" data-action="finish" data-id="${x.id}">结束并沉淀</button></div></article>`; }
function emptyFocus() { return `<article class="focus-card empty-focus"><span class="empty-symbol">↗</span><h2>今天想探索什么？</h2><p>从一个小问题开始，给它一个 3 分钟就能执行的动作。</p><button class="primary-button big" data-action="open-experiment">启动轻实验</button></article>`; }

async function loadExperiments(page = state.pages.experiments) {
    const target = document.getElementById('experiments-list'); target.innerHTML = skeleton();
    try { const [data, pausedData] = await Promise.all([api(`/api/experiments?page=${page}&per_page=20`), api('/api/experiments/paused')]), items = data.items || data, paused = pausedData.items || pausedData; state.pages.experiments = page; target.innerHTML = items.length ? items.map(experimentCard).join('') : emptyList('没有进行中的实验', '选一个真正让你好奇的问题开始吧。'); document.getElementById('paused-list').innerHTML = paused.length ? paused.map(pausedCard).join('') : '<p class="muted">没有暂停中的实验。</p>'; renderPagination('experiments', data); } catch (error) { target.innerHTML = errorState(error.message); }
}
function experimentCard(x) { const overdue = Number(x.days_left) < 0; return `<article class="project-card"><div class="project-top"><span class="status-dot"></span>${overdue ? `超出原计划 ${Math.abs(x.days_left)} 天` : `还剩 ${x.days_left} 天`}</div><h2>${esc(x.idea)}</h2><p>${esc(x.goal)}</p><div class="next-inline"><small>下一步</small><strong>${esc(x.next_action || '尚未设置')}</strong></div><div class="project-actions"><button class="primary-button" data-action="checkin" data-id="${x.id}" data-next="${attr(x.next_action)}">记一次进展</button><button class="secondary-button" data-action="pause" data-id="${x.id}">暂停</button><button class="ghost-button" data-action="finish" data-id="${x.id}">完成</button><button class="ghost-button danger-text" data-action="drop" data-id="${x.id}">停止</button></div></article>`; }
function pausedCard(x) { return `<article class="project-card paused-card"><div class="project-top">${x.wake_at ? `${formatDate(x.wake_at)} 唤醒` : '暂时休息'}</div><h2>${esc(x.idea)}</h2><p>${esc(x.next_action || x.goal)}</p><div class="project-actions"><button class="secondary-button" data-action="resume" data-id="${x.id}">重新开始</button><button class="ghost-button danger-text" data-action="drop" data-id="${x.id}">结束探索</button></div></article>`; }

async function loadIncubator(page = state.pages.incubator) {
    const target = document.getElementById('incubator-list'); target.innerHTML = skeleton();
    try { const data = await api(`/api/incubator?page=${page}&per_page=12`), items = data.items || data; state.pages.incubator = page; target.innerHTML = items.length ? items.map(x => `<article class="idea-card"><div><span class="idea-date">${formatDate(x.created_at)}</span><h2>${esc(x.idea)}</h2>${x.notes ? `<p>${esc(x.notes)}</p>` : ''}</div><button class="secondary-button" data-action="start-idea" data-id="${x.id}" data-idea="${attr(x.idea)}">做个小验证 →</button></article>`).join('') : emptyList('花园还是空的', '下一次心动时，先把它收进来。'); renderPagination('incubator', data); } catch (error) { target.innerHTML = errorState(error.message); }
}

async function loadArchive(page = state.pages.archive) {
    const target = document.getElementById('archive-list'); target.innerHTML = skeleton();
    try { const data = await api(`/api/archive?page=${page}&per_page=12`), items = data.items || data; state.pages.archive = page; target.innerHTML = items.length ? items.map(x => `<article class="archive-card"><div class="archive-type">${x.outcome === 'dropped' ? '主动停止' : '完成探索'}</div><h2>${esc(x.idea)}</h2><p class="archive-goal">${esc(x.goal)}</p>${x.conclusion ? `<blockquote>${esc(x.conclusion)}</blockquote>` : ''}${x.skill_learned ? `<div class="learning"><small>带走的收获</small>${esc(x.skill_learned)}</div>` : ''}<time>${formatDate(x.completed_at)}</time></article>`).join('') : emptyList('还没有探索足迹', '完成或主动停止的实验，都会沉淀在这里。'); renderPagination('archive', data); } catch (error) { target.innerHTML = errorState(error.message); }
}

async function loadBusiness() {
    const target = document.getElementById('business-dashboard'); target.innerHTML = skeleton();
    try {
        const data = await api('/api/business'), current = data.current; state.businessCurrent = current || null;
        document.getElementById('business-create-button').hidden = Boolean(current);
        if (!current) { target.innerHTML = `<div class="business-empty"><span>90</span><h2>先从一个付费假设开始</h2><p>不是“我想做什么”，而是“谁正在为什么问题付出代价”。</p><button class="primary-button big" data-action="open-business">开始第一轮验证</button></div>${businessHistory(data.history || [])}`; return; }
        const t = data.totals || {}, customerPct = Math.min(100, Math.round((Number(t.paid_customers || 0) / Number(current.target_customers || 10)) * 100));
        target.innerHTML = `<article class="business-hero"><div class="business-meta"><span>第 ${Math.max(1, 91 - Number(current.days_left))} 天</span><span>还剩 ${current.days_left} 天</span></div><h2>${esc(current.name)}</h2><p><strong>${esc(current.customer)}</strong> · ${esc(current.pain)}</p><div class="offer-box"><small>正在验证的交易</small>${esc(current.offer_text)} · ¥${money(current.price)}</div><div class="business-actions"><button class="primary-button big" data-action="business-checkin" data-id="${current.id}">今天的商业打卡</button><button class="secondary-button" data-action="business-review" data-id="${current.id}">做每周复盘</button><button class="ghost-button light-button" data-action="edit-business" data-id="${current.id}">修改项目</button><button class="ghost-button light-danger" data-action="delete-business" data-id="${current.id}">删除</button></div></article>
        <div class="metric-strip">${metric('触达',t.contacts)}${metric('有效访谈',t.interviews)}${metric('报价',t.offers)}${metric('付费客户',`${t.paid_customers}/${current.target_customers}`)}${metric('收入',`¥${money(t.revenue)}`)}</div>
        <div class="business-progress"><div><span>90天付费客户目标</span><strong>${customerPct}%</strong></div><i><b style="width:${customerPct}%"></b></i></div>
        <div class="business-columns"><section class="side-card"><div class="card-heading"><h2>最近证据</h2><span>只看事实</span></div>${recentCheckins(data.recent || [])}</section><section class="side-card"><div class="card-heading"><h2>每周判断</h2><span>${(data.reviews || []).length} 次</span></div>${reviewList(data.reviews || [])}</section></div>${businessHistory(data.history || [])}`;
    } catch (error) { target.innerHTML = errorState(error.message); }
}
function metric(label, value) { return `<div><strong>${value || 0}</strong><span>${label}</span></div>`; }
function recentCheckins(items) { return items.length ? items.map(x => `<div class="evidence-row"><time>${formatDate(x.checkin_date)}</time><p>${esc(x.evidence || '尚未记录关键证据')}</p><small>触达 ${x.contacts} · 访谈 ${x.interviews} · 报价 ${x.offers} · 付费 ${x.paid_customers}</small>${x.next_action ? `<b>下一步：${esc(x.next_action)}</b>` : ''}</div>`).join('') : '<p class="muted">今天联系一个潜在客户，然后记下真实反应。</p>'; }
function reviewList(items) { const names = {continue:'继续',adjust:'调整',stop:'停止'}; return items.length ? items.map(x => `<div class="review-row"><span class="decision ${x.decision}">${names[x.decision] || x.decision}</span><div><p>${esc(x.next_test)}</p><small>${formatDate(x.review_date)}</small></div></div>`).join('') : '<p class="muted">累计一周事实后再做判断，不靠当天情绪换方向。</p>'; }
function businessHistory(items) { return items.length ? `<h2 class="subheading">已结束的验证</h2><div class="card-list">${items.map(x => `<article class="archive-card"><div class="archive-type">90天验证 · 已停止</div><h2>${esc(x.name)}</h2><p>${esc(x.customer)}</p><time>${formatDate(x.updated_at)}</time></article>`).join('')}</div>` : ''; }

function openDialog(id) { document.getElementById(id).showModal(); }
function reset(id) { document.getElementById(id).reset(); }
function openExperiment(id = '', idea = '') { reset('experiment-form'); set('experiment-idea-id', id); set('experiment-idea', idea || ''); openDialog('experiment-dialog'); }
function openCheckin(id, next = '') { reset('checkin-form'); set('checkin-id', id); set('checkin-next-action', next || ''); openDialog('checkin-dialog'); }
function openPause(id) { reset('pause-form'); set('pause-id', id); const wake = new Date(); wake.setDate(wake.getDate() + 7); set('pause-wake-at', wake.toISOString().slice(0, 10)); openDialog('pause-dialog'); }
function openFinish(id) { reset('finish-form'); set('finish-id', id); openDialog('finish-dialog'); }
function openDrop(id) { reset('drop-form'); set('drop-id', id); openDialog('drop-dialog'); }
function openBusiness(item = null) { reset('business-form'); set('business-id', item?.id || ''); set('business-name', item?.name || ''); set('business-customer', item?.customer || ''); set('business-pain', item?.pain || ''); set('business-offer', item?.offer_text || ''); set('business-price', item?.price ?? 299); set('business-target-customers', item?.target_customers ?? 10); set('business-target-revenue', item?.target_revenue ?? 5000); document.getElementById('business-dialog-title').textContent = item ? '修改付费假设' : '写下付费假设'; document.getElementById('business-submit-button').textContent = item ? '保存修改' : '开始验证'; openDialog('business-dialog'); }

async function addIdea(e) { e.preventDefault(); await perform(e, '/api/incubator', { idea: val('idea-input'), notes: val('idea-notes') }, '想法已经收好', () => { close('idea-dialog'); loadToday(); }); }
async function startExperiment(e) { e.preventDefault(); await perform(e, '/api/experiments', { idea_id: val('experiment-idea-id') || null, idea: val('experiment-idea'), goal: val('experiment-goal'), next_action: val('experiment-next-action'), days: Number(val('experiment-days')) }, '实验开始了，先做最小的一步', () => { close('experiment-dialog'); showTab('today'); }); }
async function submitCheckin(e) { e.preventDefault(); const id = val('checkin-id'); await perform(e, `/api/experiments/${id}/progress`, { note: val('checkin-note'), next_action: val('checkin-next-action') }, '很好，今天已经有进展', () => { close('checkin-dialog'); refresh(); }); }
async function submitPause(e) { e.preventDefault(); const id = val('pause-id'); await perform(e, `/api/experiments/${id}/state`, { action: 'pause', wake_at: val('pause-wake-at') }, '已暂停，到时候再见', () => { close('pause-dialog'); refresh(); }); }
async function submitFinish(e) { e.preventDefault(); const id = val('finish-id'); await perform(e, `/api/experiments/${id}/complete`, { skill: val('finish-skill'), experience: val('finish-experience'), connection: val('finish-connection') }, '这次探索已经沉淀', () => { close('finish-dialog'); showTab('archive'); }); }
async function submitDrop(e) { e.preventDefault(); const id = val('drop-id'); await perform(e, `/api/experiments/${id}/state`, { action: 'drop', conclusion: val('drop-conclusion') }, '结论已留下，可以轻松放下', () => { close('drop-dialog'); showTab('archive'); }); }
async function submitBusiness(e) { e.preventDefault(); const id = val('business-id'), body = { name: val('business-name'), customer: val('business-customer'), pain: val('business-pain'), offer_text: val('business-offer'), price: num('business-price'), target_customers: num('business-target-customers'), target_revenue: num('business-target-revenue') }; const options = id ? { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : json(body); const button = e.submitter; button.disabled = true; try { await api(id ? `/api/business/${id}` : '/api/business', options); toast(id ? '项目修改已保存' : '90天验证开始了，先去找客户'); close('business-dialog'); loadBusiness(); } catch (error) { toast(error.message, true); } finally { button.disabled = false; } }
async function deleteBusiness(id) { if (!confirm('确定永久删除这个90天项目吗？所有打卡和复盘记录也会一起删除，且无法恢复。')) return; try { await api(`/api/business/${id}`, { method: 'DELETE' }); toast('90天项目已删除'); loadBusiness(); } catch (error) { toast(error.message, true); } }
async function submitBusinessCheckin(e) { e.preventDefault(); const id = val('business-checkin-id'); await perform(e, `/api/business/${id}/checkins`, { contacts: num('bc-contacts'), interviews: num('bc-interviews'), offers: num('bc-offers'), paid_customers: num('bc-paid'), revenue: num('bc-revenue'), evidence: val('bc-evidence'), next_action: val('bc-next') }, '今天的商业事实已记下', () => { close('business-checkin-dialog'); loadBusiness(); }); }
async function submitBusinessReview(e) { e.preventDefault(); const id = val('business-review-id'); await perform(e, `/api/business/${id}/reviews`, { repeated_pain: val('br-pain'), customer_behavior: val('br-behavior'), biggest_risk: val('br-risk'), next_test: val('br-next'), decision: val('br-decision') }, '本周判断已保存', () => { close('business-review-dialog'); loadBusiness(); }); }
async function submitLifePlan(e) {
    e.preventDefault();
    const button = e.submitter; button.disabled = true;
    const actions = lifeCategories.map(item => ({ category: item.key, title: val(`life-action-${item.key}`) }));
    try {
        const data = await api('/api/life/today/actions', putJson({ actions }));
        state.lifeCoach = data.life_coach; renderLifeCoach(state.lifeCoach); toast('今天只盯住这三件事');
    } catch (error) { toast(error.message, true); } finally { button.disabled = false; }
}
async function submitLifeReview(e) {
    e.preventDefault();
    const button = e.submitter; button.disabled = true;
    const results = lifeCategories.map(item => ({ category: item.key, status: val(`life-result-${item.key}`), note: val(`life-note-${item.key}`) }));
    const body = { results, location_scope: val('life-location'), low_stimulation_bucket: val('life-stimulation'), day_note: val('life-day-note') };
    try {
        const data = await api('/api/life/today/review', putJson(body));
        state.lifeCoach = data.life_coach; renderLifeCoach(state.lifeCoach); close('life-review-dialog'); toast('今天的事实已经留下');
    } catch (error) { toast(error.message, true); } finally { button.disabled = false; }
}
async function changeState(id, action) { try { await api(`/api/experiments/${id}/state`, json({ action })); toast('它重新回到进行中了'); loadToday(); } catch (error) { toast(error.message, true); } }
async function perform(e, url, body, message, done) { const button = e.submitter; button.disabled = true; try { await api(url, json(body)); toast(message); done(); } catch (error) { toast(error.message, true); } finally { button.disabled = false; } }

function json(body) { return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }; }
function putJson(body) { return { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }; }
function refresh() { showTab(document.querySelector('.tab-panel.active').id.replace('-tab', '')); }
function val(id) { return document.getElementById(id).value.trim(); } function num(id) { return Number(val(id) || 0); } function set(id, value) { document.getElementById(id).value = value; } function close(id) { document.getElementById(id).close(); }
function toast(message, error = false) { const el = document.getElementById('toast'); el.textContent = message; el.classList.toggle('error', error); el.classList.add('show'); clearTimeout(window.toastTimer); window.toastTimer = setTimeout(() => el.classList.remove('show'), 2800); }
function esc(text = '') { const div = document.createElement('div'); div.textContent = String(text || ''); return div.innerHTML; } function attr(text = '') { return esc(text).replace(/"/g, '&quot;'); }
function formatDate(value) { return value ? String(value).slice(0, 10).replaceAll('-', '.') : ''; }
function relativeDate(value) { const days = Math.max(0, Math.floor((Date.now() - new Date(String(value).replace(' ', 'T')).getTime()) / 86400000)); return days ? `${days} 天前` : '就在今天'; }
function money(value) { return Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 2 }); }
function skeleton() { return '<div class="skeleton"><i></i><i></i><i></i></div>'; } function errorState(message) { return `<div class="empty-state"><strong>暂时没加载出来</strong><p>${esc(message)}</p></div>`; } function emptyList(title, text) { return `<div class="empty-state"><strong>${title}</strong><p>${text}</p></div>`; }
function renderPagination(name, data) { const el = document.getElementById(`${name}-pagination`); if (!el || !data.pages || data.pages <= 1) { if (el) el.innerHTML = ''; return; } el.innerHTML = `<button ${data.page <= 1 ? 'disabled' : ''} data-page="${data.page - 1}">上一页</button><span>${data.page} / ${data.pages}</span><button ${data.page >= data.pages ? 'disabled' : ''} data-page="${data.page + 1}">下一页</button>`; el.querySelectorAll('[data-page]').forEach(b => b.onclick = () => ({ experiments: loadExperiments, incubator: loadIncubator, archive: loadArchive }[name])(Number(b.dataset.page))); }
