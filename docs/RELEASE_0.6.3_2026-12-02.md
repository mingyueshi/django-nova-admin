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

## 本地发行绑定

稳定目录为 [releases/django-theme/0.6.3/](../releases/django-theme/0.6.3/)，由总控从固定源码提交构建并验证，精确包含五件产物：

- `nova_django_admin_theme-0.6.3-py3-none-any.whl`
- `nova_django_admin_theme-0.6.3.tar.gz`
- `nova-static.tar.gz`
- `MANIFEST.json`
- `SHA256SUMS`

构建源码提交为 `cb3a2696424409b9f02299f7d074ca08b26811c3`，与之后保存产物及验证报告的提交分开。五件产物已从该提交的干净 detached worktree 构建，运行 `scripts/ci_artifacts.py build/verify`，复制至上述稳定目录后再次通过 `verify` 和 `shasum -c SHA256SUMS`。

构建使用 Python 3.13.14，以及 CI 锁定的 build 1.6.1、setuptools 84.0.0、wheel 0.48.0。`SOURCE_DATE_EPOCH=1796216820` 来自该源码提交的提交时间。包内版本元数据和 `nova_admin.__version__` 均为 0.6.3。

| 产物 | SHA-256 |
| --- | --- |
| `nova_django_admin_theme-0.6.3-py3-none-any.whl` | `4cd27391bf4806d7f89a12678fa7ad57fdfb366422bcee0778a7bddb40fe3311` |
| `nova_django_admin_theme-0.6.3.tar.gz` | `2d8ec7058ad7cb0952027a2af832b285521cccd3562c78d0d3b7a3371cb71679` |
| `nova-static.tar.gz` | `db478bbffa37a4681fe1d551b172995a75f224b1c1f9a4fddc9a1c6f4b4fc385` |

最终 wheel 已在新的隔离环境离线安装，Python 3.13.14 / Django 6.1.3 下实际运行 842 项测试：839 通过、3 跳过、0 失败、0 错误。测试前后均确认 `nova_admin` 从安装后的 wheel 导入，Demo 和测试仅来自解压后的发行 sdist，未使用工作区 `src`。`pip check`、迁移及漂移检查通过。

独立发布检查共 39 项通过，17 个子进程退出码均为 0；核对了 519 个 sdist 源码文件、783 个静态归档文件和 27 个 Demo 静态资源。从最终 sdist 使用相同工具链重建的 wheel 与发行 wheel 完整字节一致。可复核的结果、环境和摘要见 [独立发行验证 JSON](RELEASE_0.6.3_EVIDENCE.json)。本地构建与校验不表示已创建 GitHub Release、上传 PyPI 或部署下游。
