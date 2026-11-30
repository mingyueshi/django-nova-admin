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

## 两个可运行示例

按照 [运行 Demo](README.md#运行-demo) 启动本地 Django，登录后打开：

- `/admin/catalog/product/workspace/`：[商品查询工作页](demo/catalog/templates/admin/catalog/product/workspace_lookup.html)。读当前账号可见数据，支持筛选、分页、空结果及宽表。对应 Hen 比价页。
- `/admin/catalog/product/workspace/receipt/`：[回执示例](demo/catalog/templates/admin/catalog/product/workspace_receipt.html)。展示状态、详情与返回路径，使用明确标记的合成回执，不执行操作。对应 CSGO114 数据接口回执。

宿主试装时，先只迁这两类页面，分别验证桌面/窄屏、浅色/深色/原生模式、长中文与空态、键盘可用，以及无权限时不可访问。无需改站点定时任务、业务写入或数据库结构。
