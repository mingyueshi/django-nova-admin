# Nova Django Admin Theme 0.6.6 本地发行说明

日期：2026-12-03。主题版本为 0.6.6，交互预览保持 1.8.0。本版包含日期侧栏修复 `3762fbacd53ed96c298a0c52a07932fa7efa0b28` 及样式统一修复 `06d6169e56c3920ed2ecc0c5c3944f8e658caad0`。五件本地发行包已从干净源码 `6390ee5da686c694b55b018013db8870e8e087ea` 构建，并通过内容核验与独立安装验收：**912 项运行、909 通过、3 项预期可选集成跳过，0 失败、0 错误**。未推送、上传 PyPI、创建公开 Release 或部署。

## 本版变化

- `ModelAdmin.date_hierarchy` 与普通筛选合并到桌面同一右栏；没有 `list_filter` 时提供同款容器。标题读取实际字段元数据，不硬编码 Demo 字段。
- 日期组复用普通筛选的 `details/summary`、`ul/li` 和选中行规则，移除独立日期面板样式。日级当前日期使用 `li.selected` 与非链接 `span[aria-current=date]`；返回上级仍是原生链接。
- 原生 `filters.js` 管理日期组折叠记忆，状态键包含页面路径和日期字段，避免同名普通筛选冲突；手机共享 44px 选项高度。整体筛选栏折叠仍按原有合同工作。
- 保留实际日期链接节点和 Django 生成的查询参数，不重写日期查询。宿主自定义说明、业务表单及无法确认是纯日期导航的区域留在原位；无 JavaScript 时保留原处可用的导航，popup、原生外观和关闭主题保持回退。

继承 0.6.5 的其他右侧列表筛选与 0.6.4 基础控件。没有新增模型迁移或运行时依赖，也未修改业务状态机、权限、CSRF、数据或已有 LAN 演示服务。接入约定见 [WORKSPACES.md](../django-theme/WORKSPACES.md)。

## 已有验证与范围

以下实施自测与总控独立验证分别记录，不相加为新的全量测试数。

| 来源 | 已完成结果 |
| --- | --- |
| 0.6.6 版本与 i18n 定向检查 | Django 6.1.3 下 22 项通过，纯内存数据库；`output/independent-066/version-tests.log` |
| 实施日期后端专项 | 12 项通过，纯内存数据库；覆盖真实日期逐级查询、元数据、关联字段、参数、CSRF、表单归属、空结果与宿主内容保护 |
| 实施静态合同 | 26 项通过；CSS 预算与 `git diff --check` 通过 |
| 实施增强脚本 | 120 项及串联专项通过；原链接与多值参数、当前日语义、回退和自定义内容保护保持 |
| 实施原生折叠脚本 | 真实 Django 6.1.1 `filters.js` 下 12 项通过；新文档恢复、同名筛选及页面／字段状态隔离 |
| 实施浏览器 | Chromium / Django 6.1.3，1440px、390px 共 8 组布局；对照普通筛选计算样式，验证当前日、键盘、刷新记忆、逐级查询与无 JS 回退 |
| 总控独立真实页面 | 桌面为日期页 1093px 对照普通筛选页 1280px，手机双方均为 390px；标题、选项、列表及选中行计算样式逐项一致，手机选项 44px、无横向溢出；Enter 折叠后刷新保持，Space 展开；月份到日期真实下钻与非链接当前日正确 |
| 最终 wheel 独立安装全量 | Python 3.13.14 / Django 6.1.3，新建隔离 venv 安装正式 wheel，Demo/tests 取自正式 sdist；912 项中 909 通过、3 预期跳过，0 失败或错误 |

最终样式对照期间五个运行文件指纹保持不变。总控使用的最终记录为 `output/date-filter-consistency/root-browser-verification.json`；早一轮日期侧栏记录为 `output/date-hierarchy/root-browser-verification.json`，不将早一轮独立日期面板样式视作最终实现。实施记录为 `output/date-filter-style/implementation.json`，两阶段范围与摘要见[公开 UI 证据](RELEASE_0.6.6_UI_EVIDENCE.json)。

