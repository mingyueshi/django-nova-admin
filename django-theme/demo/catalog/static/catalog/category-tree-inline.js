"use strict";
(() => {
    const panel = document.querySelector('[data-tree-version]');
    if (!panel) return;
    const tree = panel.querySelector('.category-tree');
    const template = panel.querySelector('[data-tree-row]').content;
    const feedback = panel.querySelector('[data-tree-feedback]');
    const notice = panel.querySelector('[data-tree-notice]');
    const noticeMessage = notice.querySelector('[data-tree-message]');
    const undoButton = notice.querySelector('[data-tree-undo]');
    const dismissButton = notice.querySelector('[data-tree-dismiss]');
    const csrf = template.querySelector('[name=csrfmiddlewaretoken]').value;
    const syncRows = new WeakMap();
    const branchMotions = new Map();
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const dropLabels = { before: '前面', after: '后面', inside: '子分类' };
    let busy = false;
    let drag;
    let latestMove;
    let noticeTimer;

    const branchOf = node => node.querySelector(':scope > details');
    const nameOf = node => node.querySelector(':scope > .category-inline-row > .category-inline-name').textContent;

    function announce(text, error = false) {
        feedback.toggleAttribute('data-error', error);
        feedback.textContent = text;
    }

    async function update(node, fields, onError = text => announce(text, true)) {
        if (busy) return;
        busy = true;
        announce('');
        try {
            const response = await fetch(node.dataset.treeUpdate, {
                method: 'POST', mode: 'same-origin',
                body: new URLSearchParams({ csrfmiddlewaretoken: csrf, ...fields }),
            });
            const result = await response.json().catch(() => null);
            if (response.ok && result && !response.redirected) return result;
            onError(result?.error || '无法保存分类，请刷新后重试。', response.status);
        } catch {
            onError('无法连接服务器，请重试。');
        } finally {
            busy = false;
        }
    }

    for (const node of tree.querySelectorAll('.category-tree-node')) {
        const nativeLabel = () => branchOf(node)?.querySelector('summary') || node.querySelector(':scope > .category-tree-leaf');
        const editLink = node.querySelector(':scope > .category-tree-edit');
        const row = template.firstElementChild.cloneNode(true);
        const grip = row.querySelector('[data-tree-grip]');
        const toggle = row.querySelector('[data-tree-toggle]');
        const dot = row.querySelector('[data-tree-dot]');
        const name = row.querySelector('[data-tree-name]');
        const editor = row.querySelector('[data-tree-editor]');
        const input = editor.elements.name;
        name.textContent = nativeLabel().textContent;
        grip.hidden = !node.hasAttribute('data-tree-sortable');
        const sync = () => {
            grip.setAttribute('aria-label', `拖动排序「${name.textContent}」`);
            if (editLink) editLink.setAttribute('aria-label', `编辑「${name.textContent}」`);
            const branch = branchOf(node);
            const hasChildren = Boolean(branch?.querySelector(':scope > ul')?.firstElementChild);
            toggle.hidden = !hasChildren;
            dot.hidden = hasChildren;
            if (!hasChildren) return;
            branch.id = `${node.id}-children`;
            toggle.setAttribute('aria-controls', branch.id);
            toggle.setAttribute('aria-expanded', String(branch.open));
            toggle.setAttribute('aria-label', `${branch.open ? '收起' : '展开'}「${name.textContent}」`);
        };
        sync();
        syncRows.set(node, sync);
        toggle.addEventListener('click', () => {
            const branch = branchOf(node);
            if (branch) finishBranchMotion(branch, !(branchMotions.get(branch)?.open ?? branch.open));
        });
        if (node.dataset.treeUpdate) {
            const finish = () => {
                editor.hidden = true;
                name.hidden = false;
                if (editLink) editLink.hidden = false;
                name.focus({ preventScroll: true });
            };
            name.addEventListener('click', () => {
                input.value = name.textContent;
                editor.hidden = false;
                name.hidden = true;
                if (editLink) editLink.hidden = true;
                input.select();
                input.focus();
            });
            editor.querySelector('[data-tree-cancel]').addEventListener('click', finish);
            editor.addEventListener('keydown', event => {
                if (event.key === 'Escape' && !event.isComposing && !busy) finish();
            });
            editor.addEventListener('submit', async event => {
                event.preventDefault();
                if (busy) return;
                const buttons = editor.querySelectorAll('button');
                buttons.forEach(button => { button.disabled = true; });
                input.readOnly = true;
                const result = await update(node, { action: 'rename', name: input.value, previous_name: name.textContent });
                input.readOnly = false;
                buttons.forEach(button => { button.disabled = false; });
                if (!result) {
                    input.focus();
                    return;
                }
                name.textContent = nativeLabel().textContent = result.name;
                sync();
                finish();
                announce(`已保存「${result.name}」的名称。`);
            });
        } else {
            const text = document.createElement('span');
            text.className = name.className;
            text.textContent = name.textContent;
            name.replaceWith(text);
            editor.remove();
        }
        if (editLink) row.append(editLink);
        nativeLabel().hidden = true;
        node.prepend(row);
    }
    tree.addEventListener('toggle', event => {
        syncRows.get(event.target.parentElement)?.();
    }, true);
    tree.classList.add('category-tree--inline');
    panel.querySelector('.category-tree-hint').textContent = '点击名称编辑。拖到中央移入，上下边缘放到同级，悬停可展开。';

    function ensureBranch(node) {
        let branch = branchOf(node);
        if (!branch) {
            const label = node.querySelector(':scope > .category-tree-leaf');
            const summary = document.createElement('summary');
            summary.textContent = label.textContent;
            summary.hidden = true;
            branch = document.createElement('details');
            branch.append(summary, document.createElement('ul'));
            label.replaceWith(branch);
        }
        return branch;
    }

    function placeNode(source, placement) {
        const oldParent = source.parentElement.closest('.category-tree-node');
        const parent = placement.parent ? document.getElementById(`category-${placement.parent}`) : null;
        const branch = parent ? ensureBranch(parent) : null;
        const list = branch ? branch.querySelector(':scope > ul') : tree;
        const nextNode = placement.next_sibling ? document.getElementById(`category-${placement.next_sibling}`) : null;
        list.insertBefore(source, nextNode?.parentElement === list ? nextNode : null);
        for (let ancestor = branch; ancestor; ancestor = ancestor.parentElement.closest('details')) {
            finishBranchMotion(ancestor, true);
        }
        syncRows.get(oldParent)?.();
        syncRows.get(parent)?.();
    }

    function hideNotice() {
        clearTimeout(noticeTimer);
        notice.hidden = true;
        latestMove = null;
    }

    function scheduleNoticeDismissal() {
        clearTimeout(noticeTimer);
        if (notice.hidden || notice.hasAttribute('data-error') || undoButton.disabled) return;
        noticeTimer = setTimeout(() => {
            if (!notice.matches(':hover, :focus-within')) hideNotice();
        }, 6000);
    }

    function showNotice(text, error = false) {
        notice.toggleAttribute('data-error', error);
        noticeMessage.textContent = text;
        undoButton.hidden = !latestMove.token;
        notice.hidden = false;
        announce(text);
        scheduleNoticeDismissal();
    }

    notice.addEventListener('pointerleave', scheduleNoticeDismissal);
    notice.addEventListener('focusout', scheduleNoticeDismissal);
    dismissButton.addEventListener('click', () => {
        latestMove.grip.focus({ preventScroll: true });
        hideNotice();
    });

    undoButton.addEventListener('click', async () => {
        if (busy || drag || !latestMove?.token) return;
        const { source, grip, token } = latestMove;
        clearTimeout(noticeTimer);
        undoButton.disabled = dismissButton.disabled = true;
        const result = await update(source, { action: 'undo', token }, (message, status) => {
            if ([400, 403, 404, 409].includes(status)) latestMove.token = null;
            showNotice(`未能撤销移动。${message}`, true);
            const actionButton = latestMove.token ? undoButton : dismissButton;
            actionButton.disabled = false;
            actionButton.focus({ preventScroll: true });
        });
        undoButton.disabled = dismissButton.disabled = false;
        if (!result) return;
        panel.dataset.treeVersion = result.version;
        placeNode(source, result);
        latestMove.token = null;
        grip.focus();
        showNotice(`已撤销移动，「${nameOf(source)}」已恢复到原来的位置。`);
    });

    async function reorder(source, target, action, grip) {
        const result = await update(source, {
            action, target: target.id.slice('category-'.length), version: panel.dataset.treeVersion,
        });
        if (!result) return false;
        panel.dataset.treeVersion = result.version;
        if (result.changed) {
            placeNode(source, result);
            grip.focus({ preventScroll: true });
            latestMove = { source, grip, token: result.undo_token };
            const location = `「${nameOf(target)}」`;
            const destination = action === 'inside' ? `移入${location}，成为其子分类` : `移到${location}${dropLabels[action]}`;
            showNotice(`已将「${nameOf(source)}」${destination}。`);
        }
        return result.changed;
    }

    function sameGroup(source, target) {
        return target?.hasAttribute('data-tree-sortable') && target !== source && source.parentElement === target.parentElement;
    }

    tree.addEventListener('keydown', event => {
        if (event.key === 'Escape' && drag) {
            event.preventDefault();
            endDrag();
            return;
        }
        if (busy || drag || !event.target.matches('[data-tree-grip]') || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
        const source = event.target.closest('.category-tree-node');
        const up = event.key === 'ArrowUp';
        const target = up ? source.previousElementSibling : source.nextElementSibling;
        if (!sameGroup(source, target)) return;
        event.preventDefault();
        reorder(source, target, up ? 'before' : 'after', event.target);
    });

    function pointedRow(current, hit = document.elementFromPoint(current.x, current.y)) {
        const row = hit?.closest('.category-inline-row');
        if (row && tree.contains(row) && !current.source.contains(row)) return row;
    }

    function findDrop(row) {
        if (!row) return;
        const source = drag.source;
        const target = row.parentElement;
        const bounds = row.getBoundingClientRect();
        const edge = Math.min(16, bounds.height / 4);
        if (drag.y >= bounds.top + edge && drag.y < bounds.bottom - edge) {
            if (target.dataset.treeUpdate && source.parentElement.closest('.category-tree-node') !== target) {
                return { target, action: 'inside' };
            }
            return;
        }
        if (!target.hasAttribute('data-tree-sortable')) return;
        const action = drag.y < bounds.top + edge ? 'before' : 'after';
        const neighbor = action === 'before' ? target.previousElementSibling : target.nextElementSibling;
        if (neighbor !== source) return { target, action };
    }

    function pointDrop(row) {
        const next = findDrop(row);
        if (next?.target === drag.drop?.target && next?.action === drag.drop?.action) return;
        drag.drop?.target.removeAttribute('data-tree-drop');
        if (next) next.target.dataset.treeDrop = next.action;
        drag.drop = next;
        if (!next) {
            drag.intent.hidden = true;
            drag.marker.remove();
            return;
        }
        const label = dropLabels[next.action];
        drag.marker.textContent = drag.actionLabel.textContent = label;
        drag.destination.textContent = nameOf(next.target);
        drag.intent.hidden = false;
        if (drag.marker.parentElement !== row) row.append(drag.marker);
    }

    function finishBranchMotion(branch, open) {
        const motion = branchMotions.get(branch);
        if (motion) {
            branchMotions.delete(branch);
            motion.animation.cancel();
            motion.list.inert = false;
        }
        branch.open = open;
    }

    function animateBranch(branch, open) {
        const list = branch.querySelector(':scope > ul');
        if (!list || reducedMotion.matches || typeof list.animate !== 'function') {
            finishBranchMotion(branch, open);
            return;
        }
        const from = branch.open ? list.getBoundingClientRect().height : 0;
        finishBranchMotion(branch, true);
        const to = open ? list.getBoundingClientRect().height : 0;
        if (Math.abs(from - to) < 1) {
            branch.open = open;
            return;
        }
        // Closing rows stay visible as they shrink, but cannot become new drop targets.
        list.inert = !open;
        const animation = list.animate([
            { height: `${from}px`, overflow: 'hidden' },
            { height: `${to}px`, overflow: 'hidden' },
        ], { duration: open ? 220 : 180, easing: 'cubic-bezier(.25, .65, .35, 1)', fill: 'both' });
        branchMotions.set(branch, { animation, list, open });
        animation.onfinish = () => {
            if (branchMotions.get(branch)?.animation === animation) finishBranchMotion(branch, open);
        };
    }

    reducedMotion.addEventListener('change', () => {
        if (!reducedMotion.matches) return;
        for (const [branch, motion] of branchMotions) finishBranchMotion(branch, motion.open);
    });

    function canExpand(branch) {
        return branch && (!branch.open || branchMotions.get(branch)?.open === false) &&
            branch.querySelector(':scope > ul')?.firstElementChild;
    }

    function expandOnHover(row) {
        const current = drag;
        const branch = row && branchOf(row.parentElement);
        const next = canExpand(branch) ? branch : null;
        if (next === current.hoverBranch) return;
        clearTimeout(current.hoverTimer);
        current.hoverBranch = next;
        if (!next) return;
        current.hoverTimer = setTimeout(() => {
            if (drag !== current || pointedRow(current) !== row || !canExpand(next)) return;
            current.autoOpened.add(next);
            animateBranch(next, true);
            if (!current.frame) current.frame = requestAnimationFrame(paintDrag);
        }, 500);
    }

    function closeHoverBranches(opened, keep) {
        let closed = false;
        for (const branch of opened) {
            // A branch's header and descendants all belong to its own path.
            if (keep && branch.parentElement?.contains(keep)) continue;
            animateBranch(branch, false);
            opened.delete(branch);
            closed = true;
        }
        return closed;
    }

    function scrollNearEdge(timestamp) {
        const elapsed = Math.min(32, timestamp - (drag.scrollTime ?? timestamp - 16));
        drag.scrollTime = timestamp;
        const edge = Math.min(80, innerHeight / 5);
        const pull = drag.y < edge ? drag.y - edge : Math.max(0, drag.y - innerHeight + edge);
        const direction = Math.sign(pull);
        const scroller = document.scrollingElement;
        const limit = direction > 0 ? scroller.scrollHeight - scroller.clientHeight : 0;
        if (!direction || (direction < 0 ? window.scrollY <= .5 : window.scrollY >= limit - .5)) {
            drag.scrollSpeed = 0;
            drag.scrollRemainder = 0;
            return false;
        }

        const strength = Math.min(1, Math.abs(pull) / edge);
        const target = direction * (24 + 816 * strength ** 2);
        if (drag.scrollSpeed && Math.sign(drag.scrollSpeed) !== direction) {
            drag.scrollSpeed = 0;
            drag.scrollRemainder = 0;
        }
        // Use elapsed time so the speed stays consistent across display refresh rates.
        const speed = drag.scrollSpeed || 0;
        drag.scrollSpeed = target + (speed - target) * Math.exp(-elapsed / 95);
        const distance = (drag.scrollRemainder || 0) + drag.scrollSpeed * elapsed / 1000;
        const pixels = Math.trunc(distance);
        drag.scrollRemainder = distance - pixels;
        if (pixels) window.scrollBy({ top: pixels, behavior: 'instant' });
        // Even when a slow frame moves less than one pixel, keep scrolling while held.
        return direction < 0 ? window.scrollY > .5 : window.scrollY < limit - .5;
    }

    function paintDrag(timestamp) {
        drag.frame = 0;
        const previous = window.scrollY;
        const scrolling = scrollNearEdge(timestamp);
        const canAnchor = !scrolling && previous === window.scrollY;
        if (canAnchor) {
            const anchor = drag.anchor;
            // Compensate for animated layout shifts while the pointer is stationary.
            if (anchor && anchor.x === drag.x && anchor.y === drag.y && anchor.scroll === previous) {
                const shift = anchor.row.getBoundingClientRect().top - anchor.top;
                if (shift) window.scrollBy({ top: shift, behavior: 'instant' });
            }
        }
        const hit = document.elementFromPoint(drag.x, drag.y);
        let row = pointedRow(drag, hit);
        const anchor = canAnchor && drag.autoOpened.size ? row?.getBoundingClientRect().top : undefined;
        const closed = closeHoverBranches(drag.autoOpened, hit);
        if (closed) {
            // When possible, keep the next row under the pointer as branches above it shrink.
            if (row && canAnchor) {
                const shift = row.getBoundingClientRect().top - anchor;
                if (shift) window.scrollBy({ top: shift, behavior: 'instant' });
            }
            row = pointedRow(drag);
        }
        pointDrop(row);
        expandOnHover(row);
        const left = Math.max(8, Math.min(drag.x + 14, innerWidth - drag.preview.offsetWidth - 8));
        const height = drag.preview.offsetHeight;
        // Leave room for the badge on the hovered row, including near the bottom edge.
        const below = drag.y + 32;
        const top = Math.max(8, below + height <= innerHeight - 8 ? below : drag.y - height - 32);
        drag.preview.style.transform = `translate(${left}px, ${top}px)`;
        drag.anchor = canAnchor && branchMotions.size && row ? {
            row, top: row.getBoundingClientRect().top, x: drag.x, y: drag.y, scroll: window.scrollY,
        } : null;
        if (scrolling || closed || branchMotions.size || previous !== window.scrollY) {
            drag.frame = requestAnimationFrame(paintDrag);
        }
    }

    tree.addEventListener('pointerdown', event => {
        if (busy || drag || !event.isPrimary || event.button !== 0) return;
        const row = event.target.closest('.category-inline-row');
        const grip = row?.querySelector('[data-tree-grip]');
        if (!grip || grip.hidden) return;
        const blank = event.pointerType === 'mouse' && !event.target.closest('a, button, form');
        if (!event.target.closest('[data-tree-grip]') && !blank) return;
        const source = row.parentElement;
        event.preventDefault();
        grip.focus({ preventScroll: true });
        grip.setPointerCapture(event.pointerId);
        drag = {
            grip, source, row, id: event.pointerId, startX: event.clientX, startY: event.clientY,
            autoOpened: new Set(),
        };
    });
    tree.addEventListener('pointermove', event => {
        if (drag?.id !== event.pointerId) return;
        drag.x = event.clientX;
        drag.y = event.clientY;
        if (!drag.preview) {
            if (Math.hypot(drag.x - drag.startX, drag.y - drag.startY) < 5) return;
            const preview = document.createElement('div');
            preview.className = 'category-drag-preview';
            preview.textContent = nameOf(drag.source);
            const intent = document.createElement('div');
            intent.className = 'category-drag-intent';
            intent.hidden = true;
            const actionLabel = document.createElement('span');
            actionLabel.className = 'category-drop-badge';
            const destination = document.createElement('span');
            intent.append(actionLabel, destination);
            preview.append(intent);
            preview.setAttribute('aria-hidden', 'true');
            document.body.append(preview);
            drag.preview = preview;
            drag.intent = intent;
            drag.actionLabel = actionLabel;
            drag.destination = destination;
            drag.marker = actionLabel.cloneNode();
            drag.marker.classList.add('category-drop-label');
            drag.marker.setAttribute('aria-hidden', 'true');
            drag.row.classList.add('is-dragged');
            panel.classList.add('category-tree--dragging');
        }
        if (!drag.frame) drag.frame = requestAnimationFrame(paintDrag);
    });
    window.addEventListener('scroll', () => {
        if (drag?.preview && !drag.frame) drag.frame = requestAnimationFrame(paintDrag);
    }, { passive: true });
    function endDrag(event) {
        if (!drag || (event && drag.id !== event.pointerId)) return;
        const dropped = event?.type === 'pointerup' && drag.preview;
        if (dropped) {
            drag.x = event.clientX;
            drag.y = event.clientY;
            pointDrop(pointedRow(drag));
        }
        const { grip, source, row, drop, frame, preview, marker, id, hoverTimer, autoOpened } = drag;
        drag = null;
        cancelAnimationFrame(frame);
        clearTimeout(hoverTimer);
        preview?.remove();
        marker?.remove();
        panel.classList.remove('category-tree--dragging');
        row.classList.remove('is-dragged');
        drop?.target.removeAttribute('data-tree-drop');
        if (grip.hasPointerCapture(id)) grip.releasePointerCapture(id);
        if (drop && dropped) {
            const destination = drop.action === 'inside' ? drop.target : drop.target.parentElement;
            closeHoverBranches(autoOpened, destination);
            reorder(source, drop.target, drop.action, grip).then(changed => {
                if (!changed) closeHoverBranches(autoOpened);
                else for (const branch of autoOpened) finishBranchMotion(branch, true);
            });
        } else {
            closeHoverBranches(autoOpened);
        }
    }
    tree.addEventListener('pointerup', endDrag);
    tree.addEventListener('pointercancel', endDrag);
    tree.addEventListener('lostpointercapture', endDrag);
})();
