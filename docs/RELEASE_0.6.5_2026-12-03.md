# Nova Django Admin Theme 0.6.5 本地发行说明

日期：2026-12-03。主题版本为 0.6.5，交互预览保持 1.8.0。本版继承 [0.6.4 的基础控件与表单合同](RELEASE_0.6.4_2026-12-03.md)，包含筛选布局功能提交 `445adfe821abc97e1d568601e56545af3889b74a`。五件本地发行包已从干净源码 `fe75ee0d4546ae547f444ed134b04afd628fb3d6` 构建，并通过内容核验与独立安装验收：**900 项运行、897 通过、3 项预期可选集成跳过，0 失败、0 错误**。这是本地发行，未推送、上传 PyPI、创建公开 Release 或部署。

## 本版能力

- ModelAdmin 的单组、多组筛选统一放在桌面右侧；RTL 沿逻辑末端镜像。保留 Django 5.2/6.0 与 6.1 原生 DOM 位置、筛选和 facets 链接，不再搬入横向筛选带或复制单筛选控件。默认展开并尊重已有折叠偏好；折叠释放主区宽度，手机纵向排列，popup、无 JavaScript、原生外观及关闭主题的回退仍保留。
- 六类自定义列表接入右侧筛选：商品查询、商品核对清单、运营比价、含分类树的商品目录、订单与详情队列、商品联动分析。共七个 GET 表单，其中分析页保留两个独立 GET 表单；原查询参数、排序、分页、跨页选择及 GET/POST 表单归属保持不变。自定义侧栏在 1024px 及以下转为单列，可折叠。
- 比价页金额保持单行，宽表在自身区域横向滚动，手机保留字段标签；ModelAdmin 手机分页与保存区域允许换行，避免挤出视口。

本次没有新增模型迁移或运行时依赖。基础控件 API、业务权限、CSRF、签名、事务、幂等和业务写入仍由原宿主处理；未将编辑、确认或审批表单改成筛选表单。接入约定见 [WORKSPACES.md](../django-theme/WORKSPACES.md)。

## 当前验证依据

实施自测与总控独立验收分列；各套件覆盖可能重叠，不相加为全量测试数。最终全量结果来自新建隔离环境安装的正式 wheel。

| 来源 | 已有结果 |
| --- | --- |
| 实施后端定向回归 | 158 项通过，使用隔离测试数据库 |
| 0.6.5 版本与 i18n 定向回归 | Django 6.1.3 下 22 项通过，使用纯内存数据库；日志为 `output/independent-065/version-tests.log` |
| 首轮失败修正定向回归 | `tests.test_basic_components` 24/24 通过，使用纯内存数据库；日志为 `output/independent-065/basic-components-cache-fix.log` |
| 实施 JavaScript 回归 | 主套件 72 个场景及导入专项均通过 |
| 实施真实浏览器 | Chromium、Firefox、WebKit 每引擎各 27 个布局检查和 5 个流程检查通过 |
| 两版原生 CSS 几何 | 使用实际 Django 5.2.17、6.1.3 原生样式，48 个静态 DOM 几何用例通过；不等同两版全量应用测试 |
| CSS 预算与差异检查 | 通过；预算仅更新本次受影响的五份主题样式记录 |
| 总控独立页面验收 | 1440px、390px 各 13 页通过；保留搜索、排序、facets、GET 参数与折叠恢复行为 |
| 总控独立比价复验 | 1440px、1024px、390px 各检查 9 个金额单元格，均保持单行；旧 SKU 随重新查询移除，站点参数保留 |
| 最终 wheel 独立全量 | Python 3.13.14 / Django 6.1.3，新建 venv 离线安装正式 wheel；900 项中 897 通过、3 预期跳过，0 失败或错误；运行路径排除仓库源码与 sdist/src |

实施依据为 `output/filter-sidebar/implementation.json`，独立依据为 `output/playwright/right-filters/independent-summary.json`；[公开 UI 证据摘要](RELEASE_0.6.5_UI_EVIDENCE.json)保留可随仓库查看的结果与原证据摘要。独立布局检查期间 349 个运行输入的指纹保持不变；之后变更的三份比价相关文件另行复验。独立页面验收未提交业务写入表单，不能扩展为新增业务写入流程已验收。

## Quick 视觉结果与限制

锁定 Linux ARM64 Playwright 镜像、2 CPU / 2 GiB、1 worker 下，最终 quick **43/43 通过**：35 个交互用例及 8 个 matrix profile（24 张截图），无跳过、非预期失败或 flaky，耗时约 57.443 秒。报告为 `output/filter-sidebar/visual-final/report.json`；镜像摘要为 `sha256:47b510dd9230bf0b9bfc9b20102241e577ea7a99334ab4c3ca19f19770e9b8ea`。

本轮经批准仅更新 default/teal、标准/紧凑、明/暗组合的 8 张列表截图，其他 304 张基线逐字节不变。分析页交互断言按单列筛选改验控件高度、对齐、不重叠与日历边界，仍验证日期提交和手机焦点恢复。感知阈值 0.02、差异像素容许数 0 和只读比较模式保持不变。

