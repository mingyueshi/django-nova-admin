# Nova 后台工作页

## 真实 Django 后台首页

设置 `NOVA_ADMIN_DASHBOARD_LAYOUT = "workspace"`，即可启用安装包里的首页布局：上方保留宿主提供的指标，下面按宽度排列 Django 应用卡片，宽屏右侧保留当前用户的最近操作，窄屏按阅读顺序堆叠。排序、链接、权限和操作日志仍由原生 AdminSite 提供。未配置数据时不显示虚构图表或数字。

这只改变仍继承 `admin/index.html` 且保留原生内容区的首页。已有自定义首页应保留相应区块的 `block.super`；原生模式、主题关闭、未设置或自定义页面不受影响。

给不适合标准 ModelAdmin 列表的后台工具使用。工作页沿用当前 AdminSite 的侧栏、消息、配色和密度，不需要复制 Demo CSS，也不伪造 `#changelist`、`#result_list` 等 Django 专用结构。可在不同业务页面组合使用。

## 工作页登录

Nova 主题默认使用工作页登录布局。需要沿用旧版 Nova 布局的项目可显式设置 `NOVA_ADMIN_LOGIN_LAYOUT = "default"`。登录继续使用当前 AdminSite 的表单和地址。未登录时打开商品查询工作页，Django 会记录目标地址，认证成功后跳回原页。已配置的验证码、额外认证字段与密码重置入口沿用宿主设置。

桌面配图从页面顶边铺到左栏底部，品牌位于图上，右栏放置登录表单。手机竖屏将配图收为顶部横幅，表单紧接在下方。通过 `NOVA_ADMIN_BRANDING["login_background"]` 指定本地配图。示例项目使用楼梯照片。宿主省略配图时，桌面显示品牌首字，手机竖屏直接显示站点名称与表单。

从 `django-theme/` 启动[独立示例配置](demo/config/workspace_settings.py)：

```sh
export DJANGO_SETTINGS_MODULE=config.workspace_settings
python demo/manage.py migrate
python demo/manage.py seed_demo
python demo/manage.py createsuperuser
python demo/manage.py runserver 127.0.0.1:8127
```

