# Nova 后台工作页

给不适合标准 ModelAdmin 列表的后台工具使用。工作页沿用当前 AdminSite 的侧栏、消息、配色和密度，不需要复制 Demo CSS，也不伪造 `#changelist`、`#result_list` 等 Django 专用结构。可在不同业务页面组合使用。

## 从现有只读后台页接入

1. 保留原 URL、`admin_site.admin_view()`、`each_context(request)`、站点命名空间和业务授权。保留查询、分页、服务端状态与写入逻辑。Nova 不提供新权限，也不执行操作。
2. 将页面父模板换为 `nova_admin/workspace.html`，保留 `breadcrumbs`；把原 `content` 的内容迁入下表的公开区块。上下文提供普通文本 `title`（必填），可选 `workspace_eyebrow`、`workspace_description`。选择性启用操作、筛选和结果区域。
3. 沿用项目自身的静态资源流程（包括 `collectstatic` 和缓存更新）。自有页面样式或脚本若覆写 `extrastyle` / `extrahead`，保留 `{{ block.super }}`，并延续宿主 CSP。工作页不单独添加 JS，也不改变默认 CRUD 页的资源。
4. 明暗与密度沿用 Nova 设置；原生外观或 `NOVA_ADMIN_ENABLED=False` 时不加载工作页 CSS，语义 HTML 和原有操作仍可用。若要**卸载** Nova，先把使用它的页面换回宿主父模板；关闭外观不等于卸载模板。

| 区块 | 约定 |
| --- | --- |
| `workspace_title`, `workspace_summary`, `workspace_body` | 标题、摘要、业务内容；正文标题从 h2 开始 |
| `workspace_actions` | 设置 `workspace_has_actions=True`；使用普通链接或按钮，主操作可加 `nova-workspace__button--primary` |
| `workspace_filters` | 设置 `workspace_has_filters=True`；GET 筛选表单可用 `nova-workspace__filters`，字段组用 `nova-workspace__field`，保留 label 和校验 |
| `workspace_results`, `workspace_pagination` | 有结果才设置 `workspace_has_results=True`；可传 `workspace_results_label`。结果栏可聚焦、独立横滚；表格用 `nova-workspace__table`，保留 caption、表头 scope；分页放在滚动区外 |

`nova-workspace__panel` 可包裹内容；`nova-workspace__columns` 把主内容与右侧摘要并排，窄屏转成单列。按钮使用 Django 的 `button` 类加 `nova-workspace__button`，保证原生回退仍可阅读和操作。数值表格列可用 `nova-workspace__number`。

复用片段：

- `nova_admin/workspace_status.html`：传 `label` 和 `tone`（`neutral/info/success/warning/danger`），必须用文字表达状态，不能只用颜色。
- `nova_admin/workspace_details.html`：传 `details`，格式为 `[{"label": "...", "value": "..."}]`。传入已本地化、格式化且有权展示的内容。
- `nova_admin/workspace_empty.html`：传 `heading` 与可选 `hint`，用于没有结果或没有数据的情况。

组件接收文本，不接受 HTML；不要将凭据、原始请求或服务内部状态放进回执上下文。带写入的视图仍需宿主现有 CSRF、权限、确认、重放保护和回执逻辑。常规 ModelAdmin 编辑优先保留 `admin/change_form.html`，只扩展必要区块，不为使用工作页而改写原生表单。

## 筛选、分页、反馈与差异

四个模板都可以通过 `include ... only` 使用。宿主用当前 AdminSite 的 `reverse()` 构造链接；支持站内根路径和以 `?` 开头的查询链接。链接只用于 GET 导航。

| 模板 | 传入内容 | 使用方式 |
| --- | --- | --- |
| `nova_admin/workspace_filters.html` | `form` 为 Django Form；`action_url` 为查询入口。可选 `submit_label`、`clear_url`、`applied` | 字段使用 Django 的 widget、标签、帮助和校验。每个已选条件传 `{label, remove_url}`，移除链接保留其他条件并重置页码。清空地址由宿主指定。 |
| `nova_admin/workspace_pagination.html` | 可选 `previous_url`、`next_url`、`page_label`、导航名称 `label` | 宿主可传 Django 页码链接或游标链接。没有总数时省略 `page_label`；前后均无链接时隐藏导航。放在 `workspace_pagination` 区块。 |
| `nova_admin/workspace_feedback.html` | `heading`、`tone`、可选 `message` 和一对 `action_url`、`action_label` | 标题写出实际结果，说明写明原因或下一步。成功、部分完成、失败、待确认可分别用 `success/warning/danger/info`。入口仅在同时提供可用地址和文字时出现。 |
| `nova_admin/workspace_diff.html` | `rows`、`errors` 和 `summary` 均可独立提供。可选 `caption`、`errors_caption`、`object_label`、`reference_label` | 变更行传 `{object, field, before, after}`，错误行传 `{object, reason}`。如需行号或来源，传 `reference_label` 和每行的 `reference`。两张表各自横滚并支持键盘聚焦，适合放在 `workspace_body` 的面板内。 |

