// Local-only category tree model for the public interactive preview.
const initial = () => [
  { id: 'furniture', parent: '', title: '家具与收纳' },
  { id: 'desk', parent: 'furniture', title: '桌面用品' },
  { id: 'stand', parent: 'desk', title: '支架与配件' },
  { id: 'storage', parent: 'furniture', title: '收纳盒' },
  { id: 'lighting', parent: '', title: '照明设备' },
  { id: 'lamp', parent: 'lighting', title: '台灯' },
  { id: 'digital', parent: '', title: '数码配件' },
];
const icons = {
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
  grip: '<path d="M9 5h.01M15 5h.01M9 12h.01M15 12h.01M9 19h.01M15 19h.01" stroke-width="3.5"/>',
  caret: '<path d="m9 18 6-6-6-6"/>',
  edit: '<path d="m15 5 4 4M5 19l4-1L20 7l-4-4L5 14Z"/>',
  move: '<path d="M8 4H4v4m12-4h4v4M4 16v4h4m12-4v4h-4M4 4l5 5M20 4l-5 5m-6 6-5 5m11-5 5 5"/>',
  reset: '<path d="M4 11a8 8 0 1 1 2 6M4 5v6h6"/>',
  undo: '<path d="M4 7v6h6M4 13a8 8 0 1 1 4 6"/>',
};
const icon = (name) =>
  `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`;

