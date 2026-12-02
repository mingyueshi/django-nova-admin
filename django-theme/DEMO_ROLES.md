# 同一业务链的三个演示角色

本演示使用 Django 原生用户、组和模型权限。三种角色查看同一批商品、会员、回执、销售订单和流水；按钮与写入权限随职责变化，不为角色另造一套无关数据。账号权限只用于本地合成演示，不是宿主业务的生产权限方案。

## 在新隔离目录中启动

在 `django-theme` 目录、已安装项目依赖的虚拟环境中执行：

```sh
export NOVA_DEMO_WORKSPACE="$(mktemp -d /tmp/nova-workflow-demo.XXXXXX)"
export DJANGO_SETTINGS_MODULE=config.workflow_demo_settings
export PYTHONPATH="$PWD/src"
.venv/bin/python demo/manage.py migrate --noinput
.venv/bin/python demo/manage.py seed_demo
.venv/bin/python demo/manage.py configure_demo_roles --prefix=walkthrough
.venv/bin/python demo/manage.py changepassword walkthrough-reader
.venv/bin/python demo/manage.py changepassword walkthrough-operator
.venv/bin/python demo/manage.py changepassword walkthrough-approver
.venv/bin/python demo/manage.py runserver 127.0.0.1:8000
```

每次 `changepassword` 都交互输入一个独立密码。命令没有默认密码、共享密码或密码命令行参数；新账号初始使用不可用密码，在设置密码前不能登录。浏览器打开 `http://127.0.0.1:8000/admin/`，使用不同浏览器配置文件分别登录，或退出后切换账号。数据库和媒体均位于刚创建的 `NOVA_DEMO_WORKSPACE`，不会使用默认 `demo/db.sqlite3`。

同一前缀可以重复执行 `configure_demo_roles`：完全匹配的用户与组保持原样，包括后来人工设置的密码。遇到已有同名账号、额外直接权限、额外组、停用/超级用户状态，或同名组的权限不同，命令会拒绝并回滚整批变更。它不会“修复”已有授权。改用新 `--prefix` 创建另一组三角色，或使用新的隔离目录重演；`seed_demo` 也不会重置已经发生的业务状态。

命令仅支持本地 `DEBUG=True` 的 SQLite 演示。缺少迁移生成的新权限时会拒绝执行，先完成 `migrate`。配置来源是 `demo/catalog/demo_roles.py` 的显式清单；新增模型不会自动获得读取权限。

## 权限矩阵

| 业务能力 | reader 只读 | operator 操作 | approver 审批 |
| --- | --- | --- | --- |
| 商品、会员、收款、订单、库存、流水、佣金、报表 | 查看 | 查看 | 查看 |
| 创建/编辑商品与专题、阶段、协作备注 | 拒绝 | 允许 | 拒绝 |
| 提交商品上架申请 | 拒绝 | 允许 | 拒绝 |
| 通过/驳回商品上架申请 | 拒绝 | 拒绝 | 允许 |
| 创建充值单、登记原始回执 | 拒绝 | 允许 | 拒绝 |
| 核对回执入账、追加渠道确认凭据 | 拒绝 | 拒绝 | 允许 |
| 创建销售单、会员付款、发货、取消未付单 | 拒绝 | 允许 | 拒绝 |
| 确认全额退款或退货退款 | 拒绝 | 拒绝 | 允许 |
| 创建/提交提现申请 | 拒绝 | 允许 | 拒绝 |
| 结算佣金、通过/驳回提现 | 拒绝 | 拒绝 | 允许 |
| 对已审批提现登记打款凭证 | 拒绝 | 允许 | 拒绝 |
| 按最新流水重算现有报表 | 拒绝 | 拒绝 | 允许 |
| 直接修改余额、持有量、历史流水、用户或组 | 拒绝 | 拒绝 | 拒绝 |

账号都不是超级用户，也不拥有用户/组管理权限。所有角色的财务历史均只读。不可见按钮不是权限边界：直接提交对应 URL 也会重新校验权限。Django 原生批量 action 对未授权 action 的处理可能是返回列表且不执行；新增/修改表单和独立确认入口返回 403。

## 实际走一遍关联链

