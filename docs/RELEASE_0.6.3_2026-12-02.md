# Nova Django Admin Theme 0.6.3 本地发布说明

日期：2026-12-02。交互预览保持 1.8.0；主题版本为 0.6.3。本次仅生成本地发行包和 Git 交付，不表示已创建 GitHub Release、上传 PyPI 或部署下游。

## 交付范围

- 修复 SQLite 会员余额的小数残差，覆盖旧算法已经写入的误差值。付款、充值及兑换继续使用数据库原子条件更新、事务、幂等与余额上限。
- sdist 补齐五个 catalog Demo JS，按文件类型选择性打包；wheel 仍不含 Demo。
- 资金演示提供原回执未确认到确认的追加事件，保留原始凭据；全额未发货退款与已发货退货原子处理余额、库存、持有量及只读流水，拒绝重复和状态/额度冲突。退款报表沿用原订单冻结的站点分组。佣金来源为充值，销售退款不撤销充值佣金；本轮未引入充值冲正。
- 三角色共享真实关联链路：只读查看、操作录入/执行、审批确认/退款。配置可重复执行，冲突整批回滚，不覆盖已有用户密码或权限，新用户没有共享默认密码。
- 商品专题接入 StackedInline、GenericInline、filter_vertical、date_hierarchy、save_as，支持关联记录、动态行错误定位、通用关系隔离和原对象不变的另存为。
- 补齐跨页手动选择、list_editable 未保存值、警告与执行/取消确认、最终对象范围，以及 FK/Select2/raw-ID 弹窗新建回填并保存的真实浏览器链。另有可选规模种子及商品列表、分类树、关联候选的查询预算。

响应式侧栏和空结果布局已在 0.6.2 发布，本版继续保留。前序 `732358b` 纳入后续视觉基线更新，并使错误页截图等待加载和聚焦完成后再复位滚动；该提交是采集稳定化，不是新增用户自动滚动行为。历史发布条目保持原有范围。

真实入口与操作步骤见 [关联业务演示](../django-theme/DEMO_WORKFLOWS.md)、[三角色指南](../django-theme/DEMO_ROLES.md)、[原生变体指南](../django-theme/DEMO_NATIVE_VARIANTS.md)。

## 验证依据

以下为本轮业务源码冻结后的结果，最终发行包需另外绑定固定提交和校验摘要：

| 验证范围 | 实际结果 |
| --- | --- |
| 实施自测，Python 3.13.14 / Django 6.1.1、6.1.3 | 每组运行 842 项：839 通过、3 跳过 |
| 总控独立回归，Django 6.1.3 | 运行 842 项：839 通过、3 跳过 |
| Django 5.2.17 本轮五套件 | 68 项通过；不是该版本全量重跑 |
| CI 分发支持 | 70 项通过；JS enhancements、command palette、appearance 专项通过 |
| 总控独立 Chromium / Firefox / WebKit | 原生组件与批量操作 30 步、资金与角色 33 步，共 63 步通过 |
| 隔离数据与分发 | 迁移、重复 seed/角色配置、权限和并发资金验证通过；sdist 解压静态解析和 wheel 不含 Demo 的契约通过 |

浏览器使用合成数据与隔离会话；WebKit 引擎结果不代表真实 Safari 产品验收，键盘/语义自动检查不替代 VoiceOver/NVDA 人工读屏。查询数量预算不是生产延迟或吞吐承诺。支持范围继续见 [COMPATIBILITY.md](../django-theme/COMPATIBILITY.md)。

## 升级与 Demo 边界

宿主安装 0.6.3 wheel 后，按原部署流程执行 `python manage.py collectstatic --noinput` 并更新静态缓存；保留宿主模板、配置、锁定依赖与认证接入。主题自身没有数据库模型迁移，宿主不需要导入 Demo 数据。

仅运行源码 Demo 的环境需要执行其 `python demo/manage.py migrate`，新增两份增量迁移：

- `catalog/0014_native_collection_variants.py`：商品专题、阶段及通用关联备注。
- `operations/0009_payment_confirmations_and_sale_refunds.py`：追加确认、销售退款及报表字段；旧报表净收初始化为原实付，不重写原始凭证或存量余额。

首次体验建议使用指南中的隔离工作目录和合成种子；角色账号分别通过 `changepassword` 设置密码。Demo 是本地开发示例，不作为生产项目配置。

## 发版前修订：导航基线与资金脚本

