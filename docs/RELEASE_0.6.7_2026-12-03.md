# Nova Django Admin Theme 0.6.7 本地发行说明

日期：2026-12-03。主题版本 0.6.7，交互预览保持 1.8.0。功能基础为 `13a5a13ca92e88f7836afd7f68111181d91bd3f2`。五件本地包已生成并通过独立安装验收：**912 项运行、909 通过、3 项预期可选集成跳过，0 失败、0 错误**。本轮为本地发行与 Git 记录，不包含 push、tag、PyPI、公开 GitHub Release 或部署。

## 变化与分发边界

- 功能改动仅在 `demo/config/settings.py`、`extensions_settings.py`、`workspace_settings.py`：补齐 34 个运营模型及 `operations` 应用图标；8 个运营子分组通过现有 API 继承应用图标。
- 全部新增图标使用现有离线 Lucide 注册库；扩展／工作页继承完整配置，常用与收藏复用模型图标。原有分类标签 `tag` 图标保留，菜单顺序、权限和业务数据不变。
- 图标配置示例随 sdist 分发。wheel 仍只包含主题运行时，不包含 Demo，安装 wheel 不会自动为其他宿主补齐菜单；宿主应按自己的模型配置 `NOVA_ADMIN_NAV_ICONS`。
- 主题运行实现、模板、样式和 JavaScript 沿用 0.6.6；本轮只有运行时版本声明变化，没有新增依赖或迁移。升级遵循宿主现有安装、`collectstatic` 与缓存更新流程。

## 已完成的功能验证

| 范围 | 结果 |
| --- | --- |
| 三配置注册及渲染检查 | 每套 42 个模型、13 个分组标题有有效内联 SVG；包含全部 34 个运营模型及 8 个运营子分组，链接与顺序不变；合成未保存用户与内存数据库，0 数据库查询 |
| 常用／收藏 | 扩展配置 2 个常用、42 个收藏候选；工作页配置 2 个常用，图标随模型完整继承 |
| 总控独立实际页面 | 42 个模型、13 个标题均有单个有效 SVG，模型图标 16×16；展开运营与支付分组检查钱包、回执、确认、流水和卡片图标对齐；原会话与导航展开状态保留 |

功能证据来自 `output/lan-demo/icons-0.6.6/navigation-verification.json` 和 `root-browser-verification.json`，绑定同一组三份配置哈希，见[公开图标证据](RELEASE_0.6.7_UI_EVIDENCE.json)。实际页面验收使用已安装的 0.6.6 wheel 加更新后的 Demo 配置，不将其写成本轮 0.6.7 wheel 的浏览器测试。

本次发版不重跑浏览器／quick／完整配色矩阵或远程 CI，也不更新视觉基线；0.6.5 的 quick 43/43 仅是历史结果。现有 LAN 服务 PID 78626、数据库、媒体、密钥和账号保持不动。历史 0.6.3／0.6.4／0.6.5／0.6.6 产物与记录保留。

## 发行绑定

| 项目 | 状态 |
| --- | --- |
| 版本定向检查 | Python 3.13.14 / Django 6.1.3 下 `tests.test_theme_i18n` 22 项通过，纯内存数据库；日志 `output/independent-067/version-tests.log` |
| 固定源码 | `359cb1ae66d386d213c36895c655a5de3a6eb8d1`；干净 detached worktree 为 `output/independent-067/source-359cb1ae66d3` |
| 构建 | Python 3.13.14，CI 锁定 build 1.6.1 / setuptools 84.0.0 / wheel 0.48.0；原 `ci_artifacts.py` 执行 sdist → wheel、静态归档，候选与正式目录 verify 及 SHA256SUMS 均通过；`SOURCE_DATE_EPOCH=1796252285` 来自源码提交 |
| 正式产物 | `releases/django-theme/0.6.7/`，精确五件：wheel、sdist、`nova-static.tar.gz`、`MANIFEST.json`、`SHA256SUMS` |
| 新 wheel 独立安装验收 | Python 3.13.14 / Django 6.1.3；912 项运行、909 通过、3 预期可选集成跳过，0 失败或错误；55 项检查与 8 个子进程均通过 |
| 包内导航与来源 | 三套 sdist 配置配合已安装 wheel 渲染，每套 42 模型／13 标题／34 运营模型／8 子组、缺失 0、16px、原 tag 保留、SQL 尝试 0；135 runtime 与 54 collectstatic 文件逐字节匹配 |

源码提交和后续产物／报告提交分开记录。构建及验收日志存放 `output/independent-067/`，最终公开摘要使用相对路径和文件哈希索引，不包含本机账号或会话数据。

五件产物及构建记录见[公开构建证据](RELEASE_0.6.7_BUILD_EVIDENCE.json)。wheel SHA-256 为 `7e04c3a1ac2c0c771a35034fa66be332b612e8dea0adb5c2fce2d6d87733a32c`，sdist 为 `7f86aa173e61ff33ca5e2b46a6b6852102041866003bc016c5e173bf657ee129`。包字节保持冻结，源码与产物／报告分开提交；绑定见[最终发行证据](RELEASE_0.6.7_EVIDENCE.json)。

[公开验包摘要](RELEASE_0.6.7_PACKAGE_EVIDENCE.json)原样归档独立结果：完整套件用时 146.071 秒，测试子进程墙钟 151.885 秒。Demo/tests 取自最终 sdist，运行时来自新 venv 安装的正式 wheel，仓库源码和 sdist/src 均不参与运行时导入。三配置来源、迁移检查、测试 ID 和所有产物／输入冻结核验通过；收藏检查对象是可用候选，不是用户已保存的收藏。
