# 关联业务演示与可重复验收

本页覆盖资金后续处理、多角色、原生 Admin 变体及真实浏览器链路。所有例子使用本地合成记录；`nova_admin` wheel 仍只提供主题，业务模型、权限、数据和验收 harness 位于 Demo/sdist。没有增加主题运行依赖，演示测试不等同于宿主生产验收。

## 在独立目录中启动

从 `django-theme` 目录、已安装项目依赖的虚拟环境执行：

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

数据库为新目录中的 `workflow-demo.sqlite3`，不会打开默认 `demo/db.sqlite3`。账号初始无可用密码，分别设置后才能登录。角色配置不覆盖已有密码/权限；种子重跑保留编辑及已发生的业务状态。重新从起点演示应使用新临时目录。需要超级用户时另外交互运行 `createsuperuser`。

## A：原始收款证据、追加确认与销售售后

| 入口 | 合成数据 | 操作与证据 |
| --- | --- | --- |
| `/admin/operations/paymentreceipt/` | `PAY-1004` 原金额0.00、未确认，应收29.00（充值单`RC-1004`） | 审批员打开追加确认，填写渠道、29.00、补充凭据编号、说明并勾选确认；保留原0.00/未确认，新事件和余额流水关联原单 |
| 同上 | `PAY-RC-F1001` 待确认200.00 | 演示金额/渠道不符拒绝，以及正确确认入账 |
| 同上 | `PAY-RC-F1002` | 已从原0.00未确认追加实收500.00；查看原始与补充证据，不重复入账 |
| `/admin/operations/saleorder/` | `SO-F1001` 已付款、发货时真实缺货 | 全额退款确认页可取消；确认后退回余额并关闭缺货异常，不改库存和持有量 |
| 同上 | `SO-F1002` 已发货两件 | 全额退货退款同时收回会员两件持有量、归还两件商品库存、退回原扣款金额 |
| 同上 | `SO-F1003`、`SO-F1004` | 分别为已完成未发货退款29.00、退货退款58.00示例 |
| `/admin/operations/paymentreceiptevent/` | 回执追加确认历史 | 只读补充凭据、原核对结果/时间/经办人、本次金额和结果 |
| `/admin/operations/salerefund/` | 销售退款与退货历史 | 只读原订单、金额、数量、余额流水及库存/持有量前后值 |
| `/admin/operations/businessreport/` | 日/月经营报表 | 审批员重算，查看付款、退款、净收、退货入库及对应原单下钻 |

专属资金演示店为合成域名 `finance.example.test`，分组“资金流程演示组”。初始化该组实付174.00、退款87.00、净收87.00。后续办理操作会改变相应指标，需重算报表查看。

- 追加确认必须匹配原回执/充值单渠道和精确应收金额，原始金额、确认标记、渠道及凭据编号等证据不覆盖；原核对状态由新事件快照保留。原充值单已入账时，另一回执追加确认只记录重复结果，不增加余额或佣金。
- 确认页按操作人、对象与当前状态签名，须显式勾选。过期或状态变化的预览拒绝写入；终态重开旧操作入口隐藏提交按钮。
- 售后仅支持整单全额。未付款/已取消/已退款不得退款；待发货预览不能在并发发货后变成退货。必须有一致的原扣款/发货证据。
- 余额上限、退货库存上限、持有量不足或商品已回收等冲突会回滚状态、余额、revision、库存、持有量和全部新流水。重复请求不重复退款；唯一约束及事务保证单次记账。
- 财务历史通过 Admin 只读，普通角色无直接余额/流水编辑权限。佣金来源为 `Commission.order → TopUp`，销售退款不改充值佣金及其可用/冻结/已打款记录。本轮提供收款追加确认与销售退款，没有引入不完整的充值冲正链。
- 报表按付款/退款各自发生时间统计，净收=当期销售付款−当期退款，可以为负。退款归属原销售单冻结的 `site_group`，不跟随站点后续换组。迁移保留旧报表并初始化净收为原实付金额，不改原始凭证或存量余额。

## B：同一业务链的三角色

reader 查看同一批商品、会员、回执、订单和报表；operator 录入业务、提交商品上架、付款/发货和提交提现；approver 审批商品、核对收款、追加确认、退款、审核提现和重算报表。导航、按钮和实际 POST 都由 Django 原生权限控制。完整矩阵、重复配置的冲突处理与体验步骤见 [DEMO_ROLES.md](DEMO_ROLES.md)。

## C：原生 Admin 变体

`/admin/catalog/productcollection/` 提供关联现有商品/会员的商品专题，种子为910001、910002。阶段使用 StackedInline，协作备注使用 GenericTabularInline，商品 M2M 使用 filter_vertical，列表有 date_hierarchy，详情有原生 save_as。另存为复制父对象、当前提交的子行与M2M，原记录保持。

