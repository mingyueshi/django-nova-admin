/* Personal layout is an overlay on this AdminSite's rendered, permission-filtered menu. */
'use strict';
window.NovaNavigationLayout = function ({navigation, keys, fingerprint, scope, read, onChange}) {
    const trigger = navigation.querySelector('[data-nova-editor-open]');
    const dialog = document.getElementById('nova-navigation-editor');
    if (!scope || !trigger || typeof dialog?.showModal !== 'function' || !window.NovaNavigationEditor) return;

    const items = new Map();
    function register(element) {
        const model = element.hasAttribute('data-nova-model-key');
        const id = model ? 'm:' + fingerprint(element.dataset.novaModelKey) : keys.get(element);
        const label = element.querySelector(model ? 'th .nova-nav-model-label' : ':scope > summary .nova-nav-label');
        if (!id || !label || items.has(id)) return null;
        const item = {id, element, label, name: label.textContent.trim(), copies: [], actions: [], children: []};
        items.set(id, item);
        if (model) {
            for (const button of element.querySelectorAll('td [aria-label]')) {
                item.actions.push([button, button.getAttribute('aria-label')]);
            }
        } else {
            const children = element.matches('.nova-nav-section')
                ? element.querySelectorAll(':scope > .nova-nav-section-apps > .nova-nav-group')
                : element.querySelectorAll('tbody > tr[data-nova-model-key]');
            item.children = Array.from(children, register).filter(Boolean);
            const caption = element.querySelector(':scope > .nova-nav-app-panel > table > caption');
            if (caption) item.copies.push(caption);
        }
        return item;
    }
    const roots = Array.from(navigation.querySelectorAll(':scope > .nova-nav-section, :scope > .nova-nav-group'), register).filter(Boolean);
    if (!roots.length) return;
    for (const shortcut of navigation.querySelectorAll('[data-nova-shortcut-model]')) {
        const label = shortcut.querySelector('.nova-nav-model-label');
        const item = items.get('m:' + fingerprint(shortcut.dataset.novaShortcutModel));
        if (item && label) item.copies.push(label);
    }

    const storageKey = 'nova.admin.navigation.layout.v1.' + scope;
    const maxLength = 256 * 1024;
    const validId = /^[asm]:[a-f0-9]{16}$/;
    const blank = () => ({version: 1, aliases: Object.create(null), orders: Object.create(null)});
    function load() {
        const raw = read('localStorage', maxLength, storageKey);
        if (raw === undefined) return undefined;
        const prefs = blank();
        for (const [id, alias] of Object.entries(raw?.aliases || {})) {
            if (validId.test(id) && typeof alias === 'string' && alias.trim() && alias.length <= 100) {
                prefs.aliases[id] = alias.trim();
            }
        }
        for (const [id, order] of Object.entries(raw?.orders || {})) {
            if ((id === 'root' || validId.test(id)) && Array.isArray(order)) {
                prefs.orders[id] = [...new Set(order.filter(key => typeof key === 'string' && validId.test(key)))];
            }
        }
        return prefs;
    }

    function tree(prefs, siblings = roots, parentId = 'root') {
        const ids = new Map(siblings.map(item => [item.id, item]));
        const ordered = [];
        for (const id of prefs.orders[parentId] || []) {
            if (ids.has(id)) {
                ordered.push(ids.get(id));
                ids.delete(id);
            }
        }
        // New siblings follow the personalized ones, in the project's current default order.
        return ordered.concat([...ids.values()]).map(item => ({
            id: item.id,
            label: prefs.aliases[item.id] || item.name,
            children: tree(prefs, item.children, item.id),
        }));
    }

    function apply(nodes) {
        if (!nodes.length) return;
        const elements = nodes.map(node => items.get(node.id).element);
        const parent = elements[0].parentElement;
        const allowed = new Set(elements);
        const current = Array.from(parent.children).filter(element => allowed.has(element));
        if (current.some((element, index) => element !== elements[index])) {
            // Keep other host-supplied menu entries and controls in their own slots.
            const slots = current.map(element => {
                const slot = document.createComment('nova navigation');
                element.before(slot);
                return slot;
            });
            slots.forEach((slot, index) => slot.replaceWith(elements[index]));
        }
        for (const node of nodes) {
            const item = items.get(node.id);
            if (item.label.textContent !== node.label) {
                for (const label of [item.label, ...item.copies]) {
                    label.textContent = node.label;
                    label.title = node.label;
                }
                if (node.label === item.name) delete item.label.dataset.novaOriginalLabel;
                else item.label.dataset.novaOriginalLabel = item.name;
                for (const [button, original] of item.actions) {
                    const index = original.lastIndexOf(item.name);
                    if (index >= 0) button.setAttribute('aria-label',
                        original.slice(0, index) + node.label + original.slice(index + item.name.length));
                }
            }
            apply(node.children);
        }
    }

    const defaults = tree(blank());
    let prefs = load();
    let memoryOnly = prefs === undefined;
    prefs ??= blank();
    let beforeEdit;
    function showLayout() {
        const focused = document.activeElement;
        apply(tree(prefs));
        onChange();
        if (navigation.contains(focused) && document.activeElement !== focused) focused.focus({preventScroll: true});
    }
    // Apply only edits from this dialog. Concurrent changes to other labels and
    // sibling groups can be retained when merging with the latest stored value.
    function merge(prefs, prior, edited, defaultNodes, parent = 'root') {
        const ids = edited.map(node => node.id);
        if (ids.some((id, index) => id !== prior[index].id)) {
            // A host may temporarily omit some siblings. Change only the slots
            // this user could see in the editor and keep other positions intact.
            const visible = new Set(ids);
            let next = 0;
            const order = (prefs.orders[parent] || []).map(id => visible.has(id) ? ids[next++] : id);
            order.push(...ids.slice(next));
            if (order.length === ids.length && order.every((id, index) => id === defaultNodes[index].id)) {
                delete prefs.orders[parent];
            } else prefs.orders[parent] = order;
        }
        const priorById = new Map(prior.map(node => [node.id, node]));
        const defaultsById = new Map(defaultNodes.map(node => [node.id, node]));
        for (const node of edited) {
            const original = priorById.get(node.id);
            const standard = defaultsById.get(node.id);
            if (original.label !== node.label) {
                if (node.label === standard.label) delete prefs.aliases[node.id];
                else prefs.aliases[node.id] = node.label;
            }
            merge(prefs, original.children, node.children || [], standard.children, node.id);
        }
    }
    function persist(layout) {
        try {
            if (Object.keys(layout.aliases).length || Object.keys(layout.orders).length) {
                const json = JSON.stringify(layout);
                if (json.length > maxLength) return false;
                localStorage.setItem(storageKey, json);
            } else {
                localStorage.removeItem(storageKey);
            }
            return true;
        } catch (_) {
            return false;
        }
    }
    function save(edited) {
        // An unread existing value must not be overwritten with a partial layout.
        const latest = memoryOnly ? undefined : load();
        if (!edited) prefs = blank();
        else {
            prefs = latest ?? prefs;
            merge(prefs, beforeEdit, edited, defaults);
        }
        memoryOnly = latest === undefined || !persist(prefs);
        const notice = navigation.querySelector('[data-nova-editor-notice]');
        if (notice) {
            notice.hidden = !memoryOnly;
            notice.textContent = memoryOnly ? dialog.dataset.memoryOnly : '';
        }
        showLayout();
    }

    const editor = window.NovaNavigationEditor({dialog, labels: dialog.dataset, onSave: save, onReset: () => save(null)});
    if (!editor) return;
    if (Object.keys(prefs.aliases).length || Object.keys(prefs.orders).length) showLayout();
    trigger.hidden = false;
    trigger.addEventListener('click', () => {
        beforeEdit = tree(prefs);
        editor.open(beforeEdit, trigger, defaults);
    });
    function sync() {
        if (memoryOnly) return;
        const latest = load();
        if (latest === undefined) return;
        prefs = latest;
        showLayout();
    }
    window.addEventListener('storage', event => {
        if (event.key === storageKey || event.key === null) sync();
    });
    window.addEventListener('pageshow', event => { if (event.persisted) sync(); });
};