1. 操作员进入 `/admin/catalog/product/`，打开“状态看板”，为一个草稿商品提交上架。审批员在同一看板看到待审批申请，通过后该商品上架；只读账号可查看相同申请历史，无法提交或审批。
2. 操作员在 `/admin/operations/topup/` 新建充值单，选择一个现有会员账户与收款渠道，保存后登记回执。审批员在 `/admin/operations/paymentreceipt/` 核对入账。操作员没有核对 action，只读账号也无法 POST 新建充值单。
3. `RC-1004` 提供“渠道未确认”的原始证据。审批员从其回执详情进入追加确认入口，输入真实演示渠道与应收金额并确认。原回执的初始金额/确认状态保留，新事件及余额流水反映后续入账；重复确认不得再次入账。操作员和只读账号既看不到入口，直接访问/POST 也被拒绝。
4. 操作员在 `/admin/operations/saleorder/` 为同一充值账户和已上架商品创建订单，依次付款、发货。只读账号可在销售单详情查看同一笔扣款和发货证据。审批员没有付款/发货 action。
5. `SO-1004` 是已付款缺货示例，`SO-1003` 是已发货示例。审批员从详情进入退款/退货确认页，核对后办理。只读/操作账号没有退款权限。退款与原销售记录关联，不允许直接编辑退款历史；重新执行同一确认不得重复退款。新资金流程另外提供专属合成案例，可按覆盖文档选择。
6. 审批员在 `/admin/operations/businessreport/` 重算现有报表，三个角色查看同一组退款与净销售指标。佣金按充值来源计算，销售退款不撤销充值佣金。
7. 推广链可用草稿 `WD-1002`：操作员提交并冻结金额，审批员通过或驳回，操作员只为已通过的提现登记打款凭证。三位角色都可在提现、推广账户与代理流水中核对同一笔结果。

原生 Admin 变体入口为 `/admin/catalog/productcollection/`。三角色均可查看商品专题；操作员可编辑 `StackedInline` 执行阶段、通用关联备注和商品竖向双列表，也可“另存为新记录”；其余两角色保持只读。

## 自动化复验

在 `django-theme` 目录执行：

```sh
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" .venv/bin/python demo/manage.py test tests.test_demo_roles --settings=config.settings --noinput --verbosity=1
```

测试使用 Django 创建并销毁的独立测试库；测试中 `force_login` 只用于验证业务权限，不代表已验证真实密码登录。命令回归检查不可用密码、重跑保留密码/权限、同名冲突整批回滚、授权漂移拒绝、缺少迁移拒绝和本地环境边界；业务回归检查导航和 action 菜单、商品审批→充值→销售→发货的关联链、回执确认/退款入口的 403，以及提现提交/审批/打款职责差异。真实浏览器与多引擎证据由完整流程验证报告单独列出。

资金与角色的浏览器脚本位于 `scripts/test-finance-browser.mjs`，使用仓库 `ci/visual` 中固定版本的 Playwright。它通过实际页面填写和提交表单，并对带页面 CSRF 的直接 POST 进行拒绝验证；不使用共享密码，而是读取内存测试服务签发的合成角色会话。因此它验证浏览器业务权限，不替代人工设置密码后的登录验收。

从仓库根目录，在一个终端启动全新的内存测试服务：

```sh
PYTHONPATH="$PWD/output/visual/python:$PWD/django-theme/src:$PWD/django-theme" \
  django-theme/.venv/bin/python django-theme/scripts/demo_workflow_server.py \
  --port 4198 --manifest output/playwright/finance/manifest.json --with-roles
```

另一个终端执行：

```sh
node django-theme/scripts/test-finance-browser.mjs \
  output/playwright/finance/manifest.json chromium,firefox,webkit
```

每次完整重跑都需要重启测试服务，避免把已退款的旧测试状态当作新场景。三个引擎拥有各自的充值回执、会员账户、商品、已付款单、已发货单和充值返佣关系。报告、每个引擎的状态证据和截图写入 `output/playwright/finance/`；manifest 含仅对该内存服务有效的会话凭据，权限为 0600，不应发布。只读状态核验端点仅允许测试管理员读取。

Firefox 使用独立临时 `CFFIXED_USER_HOME`，不会覆盖用户的 HOME。若 macOS 拒绝删除该临时目录中的 Downloads，报告会记录保留路径与 errno，不修改系统目录权限。这里的 WebKit 是 Playwright 浏览器引擎验证，不能表述为真实 Safari、VoiceOver 或 NVDA 验收。
