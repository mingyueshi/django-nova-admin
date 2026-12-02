# Nova Django Admin Theme 0.6.6 本地发行说明

日期：2026-12-03。主题版本为 0.6.6，交互预览保持 1.8.0。本版包含日期侧栏修复 `3762fbacd53ed96c298a0c52a07932fa7efa0b28` 及样式统一修复 `06d6169e56c3920ed2ecc0c5c3944f8e658caad0`；最终实现以后一提交为功能基准。以下为已完成的源码验证，新的固定源码构建及 wheel 独立安装验收尚待完成。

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
| 总控独立真实页面 | 1093px 与 390px 下，日期与普通筛选标题、选项、列表及选中行计算样式逐项一致；手机选项 44px、无横向溢出；Enter 折叠后刷新保持，Space 展开；月份到日期真实下钻与非链接当前日正确 |

最终样式对照期间五个运行文件指纹保持不变。总控使用的最终记录为 `output/date-filter-consistency/root-browser-verification.json`；早一轮日期侧栏记录为 `output/date-hierarchy/root-browser-verification.json`，不将早一轮独立日期面板样式视作最终实现。实施记录为 `output/date-filter-style/implementation.json`。公开摘要将在最终产物记录中归档。

本次同步了 `test-demo-browser.mjs` 的日期定位；该脚本语法检查和相应日期浏览器流程通过，没有因此重跑整套业务浏览器流程。0.6.5 的 quick **43/43** 是[历史验证](RELEASE_0.6.5_2026-12-03.md)，本轮未重跑 quick、full 312 张配色矩阵或远程 CI，也没有更新任何视觉基线。不宣称真实 Safari 或读屏软件认证。

## 升级与本地交付

从 0.6.5 升级无需新增迁移。安装最终 wheel 后按宿主流程执行 `python manage.py collectstatic --noinput` 并更新静态缓存；Django 服务若缓存模板，应按正常升级流程重载。wheel 仅包含主题运行资源，Demo、测试及演示文档仍按 sdist 合同分发。

历史 0.6.3、0.6.4、0.6.5 五件产物及记录保持原样。本次仅生成本地发行包并提交 Git，不包含 push、tag、PyPI、GitHub Release 或下游部署。

## 待完成的发行绑定

| 项目 | 当前状态 |
| --- | --- |
| 已验收功能基础 | `06d6169e56c3920ed2ecc0c5c3944f8e658caad0` |
| 0.6.6 固定源码提交与干净 detached worktree | 待实际完成后绑定 |
| sdist → wheel 构建、静态归档、manifest 与校验和 | 待实际完成后绑定 |
| 新 wheel 独立安装全量与 collectstatic | 待实际验收，不复用旧版包测试结论 |
| 正式目录 | `releases/django-theme/0.6.6/`，仅 wheel、sdist、`nova-static.tar.gz`、`MANIFEST.json`、`SHA256SUMS` 五件 |

源码提交与后续产物／报告提交分开记录，不预填未来源码 SHA 或未运行的测试结果。