通用关系按父类型和主键共同隔离；动态新增行可触发日期范围/必填错误，修正后保存。普通FK、Select2和raw-ID popup都使用真实Django新建/关闭/回填。raw-ID新建商品后，原页面候选尚未刷新，首次保存按正常成员约束提示错误并保留输入；在刷新后的候选补选再保存，最终核对数据库主推和M2M关系。详细合同见 [DEMO_NATIVE_VARIANTS.md](DEMO_NATIVE_VARIANTS.md)。

## D：真实浏览器验收

harness只绑定127.0.0.1，启动时创建纯内存SQLite、合成数据和无可用密码账号。manifest中的fixture session仅供本次隔离进程验证真实HTTP权限；这不是密码登录测试。退出服务后数据消失，不可作为站点部署。

在仓库根运行服务，另开终端执行脚本：

```sh
PYTHONPATH="$PWD/output/visual/python:$PWD/django-theme/src:$PWD/django-theme/demo" \
  django-theme/.venv/bin/python django-theme/scripts/demo_workflow_server.py \
  --with-roles --manifest "$PWD/output/playwright/workflows/manifest.json"

node django-theme/scripts/test-demo-browser.mjs output/playwright/workflows/manifest.json chromium,firefox,webkit
node django-theme/scripts/test-finance-browser.mjs output/playwright/workflows/manifest.json chromium,firefox,webkit
```

使用`ci/visual/package.json`固定的Playwright开发依赖。Chromium使用对应headless shell，Firefox/WebKit使用真实引擎。macOS Firefox子进程使用新临时`CFFIXED_USER_HOME`，不读用户app data、不改HOME；若系统拒绝清理临时目录，报告记录保留路径。每次重跑已修改数据的流程前重启harness，各引擎拥有独立记录。

浏览器脚本记录请求负载、状态和截图，覆盖：

- 跨页手动选择两个对象，本页改库存不保存；原生警告取消不发POST且保留编辑。接受警告后确认页携带准确ID和`select_across=0`；取消不写，执行只处理两个对象，24条原记录库存均不误保存。
- 原生全匹配选择发`select_across=1`，可取消确认。
- 三种popup新建、关闭、回填和保存；raw-ID经过业务校验恢复后直接核对数据库关联。
- Stacked/Generic动态新增与删除，新增行服务器错误的Tab显示/焦点，纠错后子行持久化；键盘导航、日期层级、390宽页面无整页溢出。
- 同一资金链的三角色入口/POST拒绝、追加确认、退款取消/执行、退货、重复/过期请求及原始证据/余额库存佣金结果。

## 规模数据与查询预算

在隔离settings中可选运行`.venv/bin/python demo/manage.py seed_scale_demo --products=1000 --categories=120`。命令仅增加合成前缀记录，保留既有编辑和已回收商品，不创建账号；上限10,000商品/1,000分类。

`tests.test_demo_query_budget`在1,000商品、120→300分类下计入认证、导航和模板渲染：

| 请求 | 整次请求预算 | 增长检查 |
| --- | ---: | --- |
| 商品列表，每页10/100条 | ≤20 SQL | 行数增大最多增加1 SQL |
| 分类树，revision初始化后 | ≤12 SQL | 120→300节点最多增加1 SQL |
| 关联分类autocomplete | ≤8 SQL | 每页最多20候选，搜索及more正确 |

这是合成规模查询数量预算，不是生产延迟SLA。分类树仍呈现全部可见节点，没有宣称10,000+分类的虚拟滚动或生产吞吐通过。

## 服务端及分发复验

在`django-theme`目录运行，必须核对实际发现数量：

```sh
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" .venv/bin/python demo/manage.py test \
  tests.test_member_balance_precision tests.test_financial_followups tests.test_demo_roles \
  tests.test_native_collections tests.test_demo_query_budget --noinput --verbosity=1
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" .venv/bin/python demo/manage.py test tests --noinput --verbosity=1
```

仓库根运行：

```sh
django-theme/.venv/bin/python -m unittest scripts.tests.test_ci_support -v
node django-theme/scripts/test-enhancements.mjs
node django-theme/scripts/test-command-palette.mjs
PATH="$PWD/django-theme/.venv/bin:$PATH" PYTHONPATH="$PWD/output/visual/python" node django-theme/scripts/test-appearance.mjs
git diff --check
```

sdist选择性包含Demo Python/迁移/模板/JS；wheel仍不含Demo。交付须实际构建、比对源码、解压并运行静态查找器，记录SHA256。日志和包路径见本轮交付记录。真实三引擎的覆盖仅限已执行脚本；WebKit不等于Safari产品验收，键盘/语义自动检查不代替VoiceOver/NVDA人工读屏。支持范围继续见 [COMPATIBILITY.md](COMPATIBILITY.md)。
