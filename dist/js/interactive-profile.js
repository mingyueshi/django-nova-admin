const INITIAL = Object.freeze({
  username: 'nova.editor',
  displayName: '周亦辰',
  email: 'editor@example.invalid',
  team: '内容运营',
  active: true,
  joined: '2026-11-26',
});

export function mountProfile(root) {
  root.classList.add('nx-profile');
  root.innerHTML = `
    <form class="nx-profile-form">
      <div class="nx-profile-layout">
        <div class="nx-profile-tabs" role="tablist" aria-label="资料分组">
          <button type="button" id="nx-profile-tab-details" role="tab" aria-controls="nx-profile-panel-details" aria-selected="true">基本资料</button>
          <button type="button" id="nx-profile-tab-access" role="tab" aria-controls="nx-profile-panel-access" aria-selected="false" tabindex="-1">访问设置</button>
          <button type="button" id="nx-profile-tab-history" role="tab" aria-controls="nx-profile-panel-history" aria-selected="false" tabindex="-1">重要日期</button>
        </div>
        <div class="nx-profile-fields">
          <section id="nx-profile-panel-details" role="tabpanel" aria-labelledby="nx-profile-tab-details">
            <h3>基本资料</h3><p>修改后可以切换到其他分组，草稿会保留。</p>
            <label>用户名<input name="username" value="${INITIAL.username}" required maxlength="64" autocomplete="off"></label>
            <label>显示名称<input name="displayName" value="${INITIAL.displayName}" required maxlength="64" autocomplete="off"></label>
            <label>电子邮箱<input type="email" name="email" value="${INITIAL.email}" required maxlength="120" autocomplete="off"></label>
          </section>
          <section id="nx-profile-panel-access" role="tabpanel" aria-labelledby="nx-profile-tab-access" hidden>
            <h3>访问设置</h3><p>此处仅展示控件，不授予任何权限。</p>
            <label>团队<select name="team"><option>内容运营</option><option>数据维护</option><option>用户支持</option></select></label>
            <label class="nx-profile-check"><input type="checkbox" name="active" checked>账号启用</label>
          </section>
          <section id="nx-profile-panel-history" role="tabpanel" aria-labelledby="nx-profile-tab-history" hidden>
            <h3>重要日期</h3><p>在弹窗中选中日期，再确认应用。</p>
            <label for="nx-profile-date-trigger">加入日期</label>
            <button class="nx-profile-date-trigger" type="button" id="nx-profile-date-trigger" aria-haspopup="dialog" aria-controls="nx-profile-calendar">
              <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4m8-4v4"/></svg>
              <span data-profile-date-value>${INITIAL.joined}</span><span class="nx-profile-date-hint">选择日期</span>
            </button>
          </section>
        </div>
      </div>
      <div class="nx-profile-footer">
        <div data-profile-status role="status">还没有更改。</div>
        <button type="button" class="nx-profile-secondary" data-profile-reset>恢复示例</button>
        <button type="submit" class="nx-profile-primary">保存演示</button>
      </div>
    </form>
    <dialog class="nx-profile-calendar" id="nx-profile-calendar" aria-labelledby="nx-profile-calendar-title">
      <h3 id="nx-profile-calendar-title">选择加入日期</h3>
      <div class="nx-profile-calendar-heading">
        <button type="button" data-calendar-prev aria-label="上个月">‹</button>
        <strong data-calendar-month aria-live="polite"></strong>
        <button type="button" data-calendar-next aria-label="下个月">›</button>
      </div>
      <div class="nx-profile-calendar-grid" data-calendar-grid aria-label="可选日期"></div>
      <div class="nx-profile-calendar-actions">
        <button type="button" class="nx-profile-secondary" data-calendar-cancel>取消</button>
        <button type="button" class="nx-profile-primary" data-calendar-apply>应用日期</button>
      </div>
    </dialog>`;

  const form = root.querySelector('form');
  const tabs = Array.from(root.querySelectorAll('[role="tab"]'));
  const panels = Array.from(root.querySelectorAll('[role="tabpanel"]'));
  const status = root.querySelector('[data-profile-status]');
  const trigger = root.querySelector('#nx-profile-date-trigger');
  const dateText = root.querySelector('[data-profile-date-value]');
  const dialog = root.querySelector('#nx-profile-calendar');
  const grid = root.querySelector('[data-calendar-grid]');
  let joined = INITIAL.joined;
  let draftDate = joined;
  let month = new Date(2026, 10, 1);
  let saved = JSON.stringify(INITIAL);

  function activate(index, focus = false) {
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
      panels[i].hidden = i !== index;
    });
    if (focus) tabs[index].focus();
  }
  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => activate(i));
    tab.addEventListener('keydown', (event) => {
      let index;
      if (['ArrowDown', 'ArrowRight'].includes(event.key)) index = (i + 1) % tabs.length;
      if (['ArrowUp', 'ArrowLeft'].includes(event.key)) index = (i + tabs.length - 1) % tabs.length;
      if (event.key === 'Home') index = 0;
      if (event.key === 'End') index = tabs.length - 1;
      if (index === undefined) return;
      event.preventDefault();
      activate(index, true);
    });
  });

  function collect() {
    return {
      username: form.elements.username.value,
      displayName: form.elements.displayName.value,
      email: form.elements.email.value,
      team: form.elements.team.value,
      active: form.elements.active.checked,
      joined,
    };
  }
  function showDate() {
    dateText.textContent = joined;
    trigger.setAttribute('aria-label', `加入日期：${joined}，打开日期选择器`);
  }
  function showDraft() {
    const dirty = JSON.stringify(collect()) !== saved;
    status.textContent = dirty ? '有未保存的更改。' : '还没有更改。';
  }
  form.addEventListener('input', showDraft);
  form.addEventListener('change', showDraft);
  form.addEventListener(
    'invalid',
    (event) => {
      const index = panels.findIndex((panel) => panel.contains(event.target));
      if (index !== -1 && panels[index].hidden) activate(index);
    },
    true,
  );
  form.addEventListener('submit', (event) => {
    event.preventDefault();
    saved = JSON.stringify(collect());
    status.textContent = '演示已保存。刷新页面会恢复示例。';
  });
  root.querySelector('[data-profile-reset]').addEventListener('click', () => {
    form.reset();
    joined = INITIAL.joined;
    saved = JSON.stringify(INITIAL);
    showDate();
    status.textContent = '已恢复示例资料。';
  });

  function calendarDate(year, monthIndex, day) {
    return `${year}-${String(monthIndex + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
  }
  function refreshCalendar(focus = false) {
    const year = month.getFullYear();
    const monthIndex = month.getMonth();
    root.querySelector('[data-calendar-month]').textContent = `${year} 年 ${monthIndex + 1} 月`;
    const start = (month.getDay() + 6) % 7;
    const days = new Date(year, monthIndex + 1, 0).getDate();
    grid.replaceChildren();
    for (const text of ['一', '二', '三', '四', '五', '六', '日']) {
      const weekday = document.createElement('span');
      weekday.className = 'nx-profile-weekday';
      weekday.textContent = text;
      weekday.setAttribute('aria-hidden', 'true');
      grid.append(weekday);
    }
    for (let i = 0; i < start; i += 1) grid.append(document.createElement('span'));
    for (let day = 1; day <= days; day += 1) {
      const iso = calendarDate(year, monthIndex, day);
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.calendarDate = iso;
      button.textContent = String(day);
      button.setAttribute('aria-label', `${year}年${monthIndex + 1}月${day}日`);
      button.setAttribute('aria-pressed', String(iso === draftDate));
      grid.append(button);
    }
    if (focus)
      (grid.querySelector('[aria-pressed="true"]') || grid.querySelector('button')).focus();
  }
  grid.addEventListener('click', (event) => {
    const button = event.target.closest('[data-calendar-date]');
    if (!button) return;
    draftDate = button.dataset.calendarDate;
    grid.querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed', 'false');
    button.setAttribute('aria-pressed', 'true');
  });
  grid.addEventListener('keydown', (event) => {
    const button = event.target.closest('[data-calendar-date]');
    const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
    if (!button || delta === undefined) return;
    event.preventDefault();
    const [year, m, day] = button.dataset.calendarDate.split('-').map(Number);
    const target = new Date(year, m - 1, day + delta);
    if (target.getFullYear() < 1900 || target.getFullYear() > 2100) return;
    if (target.getMonth() !== month.getMonth() || target.getFullYear() !== month.getFullYear()) {
      month = new Date(target.getFullYear(), target.getMonth(), 1);
      refreshCalendar();
    }
    grid
      .querySelector(
        `[data-calendar-date="${calendarDate(target.getFullYear(), target.getMonth(), target.getDate())}"]`,
      )
      ?.focus();
  });
  function changeMonth(delta) {
    const next = new Date(month.getFullYear(), month.getMonth() + delta, 1);
    if (next.getFullYear() < 1900 || next.getFullYear() > 2100) return;
    month = next;
    refreshCalendar();
  }
  root.querySelector('[data-calendar-prev]').addEventListener('click', () => changeMonth(-1));
  root.querySelector('[data-calendar-next]').addEventListener('click', () => changeMonth(1));
  trigger.addEventListener('click', () => {
    const [year, m] = joined.split('-').map(Number);
    month = new Date(year, m - 1, 1);
    draftDate = joined;
    dialog.showModal();
    refreshCalendar(true);
  });
  root.querySelector('[data-calendar-cancel]').addEventListener('click', () => dialog.close());
  root.querySelector('[data-calendar-apply]').addEventListener('click', () => {
    joined = draftDate;
    showDate();
    showDraft();
    dialog.close();
  });
  dialog.addEventListener('close', () => trigger.focus());
  showDate();
}