例如，游标分页只需下一页地址：

```django
{% block workspace_pagination %}
  {% include "nova_admin/workspace_pagination.html" with next_url=next_batch_url label="运行记录分页" only %}
{% endblock %}
```

差异行传入已授权的显示值，例如 `{"object": "SKU-7", "field": "库存", "before": 5, "after": 0}`。宿主统计核对、实际变更与跳过的数量，并将文字传给 `summary`。确认表单放在差异表之后，继续使用宿主的 POST 地址与 CSRF 令牌。

## 任务进度、逐项结果和操作历史

| 模板 | 宿主传入的数据 | 显示方式 |
| --- | --- | --- |
| `nova_admin/workspace_progress.html` | 可选标题 `label`，非负整数 `total`、`processed`、`succeeded`、`failed` 均可单独提供 | 总数和已处理数已知时显示有刻度的进度条。省略总数表示待定，传 0 表示已知为空。成功、失败由宿主按业务结果计数，0 会照常显示。 |
| `nova_admin/workspace_item_results.html` | `items` 每项传 `label`、`status` 和可选 `tone`、`detail`、站内 `url` | 使用当前页的数据。可传 `caption`、`object_label`、`result_label` 改写标题。失败原因放在对应对象的状态下方。 |
| `nova_admin/workspace_history.html` | `events` 每项传 `title` 和可选 `actor`、Django 日期时间 `at`、`detail`；`label` 为列表的可访问名称 | 依传入顺序展示事件。时间按当前时区显示，带机器可读的 `datetime`。多个事件可在 `detail` 中使用同一个申请编号。 |

逐项结果与历史都支持 `empty_label`。传入空列表时，设置此参数会显示空态，省略则隐藏整段。进度摘要使用当前账号可见范围内的整批计数，逐项结果可以单独分页。续跑、重试与审批沿用宿主现有表单。

```django
{% include "nova_admin/workspace_progress.html" with total=counts.total processed=counts.processed succeeded=counts.succeeded failed=counts.failed only %}
{% include "nova_admin/workspace_item_results.html" with items=page_results caption="处理结果" only %}
{% include "nova_admin/workspace_history.html" with events=events label="审批历史" empty_label="暂无审批记录" only %}
```

## 可运行示例

按照 [运行 Demo](README.md#运行-demo) 启动本地 Django，登录后打开：

- `/admin/catalog/product/workspace/`：[商品查询工作页](demo/catalog/templates/admin/catalog/product/workspace_lookup.html)。按关键词与状态组合筛选当前账号可见的商品，可单独移除条件、清空条件和翻页。对应 Hen 比价页。
- `/admin/catalog/product/workspace/receipt/`：[回执示例](demo/catalog/templates/admin/catalog/product/workspace_receipt.html)。切换成功、部分通过、失败、待确认四种合成结果，返回时保留筛选和页码。对应 CSGO114 数据接口回执。
- 商品列表 → **批量任务进度**。先勾选商品，执行「提交所选草稿上架审批」，打开[任务详情](demo/catalog/templates/admin/catalog/product/batch_task.html)查看总进度与逐项结果。选择超过 10 件可观察自动续跑，禁用 JavaScript 后可手动继续。成功表示该商品已提交审批。
- 商品列表 → **商品状态看板**。在[商品卡片](demo/catalog/templates/admin/catalog/product/status_board.html)提交上架申请，有审批权限的账号可以通过或驳回。展开卡片上的「上架审批」可查看按时间倒序排列的提交和决定，以及各自的操作人。

库存导入示例使用独立的 `config.import_settings` 和本地演示数据库：

- `/admin/catalog/product/stock-import/`：[库存 CSV 导入向导](demo/stock_import/templates/stock_import/wizard.html)。按[库存导入说明](HOST_EXAMPLES.md#商品库存-csv-导入)准备种子数据和 CSV。上传、校验后可查看逐行错误，再预览有效行的原值和新值。点击确认提交才更新演示库存。回执显示核对数、实际变更数与跳过数。
