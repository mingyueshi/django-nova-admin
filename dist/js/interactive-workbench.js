import { icon } from './icons.js';
import { mountProfile } from './interactive-profile.js';
import { mountTree } from './interactive-tree.js';

const scenes = [
  { id: 'list', label: '商品列表', icon: 'grid', keywords: '筛选 搜索 排序 批量 勾选' },
  { id: 'profile', label: '用户表单', icon: 'users', keywords: '日期 表单 分组 标签 编辑 日历' },
  { id: 'tree', label: '分类树', icon: 'layers', keywords: '分类 拖拽 改名 撤销 目录' },
];
const find = (selector, root = document) => root.querySelector(selector);
const navigation = find('#nx-scenarios');
const quick = find('[data-nx-quick]');
const command = find('[data-nx-command]');
const commandInput = find('[data-nx-command-input]');
const commandResults = find('[data-nx-command-results]');
const sideToggle = find('[data-nx-side]');
let returnFocus = null;
let current = '';

function sceneLink(scene) {
  return (
    '<a href="#' +
    scene.id +
    '" title="' +
    scene.label +
    '">' +
    icon(scene.icon) +
    '<span class="nx-nav-label">' +
    scene.label +
    '</span></a>'
  );
}

function showScene(moveFocus = false) {
  const scene =
    scenes.find(({ id }) => location.hash === '#' + id) ??
    (location.hash === '#nx-content' ? scenes.find(({ id }) => id === current) : scenes[0]) ??
    scenes[0];
  if (scene.id === current) return;
  current = scene.id;
  for (const { id } of scenes) {
    const page = document.getElementById(id);
    const link = find('a[href="#' + id + '"]', navigation);
    page.hidden = id !== current;
    if (id === current) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  document.title = scene.label + ' · Nova Admin 交互演示';
  if (moveFocus) {
    find('#nx-' + current + '-title').focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

function renderCommands() {
  const query = commandInput.value.trim().toLowerCase();
  const matches = scenes.filter(({ label, keywords }) =>
    (label + ' ' + keywords).toLowerCase().includes(query),
  );
  commandResults.innerHTML = matches.length
    ? matches.map((scene) => '<li>' + sceneLink(scene) + '</li>').join('')
    : '<li class="nx-dialog-hint">没有匹配的场景。</li>';
}

function openCommand(opener) {
  if (document.querySelector('dialog[open]')) return;
  returnFocus = opener;
  commandInput.value = '';
  renderCommands();
  command.showModal();
  commandInput.focus();
}

function sidebarIcon(compact) {
  const chevron = compact ? 'm14 9 3 3-3 3' : 'm17 9-3 3 3 3';
  return (
    '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16 ' +
    chevron +
    '"/></svg>'
  );
}

navigation.innerHTML = scenes.map(sceneLink).join('');
sideToggle.innerHTML = sidebarIcon(false);
sideToggle.addEventListener('click', () => {
  const compact = find('.nx-shell').classList.toggle('is-compact');
  sideToggle.setAttribute('aria-expanded', String(!compact));
  sideToggle.setAttribute('aria-label', compact ? '展开侧栏' : '收起侧栏');
  sideToggle.innerHTML = sidebarIcon(compact);
});
quick.addEventListener('click', () => openCommand(quick));
find('[data-nx-command-close]').innerHTML = icon('close');
find('[data-nx-command-close]').addEventListener('click', () => command.close());
commandInput.addEventListener('input', renderCommands);
commandResults.addEventListener('click', (event) => {
  const link = event.target.closest('a');
  if (!link) return;
  if (link.hash !== location.hash) returnFocus = null;
  command.close();
});
command.addEventListener('close', () => {
  returnFocus?.focus();
  returnFocus = null;
});
command.addEventListener('keydown', (event) => {
  const links = [...commandResults.querySelectorAll('a')];
  if (!links.length) return;
  const index = links.indexOf(document.activeElement);
  if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
    event.preventDefault();
    const next =
      index < 0
        ? event.key === 'ArrowDown'
          ? 0
          : links.length - 1
        : (index + (event.key === 'ArrowDown' ? 1 : -1) + links.length) % links.length;
    links[next].focus();
  } else if (event.key === 'Enter' && event.target === commandInput) {
    event.preventDefault();
    links[0].click();
  }
});
document.addEventListener('keydown', (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k' && !event.isComposing) {
    event.preventDefault();
    openCommand(document.activeElement);
  }
});
window.addEventListener('hashchange', () => showScene(true));

const goods = [
  ['ORBIT-01', 'Orbit 折叠支架', '桌面配件', 269, 'active'],
  ['GRID-02', 'Grid 桌面收纳盒', '收纳用品', 89, 'draft'],
  ['HALO-03', 'Halo 无线键盘', '桌面配件', 399, 'active'],
  ['ARC-04', 'Arc 无线充电座', '桌面配件', 199, 'archived'],
  ['FOLD-05', 'Fold 便携理线包', '收纳用品', 59, 'active'],
  ['STILL-06', 'Still 细纹笔筒', '收纳用品', 79, 'draft'],
];
const labels = { active: '已上架', draft: '草稿', archived: '已归档' };
let rows = [];
let selected = new Set();
let filters = { q: '', status: '', category: '' };
let direction = 0;
let undoArchive = null;
const list = find('[data-nx-list]');

function mountList() {
  list.innerHTML =
    '<div class="nx-list"><div class="nx-list-tools">' +
    '<details class="nx-filter"><summary>' +
    icon('filter') +
    '顶部筛选 <span data-nx-filter-count hidden></span></summary>' +
    '<form class="nx-filter-form" data-nx-filters>' +
    '<label>商品名称或 SKU<input name="query" type="search" placeholder="搜索商品"></label>' +
    '<label>分类<select name="category"><option value="">全部分类</option><option>桌面配件</option><option>收纳用品</option></select></label>' +
    '<label>状态<select name="status"><option value="">全部状态</option><option value="active">已上架</option><option value="draft">草稿</option><option value="archived">已归档</option></select></label>' +
    '<button class="nx-button is-primary" type="submit">应用筛选</button><button class="nx-button" type="button" data-nx-clear>清除条件</button></form></details>' +
    '<div class="nx-list-actions"><span class="nx-list-meta" data-nx-summary></span>' +
    '<button class="nx-button" type="button" data-nx-bulk disabled>' +
    icon('layers') +
    '批量归档</button></div></div>' +
    '<div class="nx-table-wrap" tabindex="0" role="region" aria-label="商品表格，可横向滚动"><table aria-label="示例商品"><thead><tr>' +
    '<th scope="col"><input data-nx-all type="checkbox" aria-label="全选当前可归档记录"></th>' +
    '<th scope="col">商品</th><th scope="col">分类</th><th data-nx-price scope="col"><button type="button" class="nx-sort" data-nx-sort>价格 <span aria-hidden="true">↕</span></button></th>' +
    '<th scope="col">状态</th></tr></thead><tbody data-nx-rows></tbody></table></div>' +
    '<div class="nx-list-footer"><p data-nx-list-status role="status"></p><div><button type="button" class="nx-button" data-nx-undo hidden>撤销归档</button> ' +
    '<button type="button" class="nx-button" data-nx-list-reset>重置示例</button></div></div></div>' +
    '<dialog class="nx-dialog" data-nx-bulk-dialog aria-labelledby="nx-bulk-title"><h2 id="nx-bulk-title">确认批量归档</h2>' +
    '<p data-nx-bulk-confirmation></p><div class="nx-dialog-actions"><button type="button" class="nx-button" data-nx-bulk-cancel autofocus>取消</button>' +
    '<button type="button" class="nx-button is-primary" data-nx-bulk-confirm>确认归档</button></div></dialog>';

  const form = find('[data-nx-filters]', list);
  const dialog = find('[data-nx-bulk-dialog]', list);
  const all = find('[data-nx-all]', list);
  const bulk = find('[data-nx-bulk]', list);
  const sort = find('[data-nx-sort]', list);
  const undo = find('[data-nx-undo]', list);
  const status = find('[data-nx-list-status]', list);
  const prices = new Intl.NumberFormat('zh-CN', {
    style: 'currency',
    currency: 'CNY',
    maximumFractionDigits: 2,
  });

  function visible() {
    const q = filters.q.toLowerCase();
    const items = rows.filter(
      ({ sku, name, category, state }) =>
        (!q || (name + ' ' + sku).toLowerCase().includes(q)) &&
        (!filters.category || category === filters.category) &&
        (!filters.status || state === filters.status),
    );
    return direction ? items.sort((a, b) => (a.price - b.price) * direction) : items;
  }

  function syncSelection() {
    const eligible = visible()
      .filter(({ state }) => state !== 'archived')
      .map(({ sku }) => sku);
    const count = eligible.filter((sku) => selected.has(sku)).length;
    all.disabled = !eligible.length;
    all.checked = eligible.length > 0 && count === eligible.length;
    all.indeterminate = count > 0 && count < eligible.length;
    bulk.disabled = !count;
    find('[data-nx-summary]', list).textContent =
      '显示 ' + visible().length + ' / ' + rows.length + ' 条 · 已选 ' + count + ' 条';
  }

  function renderRows() {
    const count = Object.values(filters).filter(Boolean).length;
    const badge = find('[data-nx-filter-count]', list);
    badge.textContent = count ? '· ' + count : '';
    badge.hidden = !count;
    const price = find('[data-nx-price]', list);
    if (direction) price.setAttribute('aria-sort', direction > 0 ? 'ascending' : 'descending');
    else price.removeAttribute('aria-sort');
    find('span', sort).textContent = !direction ? '↕' : direction > 0 ? '↑' : '↓';
    const items = visible();
    find('[data-nx-rows]', list).innerHTML = items.length
      ? items
          .map(
            ({ sku, name, category, price, state }) =>
              '<tr><td><input type="checkbox" data-nx-row="' +
              sku +
              '" aria-label="选择 ' +
              name +
              '"' +
              (selected.has(sku) ? ' checked' : '') +
              (state === 'archived' ? ' disabled' : '') +
              '></td>' +
              '<th scope="row">' +
              name +
              '<small class="nx-sku">' +
              sku +
              '</small></th><td>' +
              category +
              '</td><td>' +
              prices.format(price) +
              '</td><td><span class="nx-state is-' +
              state +
              '">' +
              labels[state] +
              '</span></td></tr>',
          )
          .join('')
      : '<tr><td class="nx-empty" colspan="5">没有匹配记录。清除筛选可恢复列表。</td></tr>';
    undo.hidden = !undoArchive;
    syncSelection();
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    filters = {
      q: form.elements.query.value.trim(),
      category: form.elements.category.value,
      status: form.elements.status.value,
    };
    selected.clear();
    renderRows();
    status.textContent = '筛选已应用，找到 ' + visible().length + ' 条记录。';
  });
  find('[data-nx-clear]', list).addEventListener('click', () => {
    form.reset();
    form.requestSubmit();
  });
  list.addEventListener('change', (event) => {
    if (event.target === all) {
      selected = new Set(
        all.checked
          ? visible()
              .filter((row) => row.state !== 'archived')
              .map(({ sku }) => sku)
          : [],
      );
      for (const box of list.querySelectorAll('[data-nx-row]'))
        box.checked = selected.has(box.dataset.nxRow);
    } else if (event.target.matches('[data-nx-row]')) {
      if (event.target.checked) selected.add(event.target.dataset.nxRow);
      else selected.delete(event.target.dataset.nxRow);
    } else return;
    syncSelection();
  });
  sort.addEventListener('click', () => {
    direction = direction > 0 ? -1 : 1;
    renderRows();
  });
  bulk.addEventListener('click', () => {
    find('[data-nx-bulk-confirmation]', list).textContent =
      '将 ' + selected.size + ' 条示例记录改为「已归档」。这不会发送请求，可以撤销。';
    dialog.showModal();
  });
  find('[data-nx-bulk-cancel]', list).addEventListener('click', () => dialog.close());
  find('[data-nx-bulk-confirm]', list).addEventListener('click', () => {
    undoArchive = new Map();
    for (const row of rows.filter(({ sku }) => selected.has(sku))) {
      undoArchive.set(row.sku, row.state);
      row.state = 'archived';
    }
    selected.clear();
    dialog.close();
    renderRows();
    status.textContent = '已归档 ' + undoArchive.size + ' 条演示记录。';
    undo.focus();
  });
  undo.addEventListener('click', () => {
    if (!undoArchive) return;
    for (const row of rows.filter(({ sku }) => undoArchive.has(sku)))
      row.state = undoArchive.get(row.sku);
    undoArchive = null;
    renderRows();
    status.textContent = '已撤销上一次归档。';
    find('[data-nx-list-reset]', list).focus();
  });

  function reset() {
    form.reset();
    filters = { q: '', status: '', category: '' };
    direction = 0;
    selected.clear();
    undoArchive = null;
    rows = goods.map(([sku, name, category, price, state]) => ({
      sku,
      name,
      category,
      price,
      state,
    }));
    status.textContent = '仅演示，不会写入真实商品。';
    renderRows();
  }

  find('[data-nx-list-reset]', list).addEventListener('click', () => {
    reset();
    status.textContent = '列表已恢复为初始示例。';
  });
  reset();
}

mountList();
mountProfile(find('[data-nx-profile]'));
mountTree(find('[data-nx-tree]'));
showScene();
