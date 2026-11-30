# Native tree workspace

Opt in from a custom admin template that extends `admin/base_site.html`. In
`extrastyle`, preserve `block.super` and add the packaged
`nova_admin/tree-workspace.css` stylesheet when `nova_admin_active` is true.
No JavaScript is needed. The markup stays a list with native disclosure
controls, not an ARIA tree widget.

```html
<section class="nova-tree-workspace" aria-label="目录结构">
  <p class="nova-tree-hint">点击分类可展开或收起。</p>
  <ul class="nova-tree" aria-label="目录层级">
    <li id="entry-1" class="nova-tree-node">
      <a class="nova-tree-edit" href="/admin/example/1/move/"
         aria-label="调整「一级目录」的位置">调整位置</a>
      <details open>
        <summary>一级目录</summary>
        <ul>
          <li class="nova-tree-node">
            <span class="nova-tree-leaf">二级目录</span>
          </li>
        </ul>
      </details>
    </li>
  </ul>
</section>
```

Keep an optional action as a direct child **before** the disclosure or leaf
label, not inside the `summary` or the collapsible content. The example
column is sized for a short visible action label; keep the full accessible
name in `aria-label`. Omit the action for read-only nodes. Mark an empty
list item with `nova-tree-empty`. A separate move page can apply
`nova-tree-controls` to the section containing its forms.

The application supplies hierarchy and order, visible and editable row
permissions, URLs, forms, concurrency checks, and mutation handling. The
stylesheet does not change Django Admin behavior for other pages, grant
permissions, implement node moves, or load when the host does not opt in.