本次同步了 `test-demo-browser.mjs` 的日期定位；该脚本语法检查和相应日期浏览器流程通过，没有因此重跑整套业务浏览器流程。0.6.5 的 quick **43/43** 是[历史验证](RELEASE_0.6.5_2026-12-03.md)，本轮未重跑 quick、full 312 张配色矩阵或远程 CI，也没有更新任何视觉基线。不宣称真实 Safari 或读屏软件认证。

## 升级与本地交付

从 0.6.5 升级无需新增迁移。安装最终 wheel 后按宿主流程执行 `python manage.py collectstatic --noinput` 并更新静态缓存；Django 服务若缓存模板，应按正常升级流程重载。wheel 仅包含主题运行资源，Demo、测试及演示文档仍按 sdist 合同分发。

历史 0.6.3、0.6.4、0.6.5 五件产物及记录保持原样。本次仅生成本地发行包并提交 Git，不包含 push、tag、PyPI、GitHub Release 或下游部署。

## 本地构建绑定

| 项目 | 当前状态 |
| --- | --- |
| 已验收功能基础 | `06d6169e56c3920ed2ecc0c5c3944f8e658caad0` |
| 0.6.6 固定源码提交与干净 detached worktree | `6390ee5da686c694b55b018013db8870e8e087ea`；`output/independent-066/source-6390ee5da686` |
| 构建工具 | Python 3.13.14；CI 锁定 build 1.6.1 / setuptools 84.0.0 / wheel 0.48.0，全部 8 项工具版本与锁定配置一致，pip check 通过 |
| 构建时间基准 | `SOURCE_DATE_EPOCH=1796249833`，来自上述源码提交 |
| sdist → wheel 构建、静态归档、manifest 与校验和 | 原 `scripts/ci_artifacts.py build/verify`，源码外新目录输出；候选与正式目录 verify、`shasum -a 256 -c SHA256SUMS` 均通过 |
| 新 wheel 独立安装全量与 collectstatic | 912 项运行、909 通过、3 预期可选集成跳过；135 个运行文件、54 个 collectstatic 主题资源逐字节匹配，测试 ID 与固定源码清单一致 |
| 正式目录 | `releases/django-theme/0.6.6/`，仅 wheel、sdist、`nova-static.tar.gz`、`MANIFEST.json`、`SHA256SUMS` 五件 |

源码提交与后续产物／报告提交分开记录。发行包包含 135 个主题运行文件、535 个 sdist 源文件和 783 个静态归档文件；五件摘要及构建记录见[公开构建证据](RELEASE_0.6.6_BUILD_EVIDENCE.json)，完整绑定见[最终发行证据](RELEASE_0.6.6_EVIDENCE.json)。wheel SHA-256 为 `318c346837fdc2a9dfbcda843bdb81aad5c36d7a431345bb6569a0354c2f978c`，sdist 为 `67cf2a1ab619cdf041204ab4c94a6fe7d2e61657af0fc53f351d6115fc74ec1d`。

[公开验包摘要](RELEASE_0.6.6_PACKAGE_EVIDENCE.json)记录 51 项验收检查与 5 个子进程全部通过，包含模板及日期字段来源、纯内存迁移、迁移漂移、collectstatic、完整测试及输入冻结核验。套件用时 112.692 秒，测试子进程墙钟 115.188 秒。仓库源码与 sdist/src 均排除出运行时导入路径；测试后五件产物和来源清单未变。

实际构建使用 `output/independent-064/build-tools/bin/python` 执行固定 worktree 内的 `scripts/ci_artifacts.py build --source <干净源码目录> --directory <源码外新目录> --commit 6390ee5da686c694b55b018013db8870e8e087ea`，随后分别对候选与正式目录执行 `verify`。本地日志保存在 `output/independent-066/`，安装验收记录保存在 `output/independent-066/package/runs/final-6390ee5da686/`；公开结果摘要随仓库归档。