打开[商品查询工作页](http://127.0.0.1:8127/admin/catalog/product/workspace/)体验登录并返回，或直接打开[登录页](http://127.0.0.1:8127/admin/login/)。示例使用独立的 `workspace-demo.sqlite3`，账号由上面的创建管理员命令设置。

## 从现有只读后台页接入

标准 Django 列表的新增、搜索、筛选和批量选择由 Nova 按页加载样式，不改变 Django 的提交参数。自定义工作页可复用带文本计数的批量栏和分组导航；目录树的通用展示约定见 [目录树工作页](TREE_WORKSPACE.md)。

1. 保留原 URL、`admin_site.admin_view()`、`each_context(request)`、站点命名空间和业务授权。保留查询、分页、服务端状态与写入逻辑。Nova 不提供新权限，也不执行操作。
2. 将页面父模板换为 `nova_admin/workspace.html`，保留 `breadcrumbs`；把原 `content` 的内容迁入下表的公开区块。上下文提供普通文本 `title`（必填），可选 `workspace_eyebrow`、`workspace_description`。选择性启用操作、筛选和结果区域。
3. 沿用项目自身的静态资源流程（包括 `collectstatic` 和缓存更新）。自有页面样式或脚本若覆写 `extrastyle` / `extrahead`，保留 `{{ block.super }}`，并延续宿主 CSP。通用工作页通过 HTML 和 CSS 渲染。陈列表单示例单独加载演示脚本来更新卡片和预算小计。
4. 明暗与密度沿用 Nova 设置；原生外观或 `NOVA_ADMIN_ENABLED=False` 时不加载工作页 CSS，语义 HTML 和原有操作仍可用。若要**卸载** Nova，先把使用它的页面换回宿主父模板；关闭外观不等于卸载模板。

| 区块 | 约定 |
| --- | --- |
| `workspace_title`, `workspace_summary`, `workspace_body` | 标题、摘要、业务内容；正文标题从 h2 开始 |
| `workspace_actions` | 设置 `workspace_has_actions=True`；使用普通链接或按钮，主操作可加 `nova-workspace__button--primary` |
| `workspace_filters` | 设置 `workspace_has_filters=True`；GET 筛选表单可用 `nova-workspace__filters`，字段组用 `nova-workspace__field`，保留 label 和校验 |
| `workspace_results`, `workspace_pagination` | 有结果才设置 `workspace_has_results=True`；可传 `workspace_results_label`。结果栏可聚焦、独立横滚；表格用 `nova-workspace__table`，保留 caption、表头 scope；分页放在滚动区外 |

`nova-workspace__panel` 可包裹内容；`nova-workspace__columns` 把主内容与右侧摘要并排，窄屏转成单列。按钮使用 Django 的 `button` 类加 `nova-workspace__button`，保证原生回退仍可阅读和操作。数值表格列可用 `nova-workspace__number`。

新页面的按钮和字段优先使用安装包内的 [基础控件接口](BASIC_COMPONENTS.md)，与以上骨架共用样式，不需要复制 Demo 资源。原有 class、block 和 `workspace_form_section.html` / `workspace_filters.html` include 参数继续有效。

```django
{% extends "nova_admin/workspace.html" %}
{% load nova_components %}
{% block workspace_body %}
  <section class="nova-workspace__panel">
    <h2>处理资料</h2>
    <form method="post" novalidate>
      {% csrf_token %}
      {% include "nova_admin/components/form.html" with form=form only %}
      <div class="nova-workspace__actions nova-workspace__actions--form">
        {% nova_button "保存" type="submit" variant="primary" name="action" value="save" %}
        {% nova_button "取消" href=return_url %}
      </div>
    </form>
  </section>
{% endblock %}
```

`components/form.html` 输出隐藏字段、非字段错误和字段网格，不创建 form 或 CSRF；如需逐字段安排布局，使用 `{% nova_field form.title %}`。`workspace.html` 已加载组件样式；保留其他父模板时，可在 `extrastyle` 中保留 `block.super` 并 include `nova_admin/components/assets.html`。组件仅负责呈现，宿主仍提供 Form、校验、权限和保存。

复用片段：

- `nova_admin/workspace_status.html`：传 `label` 和 `tone`（`neutral/info/success/warning/danger`），必须用文字表达状态，不能只用颜色。
- `nova_admin/workspace_details.html`：传 `details`，格式为 `[{"label": "...", "value": "..."}]`。传入已本地化、格式化且有权展示的内容。
- `nova_admin/workspace_empty.html`：传 `heading` 与可选 `hint`，用于没有结果或没有数据的情况。

以上状态、详情和反馈片段接收文本，不接受 HTML；BoundField 字段组件保留 Django 将 `help_text` 视为受信任 HTML 的原合同，宿主不能直接把未清洗的用户输入用作帮助文本。不要将凭据、原始请求或服务内部状态放进回执上下文。带写入的视图仍需宿主现有 CSRF、权限、确认、重放保护和回执逻辑。常规 ModelAdmin 编辑优先保留 `admin/change_form.html`，只扩展必要区块，不为使用工作页而改写原生表单。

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

## 队列与详情

异常订单和人工审核使用同一个 `nova_admin/workspace_queue_detail.html`。在 `workspace_body` 中传入队列标题、记录和宿主详情模板。

```django
{% include "nova_admin/workspace_queue_detail.html" with heading="待审核" items=review_items empty_label="暂无待审核申请" detail_template="operations/review_detail.html" %}
```

每项传 `label`、可选说明 `description`、站内 `url`，并给当前项设 `current=True`。宿主在生成链接时保留筛选条件。宽屏并排展示队列和详情，窄屏将队列收在详情上方的可滚动区域。队列为空时仍会渲染详情，可用于查看已经办结的记录。

`detail_template` 使用代码中固定的模板名。详情继承页面上下文，可直接使用 Django 表单、CSRF 令牌、权限判断和当前记录。运营 Demo 的 `cases.html` 和 `reviews.html` 分别展示只读核对与审核提交。

## 带小计和总计的分组表

`nova_admin/workspace_grouped_table.html` 可用于工作页或原生 ModelAdmin 的详情页。在宿主的 `extrastyle` 保留 `{{ block.super }}`，并加载表格样式。

```django
{% load static nova_tags %}
{% block extrastyle %}
  {{ block.super }}
  <link rel="stylesheet" href="{% static 'nova_admin/workspace-grouped-table.css' %}" {% nova_nonce %}>
{% endblock %}
```

```django
{% include "nova_admin/workspace_grouped_table.html" with caption="分站经营明细" row_heading="站点" columns=metric_labels groups=report_groups total=report_total links_heading=report_links_heading empty_label="所选期间没有经营记录" only %}
```

`columns` 按显示顺序传入数值列的列名。每组有 `label` 和 `rows`，每行有 `label` 和与列名一一对应的 `values`。可选的组 `subtotal` 和整表 `total` 也使用 `label`、`values`。宿主负责计算和格式化金额及数量。宽表可在键盘聚焦后横向滚动。

有权核对明细时传入 `links_heading`，并为每行提供 `links`，每个链接包含 `label` 和站内 `url`。省略列名即可隐藏整列。无分组时可用 `empty_label` 显示空态。经营报表用同一张表展示站点、分组小计及全部站点合计，原单链接保留报表期间和分组条件。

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

### 运营管理

运行 `python demo/manage.py migrate` 和 `python demo/manage.py seed_demo` 后，在侧栏展开「运营管理」，或打开运营管理目录（`/admin/operations/`）。两个入口都按订单与履约、充值与支付、会员与审核、兑换码管理、推广与结算、采集与报价、站点与接入、经营报表分组。点开组名即可查看当前账号可访问的模型。已有批次保留当时的报价，操作结果可在对应的批次、报价快照、审核记录和应用操作记录里查询。

| 入口 | 可以尝试的操作 |
| --- | --- |
| 多来源比价 | 搜索 `KEYBOARD`，切换折算站点，对照最低在售价、成交中位数和站内售价，打开滞后或缺价批次。 |
| 分组配置 | 在主站修改美元折算率，预览 50 美元样品的计算结果，保存后回到比价页核对。 |
| 异常订单 | 按已付待入库、付款待核实或退款待核对筛选，查看订单金额、付款证据、库存记录和时间线。 |
| 采集计划 | 在「来源报价」修改一条原币报价，从「采集来源与计划」试运行、启用并手动采集一个周期。用批次号对照新旧报价快照。 |
| 接入应用 | 从应用列表进入「管理凭据」，签发后粘贴凭据进行本地校验，再轮换或停用。结果写入「应用操作记录」。 |
| 站点预览 | 在两个站点间切换，预览不同店铺模板的桌面和手机版，再保存到选定站点。 |
| 人工审核 | 从「注销审核申请」打开审核。余额、持有量、未结订单数分别读取会员账户、会员库存和订单。结清后可完成审核，在「审核记录」查看处理人和结论。 |
| 分类选品 | 选父分类或子分类，按商品名称、SKU 和上架状态组合筛选。分类树页也有此入口。 |
| 充值与对账 | 打开「支付回执」，选中 `PAY-1001`，执行「核对所选回执并入账」。在「余额流水」搜索充值单号 `RC-1001` 核对经办人、入账前后余额，再到「支付渠道」查看当天入账合计。 |
| 商城订单 | 在「商城订单」创建单商品订单，选会员账户、已上架商品和件数。系统保存当时的商品名称、SKU、单价和总价。在列表依次执行「用会员余额付款」「发货到会员库存」，在订单详情核对扣款流水和发货前后库存。 |
| 兑换码 | 在「兑换码批次」选中草稿 `VC-1002`，执行「生成所选批次的兑换码」。点击「查看本批兑换码」，选一条未核销的码并点击「兑换到会员账户」。兑换记录详情可查看关联余额流水。 |
| 推广返佣 | 在「支付回执」核对 `PAY-RC-P1003`。受邀会员方予安的 50 元充值到账后，「推广佣金」生成一笔 5 元的待结算佣金。勾选该笔并执行「结算到代理余额」，可在「代理余额流水」按充值单号查询。 |
| 代理提现 | 在「代理提现单」提交草稿 `WD-1002`，或审核待审的 `WD-1001`。提交时冻结金额，驳回后退回可用余额。审核通过后点击「登记凭证」，填写本地演示凭证号，保存后扣减冻结金额。 |
| 站点分组 | 在「站点分组」查看华东门店组的两个站点，也可打开该组历期的分站经营明细。在「站点配置」修改所属分组，此后新建的充值单和商城单会记录新的归属。 |
| 经营日报与月报 | 打开「经营日报与月报」，点选日期或月份，比较各站点、分组小计和全站合计。每行的「核对原单」链接按相同期间和下单归属筛选。新增报表时月报可选月内任意一天，已有期间可在列表勾选后重算。 |

报表使用演示站所在时区，分别按充值入账、商城下单、实付流水、发货记录和取消时间统计。充值和商城实付各自核算。没有站点归属的订单单列为「未记录站点」。演示初始化时写入当日、上月末两份日报和对应月份的月报。湖畔门店的 `SO-R1002` 在上月下单，本月付款 73 元并发货。报表保留生成时的结果，补录交易后可重算。

推广账户 `NOVA-AGENT` 的初始返佣比例为 10%。只计算直接邀请关系绑定后下单并成功入账的充值，按入账时比例四舍五入到分，佣金为零时跳过。结算进入独立的推广账户。可在「推广佣金」先试结算 `RC-P1002` 的 10 元，在「代理提现单」查看驳回样例 `WD-1003`、已登记打款的 `WD-1004`，或为待打款的 `WD-1005` 填写凭证。结算、提交、审核和登记凭证分别使用对应业务权限。打款登记只更新本地账簿。

`VC-1001` 包含 3 个面额 20 元的码，初始样例中 1 个已兑换，2 个可试用。`VC-1002` 可一次生成 5 个面额 50 元的码。每批只能发码一次，发码后面额和数量固定。核销人员也可以在「兑换记录」的新增表单中粘贴收到的码，选择已启用的会员账户。发码使用「可批量生成兑换码」权限，核销使用「新增兑换记录」权限。

商城样例 `SO-1001` 待付款，`SO-1002` 已付款待发货，`SO-1003` 已发货，`SO-1004` 因缺货进入异常订单。下单时检查可售数量，发货时扣减商品库存并增加会员持有量。给「Note 方格便笺套装」补足库存后，可对 `SO-1004` 重试发货，原异常单会追加发货记录并结案。付款、发货和取消未付款订单分别使用独立操作权限。

充值使用本地人民币演示账户。在「充值订单」选择会员账户、渠道和应收金额，下单后通过该行的「登记回执」录入实收金额和渠道凭证。每个渠道的回执编号唯一。核对需要「可核对支付回执并入账」权限和回执查看权限。已有订单可以在渠道停用后继续核对。金额或渠道不符、收款未确认和订单已入账各有核对结果。历史回执与流水在后台只读。会员账户的余额调整也会生成流水。

报价、支付记录和审核资料均为合成样例。采样和连接测试只在本地执行，审核意见只更新演示申请。管理操作需要对应 `operations` 模型的修改权限。查看报价和分类选品还使用当前商品后台的可见范围。

### 陈列方案表单

有商品查看权限的账号可在商品列表的「商品工具」中打开「表单演示」。三个页面共用一份会话草稿。

| 页面 | 可以操作的内容 |
| --- | --- |
| [陈列草稿](http://127.0.0.1:8127/admin/catalog/product/workspace/forms/) | 编辑标题和文案，选择主推样品、投放位置及日期。卡片跟随输入更新，结束日期早于开始日期时原地显示错误。 |
| [费用测算](http://127.0.0.1:8127/admin/catalog/product/workspace/forms/budget/) | 添加或移除费用行，填写数量与含税单价，查看小计与总额。服务端用 Django FormSet 校验，并以 Decimal 计算金额。 |
| [方案预览](http://127.0.0.1:8127/admin/catalog/product/workspace/forms/preview/) | 查看陈列卡、投放排期和预算明细，可分别返回编辑。首次打开显示示例值，保存后显示当前会话的方案。 |

两个表单均使用 POST 和 CSRF，保存后重定向到预览。数据按当前站点、账号和登录会话隔离；样品来自内置演示素材。关闭 JavaScript 时可以填写表单、勾选删除和保存，再在预览页看到服务端结果。

宿主在 `nova_admin/workspace.html` 中可以复用两个片段：

- `nova_admin/workspace_form_section.html` 接收 `heading` 和 Django BoundField 列表 `fields`。片段按双列呈现字段、帮助和错误，长文本和复选组占整行。宿主表单负责 method、action、CSRF、隐藏字段和跨字段错误。
- `nova_admin/workspace_section_nav.html` 接收导航名称 `label` 和 `sections`。每项提供 `label`、站内 `url` 和标记当前页面的 `current`。

### 查询与批量操作

[商品核对清单](http://127.0.0.1:8127/admin/catalog/product/workspace/checklist/) 使用当前站点可见的真实商品 ID。输入 `#12` 或 `12` 精确查找，也可以按名称、SKU 或核对状态筛选。点击 ID 表头可切换升降序。

勾选商品后翻页可以继续加选，表头复选框只控制本页。选择「标记已核对」或「退回待核对」，在确认页逐项核对 ID，也可以返回调整选择。每批最多 100 条。执行后会生成逐项回执；从清单右上角可以重新打开最近一批。普通商品列表也增加了可排序的 ID 列，并支持使用 `#ID` 搜索。

此演示使用 Django 的数据库会话。运行上文的 `migrate` 即可创建 `catalog.0013_product_review_entries` 的核对记录表。记录属于当前会话和 AdminSite，随数据库会话删除。商品查看权限即可试用，展示与提交均按当前商品可见范围检查。批次仅写入核对记录。

复用选择工具栏时，在同一个 POST 表单上加 `data-nova-selection`，逐行复选框使用 `name="selected"`，表头复选框加 `data-select-page` 和可访问名称。引入 `nova_admin/workspace_selection.html` 并传 `selected_count` 与 `actions`（每项含 `key`、`label`，可选 `primary`）。按页加载 `nova_admin/workspace-selection.js` 后，全选、半选、计数和清空会随勾选更新。翻页链接使用 `rel="prev"` 或 `rel="next"`，排序链接加 `data-selection-link`。宿主接收链接上的 `picked` ID 列表，核对作用范围后将其他页的选择渲染为同名隐藏字段。关闭 JavaScript 后仍可逐行选中本页商品并提交。

- `/admin/catalog/product/workspace/`：[商品查询工作页](demo/catalog/templates/admin/catalog/product/workspace_lookup.html)。按关键词与状态组合筛选当前账号可见的商品，可单独移除条件、清空条件和翻页。对应 Hen 比价页。
- `/admin/catalog/product/workspace/receipt/`：[回执示例](demo/catalog/templates/admin/catalog/product/workspace_receipt.html)。切换成功、部分通过、失败、待确认四种合成结果，返回时保留筛选和页码。对应 CSGO114 数据接口回执。
- 商品列表 → **批量任务进度**。先勾选商品，执行「提交所选草稿上架审批」，打开[任务详情](demo/catalog/templates/admin/catalog/product/batch_task.html)查看总进度与逐项结果。选择超过 10 件可观察自动续跑，禁用 JavaScript 后可手动继续。成功表示该商品已提交审批。
- 商品列表 → **商品状态看板**。在[商品卡片](demo/catalog/templates/admin/catalog/product/status_board.html)提交上架申请，有审批权限的账号可以通过或驳回。展开卡片上的「上架审批」可查看按时间倒序排列的提交和决定，以及各自的操作人。

库存导入示例使用独立的 `config.import_settings` 和本地演示数据库：

- `/admin/catalog/product/stock-import/`：[库存 CSV 导入向导](demo/stock_import/templates/stock_import/wizard.html)。按[库存导入说明](HOST_EXAMPLES.md#商品库存-csv-导入)准备种子数据和 CSV。上传、校验后可查看逐行错误，再预览有效行的原值和新值。点击确认提交才更新演示库存。回执显示核对数、实际变更数与跳过数。

## 简洁列表工作台（安装包）

宿主可设置 `NOVA_ADMIN_LIST_LAYOUT = "workspace"`，或在单个
`ModelAdmin.changelist_view()` 中通过 `extra_context["nova_list_workbench"] = True`
开启。全局开启时可在单个视图明确传 `False`。需要保留继承的
`admin/change_list.html`。原生模式、关闭主题、弹窗不加载工作台。

标题、计数、按钮尺寸和表格框架来自安装包，不再依赖商品 Demo 的 CSS。
保留原来的 `object-tools-items` 来追加业务按钮；若宿主覆写了
`content_title`，请改用内部的 `nova_list_title`，或保留 `block.super`。
可用 `nova_list_count` 定制计数，尤其是有上限或不计算全量的日志/流水视图。
不要把当前可见结果数写成全站记录总数。

桌面筛选统一位于列表右侧（RTL 使用对应逻辑末端），单组筛选也保留原生面板。
`ModelAdmin.date_hierarchy` 的日期导航使用实际字段标题，并合并进入同一右栏；
没有 `list_filter` 时建立同款筛选容器。年、月、日与返回上级仍使用 Django
生成的原始链接，保留搜索、排序及其他筛选参数；返回全部日期只清除该日期条件。
日期组复用普通筛选的 `details/summary`、选项列表和选中行样式，折叠由 Django
原生 `filters.js` 记忆；状态键包含页面路径和日期字段，避免与同名普通筛选冲突。
仅移动原生日期导航，不搬动宿主在日期区块后追加的图表或业务表单。
启用 JavaScript 后可在工具栏折叠筛选，即使模型没有搜索框也能用；折叠状态按页面路径记忆。
Django 本身的搜索、筛选 URL、行选择、POST、分页及权限不变。滤镜若原本
就在某个表单内，保留其表单归属，不挪动。禁用 JavaScript 时 Django 原始
筛选仍可用，日期导航留在原位置；原生模式、关闭主题及 popup 不启用日期增强。
裸 `ModelAdmin` 不需要引入商品 Demo；自有标题和自定模板
若不继承上述区块，需逐页接入，不会自动被工作台覆盖。

## 自定义列表的右侧筛选

设置 `workspace_has_filters=True` 与 `workspace_filters_collapsible=True`，
在原 `workspace_filters` 区块提供 GET 表单。已有条件或校验错误时，传入
`workspace_filters_open=True`，保证条件与错误可见。此区域使用
原生 HTML disclosure，不依赖 JavaScript；桌面与结果分列，1024px 及以下改为可折叠单列。
关闭 Nova 时直接展示原表单。建议默认传 `workspace_filters_open=True`。

不使用该骨架的自定义列表可加载 `nova_admin/components/assets.html`，并复用以下结构。
侧栏中的 GET 表单、内容区中的 POST 表单保持独立；分页仍放结果区。

```django
<div class="nova-workspace__list-layout">
  <details class="nova-workspace__panel nova-workspace__filter-sidebar" open>
    <summary>筛选</summary>
    <div class="nova-workspace__filter-content">
      {% include "nova_admin/workspace_filters.html" with form=filter_form %}
    </div>
  </details>
  <div class="nova-workspace__list-main">…结果、分页和业务操作…</div>
</div>
```

商品查询、核对清单、价格查询、运营商品目录（含分类导航）、异常队列和商品分析
均使用此布局。分析页的图表查询和标签组合查询位于同一筛选区；首页仪表盘、
编辑/确认/审批详情表单，以及分页控件不因此移动。
自定义页面的业务流、状态机、权限与写入仍由宿主负责。