[原 CI run 46890192324](https://github.com/mingyueshi/django-nova-admin/actions/runs/46890192324) 的 visual 为 35 通过、8 失败。本地先使用 `ci/visual/run.sh` 锁定的 Linux ARM64 Playwright 镜像复现相同结果：新增“商品专题”导航使 default/teal × standard/compact × light/dark 的 8 张 list 基线过期，入口还缺少图标。

Demo 已为该入口配置收录在图标库中的 `lucide:clipboard-list`。只更新 8 张 list 后，串行用例继续执行并暴露同组 8 张 error 的相同侧栏差异；经确认，最终定向更新 16 张 list/error 基线。逐像素比较显示正文区域保持不变，其余 296 张基线文件也未改动。`NOVA_VISUAL_SCOPE=quick ci/visual/run.sh` 最终 **43 项通过**；本次没有执行 full 配色矩阵，不将 312 张文件的哈希核对视为 312 张视觉验收通过。

资金浏览器脚本的 `browserPost` 现在优先采用传入 FormData 快照中的 `csrfmiddlewaretoken`，未提供时才从当前 DOM 读取；两处都没有时明确拒绝发出请求。业务确认签名与 CSRF 校验保持不变。默认详情页可能仍有外观或退出表单的令牌，回归测试专门移除测试 DOM 中的 CSRF 输入来构造缺失条件，不声称所有只读详情天然缺少令牌。

修复后的 Chromium/Firefox/WebKit 各 11 步、共 **33 步自测通过**。每个引擎的确认、退款、退货三次重放都观测到恰好 1 次真实 POST（共 9 次），CSRF 与业务签名均匹配原快照，HTTP 200 响应到达“记录已更新”的业务校验，完整资金状态保持不变；缺少快照和 DOM 两种令牌时观测到 0 次 POST。仅撤回令牌来源修复的反向探针在首次重放失败，证明新回归覆盖原缺陷。

总控另行完成三引擎 33 步资金独立复验，确认上述 9 次真实重放、9 次无令牌零请求及完整状态不变，脚本前后哈希一致；可复核结果见 [资金重放独立证据](RELEASE_0.6.3_FINANCE_REPLAY_EVIDENCE.json)。

总控独立复验同样通过：在只读源码挂载的锁定容器内，quick 43 项全部通过（35 项 interaction、8 项 matrix），其余 296 张基线哈希未变；三浏览器资金流程 33 步、9 次实际重放和 9 次无令牌拒发检查通过。可复核结果见 [独立视觉证据](RELEASE_0.6.3_VISUAL_EVIDENCE.json)和[独立资金重放证据](RELEASE_0.6.3_FINANCE_REPLAY_EVIDENCE.json)。

本修订保持版本 0.6.3，未改业务模型或资金操作。下节已绑定修订后的固定源码提交及重新构建的五件产物；修订包重新通过独立安装、全量测试和分发核验。初次 `cb3a269` 源码及旧包记录保留在 Git 历史中。

## 本地发行绑定

稳定目录为 [releases/django-theme/0.6.3/](../releases/django-theme/0.6.3/)，由总控从固定源码提交构建并验证，精确包含五件产物：

- `nova_django_admin_theme-0.6.3-py3-none-any.whl`
- `nova_django_admin_theme-0.6.3.tar.gz`
- `nova-static.tar.gz`
- `MANIFEST.json`
- `SHA256SUMS`

构建源码提交为 `a3de37edcb635fb8bb760fee4ff92ef75faf9831`，与之后保存产物及验证报告的提交分开。五件产物已从该提交的干净 detached worktree 构建，运行 `scripts/ci_artifacts.py build/verify`，复制至上述稳定目录后再次通过 `verify` 和 `shasum -c SHA256SUMS`。

构建使用 Python 3.13.14，以及 CI 锁定的 build 1.6.1、setuptools 84.0.0、wheel 0.48.0。`SOURCE_DATE_EPOCH=1796218963` 来自该源码提交的提交时间。包内版本元数据和 `nova_admin.__version__` 均为 0.6.3。

| 产物 | SHA-256 |
| --- | --- |
| `nova_django_admin_theme-0.6.3-py3-none-any.whl` | `bed866e06b6d5432fc7ae720fc8d5def260ee902ee3b0ad38a02695324d1347b` |
| `nova_django_admin_theme-0.6.3.tar.gz` | `04c12218659273f7480c096bd1001e6db889645f830cbedce4f585392a1acd8f` |
| `nova-static.tar.gz` | `60c80c5a2e296d8ad1d8b669c60d0b9f040d180745555bec031baa4ffe586e83` |

最终 wheel 已在新的隔离环境离线安装，Python 3.13.14 / Django 6.1.3 下实际运行 842 项测试：839 通过、3 跳过、0 失败、0 错误。测试前后均确认 `nova_admin` 从安装后的 wheel 导入，Demo 和测试仅来自解压后的发行 sdist，未使用工作区 `src`。`pip check`、迁移及漂移检查通过。

独立发布检查共 39 项通过，17 个子进程退出码均为 0；核对了 519 个 sdist 源码文件、783 个静态归档文件和 27 个 Demo 静态资源。从最终 sdist 使用相同工具链重建的 wheel 与发行 wheel 完整字节一致。可复核的结果、环境和摘要见 [独立发行验证 JSON](RELEASE_0.6.3_EVIDENCE.json)。本地构建与校验不表示已创建 GitHub Release、上传 PyPI 或部署下游。
