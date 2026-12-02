# Nova 简洁后台：双站覆盖核对

## 2026-12-02 本地关联演示补充

Nova Demo已补齐收款追加确认、全额退款/退货与报表、可重复三角色、商品专题的五种原生Admin变体，以及真实浏览器批量/popup验收脚本和查询预算。入口、隔离启动、数据口径与命令见 [DEMO_WORKFLOWS.md](../django-theme/DEMO_WORKFLOWS.md)。这是Nova合成演示覆盖补充，以下两站固定快照核对及宿主待验收边界保持。

| 本轮范围 | 实际入口/证据合同 |
| --- | --- |
| A资金后续 | 追加事件保留原0.00未确认凭据；缺货退款/退货原子入账；冻结分组的退款净收报表；保留充值佣金来源 |
| B多角色 | configure_demo_roles和独立密码；同一商品/充值/销售/报表链的导航按钮与POST拒绝 |
| C原生变体 | 商品专题StackedInline、GenericInline、filter_vertical、date_hierarchy、save_as，关联已有商品会员 |
| D可重复验收 | actions.js真实负载、未保存警告取消、执行/取消及最终ID；三类popup保存；动态行错误定位；三引擎脚本和查询预算 |

实际通过范围以交付日志为准，不从脚本存在推断通过；WebKit不等同Safari产品认证，没有VoiceOver/NVDA人工验收结论。未升级、部署或改写下游站点。

结论：**通用后台骨架已进入安装包；两站业务页不算全部覆盖。** “能套用通用布局”“读过宿主源码”和“用新包实际跑过业务流程”是三件事。此次仅在云端 Nova 隔离演示使用合成数据；未改两站代码、依赖、配置或生产。两站当前仍从自己的锁定路径加载已 vendored 的 Nova 构建，升级不能只看 `0.6.1` 版本号。

## 核对范围

- Nova 视觉参考：`f59c8fb` 的简洁商品列表。参考图中的右侧筛选未采用，保留新版左侧导航。标题没有深蓝横幅，三个顶栏按钮等高；主要操作用主色，表格不被筛选压缩。
- Hen 官方主分支快照：`6180e034745b1cae23d069bc4b5909c9112c9cbe`（Django 5.2 系列）。
- CSGO114 官方主分支快照：`bdef6f9a3c436918917e845066fe4276ed720fc0`（Django 6.1 系列）。
- 两站核对的是上述固定快照的后台注册、模板继承、主题覆盖和测试入口，不是线上采样；没有把文件数、单个管理员登录或样例通过折算为全站验收比例。

## 场景矩阵

| 场景 | Nova 安装包 | Hen 接入判断 | CSGO114 接入判断 |
| --- | --- | --- | --- |
| 首页、指标、最近操作 | 原生 AdminSite 首页、实际指标插槽、按权限的模块、桌面侧栏 | 宿主首页替换内容，有经营指标、日期口径与下钻；保留实际指标、角色与统计查询 | 宿主首页替换内容，有独立指标与应用列表；开通 Nova 首页选项不会自动迁移 |
| 菜单、图标、收起、键盘 | 同一权限菜单、图标配置、短动效、减少动态、跨页折叠状态；旧空折叠按钮可补图标 | 自定义导航模板和价格管理快捷入口必须保留。旧折叠按钮可用渐进增强；主页图标与业务图标仍需宿主模板/配置 | 现有分组、暗色/石墨配色、权限与 URL 均保留；更换后复验跨层导航和图标配置 |
| 原生列表、主按钮、长名称、ID、分页与筛选 | 安装包可选统一标题、计数、按钮和全宽列表；有/无搜索框都支持上方筛选；保留原生 GET/POST、排序、列配置 | 饰品、价格、用户、内容列表可先选一页接入；树切换、配置专页、内容审批覆写逐页核对，不全局盲开 | 原生列表可试接入。现有要求每个注册列表仅一个可排序 ID，保留原主链接，测数字/UUID/文本 PK |
| 表单、分组 Tab、长表单、关联选择、内联 | 原生 Django 字段、错误、选框、内联表格、分段导航；自定义工作页支持表单、回执 | Article 附件、ItemInfo 价格、AuthUser、Case/Roll；已有分组 CSS/JS，不叠第二套控制 | Rule、PlatformFee 有宿主分组；CaseItem 有自定义 autocomplete；账号注销有只读历史内联和审核权限 |
| 树、树/表切换、只读与弹窗 | 目录树样式与原生 details；保留移动操作和权限，不承诺把任意树换皮 | ItemCategory 与 NavigationItem 各自有搜索、切换与授权；分别测祖先筛选、相关对象弹窗、权限、循环标识 | 分类/导航管理走现有宿主入口。NavItem 重点是多条件列表、行内编辑和保存；不强行替换为样例树 |
| 批量、选择、确认、冲突、收据 | 可复用选择条、差异、确认、状态、进度及逐项结果；保留宿主参数、确认与授权 | 内容逐行审批用独立 POST 表单和版本字段，不能连带保存未提交的行内编辑；批量分类、市场确认和价格回执逐一核对 | 内容批量有签名/版本和 HTTP 409 分支，广告批量有签名选择令牌；计划任务另有逐行/批量确认。不可用 Demo 操作替代 |
| 自定义工具页、筛选、预览、历史 | 工作页组件可选择顶部原生折叠筛选、错误提示、结果、进度、差异、历史；没有 JS 依赖 | SiteConfig 的自有筛选/编辑、参考价计划/账号/回执、CS2DT 三步流程、提现、OpenAPI 一次性密钥页面仍需单独适配 | Data API 管理列表、ConsumerFilter、请求流水、密钥管理和广告工作页有独立安全约束；表单整体移动须确保仍在原表单归属 |
| 登录、验证码、无权限与原生恢复 | 工作页登录布局可选，保留 Django 认证、重定向；关闭主题不等于卸载 | 现有滑块、登录后返回、无权限与只读角色需隔离验证 | 默认暗色/石墨布局、宿主滑块和登录后返回需隔离验证；同一身份分别验证暗色与原生 |

