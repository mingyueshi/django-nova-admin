# Nova Django Admin Theme 0.6.7

`0.6.7` 补齐源码 Demo 的运营导航图标：34 个运营模型和运营应用使用已有离线 Lucide 图标，8 个运营子分组继承应用图标；扩展与工作页设置继承完整图标表，原分类标签图标保留。功能改动仅在 Demo 的三份设置文件，不改变菜单顺序、权限或业务数据。示例由 sdist 携带，wheel 仍只包含主题运行时；安装 wheel 不会自动为其他宿主补菜单图标，宿主应按[导航扩展](NAVIGATION_EXTENSIONS.md)自行配置。版本范围及验证记录见仓库[发行说明](https://github.com/mingyueshi/django-nova-admin/blob/main/docs/RELEASE_0.6.7_2026-12-03.md)（该记录不随 sdist 分发）。

沿用 `0.6.6` 的实现，将 `ModelAdmin.date_hierarchy` 日期导航纳入统一右侧筛选区：有普通筛选时合并，无普通筛选时建立同款容器。日期组复用 Django 的折叠标题、选项列表、选中行样式与状态记忆，字段标题取自模型元数据，原生日期链接与查询参数保留；手机共享 44px 选项高度。原生模式、关闭主题、popup、无 JavaScript 及宿主自定义内容保留回退。接入方式见[工作页与筛选](WORKSPACES.md#简洁列表工作台安装包)，版本范围及验证依据见仓库的[发行说明与验证记录](https://github.com/mingyueshi/django-nova-admin/blob/main/docs/RELEASE_0.6.6_2026-12-03.md)（该记录不随 sdist 分发）。

继承 `0.6.5` 的模型列表与六类自定义列表右侧筛选、价格金额完整显示和局部横滚；原生查询、计数、清除、排序、分页、批量操作及表单归属保持。

沿用 `0.6.4` 的可复用按钮、Django BoundField、表单网格和真实“基础控件”会话演练，接口和安全边界见[基础控件](BASIC_COMPONENTS.md)。本版没有新增运行时依赖或模型迁移。升级后请重新收集静态资源并更新缓存；wheel 仍不含 Demo。`0.6.3` 的账户精度、分发修复和关联业务演示保持，只有从更早版本升级源码 Demo 才涉及该版新增迁移。历史范围见[变更记录](CHANGELOG.md)和[关联业务演示](DEMO_WORKFLOWS.md)。

既有的可选品牌/令牌/导航扩展、自检与上游漂移工具继续保留；核心仍无额外依赖。可选 Axes 登录桥接只在项目显式选择 security extra 与对应登录表单后启用。入口见 [BRANDING.md](BRANDING.md)、[NAVIGATION_EXTENSIONS.md](NAVIGATION_EXTENSIONS.md)、[UPSTREAM_DRIFT.md](UPSTREAM_DRIFT.md)。维护范围与既有测试记录分别见 [COMPATIBILITY.md](COMPATIBILITY.md) 和 [TEST_REPORT.md](TEST_REPORT.md)，本版实际结果以页首发布说明为准。

后台名称与 Logo 可按项目配置：`NOVA_ADMIN_BRANDING = {"name": "星河管理后台"}`。未配置图片时自动取英文首字母或中文首字；未配置名称时沿用当前 `AdminSite.site_header`，详见 [品牌设置](BRANDING.md#后台名称与自动-logo)。

核心安装仍只依赖Django。图片验证码使用可选extra，拼图滑块使用独立的 `nova-slider-captcha` 包；两者均需显式挂载接口、迁移独立表，并可选择每次验证或服务端渐进式验证，见 [CAPTCHA_INTEGRATION.md](CAPTCHA_INTEGRATION.md)。原生外观/主题关闭后，已启用的验证码策略继续生效；完全卸载主题时，也要先处理已配置的login_form/login_template及可选刷新URL。

# Nova · 原生 Django Admin 可逆主题

Nova 0.6.7 是可复用的 Django Admin 主题包，直接作用于项目现有的 `AdminSite` / `ModelAdmin`。支持深色、浅色、跟随系统和 Django 原生外观，包含可选的分组 → 应用 → 模型三级导航。**这是实际运行 Django 模板、权限、表单和数据库流程的主题，不是用 React 重做的管理后台。**

## 覆盖范围与边界

- 自定义页面可使用安装包内的 Django BoundField、按钮和工作页骨架组件；真实 GET/POST 示例位于商品工具的“基础控件”。接口、只读合同及安全边界见 [基础控件](BASIC_COMPONENTS.md)。
- 关联演示包含回执追加确认、销售全额退款/退货、三角色权限、商品专题原生内联和popup，以及真实跨页批量操作验收；隔离启动与复验见 [关联业务演示](DEMO_WORKFLOWS.md)。
- 站点首页保留应用、模型与最近操作。Demo 的商品总数、已上架、草稿和零库存指标按用户权限展示，点击可打开对应列表。[首页 KPI 接入](INTEGRATION_GUIDE.md#首页-kpi)
- 商品列表「商品工具」中的「表单演示」可体验陈列草稿、逐行费用测算与方案预览。商品只读账号也可在自己的登录会话保存演示方案。[表单与复用片段](WORKSPACES.md#陈列方案表单)
- 商品列表「商品工具」中的「列表与批量操作」可按真实 ID 定位商品，跨页勾选并更新会话核对状态，再从批次回执核对具体 ID。[商品核对清单](WORKSPACES.md#查询与批量操作)
- 首页 ECharts 展示近 7 天或 30 天的每日商品更新数，Chart.js 展示草稿、已上架、已归档的商品数。选择状态可看该状态的每日分布，选择日期可看当天的状态分布。从任一图表可进入日期与状态的交集，持有 `catalog.export_product` 权限的账号可导出当前列表。两张图、下钻列表与 CSV 共用图表的时区、截止时刻和账号可见范围。[图表快照与导出说明](CHART_SNAPSHOTS.md)
- 模型列表：原生搜索、排序、筛选、批量操作、分页、选择框、添加入口；Demo 增加圆形头像 / 方形商品图 / 16:9 新闻封面三种真实 image list_display 示例
- 商品、会员、新闻列表可保存列显隐与顺序。偏好按当前会话中的账号、站点和模型隔离。[列表列偏好接入](INTEGRATION_GUIDE.md#列表列偏好)
- 编辑表单：原生字段布局、fieldset、只读字段、帮助文本、校验错误、保存栏
- 关联字段：ForeignKey 自动完成、关联对象入口、M2M 双栏选择器
- 内联：原生 TabularInline 行、添加/删除、管理表单、行级错误
- 其他：登录、退出、面包屑、删除确认、消息、popup、原生模式恢复
- 可选侧栏：从 `available_apps` 直接生成应用 → 模型导航；配置分组后成为分组 → 应用 → 模型三级结构。只分组原生权限允许的应用，支持键盘折叠、原生搜索、当前模型状态

核心主题没有另建站点、复制注册表、查询业务数据、改写 ModelAdmin、修改认证/CSRF/权限/查询集或替换业务表单。`admin/base.html`、`admin/index.html` 和 `admin/login.html` 使用同名继承，保留适用的 `block.super`；列表、表单、关联、内联和删除模板继续使用对应版本的 Django 原模板。登录页单独覆盖呈现区，保留原生表单字段、错误、CSRF、next 与认证语义；未启用主题时恢复上游内容。导航自有模板只消费原生 `available_apps`。显式启用的可选 CAPTCHA 会在调用认证后端前增加服务端挑战校验，独立于外观开关。

自定义导航默认关闭，Demo 显式开启。它提供真实的分组/应用/模型层级，不凭空添加“报表”“系统设置”等无后端页面。复杂自定义 Admin 模板、第三方主题、额外 JS 组件需要目标项目验证；完整无障碍认证、全浏览器认证、生产安全审计不在本次结果内。

## 0.5.1 历史矩阵（2026-10-03；0.6.0 新增结果见 TEST_REPORT.md）

| Python | Django | 核心源码及 wheel（各轮） | 可选验证码源码及 wheel（各轮） |
|---|---|---:|---:|
| 3.11.17 | 5.2.17 | 269通过 + 1预期跳过 | 22 / 22 |
| 3.12.15 | 5.2.17 | 269通过 + 1预期跳过 | 22 / 22 |
| 3.12.15 | 6.0.8 | 269通过 + 1预期跳过 | 22 / 22 |
| 3.12.15 | 6.1.1 | 269通过 + 1预期跳过 | 22 / 22 |
| 3.13.16 | 6.1.1 | 269通过 + 1预期跳过 | 22 / 22 |
| 3.14.8 | 5.2.17 | 269通过 + 1预期跳过 | 22 / 22 |
| 3.14.8 | 6.1.1 | 269通过 + 1预期跳过 | 22 / 22 |

七组精确组合共28次独立运行，Django系统检查、迁移漂移检查和pip check均通过。核心的唯一跳过项是未安装captcha时的明确占位；可选套件没有跳过。wheel实际从各自site-packages导入，27个运行文件与源码逐字节一致。

这不是整个 Python × Django 笛卡尔积。测试平台仅为Linux x86-64标准GIL CPython；其它补丁、操作系统、CPU、free-threaded构建与第三方Admin插件不因此视为已验证。完整边界、官方维护日期和复现命令见 [COMPATIBILITY.md](COMPATIBILITY.md)，实际执行记录见 [TEST_REPORT.md](TEST_REPORT.md)。

最低安装声明仍为 `requires-python >=3.10`，Django区间仍为 `Django>=5.2.17,<6.2`；Python3.10已EOL，仅保留历史安装边界，当前维护目标从3.11开始。此前0.5.0在Python3.12.14的三分支结果保留为历史证据，不冒充当前安全补丁结果。

已检查 6.1 的真实模板变化：面包屑从 `div` 改为 `ol`、字段标签/错误布局变更、`object-tools` 移到 `titles-and-tools`、列表筛选器移入表单容器。CSS 匹配对应结构，未用旧版整页模板覆盖新版。主题资源支持可选 `csp_nonce` 上下文，但 CSP 策略本身仍由宿主项目负责。

## 运行 Demo

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e . -r requirements-test.txt
python demo/manage.py migrate
python demo/manage.py seed_demo
python demo/manage.py createsuperuser
python demo/manage.py runserver 127.0.0.1:8000
```

裸 demo 默认只接受回环连接，按连接 `REMOTE_ADDR` 检查，不信任转发头。
未设置 `DJANGO_SECRET_KEY` 时每次进程启动生成新的临时密钥，重启会使旧会话失效；
需要保留本地会话时可通过环境提供自己的随机密钥。Compose 示例使用独立密钥文件，
由回环端口发布约束访问范围。这些演示设置仍只用于本地开发。

访问 `http://127.0.0.1:8000/admin/`，使用你刚创建的管理员。没有默认账号、共享密码、免登录入口。本地研究包附带可重复运行的 `seed_demo`，预置合成分类、标签、商品、会员头像与新闻封面，不创建登录账号、不会覆盖已有样例的修改。也可跳过种子，自行先建立分类和标签，再创建商品；可测试分类自动完成、标签多选、规格内联、字段分组、只读更新时间、批量上架、分页与删除确认。

Demo 模型只是接入示例，不需要复制进你的业务项目。`0002` 增加可选分类 FK、标签 M2M；`0003` 增加默认为 False 的精选推荐 BooleanField。`0004` 新增可选商品图片 key、会员资料和新闻两个轻量示例模型。`0005` 增加日期下钻 CSV 的独立权限 `catalog.export_product`。均为保留原商品的增量迁移；从上一版 Demo 升级需运行 `migrate`。会员资料不是认证账号，新闻示例不是 CMS 或发布服务。

`demo/config/settings.py` 只供本地演示：SQLite、DEBUG、临时随机密钥或环境密钥。不能直接用于生产。生产仍须自行配置真实密钥、HTTPS、ALLOWED_HOSTS、安全 Cookie、数据库备份、关闭 DEBUG 和静态资源部署。

## 接入已有项目

自定义后台工具可按页复用 Nova 的筛选、分页、反馈、差异预览、任务进度、逐项结果和操作历史。[后台工作页](WORKSPACES.md)包含工作页登录、商品查询、回执、库存导入、批量任务和审批看板的 Django 示例。

### 1. 安装本地包

```bash
python -m pip install /path/to/nova-admin/django-theme
```

也可安装本地构建的 wheel。该包没有发布到公共 PyPI，不能假设直接通过包名安装即可获得它。

### 2. 启用模板与上下文

```python
INSTALLED_APPS = [
    "nova_admin",  # 必须在 django.contrib.admin 之前
    "django.contrib.admin",
    # 保留其余现有应用
]
```

在现有 DjangoTemplates 的 `OPTIONS.context_processors` 中增加：

```python
"nova_admin.context_processors.theme"
```

保留项目已有的 request/auth/messages 上下文处理器及 Session、Authentication、CSRF、Message 中间件。没有主题上下文处理器时模板安全退回原生内容，不会报空配置错误。

```python
NOVA_ADMIN_ENABLED = True
NOVA_ADMIN_DEFAULT_MODE = "dark"  # dark / light / native
NOVA_ADMIN_NAVIGATION = True     # 默认 False；显式选择分组侧栏
NOVA_ADMIN_PRINT = True          # 默认 False；显式选择「打印当前页」入口
NOVA_ADMIN_MARKDOWN = True       # 默认 False；给标记了 data-nova-markdown 的 textarea 加本地 Markdown 工具栏
```

### 可选三级导航配置

只对当前 `AdminSite` 已提供的权限过滤列表进行分组：

```python
NOVA_ADMIN_NAV_GROUPS = [
    {"label": "业务管理", "apps": ["catalog"]},
    {"label": "系统管理", "apps": ["auth"]},
]
```

`apps` 填 Django 的 `app_label`，不填模型名或自定义 URL。Demo 的显示路径为“业务管理 → 商品示例 → 商品 / 商品分类 / 商品标签”。应用名称仍来自 AppConfig，模型名称仍来自原生 Admin。

- 未配置或空列表：保持应用 → 模型两级导航
- 未知应用、无权限应用、没有可见模型的应用：不加入任何分组
- 空组、无可见成员的组、无效配置项：不渲染标题，不泄露其模型
- 同一应用出现多次：仅首次有效分组生效，不重复展示
- 可见但未配置分组的应用：自动出现在“其他应用”，避免导航丢失
- 分组不会产生查询、修改 available_apps、复制注册表或改变权限
- 直接打开或刷新列表、编辑/查看、历史及模型内自定义页面时，展开当前菜单的应用与分组；其他菜单恢复手动偏好，未操作的菜单关闭。自动展开不写入偏好，本页仍可手动收起。
- 当前菜单存在时，页面初始化清空上一页的导航搜索，避免残留词隐藏当前位置；本页可以重新搜索。无 JavaScript 时模板也展开当前路径，手机抽屉仍由原来的按钮控制。
- 搜索模型时自动展开匹配分组与应用；清空后恢复各层原展开状态
- native、全局关闭、popup 和站点侧栏关闭均不会渲染该分组导航

启用 Nova 导航后，支持原生 `<dialog>` 的浏览器还会显示「搜索导航」按钮。可用 Cmd/Ctrl+K 打开命令面板，按当前页面已授权的模型名称和应用名称筛选，跳转到模型列表或本站首页；只有新增权限的模型不会生成列表入口。方向键选择、Enter 打开、Escape 关闭，Tab 约束在面板内，关闭后回到触发点。输入框和富文本编辑区域保留原有快捷键，中文输入组合期间不抢 Enter。面板不搜索业务数据、不存储菜单或最近动作，也不改变侧栏的筛选、收藏和展开状态。无 JavaScript 或原生 dialog 不可用时入口保持隐藏，继续使用原导航。只读静态导出不提供此交互。

### 列宽与表单分组

Nova 列表横向滚动时固定首个业务列。拖拽表头边缘可调整当前页列宽，也可以用 Tab 聚焦边缘，再按左右方向键微调。双击边缘或按 Home 恢复该列的自动宽度。点击列名仍使用 Django 原生排序。

Django 内置用户编辑页在左侧显示账户信息、个人信息、权限和重要日期标签，右侧显示当前分组。窄屏时标签移到表单上方。可用方向键切换分组，切换时保留未保存的编辑。

默认的编辑页布局在有两个及以上具名分组时显示锚点导航，包含主表单和 inline 分组。选择锚点会展开目标并聚焦标题。原生可折叠分组在当前标签页的 `sessionStorage` 中按账号、AdminSite 和模型记忆开合，同模型的不同记录共用偏好。提交后有错误的分组优先展开或选中，焦点移到首个错误字段或错误说明。

### 跨页勾选与批量操作

使用 Django 原生批量操作栏和选择计数器时，Nova 会分别显示本页勾选数和跨页手动勾选总数。表头复选框只勾选当前页。翻页、调整每页条数或排序后，可直接在当前页执行此前勾选的记录。点击 Django 的“选择全部 …”链接才进入全部匹配模式，执行范围由提交时的筛选结果决定。在此模式下取消勾选一行，会切回手动模式，仅保留本页仍勾选的行。

当前标签页的 `sessionStorage` 保存一个选择范围，由登录身份、AdminSite、模型、搜索词及筛选参数共同确定。手动模式只保存对象主键，全部匹配模式只保存模式标记。切换范围、点击“清空勾选”或将批量操作交给 Django 时清空选择。需要确认的操作继续使用宿主确认页。超出宿主 POST 字段数限制时，页面提示减少勾选；浏览器存储不可用时使用当页勾选。

列表的“保存”继续提交当前页的 `list_editable` 表单。保存后可以继续执行先前选好的批量操作。批量操作沿用 Django 当前查询集、权限检查和宿主 action，宿主继续负责逐对象授权。

### 当前列表打印

「打印当前页」默认不显示；宿主设置 `NOVA_ADMIN_PRINT = True` 后，Nova 外观下的真实 changelist 才提供该入口。只取当前页已经显示的标题、列名和行，打印说明中标明页码和显示行数；不查询其他页、不打开新窗口、不提交或保存表单。当前可见的 `list_editable` 值会按屏幕状态打印，并注明可能尚未保存。打印使用临时纯文本表格，去掉链接、动作、筛选、分页控件，黑白排版、长文本换行并重复表头；默认 A4 横向，实际设置由浏览器和打印机决定。

宿主可给元素或容器加 `data-nova-no-print`（兼容 `data-nova-print-exclude`）排除其内容；在表头 `th` 上添加会排除整列，在 `tr` 上添加会排除整行。隐藏行列、`hidden`/`aria-hidden`/`inert` 内容、hidden/password/file 控件均不复制到打印表格。先在屏幕模式记录可见节点，避免宿主打印 CSS 把屏幕隐藏的值重新显露。排除标记是呈现选项，宿主仍负责对象和字段权限。

### 编辑器接入边界

主题不捆绑任何编辑器运行时。富文本（CKEditor、TinyMCE、TipTap 等）由宿主自行安装并通过 widget 接入，Nova 只约定加载顺序和暗色令牌映射；纯文本字段可选开启 `NOVA_ADMIN_MARKDOWN`，为标记了 `data-nova-markdown` 的 textarea 注入零依赖的本地 Markdown 工具栏，无 JavaScript 时完整退化为普通 textarea。设置不是布尔值会触发 `nova_admin.W004` 系统检查。接入细节、安全边界与样式映射见 [EDITORS.md](EDITORS.md)。

打印关闭、取消、重复触发或 API 抛错后移除临时表格，不修改原始值、勾选、CSRF、排序或分页。原生外观、全局关闭、popup、匿名及非列表页不增加入口；无 JS、print API 或打印样式不可用时隐藏入口，保留原页面和浏览器原有打印能力。只读导出样本保持入口隐藏、控件禁用，不提供此交互。

### 当前响应消息

Nova 外观把本次响应的 Django messages 按 `message.level` 分组，提供展开/折叠和单条关闭。所有消息初始可见，分组按首次出现的顺序排列，同级消息保持原顺序；debug/info/success/warning/error 有级别文本，自定义级别回退普通消息，`extra_tags` 不参与分组或严重度样式。每个响应只迭代一次原消息存储；普通文本和 Django 标记安全的链接继续使用原生 `capfirst`/自动转义语义。

折叠在原有 DOM 上操作，保留消息内的安全链接；关闭仅移除当前页面的对应消息。清空后不留空消息容器，键盘焦点移到后续控件或主内容；没有新增 live region、自动消失、历史、未读存储或接口，也不操作表单的 errorlist/errornote。无 JS 或消息样式加载失败时所有消息继续显示，控件隐藏；native、主题关闭、匿名、popup 使用 Django 原消息模板。此功能不做跨页归档，不改宿主存储后端。

### 3. 可选外观切换端点

Nova 模式下，页头「外观设置」使用原生 `details/summary` 展开已有明暗、自动、native及配色表单。Enter/Space打开或收起，Tab进入选项，点击「应用」才执行原来的POST；收起不提交，不改变当前外观或业务表单值。一个小型外部脚本仅隔离此外观披露的toggle事件，避免Django的全局filters.js把它写入筛选记忆；真实筛选披露仍由Django管理。不克隆表单或令牌，没有JS或组件CSS时原生披露和原表单仍可操作。native模式继续显示原来的普通表单，以便切回Nova。字段name/id、CSRF、next和AdminSite端点保持不变；没有新增密度、每页条数或跨账号同步设置。

在原有 `admin.site.urls` 之前挂载，不创建第二个站点：

```python
from django.contrib import admin
from django.urls import include, path
from nova_admin.urls import for_admin

urlpatterns = [
    path("admin/_theme/", include(for_admin(admin.site))),
    path("admin/", admin.site.urls),
]
```

原有 `admin.py` 注册、`ModelAdmin`、站点属性保持原样。主题不要求导入 Demo。省略端点时仍能用配置设定外观，模板不会显示无效切换控件。

切换只接受 CSRF 保护的 POST，使用该 **同一个站点** 的 `admin_view` 检查登录和权限；偏好保存在 Django 会话内。`next` 仅允许该站点 URL 前缀下的本地规范路径，拒绝外链、协议相对 URL、反斜线和路径穿越。不能把 `HTTP Referer` 当作可信返回地址。

### 4. 多 AdminSite

如果项目原来就有多个站点，可以分别挂载端点，并显式映射命名空间；不要为了主题另建站点或复制注册表。

```python
urlpatterns = [
    path("operations/_theme/", include(for_admin(operations_site), namespace="operations_theme")),
    path("operations/", operations_site.urls),
    path("audit/_theme/", include(for_admin(audit_site), namespace="audit_theme")),
    path("audit/", audit_site.urls),
]
NOVA_ADMIN_URL_NAMESPACES = {
    "operations": "operations_theme",  # 键为现有 AdminSite.name
    "audit": "audit_theme",
}
```

未配置的站点不会错误链接到另一个站点的切换端点。每个端点使用所属站点的权限与重定向范围。同一 Django 会话内的外观偏好是共享的，并非按站点单独储存。默认映射是 `{"admin": "nova_admin"}`。原生 `enable_nav_sidebar=False` 与 popup 隐藏规则仍被尊重。

### 5. 静态资源与 CSP

```bash
python manage.py collectstatic
```

包中有一份作用域 CSS、仅补搜索提示的小型渐进增强 JS，以及可选导航 JS。Django 自己的表单/自动完成/内联/选择器脚本继续由 Django 加载。自定义 JS 不发请求、不改变权限或表单提交。导航支持分组/应用/模型搜索及按站点、用户隔离的折叠偏好；清空搜索恢复各层原展开状态。搜索提示只读取已有可见帮助文字，不改变字段值。

全部 CSS 选择器以 `body.nova-admin` 为作用域。外观切到 native 时不加载主题 CSS/JS、不注入分组导航。CSP 若使用 Django 6.x nonce 上下文，会为主题 link/script 同样输出经过转义的 nonce；没有 nonce 时不输出该属性。与项目自己的严格 CSP/静态域配置仍需联合验证。

## 原生控件与列表状态

- Nova 表单、列表和外观设置中的普通单选共享 Select2 下拉样式，较长的选项列表支持搜索。原有 `<select>` 负责表单提交和校验，禁用 JavaScript 或使用系统强制颜色时回退到平台下拉。自定义单选组件可在源字段添加 `data-nova-choice-native`，由项目接管交互
- 自动完成继续使用 Django 自带 Select2，覆盖搜索框、选项高亮/已选/不可选/无结果、多选标签、打开/焦点/错误/禁用状态。服务端查询、分页与权限仍完全归 Django 所有；静态导出不执行 Select2
- 数字输入保留原生 number、step/min/max、键盘步进和系统微调按钮，仅规范尺寸、数字对齐与一层外部焦点，不拦截滚轮或键盘，不引入第二组自定义加减按钮
- 布尔只读显示保留 Django 图标及原有 True/False/None 替代文本；装饰不会变成可点击控件。列表状态用带原文的视觉徽章，仍支持原生排序和状态筛选
- 需要开关外观时，业务项目自行给已有 CheckboxInput 增加 class `nova-switch` 和可访问名称；主题不会自动改变全站复选框。选行、全选、内联删除、权限复选框均维持原生外观。强制颜色模式退回平台复选框/下拉
- 商品列表用 Django 原生 `list_editable` 编辑库存和精选推荐。有修改权限的账号可输入非负整数库存、切换推荐状态，再点击「保存」提交当前页。任一行校验失败时，错误显示在对应字段，整组修改均可在页面上继续纠正。只读账号看到库存数值和推荐状态图标。保存时重新检查当前页范围与对象修改权限，成功修改沿用 Django 的管理日志。
- 商品编辑页将「商品名称」作为中文名称。有修改权限的账号可以手工填写英文名称，也可以勾选「保存时将中文名称复制到英文名称」。覆盖已有译文或本次输入的译文时，先核对将要保存的内容，再勾选「确认覆盖英文名称」并保存。只读账号可查看两个名称。迁移 `0011_product_english_name` 为已有商品添加空白英文名称。
- 分类列表的「商品分类树」按当前站点和账号的查看权限展示父子层级。只读账号可用键盘展开或收起分支；父分类不可见时，可见子分类独立展示。点击行尾的「编辑」可修改分类名称和标识，也可以从编辑页进入「调整位置」，更换父分类或调整同级顺序。分类树也支持拖动排序和跨层级移动，整棵子树随分类移动。服务端检查所涉及分类的权限、真实祖先链与页面版本，成功调整写入 Django 管理日志。迁移 `0007_category_tree` 将已有分类保留在顶层并保留原显示顺序。
- 商品列表的「商品状态看板」按草稿、已上架、已归档展示当前站点和账号可见的商品。只读账号可查看商品和上架审批记录。有该商品修改权限的账号可将商品转为草稿或归档，也可在草稿卡片或列表批量操作中提交上架申请。每件商品同时只能有一条待审批申请，审批期间保留草稿状态。
- 商品上架须由能查看该商品并持有 `catalog.approve_product` 的账号在看板通过，也可驳回。审批权限可单独授予已有查看权限的账号。通过后商品上架，驳回后可重新提交；每次申请分别记录提交人、审批人、时间和结果。运行 Demo 的 `python manage.py migrate` 可安装审批表和新权限，已有商品维持原状态。
- 商品列表的「商品上架日历」按当前时区显示审批通过的日期；关闭时区支持时按项目本地时间显示。点击日期可查看当天有权查看的商品和审批通过时间，使用上个月、下个月或本月切换。同一商品在同一天多次通过只计一件，显示最后一次通过时间。后续归档保留上架历史，仅有已上架状态但缺少通过记录的商品不会计入。
- 商品删除经单条或批量确认后移入「商品回收站」。移入回收站的商品会从普通列表、看板、日历和首页指标中隐藏。回收站保留原商品、SKU、分类、标签、规格和审批历史。只读账号可查看所在站点权限范围内的记录，额外授予 `catalog.restore_product` 即可还原。现有 Demo 运行 `python manage.py migrate` 安装回收站和恢复权限。
- 在商品列表选择「提交所选草稿上架审批」后会打开「批量任务进度」。任务固定本次选择，按每批 10 件提交审批，逐件记录结果。成功表示已发起审批，商品仍待审批人处理。进度页显示当前可见商品的总数、已处理数、成功数和失败原因。只能查看本站本人发起的任务，权限收窄或商品进入回收站后会重新计算可见结果。页面打开时自动继续，关闭后可从商品列表重新进入；关闭 JavaScript 时可用「继续处理」。运行 Demo 的 `python manage.py migrate` 安装任务表。
- 后台顶部的「通知中心」显示本站本人的未读数。审批通过或驳回后，申请人在提交站点收到结果。批量任务的所有商品处理完毕后，发起人收到一条完成通知，可进入任务页查看逐件结果。未读数、列表和标记已读均按当前商品权限过滤。应用迁移 `0010_product_notifications` 后开始记录新事件。迁移前尚未办结且缺少来源站点的申请，归到实际办理审批的站点。

Demo 列表额外用同名继承的 result_list 小块显示“点击保存后生效”提示；它只存在于 Demo，并保留 block.super。只读用户没有这个编辑提示。主题运行时包仍没有列表模板覆盖。

这些是 CSS 状态与 TestClient/DOM 回归覆盖，不等于浏览器端自动完成或完整无障碍认证。业务项目的现有 ModelAdmin 不会被主题修改；Demo 的字段和方法仅是接入示例。


## 原生图片列示例

Demo 使用同一个 `ModelAdmin.list_display` 输出三种业务图片：会员头像 44×44 圆形、商品图片 60×60 方形、新闻封面 96×54 横向。名称、排序、搜索、筛选、分页、批量操作与现有商品内联 / `list_editable` 都继续由 Django 负责；没有替换 changelist 模板或在主题中查询业务数据。

- 文件只来自 `demo/catalog/static/catalog/demo-media/` 的三张本地 WebP 合成图集，共约 694 KB；头像均为虚构成年人，商品无品牌，新闻场景为虚构。每张 3 列×2 行，用 CSS 显示独立格子，不使用外链
- 记录只存允许列表 `"0"`–`"5"` 的 key 或空值，不接收 URL、文件路径或上传。模型表单拒绝非法 key；即使数据库被写入非法值也显示占位，不会生成外部图片请求。跨域 `STATIC_URL` 在该安全示例中也会退回占位
- `format_html` 转义姓名、标题、alt 和链接；图片保留 `alt`、`loading="lazy"`、`decoding="async"` 与宽高。容器固定尺寸；缺图显示“暂无”，请求失败保留背景占位 / 原生替代文本，不依赖 `onerror` 或自定义 JS
- 缩略图链接到所属 `AdminSite` 已有的对象 change view，保留原查询条件；读权限用户只能阅读，写入继续受原生权限与 CSRF 保护。没有新的图片预览端点或认证旁路
- 图片列调用现有对象权限 hook；记录级列表可见性仍须由宿主 `ModelAdmin.get_queryset()` 正确限制。测试覆盖无模型权限、隐藏 queryset 记录和对象级拒绝。图集本身是公开静态合成资源，**不是私有媒体授权或上传系统的示例**
- native / 全局关闭 / 移除主题后，仍保留业务图片列和 Demo 自有的裁切尺寸 CSS；Nova 的主题 / 导航 CSS 和 JS 则完整移除。原生 Django 表格、文字和对象链接不变

业务项目可以参考 `demo/catalog/media.py` 与三个 Admin 类接入自己的 `list_display`，保留自己的权限和 queryset。`catalog/demo-media.css` 只控制示例图片几何尺寸，Nova runtime wheel 仅增加相应的可选配色 / 焦点样式，不含 Demo 模型、图片或媒体后端。采用私有上传时应另行实现经过授权的媒体访问，不能照搬公开 static 图集。

真实 Django Demo 的图片入口是对象详情；公开只读导出仅保留已有对应静态样本的链接，其他链接禁用，不提供在线图片预览或真实修改能力。

## 三条恢复路径

1. 当前用户选“Django 原生”：立即卸载 Nova CSS/导航，留下一个普通外观控件以便切回；保留会话偏好
2. `NOVA_ADMIN_ENABLED = False`：全站原生模板内容，不显示主题控件，偏好端点返回 404
3. 完全卸载：从 INSTALLED_APPS、上下文处理器和 urls 中移除 Nova 配置，再卸载包；不需要迁移业务数据或重新注册模型

主题没有数据库表或迁移。剩余的会话键 `nova_admin_mode` 不参与业务逻辑，可随会话自然过期。原生模式仍由 Django 自己的主题切换负责系统深浅色。

## 重复验证与构建

```bash
# 已安装本包的当前环境
python demo/manage.py test tests -v 2
python demo/manage.py check
python demo/manage.py makemigrations --check --dry-run

# 多 Python 精确矩阵：控制脚本需要 Python >=3.11
# 完整参数、解释器映射、独立输出目录见 COMPATIBILITY.md

# 打包
python -m pip install build
python -m build
```

矩阵脚本先核对每个解释器的真实微版本，再在明确指定的全新目录按 Python / Django / core或captcha / source或wheel 隔离执行。默认串行；日志与结果保留每组实际版本、安装来源和退出状态。`PYTHON` 只选择控制脚本的解释器，不再替代全部目标；`NOVA_MATRIX_LOGS` 已由独立运行目录中的分组日志代替。它不会下载运行时、复用未知环境或触碰 Demo 数据库。用法见 [COMPATIBILITY.md](COMPATIBILITY.md)。

套件保留项目中文、模板、auto、密度和分页覆盖；核心默认测试与项目默认浅色隔离。实际发现/执行数量以 [本次发行验证](RELEASE_VALIDATION.md) 为准，不沿用历史套件次数。原有覆盖包括：真实 CRUD POST、FK/M2M 保存、内联新增/删除/校验与事务保持、无效关联、只读字段、自动完成权限与分页、批量发布/删除确认/日志、列表分页、CSRF、匿名/非 staff/只读拒绝、popup、三种恢复方式、两站点命名空间与自定义 has_permission、导航权限、nonce 属性转义、三级分组的过滤/去重/不泄露与布局回归。多项测试内部对 dark/light/native 分别执行。

## 真实模板静态样本（可选产物）

```bash
python -m pip install beautifulsoup4==4.15.0
PYTHONPATH=src:demo:. python scripts/export_admin_samples.py
```

`exported-admin-samples/index.html` 为样本入口，包含 light/dark/auto 三种外观的标准与紧凑版本，加上 native 原生外观，每种各八页，共 56 页（另加入口）。由 Django 6.1.1 的真实 TestClient 响应生成，使用独立内存数据库和纯虚构数据，不连接外部服务，也不读取本地业务数据库。

对外呈现必须标记“真实 Django 模板渲染样本 · 只读”：它不是在线 Django 服务。保留原生表单标签、ID与类名以保持响应式布局；移除所有提交/关联属性、字段name、隐藏字段、脚本、CSRF/会话数据、密码字段和在线端点。全部控件禁用，严格CSP设置 form-action none，禁止任何功能性提交；只允许样本之间的相对链接。JS 依赖的自动完成/M2M 交互不能在静态样本工作。`manifest.json` 记录源版本、哈希和消毒验证结果；必须连同 `static/` 整体复制，不能把模板包作为公开下载附件。

宽屏主体使用可用宽度，不再有1680px外层上限；表单字段保留独立阅读宽度。手机5–7列表格保留44rem，8列及以上54rem且商品名称单元格至少140px，额外宽度只在.results内部滚动。该范围由CSS契约测试约束；浏览器实际尺寸验收另行记录。

主表单中未增强的原生多选fallback使用min(24rem,100%)阅读宽度；只针对主fieldset，排除Select2隐藏源、Django已初始化的.filtered及.selector内控件，不改变Inline或双栏/堆叠多选增强组件。
若有related-widget-wrapper，同样只对直系未增强多选的包装器设置min(24rem,100%)，内层列表按flex分配剩余宽度，关联加号固定34px并同排保留；避免包装器按短选项文字缩合。此范围在初始化为.selector后立即不再匹配。


## 0.2.2 移动导航

可选导航在宽度不超过 767px 时提供「导航菜单」原位展开按钮，复用同一个原生权限过滤后的菜单。按钮与菜单状态同步，Esc 先清空已有筛选，再收起并把焦点送回按钮；窗口旋转或缩放时保留可见焦点。移动展开不修改桌面侧栏偏好，也不创建遮罩、焦点锁或 inert 状态。没有 JavaScript 时移动菜单保持可读；Django 原生模式及自定义导航关闭时不加入该按钮。新增文案使用 Nova Admin gettext context，提供英文和简体中文。

导航交互样例也保留该入口；所有样例链接仍只跳到本页说明，不执行管理操作。版本断言从 0.2.1 明确更新为 0.2.2；历史报告保持原验证日期和结果，新的浏览器验收与矩阵结果另行记录。

## 0.2.1 报告整改

详见 [CHANGELOG.md](CHANGELOG.md)、[REVIEW_RESPONSE.md](REVIEW_RESPONSE.md) 与 [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md)。Nova 自有文案随 Django 激活语言显示；没有修改上游全局译文，中文 Demo 业务字段仍为中文示例。显式加入应用和 context processor 是 opt-in 接入，NOVA_ADMIN_ENABLED 省略时仍默认 True。

导航仅在 Nova 模式接管它自己生成的搜索输入：Django 的匿名模型筛选事件无卸载 API，因此初始化时用等价克隆建立单一事件归属，保留值/标签/ARIA/焦点与选择区；Django 总侧栏开关不变。提前绑定到该 Nova 搜索输入的第三方监听器不属于兼容承诺，请使用项目级验收。偏好不参与权限；渲染菜单仍来自原生 available_apps。

Node 交互回归需要先在研究包根目录运行 npm ci。随后激活 Django 环境，在本目录执行 `node scripts/test-navigation.mjs` 与 `node scripts/test-enhancements.mjs`；前者可通过 PYTHON 指定已安装 Django 的解释器，或传入一个/多个官方 nav_sidebar.js 路径。

## 0.3.0 企业项目预设

完整可复制项目词典、中文全角冒号、默认浅色与企业蓝见 [PROJECT_CUSTOMIZATION.md](PROJECT_CUSTOMIZATION.md)。真实密度变量与自动外观见 [DENSITY_PRESETS.md](DENSITY_PRESETS.md)。这些项目文案/模板不包含在通用主题 wheel 中；研究包提供完整 Demo 与源文件。旧会话保存的选择继续优先，不会被浅色默认强制覆盖。项目中文定制与 Nova 外观恢复互相独立。

### Palette presets

Appearance and color are independently selectable. Keep “Project default” for
unchanged project branding, or choose 医疗青 / 专业靛 / 文教紫 / 零售陶 / 石墨黑 / 午夜蓝 / 松林绿 / 暖琥珀.
Graphite, Midnight, Forest and Amber include distinct dark backgrounds, panels and controls.
Forest pairs green surfaces with mint accents; Amber pairs warm brown surfaces with amber accents.
Use dark or system-following appearance to enable those surfaces. See
[PALETTE_PRESETS.md](PALETTE_PRESETS.md) for session validation, compatibility,
CSS override order, and tests.

中文接入、验证边界和人工验收重点见 [PALETTE_PRESETS_ZH.md](PALETTE_PRESETS_ZH.md)。

## 开源SVG图标

随包提供Lucide、Tabler、Heroicons、Iconoir、Bootstrap Icons各64个常用图标，共320个，涵盖订单支付、库存物流、审批工单、数据报表、运维等11类场景，可用 `nova_icon` 模板标签及现有导航配置按固定名称选择，保持服务器渲染与权限过滤。旧内置名称继续可用；许可文本随包保留，运行时不访问第三方图标服务。预览、版本、完整用法和添加资源步骤见 [ICONS.md](ICONS.md)。