export function mountTree(root) {
  root.classList.add('nx-tree');
  root.innerHTML = `
    <div class="nx-tree-card">
      <div class="nx-tree-toolbar">
        <div class="nx-tree-caption"><span class="nx-tree-symbol">${icon('folder')}</span><div><strong>商品分类</strong><span data-tree-count></span></div></div>
        <button type="button" data-tree-reset>${icon('reset')}<span>重置</span></button>
      </div>
      <p class="nx-tree-hint">拖动左侧手柄调整顺序；放在一行中间可移入该分类。也可以用「移动」按钮，或聚焦手柄后按上下键。</p>
      <div data-tree-list></div>
      <div class="nx-tree-status-row">
        <p data-tree-status role="status" aria-atomic="true"></p>
        <button type="button" data-tree-undo disabled>${icon('undo')}<span>撤销</span></button>
      </div>
    </div>
    <dialog class="nx-tree-dialog" aria-label="移动分类">
      <form data-tree-move-form method="dialog">
        <h3>移动分类</h3>
        <p data-tree-move-title></p>
        <label>目标分类<select data-tree-target></select></label>
        <label>放置位置<select data-tree-placement><option value="inside">移入该分类</option><option value="before">放在之前</option><option value="after">放在之后</option></select></label>
        <div class="nx-tree-dialog-actions">
          <button type="button" data-tree-close>取消</button>
          <button type="submit" class="nx-tree-primary">确认移动</button>
        </div>
      </form>
    </dialog>`;
  const list = root.querySelector('[data-tree-list]');
  const status = root.querySelector('[data-tree-status]');
  const undoButton = root.querySelector('[data-tree-undo]');
  const dialog = root.querySelector('dialog');
  const initialOpen = () => new Set(['furniture', 'desk', 'lighting']);
  const intro = '演示数据仅在此页面生效，刷新后恢复。';
  let items = initial();
  let open = initialOpen();
  let undo = null;
  let editing = null;
  let moving = null;
  let drag = null;

  const get = (id) => items.find((item) => item.id === id);
  const children = (id) => items.filter((item) => item.parent === id);
  const branch = (item) => children(item.id).length > 0;
  const setStatus = (message) => {
    status.textContent = message;
    undoButton.disabled = !undo;
  };
  const remember = () => {
    undo = { items: items.map((item) => ({ ...item })), open: new Set(open) };
  };
  const focus = (id, action) =>
    list
      .querySelector(`[data-tree-node="${id}"] [data-tree-action="${action}"]`)
      ?.focus({ preventScroll: true });

  function insideOf(item, ancestor) {
    while (item?.parent) {
      if (item.parent === ancestor) return true;
      item = get(item.parent);
    }
    return false;
  }
  function permitted(source, target) {
    return get(source) && get(target) && source !== target && !insideOf(get(target), source);
  }
  function relocate(id, targetId, position, focusAction = 'grip') {
    if (!permitted(id, targetId)) return false;
    const item = get(id);
    const target = get(targetId);
    const parent = position === 'inside' ? target.id : target.parent;
    const oldNeighbors = children(item.parent);
    const oldIndex = oldNeighbors.indexOf(item);
    const newNeighbors = children(parent).filter((other) => other !== item);
    const newIndex =
      position === 'inside'
        ? newNeighbors.length
        : newNeighbors.indexOf(target) + Number(position === 'after');
    if (item.parent === parent && newIndex === oldIndex) {
      setStatus('分类已在这个位置。');
      return false;
    }
    remember();
    const prev = newNeighbors[newIndex - 1];
    const next = newNeighbors[newIndex];
    const without = items.filter((other) => other !== item);
    const at = next ? without.indexOf(next) : prev ? without.indexOf(prev) + 1 : without.length;
    items = without.toSpliced(at, 0, { ...item, parent });
    for (let ancestor = get(parent); ancestor; ancestor = get(ancestor.parent))
      open.add(ancestor.id);
    editing = null;
    render();
    focus(id, focusAction);
    const note =
      position === 'inside'
        ? `移入「${target.title}」`
        : `移到「${target.title}」${position === 'before' ? '之前' : '之后'}`;
    setStatus(`「${item.title}」已${note}。`);
    return true;
  }

  function renderBranch(parent, depth = 0) {
    const ul = document.createElement('ul');
    ul.className = depth ? 'nx-tree-children' : 'nx-tree-nodes';
    for (const item of children(parent)) {
      const li = document.createElement('li');
      const row = document.createElement('div');
      const isBranch = branch(item);
      const isEditing = editing === item.id;
      row.className = 'nx-tree-node';
      row.dataset.treeNode = item.id;
      row.dataset.treeDepth = String(Math.min(depth, 4));
      row.innerHTML = `
        <button type="button" class="nx-tree-icon nx-tree-grip" data-tree-action="grip" title="拖动或用上下键排序">${icon('grip')}</button>
        ${isBranch ? `<button type="button" class="nx-tree-icon nx-tree-branch" data-tree-action="toggle" aria-expanded="${open.has(item.id)}">${icon('caret')}</button>` : '<span class="nx-tree-leaf" aria-hidden="true"></span>'}
        <div class="nx-tree-label"></div>
        ${
          !isEditing
            ? `<div class="nx-tree-tools">
          <button type="button" data-tree-action="rename">${icon('edit')}<span>改名</span></button>
          <button type="button" data-tree-action="move">${icon('move')}<span>移动</span></button>
        </div>`
            : ''
        }`;
      row.querySelector('[data-tree-action=grip]').ariaLabel = `排序：${item.title}`;
      const toggle = row.querySelector('[data-tree-action=toggle]');
      if (toggle) toggle.ariaLabel = `${open.has(item.id) ? '收起' : '展开'}：${item.title}`;
      const label = row.querySelector('.nx-tree-label');
      for (const button of row.querySelectorAll('.nx-tree-tools button'))
        button.ariaLabel = `${button.textContent.trim()}：${item.title}`;
      if (isEditing) {
        label.innerHTML =
          '<form data-tree-rename-form><input name="title" maxlength="48" aria-label="分类名称" required><button type="submit" class="nx-tree-primary">保存</button><button type="button" data-tree-action="cancel">取消</button></form>';
        label.querySelector('input').value = item.title;
      } else {
        const title = document.createElement('span');
        title.textContent = item.title;
        const count = document.createElement('small');
        count.textContent = isBranch
          ? `${children(item.id).length} 个子类`
          : depth === 0
            ? '顶级分类'
            : '';
        label.append(title, count);
      }
      li.append(row);
      if (isBranch && open.has(item.id)) li.append(renderBranch(item.id, depth + 1));
      ul.append(li);
    }
    return ul;
  }

  function render() {
    list.replaceChildren(renderBranch(''));
    root.querySelector('[data-tree-count]').textContent =
      `${items.length} 个分类 · ${children('').length} 个顶级分类`;
  }
  function moveDialog(item) {
    moving = item.id;
    dialog.querySelector('[data-tree-move-title]').textContent = `为「${item.title}」选择新位置`;
    const target = dialog.querySelector('[data-tree-target]');
    target.replaceChildren(
      ...items
        .filter((other) => permitted(item.id, other.id))
        .map((other) => new Option(other.title, other.id)),
    );
    dialog.querySelector('[data-tree-placement]').value = 'inside';
    dialog.showModal();
  }

  root.addEventListener('click', (event) => {
    if (event.target.closest('[data-tree-reset]')) {
      items = initial();
      open = initialOpen();
      undo = null;
      editing = null;
      render();
      setStatus('已恢复初始分类。');
      return;
    }
    if (event.target.closest('[data-tree-undo]') && undo) {
      ({ items, open } = undo);
      undo = null;
      editing = null;
      render();
      setStatus('已撤销上一步操作。');
      root.querySelector('[data-tree-reset]').focus();
      return;
    }
    if (event.target.closest('[data-tree-close]')) dialog.close();
    const button = event.target.closest('[data-tree-action]');
    const id = button?.closest('[data-tree-node]')?.dataset.treeNode;
    if (!id) return;
    switch (button.dataset.treeAction) {
      case 'toggle':
        if (open.has(id)) open.delete(id);
        else open.add(id);
        if (editing && insideOf(get(editing), id)) editing = null;
        render();
        focus(id, 'toggle');
        break;
      case 'rename': {
        editing = id;
        render();
        const input = list.querySelector('[data-tree-rename-form] input');
        input.focus();
        input.select();
        break;
      }
      case 'cancel':
        editing = null;
        render();
        focus(id, 'rename');
        break;
      case 'move':
        moveDialog(get(id));
        break;
    }
  });
  root.addEventListener('submit', (event) => {
    if (event.target.matches('[data-tree-move-form]')) {
      event.preventDefault();
      const id = moving;
      const target = dialog.querySelector('[data-tree-target]').value;
      const position = dialog.querySelector('[data-tree-placement]').value;
      dialog.close();
      relocate(id, target, position, 'move');
    }
    if (event.target.matches('[data-tree-rename-form]')) {
      event.preventDefault();
      const item = get(editing);
      const input = event.target.elements.title;
      const name = input.value.trim();
      if (!name) {
        input.setCustomValidity('请输入分类名称。');
        input.reportValidity();
        return;
      }
      if (name !== item.title) {
        remember();
        const old = item.title;
        item.title = name;
        setStatus(`「${old}」已改名为「${name}」。`);
      }
      editing = null;
      render();
      focus(item.id, 'rename');
    }
  });
  root.addEventListener('input', (event) => {
    if (event.target.matches('[data-tree-rename-form] input')) event.target.setCustomValidity('');
  });
  dialog.addEventListener('close', () => {
    if (moving) focus(moving, 'move');
    moving = null;
  });
  list.addEventListener('keydown', (event) => {
    const row = event.target.closest('[data-tree-node]');
    if (!row) return;
    const id = row.dataset.treeNode;
    if (event.key === 'Escape' && editing === id) {
      editing = null;
      render();
      focus(id, 'rename');
    }
    if (
      !event.target.matches('[data-tree-action=grip]') ||
      !['ArrowUp', 'ArrowDown'].includes(event.key)
    )
      return;
    event.preventDefault();
    const siblings = children(get(id).parent);
    const up = event.key === 'ArrowUp';
    const target = siblings[siblings.findIndex((item) => item.id === id) + (up ? -1 : 1)];
    if (target) relocate(id, target.id, up ? 'before' : 'after');
    else setStatus('已经到达同级边界。');
  });

  function dropTarget(event) {
    const row = document
      .elementFromPoint(event.clientX, event.clientY)
      ?.closest('[data-tree-node]');
    if (!row || !list.contains(row) || !permitted(drag.id, row.dataset.treeNode)) return null;
    const bounds = row.getBoundingClientRect();
    const fraction = (event.clientY - bounds.top) / bounds.height;
    return {
      row,
      id: row.dataset.treeNode,
      position: fraction < 0.27 ? 'before' : fraction > 0.73 ? 'after' : 'inside',
    };
  }
  list.addEventListener('pointerdown', (event) => {
    if (event.button !== 0 || !event.isPrimary) return;
    const grip = event.target.closest('[data-tree-action=grip]');
    if (!grip || drag) return;
    drag = {
      id: grip.closest('[data-tree-node]').dataset.treeNode,
      grip,
      pointer: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      active: false,
      target: null,
    };
    grip.setPointerCapture(event.pointerId);
  });
  list.addEventListener('pointermove', (event) => {
    if (!drag || drag.pointer !== event.pointerId) return;
    if (!drag.active && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 6) return;
    drag.active = true;
    list.classList.add('nx-tree-dragging');
    drag.target?.row.removeAttribute('data-tree-drop');
    drag.target = dropTarget(event);
    if (drag.target) drag.target.row.dataset.treeDrop = drag.target.position;
  });
  function finishDrag(event, commit) {
    if (!drag || drag.pointer !== event.pointerId) return;
    const target = commit && drag.active && dropTarget(event);
    const id = drag.id;
    drag.target?.row.removeAttribute('data-tree-drop');
    list.classList.remove('nx-tree-dragging');
    drag = null;
    if (target) relocate(id, target.id, target.position);
  }
  list.addEventListener('pointerup', (event) => finishDrag(event, true));
  list.addEventListener('pointercancel', (event) => finishDrag(event, false));
  list.addEventListener('lostpointercapture', (event) => finishDrag(event, false));
  render();
  setStatus(intro);
}
