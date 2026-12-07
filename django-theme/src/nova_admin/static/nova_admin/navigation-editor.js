'use strict';

window.NovaNavigationEditor = function ({dialog, labels = dialog.dataset, onSave, onReset}) {
    const tree = dialog.querySelector('[data-nova-editor-tree]');
    const status = dialog.querySelector('[data-nova-editor-status]');
    let opener = null;
    let defaults = [];
    let resetRequested = false;
    let drag = null;
    let scrollFrame = 0;

    const message = (key, values = {}) => labels[key].replace(/\{(label|position|count)\}/g,
        (placeholder, name) => values[name] ?? placeholder);
    const make = (tag, className) => {
        const element = document.createElement(tag);
        element.className = className;
        return element;
    };
    const icon = path => {
        const ns = 'http://www.w3.org/2000/svg';
        const svg = document.createElementNS(ns, 'svg');
        svg.setAttribute('viewBox', '0 0 16 16');
        svg.setAttribute('width', '16');
        svg.setAttribute('height', '16');
        svg.setAttribute('fill', 'none');
        svg.setAttribute('stroke', 'currentColor');
        svg.setAttribute('stroke-width', '1.6');
        svg.setAttribute('stroke-linecap', 'round');
        svg.setAttribute('stroke-linejoin', 'round');
        svg.setAttribute('aria-hidden', 'true');
        const shape = document.createElementNS(ns, 'path');
        shape.setAttribute('d', path);
        svg.append(shape);
        return svg;
    };
    const moveButton = (className, path) => {
        const button = make('button', className);
        button.type = 'button';
        button.append(icon(path));
        return button;
    };
    const updateNames = row => {
        const input = row.querySelector('input');
        const value = {label: input.value.trim() || input.defaultValue};
        input.setAttribute('aria-label', message('rename', value));
        row.querySelector('.nova-editor-handle').title = message('drag', value);
        for (const [direction, label] of [['up', 'moveUp'], ['down', 'moveDown']]) {
            const button = row.querySelector('.nova-editor-' + direction);
            button.title = message(label, value);
            button.setAttribute('aria-label', button.title);
        }
    };
    const updateBoundaries = list => {
        for (const item of list.children) {
            const row = item.firstElementChild;
            row.querySelector('.nova-editor-up').disabled = !item.previousElementSibling;
            row.querySelector('.nova-editor-down').disabled = !item.nextElementSibling;
        }
    };
    const renderList = nodes => {
        const list = make('ol', 'nova-editor-children');
        for (const node of nodes) {
            const item = make('li', 'nova-editor-node');
            item.dataset.novaEditorId = node.id;
            const row = make('div', 'nova-editor-row');
            const handle = make('span', 'nova-editor-handle');
            handle.setAttribute('aria-hidden', 'true');
            handle.append(icon('M5.5 3h.01m4.99 0h.01M5.5 8h.01m4.99 0h.01M5.5 13h.01m4.99 0h.01'));
            const input = make('input', 'nova-editor-label');
            input.type = 'text';
            input.maxLength = 100;
            input.defaultValue = node.label;
            row.append(handle, input, moveButton('nova-editor-up', 'M8 13V3m-4 4 4-4 4 4'),
                moveButton('nova-editor-down', 'M8 3v10m-4-4 4 4 4-4'));
            updateNames(row);
            item.append(row);
            if (node.children?.length) item.append(renderList(node.children));
            list.append(item);
        }
        updateBoundaries(list);
        return list;
    };
    const readList = list => Array.from(list.children, item => {
        const input = item.firstElementChild.querySelector('input');
        const children = item.firstElementChild.nextElementSibling;
        const label = input.value === input.defaultValue ? input.value : input.value.trim();
        return {id: item.dataset.novaEditorId, label, children: children ? readList(children) : []};
    });
    const matchesDefaults = (nodes, original) => nodes.length === original.length && nodes.every((node, index) => {
        const expected = original[index];
        return node.id === expected.id && node.label === expected.label &&
            matchesDefaults(node.children, expected.children || []);
    });
    const move = (item, target, after, focusControl) => {
        const list = item.parentElement;
        const before = after ? target.nextElementSibling : target;
        if (item === before || item.nextElementSibling === before || target.parentElement !== list) return;
        list.insertBefore(item, before);
        updateBoundaries(list);
        const row = item.firstElementChild;
        if (focusControl) {
            const focus = focusControl.disabled ? row.querySelector('button:not(:disabled)') : focusControl;
            focus?.focus({preventScroll: true});
            row.scrollIntoView?.({block: 'nearest'});
        }
        status.textContent = message('moved', {
            label: row.querySelector('input').value.trim(),
            position: Array.from(list.children).indexOf(item) + 1,
            count: list.children.length,
        });
    };
    const moveStep = (button, down) => {
        const item = button.closest('.nova-editor-node');
        const target = down ? item.nextElementSibling : item.previousElementSibling;
        if (target) move(item, target, down, button);
    };
    tree.addEventListener('input', event => {
        if (!event.target.matches('.nova-editor-label')) return;
        event.target.setCustomValidity('');
        event.target.removeAttribute('aria-invalid');
        updateNames(event.target.parentElement);
    });
    tree.addEventListener('click', event => {
        const button = event.target.closest('.nova-editor-up, .nova-editor-down');
        if (button) moveStep(button, button.classList.contains('nova-editor-down'));
    });
    tree.addEventListener('keydown', event => {
        if (!event.target.matches('.nova-editor-up, .nova-editor-down') ||
            !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
        event.preventDefault();
        moveStep(event.target, event.key === 'ArrowDown');
    });

    const updateDrop = () => {
        drag.target?.removeAttribute('data-nova-editor-drop');
        drag.target = null;
        const hit = document.elementFromPoint(drag.x, drag.y);
        let item = hit?.closest('.nova-editor-node');
        const siblings = drag.item.parentElement;
        while (item && item.parentElement !== siblings) item = item.parentElement.closest('.nova-editor-node');
        if (!item || !tree.contains(item) || item === drag.item) return;
        const row = item.firstElementChild.getBoundingClientRect();
        drag.target = item;
        drag.after = drag.y >= row.top + row.height / 2;
        item.dataset.novaEditorDrop = drag.after ? 'after' : 'before';
    };
    // A captured touch cannot scroll the tree natively. Keep scrolling while it
    // rests near an edge, even if the pointer stops sending movement events.
    const edgeScroll = () => {
        scrollFrame = 0;
        if (!drag?.active) return;
        const box = tree.getBoundingClientRect();
        const edge = Math.min(48, box.height / 4);
        if (!edge || drag.x < box.left || drag.x > box.right) return;
        const offset = drag.y < box.top + edge ? drag.y - box.top - edge :
            Math.max(0, drag.y - box.bottom + edge);
        if (!offset) return;
        const top = tree.scrollTop;
        tree.scrollTop += Math.sign(offset) * Math.ceil(Math.min(1, Math.abs(offset) / edge) * 18);
        if (tree.scrollTop === top) return;
        updateDrop();
        scrollFrame = requestAnimationFrame(edgeScroll);
    };
    const stopDrag = () => {
        if (!drag) return;
        const {item, target, pointerId} = drag;
        drag = null;
        cancelAnimationFrame(scrollFrame);
        scrollFrame = 0;
        item.removeAttribute('data-nova-editor-dragging');
        target?.removeAttribute('data-nova-editor-drop');
        if (tree.hasPointerCapture?.(pointerId)) tree.releasePointerCapture(pointerId);
    };
    tree.addEventListener('pointerdown', event => {
        const handle = event.target.closest('.nova-editor-handle');
        if (!handle || drag || event.button !== 0 || event.isPrimary === false) return;
        const item = handle.closest('.nova-editor-node');
        if (item.parentElement.children.length < 2) return;
        event.preventDefault();
        drag = {item, pointerId: event.pointerId, startX: event.clientX, startY: event.clientY};
        tree.setPointerCapture(event.pointerId);
    });
    tree.addEventListener('pointermove', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        drag.x = event.clientX;
        drag.y = event.clientY;
        if (!drag.active && Math.hypot(drag.x - drag.startX, drag.y - drag.startY) < 4) return;
        drag.active = true;
        drag.item.setAttribute('data-nova-editor-dragging', '');
        updateDrop();
        if (!scrollFrame) scrollFrame = requestAnimationFrame(edgeScroll);
    });
    tree.addEventListener('pointerup', event => {
        if (!drag || event.pointerId !== drag.pointerId) return;
        if (drag.active) {
            drag.x = event.clientX;
            drag.y = event.clientY;
            updateDrop();
            if (drag.target) move(drag.item, drag.target, drag.after);
        }
        stopDrag();
    });
    for (const type of ['pointercancel', 'lostpointercapture']) {
        tree.addEventListener(type, event => {
            if (drag && event.pointerId === drag.pointerId) stopDrag();
        });
    }

    const cleanUp = () => {
        stopDrag();
        tree.replaceChildren();
        status.textContent = '';
        defaults = [];
        resetRequested = false;
        if (opener?.isConnected) opener.focus({preventScroll: true});
        opener = null;
    };
    const close = () => {
        if (dialog.open) dialog.close();
        cleanUp();
    };
    dialog.addEventListener('close', () => { if (!dialog.open && opener) cleanUp(); });
    dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });
    dialog.querySelector('[data-nova-editor-cancel]').addEventListener('click', close);
    dialog.querySelector('[data-nova-editor-reset]').addEventListener('click', () => {
        stopDrag();
        tree.replaceChildren(renderList(defaults));
        tree.scrollTop = 0;
        status.textContent = '';
        resetRequested = true;
    });
    dialog.querySelector('[data-nova-editor-save]').addEventListener('click', () => {
        for (const input of tree.querySelectorAll('.nova-editor-label')) {
            if (input.value.trim()) continue;
            input.setAttribute('aria-invalid', 'true');
            input.setCustomValidity(labels.emptyLabel);
            input.focus();
            input.reportValidity();
            return;
        }
        const result = readList(tree.firstElementChild);
        if (resetRequested && matchesDefaults(result, defaults)) onReset();
        else onSave(result);
        close();
    });
    return {
        open(nodes, trigger, defaultTree) {
            if (dialog.open) return;
            opener = trigger || document.activeElement;
            defaults = defaultTree;
            resetRequested = false;
            tree.replaceChildren(renderList(nodes));
            status.textContent = '';
            dialog.showModal();
            tree.scrollTop = 0;
        },
        close,
    };
};
