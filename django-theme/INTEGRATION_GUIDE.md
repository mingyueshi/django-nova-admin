# 宿主项目接入指南

本文件说明如何利用 Django 的公开扩展点继续建设业务后台。除 README 明确列出的主题功能外，以下能力不会因安装 Nova 自动启用，也没有暗含的新 API、权限、上传目录或认证端点。

## 多语言与中文文案

Nova 自有界面使用英文源消息与 `Nova Admin` gettext context，随 Django 当前激活语言显示；包中提供简体中文词典。英文项目不再混入 Nova 硬编码中文。宿主仍负责 `LANGUAGE_CODE`、LocaleMiddleware、语言选择入口及业务模型字段/导航配置的翻译。Demo 的业务字段与合成姓名是中文示例，不宣称整个 Demo 为双语业务系统。

不在主题词典中覆盖 Django 的通用消息。翻译目录优先级是项目/应用级，而非 CSS 外观级：在主题中覆盖“Add”“Log out”或“- Select an option -”会同时影响原生恢复及其他页面。需要统一业务中文措辞时，由宿主有意识地维护自己的 `LOCALE_PATHS`；将它视为产品文案定制，单独测试 native 模式，而不是 Nova 默认行为。参阅 [Django 翻译优先级](https://docs.djangoproject.com/en/6.1/topics/i18n/translation/#how-django-discovers-translations)。

### 可直接复制的项目配置与词典

研究包已提供完整可运行示例：`demo/locale/zh_Hans/LC_MESSAGES/django.po`、编译后的`django.mo`、`demo/catalog/forms.py`、项目模板与企业蓝/紧凑CSS。直接参考 [PROJECT_CUSTOMIZATION.md](PROJECT_CUSTOMIZATION.md)，不需要改 Django 或 Nova 安装目录。

```python
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_CODE = "zh-hans"
NOVA_ADMIN_DEFAULT_MODE = "light"
FORM_RENDERER = "catalog.forms.ProjectAdminFormRenderer"
PROJECT_ADMIN_COMPACT = False
# 合并到已有配置，保留原 context processors：
TEMPLATES[0]["DIRS"] = [BASE_DIR / "templates"]
# 追加 catalog.context_processors.project_admin
```

项目 `.po` 中的可复制片段如下；完整词典还覆盖 Add 的带模型名变体、group/groups、显示数量及菜单占位：

```po
msgid "- Select an option -"
msgstr "请选择"

#, python-format
msgid "Select %s to change"
msgstr "%s列表"

msgid "Add"
msgstr "新增"

msgid "Log out"
msgstr "退出登录"

msgctxt "Nova Admin"
msgid "Site overview"
msgstr "工作台"

msgctxt "Nova Admin"
msgid "Manage models and everyday work. Available content depends on your site permissions."
msgstr "管理内容数据"
```

三个已测 Django 版本的列表标题实际使用 `%s`，不能把 msgstr 单独换成 `%(verbose_name)s`。Inline 等命名消息则原样保留其 `%(verbose_name)s`、`%(name)s` 或 `%(model)s`。本次要求的消息均在 `django` 域；Inline 新增文字也由服务端写入组件数据，不能误放 `djangojs.po` 后以为已覆盖。详细核验表见项目指南。

有 GNU gettext 时在 `demo/` 执行 `PYTHONPATH=../src:. python manage.py compilemessages --locale zh_Hans`；无该工具时，先安装 `demo/requirements-localization.txt`，再执行 `python demo/compile_catalog.py`。交付已包含 `.mo`，普通启动无需先编译。

中文全角冒号由项目 Form renderer 和少量版本对应的 Admin 模板产生，保留真实 label/legend/for/id、readonly 与 Inline 语义；checkbox 动作短语及组内选项不强加冒号，英语保持原样。不是 CSS 伪元素，且不会叠加双冒号。移除项目定制时可同时移除 `LOCALE_PATHS`、renderer、项目模板与样式；只关闭 Nova 时项目文案仍是项目文案。

主题默认启用是指：**你显式安装包、加入 INSTALLED_APPS 和 context processor 后**，省略 `NOVA_ADMIN_ENABLED` 时为 True。没有安装配置时不会自行启用。此版本保留该默认以免升级突然关闭外观；显式 False 仍可完整关闭。

## 列表搜索、数字与币种

`ModelAdmin.search_fields` 决定真实可搜索字段，`search_help_text` 给出可见说明。Nova 仅在没有现有 placeholder 的可编辑搜索框上补提示，优先使用该说明；不会改变 GET、q 参数、标签、帮助文字或提交逻辑。无 JavaScript 时仍显示原生帮助文字。[Django 搜索设置](https://docs.djangoproject.com/en/6.1/ref/contrib/admin/#django.contrib.admin.ModelAdmin.search_help_text)

表格常见 `price`、`stock`、`sku` 字段及显式 `.nova-number` 内容使用等宽数字；价格/库存按末端对齐。它不推断币种，也不改数据库值。若业务确认全部为人民币，可以在自己的 ModelAdmin 添加 `@admin.display(ordering="price", description="价格（CNY）")` 方法，返回 `f"¥{obj.price:,.2f}"`；把它放入 list_display。混合币种应有独立 currency 字段，不能全站盲加 ¥。排序继续指向数值字段，导出使用原始 Decimal，而不是格式化字符串。

## 找回密码与账号安全

找回密码应由现有身份系统决定。Django 提供四个标准密码重置视图，登录页在存在 `admin_password_reset` 命名 URL 时显示入口；邮件后端、发件域名、链接域名、模板与频率限制需一起配置和验收。优先沿用已有 SSO/身份提供方，避免同时出现两套恢复路径。[官方接入说明](https://docs.djangoproject.com/en/6.1/ref/contrib/admin/#adding-a-password-reset-feature)

上线前验证：合法账号、无效账号、禁用账号、无可用密码的 SSO 账号、过期/重复令牌、邮件不可达、HTTPS 链接和防枚举响应。验证码、锁定策略、MFA、“记住我”和会话时长同属身份/风险策略；Nova 不自动添加或更改它们。使用 config.reset_settings 可在本机通过控制台邮件跑通四个重置视图。使用 config.mfa_settings 可单独验证 Axes、TOTP、恢复码与会话期限。[运行密码重置及 MFA 示例](HOST_EXAMPLES.md)

## 只读审计日志

通过 `config.audit_settings` 显式注册原生 `LogEntry` 查看器。持有 `admin.view_logentry` 的审计员可以按用户、动作与时间筛选既有记录。[启动与权限验收](HOST_EXAMPLES.md#审计查看器)

## 图片/文件上传与授权媒体

Demo 的合成 static 图集只用于 list_display 样式，不是私有媒体方案。若接入 ImageField/FileField，应保留 Django ModelForm 与原生 multipart 提交；同时明确文件类型/大小、解码与重编码、随机文件名、病毒扫描、存储额度、审计、删除与备份策略。[上传机制](https://docs.djangoproject.com/en/6.1/topics/http/file-uploads/)

私有文件不能直接用公开 MEDIA_URL 暴露：下载/预览先根据宿主权限、对象归属和 queryset 检查，再由授权响应或短时签名方式交付；列表能看到对象不等于媒体自动安全。不要把不可信 SVG/HTML 作为同源可执行内容提供。对公网用户内容应考虑独立媒体域及合适的 Content-Type/Disposition。[Django 用户上传内容安全说明](https://docs.djangoproject.com/en/6.1/topics/security/#user-uploaded-content)

使用 `config.media_settings` 可从原生 ImageField 上传进入授权预览和下载，验证撤权后旧链接失效。[私有图片示例](HOST_EXAMPLES.md#私有图片)

富文本/Markdown 编辑器属于内容输入功能：采用可信维护的集成，并在服务端按允许列表净化输出；不能只靠编辑器按钮限制 HTML。主题不会把已有普通 TextField 悄悄换成编辑器。

## 导入与导出

导出可使用原生 admin action 接收已筛选/选中的 queryset，但还需遵守宿主对象级/字段级权限，明确允许导出的列，禁止信任客户端提供任意模型/字段名。CSV 用标准 csv writer 转义逗号/引号；电子表格打开场景还要处理不可信单元格的公式注入，并限制数据量。[Admin actions](https://docs.djangoproject.com/en/6.1/ref/contrib/admin/actions/) · [CSV 输出](https://docs.djangoproject.com/en/6.1/howto/outputting-csv/)

导入应分成上传、解析/类型校验、预览差异、确认提交四步；使用已有认证和 CSRF，限制文件/行数、列允许列表、可关联对象范围与重复主键策略。提交需事务或明确的逐行失败策略，并记录操作者与结果；不建议一键覆盖生产表。导入导出库可以作为宿主依赖独立选择，Nova 不捆绑安装。

使用 `config.import_settings` 可按 SKU 预览并更新库存，包含逐行错误报告、显式跳过、事务提交和重复确认处理。[样例 CSV 与操作步骤](HOST_EXAMPLES.md#商品库存-csv-导入)

## 仪表盘、行操作与分页

### 首页 KPI

主题首页提供 `nova_dashboard` 模板块。宿主可以在自己的 `AdminSite.index()` 里通过 `extra_context["nova_kpis"]` 传入一组 `{"label": ..., "value": ...}` 卡片，也可以用 `AdminSite.index_template` 指定继承 `admin/index.html` 的模板，在这个块里调用宿主的数据钩子。默认首页保留应用入口与最近操作。未传入指标时省略区块，传入空列表显示空态；指标值 `0` 显示为零，`None` 显示“暂无数据”。宿主读取失败可向 `nova_admin/kpi_cards.html` 传入 `unavailable=True` 显示加载失败。

卡片可通过 `url` 指向站内列表或查询，通过 `icon` 选用随包图标，例如 `lucide:package`。商品示例首页展示可见商品、已上架、草稿和零库存，每张卡片均可打开对应列表。统计使用当前 AdminSite 注册实例的查询集并检查对象及字段权限。[Demo 首页模板](demo/templates/project_admin/dashboard.html) · [指标实现](demo/catalog/templatetags/project_admin.py)

启用 Nova 导航的站点可以在 `admin/base_site.html` 中覆写 `nova_header_actions`，把需要常驻的入口放在搜索与外观选择器之间。Demo 在这里展示通知中心及未读数，账户菜单沿用 Django 的 `usertools` 和退出表单。

### 首页图表

宿主按当前用户权限聚合数据后，在首页模板中加载每日图表。例如，`activity` 由宿主数据钩子返回，只有有权查看指标时才提供。

```django
{% if activity %}
  {% include "nova_admin/daily_chart.html" with chart_snapshot=activity.snapshot chart_title="每日更新商品数" %}
{% endif %}
```

图表和键盘可展开的数据表共用同一份数据。商品示例按当前站点的商品查询集统计近 7 或 30 天的最近更新日期，使用一次分组查询。点击某天或从每日数据表选择日期即可进入同口径的商品明细。宿主通过 `chart_date` 提供日期链接，并在目标列表重新校验访问权限。[快照契约与日期口径](CHART_SNAPSHOTS.md)

### 列表列偏好

将 mixin 放在已有 ModelAdmin 基类之前，声明允许用户调整的列。例如：

```python
from django.contrib import admin
from nova_admin.columns import ColumnPreferencesMixin

class ProductAdmin(ColumnPreferencesMixin, admin.ModelAdmin):
    list_display = ("name", "sku", "stock", "featured")
    list_editable = ("featured",)
    nova_preference_columns = ("sku", "stock")
```

“列表列设置”提供显隐、上下移动和恢复默认。偏好保存在当前 Django session，按用户、完整 AdminSite 命名空间和模型隔离。每次打开列表和保存时，都与该请求的实际 `list_display` 取交集。候选列使用稳定的字符串标识；第一列、详情链接、操作选择框和当前账号可编辑的列保留在原位。Demo 的库存列在编辑时固定，只读账号仍可调整它的显示位置。宿主应在 `get_list_display(request)` 等服务端钩子中过滤受限字段，列显隐只是用户的显示选择。退出登录或 session 到期后恢复默认，不跨设备同步。

列偏好使用独立的 CSRF POST，只提交布局，保留待保存的行内值。排序继续使用 Django 原生链接。原生外观、弹窗及无 JavaScript 环境使用标准列表。

行操作可用 `@admin.display` 与 `format_html` 生成所属 AdminSite 的原生 change/delete 链接，并逐对象调用权限 hook。删除继续使用原生确认与 CSRF POST，不能以 GET 完成操作。跳页/每页条数由 ModelAdmin/paginator 的业务容量与查询成本决定；设置有限允许值，不能信任无限 page_size。`date_hierarchy` 可按模型已有日期字段启用；新闻发布校验、缺货警示由业务规则决定，不是主题自动推断。

## 生产检查清单

在自己的生产 settings 中，逐项核对后运行 `python manage.py check --deploy --settings=你的生产配置`，不要复制 Demo settings：[官方部署清单](https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/)

- DEBUG=False；正确且明确的 ALLOWED_HOSTS、CSRF_TRUSTED_ORIGINS
- 由现有秘密管理流程提供独立 SECRET_KEY；不使用 Demo 占位值
- HTTPS、安全 Session/CSRF Cookie；HSTS 根据实际域名/子域覆盖逐步配置
- 只有在可信代理明确移除外来同名请求头时，才配置代理 HTTPS 头
- 数据库/媒体/备份最小权限、限流、错误监测、审计与恢复演练
- collectstatic、缓存更新与 CSP nonce 配合；不得为主题草率放开脚本策略
- 管理员及各类受限账号分别验证列表、对象、动作、媒体和导出权限

## 浏览器与视觉定制

主题使用 CSS variables、`:is()`、`:has()`、逻辑属性和原生 details。完整增强布局要求支持这些特性的现代浏览器；`:has()` 跨浏览器基线为 2023 年 12 月。旧浏览器可能仍可使用原生表单，但本主题不承诺其完整响应式布局。应以项目目标浏览器实测，而不是把服务端版本矩阵当浏览器认证。[MDN :has()](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Selectors/:has)

品牌颜色可以在主题 CSS 后加载自己的文件，覆盖 `body.nova-admin.nova-mode-light` / `.nova-mode-dark` 下的 `--button-bg`、`--button-fg`、`--default-button-bg`、`--link-fg`。保留 hover/focus/disabled/error 对应状态，并检查文字对比度。Nova 没有强制改成蓝色，也没有压缩掉可读源码；压缩/缓存属于宿主 collectstatic 工具链。

多 AdminSite 时，每个 `include(for_admin(site), namespace="唯一名称")` 使用不同命名空间，并与 `NOVA_ADMIN_URL_NAMESPACES` 映射一致；运行系统检查。默认 app namespace 相同本身并非错误，真正需要唯一的是各实例 namespace，不能依赖默认名重复挂载。

### 企业颜色和紧凑布局现成文件

`demo/catalog/static/catalog/enterprise.css` 提供浅色蓝 `#1d4ed8`、深色蓝 `#93c5fd` 及 hover/选中/按钮文字变量。通过 `admin/base_site.html` 在 Nova CSS 后加载；已有会话的明确外观选择优先于项目默认浅色。auto 使用系统明暗偏好，不重置已保存的 light/dark/native。

`enterprise-compact.css` 是实际原生布局覆盖，包含 `--nova-cell-padding`、`--nova-form-row-padding`、`--nova-control-padding-block`、`--nova-control-padding-inline`、`--nova-control-min-height`、`--nova-action-padding` 和 `--nova-section-padding`。核心还暴露行高/最小行高；完整变量默认值和触控保底见 [DENSITY_PRESETS.md](DENSITY_PRESETS.md)。Demo 以 `PROJECT_ADMIN_COMPACT=True` 加载预设，原生恢复模式不加载项目配色/密度样式。


## 可选登录验证码（0.4.0）

登录页默认采用桌面双栏、手机单栏的工作页布局。项目可用 `NOVA_ADMIN_BRANDING["login_background"]` 配图，也可覆盖 `nova_admin/login_brand.html` 定制装饰区域。[工作页登录](WORKSPACES.md#工作页登录)说明布局和旧版切换设置。服务端验证码须显式接入，配置步骤见 [CAPTCHA_INTEGRATION.md](CAPTCHA_INTEGRATION.md)。已有 MFA/SSO 的项目应在自己的表单中合并验证码字段和校验逻辑。


## 0.5.0 呈现约定

主题首页直接把有上下文的 `Site overview` 翻译作为主标题；项目词典仍可把它译成“工作台”，不再产生额外的小标题。英文 locale 保持英文标题，关闭主题后恢复上游首页标题。组件状态/分类文本与无障碍说明不是装饰标签。

当前演示的企业蓝已经由项目 `enterprise.css` 覆盖生效；核心可复用包的默认紫色仍可用于其他品牌。主原型已合并重复的主色定义，不能把源码里存在核心默认紫色误认为线上企业预设失效。字体声明只使用宿主已有字体；新增 Noto Sans SC、Source Han Sans SC、HarmonyOS Sans SC 回退不代表已在所有国产系统验证。


## 可选的真实分页接入

参见 [PAGINATION_INTEGRATION.md](PAGINATION_INTEGRATION.md)。Demo 只在商品、成员、新闻三个 ModelAdmin 显式采用该示例；每页仍默认20条，可选10/20/50/100及跳页。它不改未知项目的默认值，不改变原生权限、动作、CSRF、表单保存或查询集。宿主“显示全部”策略和无效页处理仍遵循Django。


## 0.6.0 可选扩展入口

- [BRANDING.md](BRANDING.md)：七个常用CSS令牌、NOVA_ADMIN_BRANDING安全资源配置，以及完整模板block/include清单
- [NAVIGATION_EXTENSIONS.md](NAVIGATION_EXTENSIONS.md)：收藏、常用模型、受控图标、一次调用的权限内计数；Django W001–W003自检
- [UPSTREAM_DRIFT.md](UPSTREAM_DRIFT.md)：本地差异报告、已审查版本与尚未运行的GitHub主线cron
- [CAPTCHA_INTEGRATION.md](CAPTCHA_INTEGRATION.md)：可选security extra、Axes8.3.1接入与实际边界
- 仓库 `examples/compose/README.md`：隔离的PostgreSQL/验证码/多AdminSite一条命令示例；当前无Docker运行结果

本地品牌/导航配置可直接复制 `demo/config/extensions_settings.py`，或运行 `python demo/manage.py runserver --settings=config.extensions_settings`（先按该settings执行migrate并创建自己的管理员）。该示例只在原有Demo之上启用样式/导航，不启用验证码或Axes；需要登录防护时显式使用相应settings。生产项目应逐项合并到已有设置，不替换未知配置。