历史结果保留：首次更新后 quick 为 **41/43**，两项失败为 default-compact-light 与 default-compact-dark 列表的局部中文表头像素差异；随后 compact repeat 的明色两次通过、暗色两次失败。暗色实际图在三次捕获中保持一致，经批准用于相应列表基线，之后完整 quick 43/43。记录分别为 `output/filter-sidebar/visual-after/report.json` 和 `output/filter-sidebar/visual-compact-repeat/report.json`。这些差异的根因尚未证实，不能归因为字体缓存或资源压力，也不能据最终一次通过宣称所有渲染条件均稳定。

本轮没有运行 full 312 张配色矩阵或远程 CI；Playwright WebKit 不等同实际 Safari 或读屏软件实测。0.6.4 的全量与安装验收结果保留在其历史报告中，不作为 0.6.5 已完成的新全量结果。

## 首轮安装验收与修正

首个候选由干净源码 `92d06434c6126ec90968922f2bc99e2d6a390120` 构建。独立安装后的 900 项测试结果为 **896 通过、3 预期可选集成跳过、1 失败**，耗时 94.198 秒。失败来自 `test_assets_are_opt_in_css_only_and_preserve_nonce` 仍期待 `workspace.css?v=3`，而已验收模板使用 `?v=4`；现仅同步该断言，保留 CSS 选择性加载和 nonce 校验。定向搜索未发现同类旧缓存版本断言，不更改运行时或视觉实现。

首轮包内容、来源、迁移和 collectstatic 检查已通过，其中 54 个主题静态文件与 wheel 逐字节一致；这些结果不能替代完整测试通过。首个候选保留在 `output/independent-065/candidate-92d06434c612/`，失败记录保留在 `output/independent-065/package/runs/final-92d06434c612/`；[首轮失败公开摘要](RELEASE_0.6.5_FIRST_CANDIDATE_EVIDENCE.json)随仓库归档。修正后基础控件 24/24 定向通过，已从新提交重建，新包独立全量验收结果为 897 通过、3 预期跳过。

## 升级与本地交付边界

从 0.6.4 升级无需新增迁移。安装新 wheel 后，宿主按现有流程执行 `python manage.py collectstatic --noinput`，更新静态缓存。wheel 仍只包含主题运行资源，Demo、测试及演示文档按既有 sdist 合同分发；本版没有把 Demo 装入 wheel。

历史 `releases/django-theme/0.6.4/` 五件发行产物保持原样。本次授权仅限本地发行，不包含 push、tag、PyPI、GitHub Release 或下游部署。

## 本地构建绑定

| 项目 | 当前状态 |
| --- | --- |
| 已验证功能基础 | `445adfe821abc97e1d568601e56545af3889b74a` |
| 发行源码与干净构建来源 | `fe75ee0d4546ae547f444ed134b04afd628fb3d6`，独立 detached worktree；与后续产物及记录提交分开 |
| 构建环境 | Python 3.13.14；CI 锁定 build 1.6.1 / setuptools 84.0.0 / wheel 0.48.0；`SOURCE_DATE_EPOCH=1796247329` 来自源码提交 |
| sdist、wheel、静态归档构建与内容核验 | 原 `scripts/ci_artifacts.py build/verify`，sdist → wheel，源码外输出；候选与正式目录核验、`shasum -a 256 -c SHA256SUMS` 均通过 |
| 最终 wheel 独立安装、来源隔离及新全量验收 | 通过；900 项运行，897 通过、3 预期可选跳过；仓库源码与 sdist/src 不在测试导入路径 |
| 五件产物路径与内容清单 | `releases/django-theme/0.6.5/`；135 个主题运行文件、534 个 sdist 源文件、783 个静态归档文件 |

五件文件的大小、SHA-256、构建日志摘要与首轮历史见[公开构建证据](RELEASE_0.6.5_BUILD_EVIDENCE.json)，完整绑定见[最终发行证据](RELEASE_0.6.5_EVIDENCE.json)，安装验收见[公开验包摘要](RELEASE_0.6.5_PACKAGE_EVIDENCE.json)。wheel SHA-256 为 `87dd9433ab1cd34c16a3a125ad419cfad80e2a59e266d67bc46311582b83028e`，sdist 为 `d668aad866e259b0573789085142ac43352ebf5898f8803d59d46878124fd298`。

最终验包的 41 项检查与 5 个子进程全部通过；135 个运行文件、7 个运行模板、7 个 Demo 模板来源正确，实际 collectstatic 收集的 54 个主题静态文件均与 wheel 一致。纯内存迁移、迁移漂移、测试 ID 清单以及测试后来源和输入指纹核验通过。完整套件计时为 96.082 秒，包含启动等开销的测试子进程墙钟为 98.632 秒。

实际构建使用 `output/independent-064/build-tools/bin/python` 执行固定 worktree 内的 `scripts/ci_artifacts.py build --source <干净源码目录> --directory <源码外新目录> --commit fe75ee0d4546ae547f444ed134b04afd628fb3d6`，再对候选及正式目录分别执行同脚本的 `verify`。完整命令环境和日志摘要随公开构建证据保留；原始本地记录在 `output/independent-065/`，最终安装记录在 `output/independent-065/package/runs/final-fe75ee0d4546/`。