## 两站应优先验证的关键点

### Hen

- `backend/steambase/admin_theme.py` 的宿主模板查找优先。在候选 wheel 上先测反向导航、价格快捷入口与折叠，不用包内 Demo 的图标推断现网。
- `backend/templates/admin/article/content/change_list.html` 保留独立 `#article-approve-form`、`expected_version` 和 CSRF；确认审批动作不会连带提交库存或其他未保存字段。
- SiteConfig 自定义 `#siteconfig-filters` / `#siteconfig-workspace` 不进原生侧栏重排逻辑；测未保存状态、错误、无权限。
- 先用宿主 `scripts/admin/nova_validation_controller.py` 及 `nova_browser_verify.mjs` 的隔离配置（合成 MySQL/Redis），复用 `test_nova_latest_compat.py`、`test_admin_presentation.py`、`test_item_category_admin_tree.py`、`test_navigation_admin_tree.py`、`test_siteconfig_groups.py`、`test_reference_prices_layout.py`、内容审批及长表单测试。先读宿主启动说明，不用生产 .env。
- 真正升级时同改 wheel 路径、requirements、Dockerfile、构建上下文白名单、SOURCE 和 SHA256SUMS；本次不动。

### CSGO114

- `backend/tests/test_admin_list_ids.py` 是原生列表防回归入口；包括重定向型文章入口、单例 SiteConfig、白名单与原主要链接，不加第二份 ID。
- `backend/templates/admin/data_api/managed_list.html` 直接覆盖标题，接入时用 `nova_list_title` 或保留父块。其 ConsumerFilter 独立 GET 表单不能进原生查询或批量 POST；还要验证分页和重复参数约束。流水最多 500 条，不把可见数量标成总数、不新增排序和统计开销。
- 核对原生列表与 `admin_form_tabs.js` 自定义 Tab 的组合；广告/内容/任务的权限、签名、冲突和回执应跑真实宿主隔离测试，不能把视觉样例当业务通过。
- 真正升级时一起更新 vendor 路径、pyproject 和 uv.lock；不改默认暗色/石墨配置与业务权限。本次不动。

## 验收顺序

1. 本地先看 Nova 自带 Django 样例，其脚本与静态 HTML 演示不是一回事；包级场景从真实 Django 路由进入。
2. 两站分别用新 wheel、真实宿主代码及隔离合成数据走首页 → 列表 → 筛选 → 详情 → 返回；再测只读/普通编辑/管理员、错误、没有结果及批量确认。先选普通列表试接，再逐页处理上表特例，避免在原有自定义页面上叠加两个筛选器或两个 Tab 控制器。
3. 密钥/支付/提现、价格采集和生产业务状态全部不在视觉回归里实际触发。批准宿主接入后再对隔离环境验收；未经确认不发布。

## 本地查看入口

从候选源码的 `django-theme/` 目录，用独立 Python 环境安装候选 wheel，不要在 Hen 或 CSGO114 的虚拟环境中覆盖现有包。使用同一终端执行：

```sh
export DJANGO_SETTINGS_MODULE=config.complete_review_settings
python demo/manage.py migrate
python demo/manage.py seed_demo
python demo/manage.py createsuperuser
python demo/manage.py runserver 127.0.0.1:8127
```

该配置只在本机启动，使用独立合成 SQLite 数据库 `complete-review.sqlite3`，不连线上。没有预设管理员密码。以下路径均以 `http://127.0.0.1:8127` 开头：

| 路径 | 看什么 |
| --- | --- |
| `/admin/` | 权限模块、导航、实际演示数据的指标与最近操作 |
| `/admin/catalog/product/` | 白底标题、等高主次按钮、上方筛选、行内编辑、跨页勾选与确认 |
| `/admin/catalog/category/` 和 `/admin/catalog/category/tree/` | 复用安装包的普通列表、树/表切换、分支展开 |
| `/admin/catalog/product/workspace/` | 自定义 GET 顶部筛选、清除条件、结果和收据 |
| `/admin/catalog/product/workspace/forms/` | 分组表单、日期异常、跨步骤预览 |
| `/admin/catalog/product/workspace/forms/budget/` | FormSet、费用行、校验、合计 |
| `/admin/catalog/product/workspace/checklist/` | 勾选、差异确认和回执 |
| `/admin/catalog/product/stock-import/` | 仅演示库里的 CSV 校验、有效行预览和回执 |
| `/admin/login/` | 未登录时看工作页登录；已登录先退出 |

## 候选验证记录

- 在独立环境安装同一个 wheel。Django 5.2.19、6.1.1、6.1.3 各运行 713 项：710 通过、3 跳过。样式大小预算通过。
- 在 6.1.3 的 Chromium 中用真实 Django 演示验证：登录后进入首页、商品筛选显示、搜索保留已选条件、批量删除确认后取消、无搜索框的分类列表顶部筛选、商品表单校验错误、分类树、只读查询顶部筛选、分组表单和费用表单入口、批量核对入口、CSV 导入入口。1280/1440 桌面检查横向布局，390/320 窄屏仅保证页面本身不溢出。CSV 入口验证不等于两站实际导入通过。
- 在 Nova 演示的单次响应中复刻宿主旧空折叠按钮，验证它可以获得包内图标和 `aria-controls`。这不是 Hen 自定义导航在其数据库与权限配置下的验收。
- 上述包级证据不包括两站宿主集成后运行。任何支付、提现、API 密钥、行情采集或内容生产操作未触发。
