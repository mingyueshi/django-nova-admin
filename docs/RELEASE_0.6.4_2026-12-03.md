# Nova Django Admin Theme 0.6.4 本地发行说明

日期：2026-12-03。主题版本为 0.6.4，交互预览保持 1.8.0。本地五件发行产物已从固定源码 `ef6a4b887c7ffe3cc889bf119558a3cbbd3990d4` 构建并通过内容核验和独立最终 wheel 安装验收。本文区分实施自测、总控独立验收与实际包验证，完整绑定见[最终发行证据](RELEASE_0.6.4_EVIDENCE.json)。

## 本版能力

- 可安装主题增加 `{% load nova_components %}`：`nova_button` 渲染原生按钮或受限导航链接，`nova_field` 渲染 Django `BoundField`。按钮支持四类外观、两种尺寸、图标、显式禁用和忙碌状态；字段保留原 widget、名称、前缀、值、必填校验、错误和帮助文字，并关联标签、fieldset、描述与可见必填标记。
- `nova_admin/components/form.html` 输出隐藏字段、非字段错误和可见字段网格，不创建外层 form 或 CSRF token。`components/assets.html` 在 Nova 外观启用时只引入已有工作页 CSS；工作页骨架与筛选/分区片段复用组件。主题仍由宿主 Form、视图、权限和 CSRF 处理业务。
- 商品工具的“基础控件”入口位于 `/admin/catalog/product/workspace/components/`，提供补货申请演练。登录且具有商品查看或修改权限可完成真实 GET/POST、字段及业务错误、有效提交后重定向、三种 submitter 动作、固定字段防篡改，以及最多 8 KiB 的 UTF-8 纯文本附件校验。
- 演练只在现有 session backend 保存当前账号、会话和 AdminSite 的最近一次有效回执。错误提交不覆盖有效回执；口令、文件内容和原文件名不保存、不进入回执，附件只留安全元数据；不创建采购、库存、通知等业务记录。
- 审批详情、价格查询和资金确认三类页面改用组件；表单工作室草稿/预算片段同步复用。现有权限、GET 参数、POST 字段、CSRF、业务签名、状态检查、事务和幂等仍由原业务负责。

完整参数、复制示例、隔离演练启动方法见 [BASIC_COMPONENTS.md](../django-theme/BASIC_COMPONENTS.md)，工作页约定见 [WORKSPACES.md](../django-theme/WORKSPACES.md)。这次没有新增运行时依赖、组件 JavaScript 或模型迁移，不需要导入 Demo 模型才能使用主题组件。

## 需要保留的语义边界

`readonly=True` 只允许用于服务端已经设置 `field.disabled=True` 的字段，否则明确报错。Django 校验采用初值并忽略伪造提交；仅设置 HTML readonly/disabled 不能替代服务端保护。只读值使用选项标签和本地化日期/布尔显示，密码及文件原值不展示；编辑中的密码也不强迫回显。

`help_text` 沿用 Django 的受信任 HTML 合同。组件保留开发者有意提供的帮助链接与标记，宿主不得把未清洗的外部输入直接放入其中。普通字段值及演练回执按模板转义；组件不替代内容清洗或业务校验。

`loading=True` 只增加忙碌状态，不自动禁用按钮，实际提交的 name/value 仍保留。显式 disabled 使用原生禁用行为；禁用链接没有 href。忙碌提示不等于重复提交拦截，资金等业务继续使用已有签名、事务、状态约束与幂等机制。

## 当前验证依据

下表记录本轮源码的实施自测，不等同总控独立验收，也不是最终 wheel 安装验证。不同套件之间存在覆盖重叠，不相加为全量计数。

| 范围 | 已有结果 |
| --- | --- |
| Python 3.13.14 / Django 5.2.17、6.1.1、6.1.3 | 每个版本各 50 项通过：组件核心 24、既有 workspace 14、业务接入 12；使用内存测试数据库 |
| 基础控件 Demo 专项 | 17 项通过，覆盖权限、CSRF、真实提交、校验与回显、回执隔离、固定值防篡改、上传约束、秘密保护与原生外观回退 |
| 0.6.4 版本及 i18n 定向回归，Django 6.1.1 | 22 项通过；包元数据与运行时版本同为 0.6.4，运行时依赖清单保持不变 |
| Django 6.1.1 源码全量 | 895 项运行：892 项通过、3 项跳过；使用内存测试数据库 |
| 组件真实浏览器，Chromium / Firefox / WebKit | 每引擎 10 步通过，共 30 步；另有站点紧凑密度 Chromium 10 步通过。覆盖明暗、390px、键盘、标签关联、错误回显、真实 multipart 提交与回执、原生回退、价格 GET 和审批 POST |
| 资金及角色真实浏览器，三引擎 | 每引擎 11 步通过，共 33 步；保持原业务权限、确认、退款/退货、回放拒绝及资金状态断言 |
| 既有 JS 回归 | 列表 44、打印 26、消息 26、Markdown 15、日图表 5、分类图表 4、命令面板 25、外观 8 项及四个未计数专项均通过 |
| CI 支持 / CSS 预算 | CI 支持 118 项通过；CSS 预算通过，仅更新 workspace.css 的记录和 10% 余量 |
| Linux ARM64 锁定镜像 quick 初轮自测，3 workers | 40/43；35 项交互全部通过，三个 error 截图有侧栏中文字形差异。后续总控受控串行验证 43/43，详见独立验收记录。未更新任何视觉基线；未运行 full 配色矩阵 |

源码定向测试可从 `django-theme/` 执行：

```sh
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" \
  .venv/bin/python demo/manage.py test \
  tests.test_basic_components tests.test_workspace tests.test_component_integrations \
  --noinput --verbosity=1
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" \
  .venv/bin/python demo/manage.py test tests.test_component_demo --noinput --verbosity=1
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" \
  .venv/bin/python demo/manage.py test tests.test_theme_i18n --noinput --verbosity=1
```

`output/visual/python` 是本仓库已有的隔离测试依赖路径；它选择 Django 6.1.1，不能用同一命令声称测得其他版本。另两组先从本地既有环境导入指定 Django，再追加测试依赖路径，日志分别为 `output/basic-components-5217.log` 和 `output/basic-components-613.log`；6.1.1 日志为 `output/basic-components-tests.log`，版本/i18n 定向日志为 `output/release-064-version-tests.log`。版本及安装来源以各组运行记录为准。

全量命令为同一环境下的 `demo/manage.py test tests --noinput --verbosity=1`，日志为 `output/basic-components/full-611.log`。真实浏览器使用 `django-theme/scripts/demo_workflow_server.py --with-roles` 启动内存数据库，再运行 `test-basic-components-browser.mjs` 和 `test-finance-browser.mjs`，传入该服务生成的 manifest 及 `chromium,firefox,webkit`。站点紧凑密度由隔离服务的 `--compact` 开关验证，不修改宿主设置；JSON 和截图分别位于 `output/basic-components/final/` 与 `output/basic-components/compact/`。测试 WebKit 不等同实际 Safari 或读屏实测，macOS WebKit 的完整按钮焦点顺序使用 Option-Tab。

quick 命令是仓库根目录的 `NOVA_VISUAL_SCOPE=quick ci/visual/run.sh`；默认配置现为 1 worker。初轮 3 workers 自测日志为 `output/basic-components/visual-quick.log`，当时三个差异位于 `default-compact-dark-error.png`、`teal-standard-light-error.png`、`teal-standard-dark-error.png`。单行输入高度回归已修复，既有 standard 40px、compact 32px、手机 44px 三项同高判据均通过。CSS 只更新已有 workspace 层，预算仅复核对应条目；危险按钮在默认明暗配色的实测文字对比度分别为 6.22:1、6.36:1。

JS 命令为 `node django-theme/scripts/test-enhancements.mjs`、`test-command-palette.mjs`、`test-appearance.mjs`；最后一项的 PATH 包含 `django-theme/.venv/bin`，PYTHONPATH 指向 `output/visual/python`。CI 支持使用现有 Python 3.13.14 / packaging 26.3 环境执行 `python -m unittest discover -s scripts/tests -v`，成功日志为 `output/basic-components/ci-support-verified-env-selftest.log`；最初系统 Python 3.10 缺 tomllib、项目环境缺 packaging 的失败日志单独保留，不作为产品失败或成功结果。CSS 验证命令为 `python3 scripts/css_budget.py`。

## 总控独立验收

以下结果来自总控独立环境，与上面的实施自测分开记录；最终 wheel 验收单独列明：

- 后端独立源码全量运行 895 项，892 项通过、3 项跳过；CI 支持 118 项通过，组件定向 102 项通过。该轮原始临时记录已随主机重启清理；以下最终 wheel 验收是在新环境另行执行的完整套件。
- 控件 UI 最终验收的 13 个 profile、160 个断言均通过，共生成 71 张截图；报告无页面错误或失败响应。Chromium 9 组包含明暗、标准/紧凑、1440/390px，以及无 JS、原生模式和关闭主题；Firefox/WebKit 各 2 组验证桌面浅色标准密度与手机暗色紧凑密度，并非所有选项的完整组合。总控亲查最终桌面及手机样图（并非逐张人工审阅全部 71 张），确认面板间距、checkbox 与标签同行、常规/紧凑/图标按钮尺寸正确；默认明暗危险按钮文字对比度约为 6.2:1、6.35:1。[独立 UI 结构化摘要](RELEASE_0.6.4_COMPONENTS_UI_EVIDENCE.json)已保留，原始临时截图已清理。
- 总控另行记录的源码核对显示，UI 验收前后 1165 个功能文件的内容指纹保持一致，聚合 SHA-256 为 `b4a2cbea944ba0fd6073d1269e15aabb0dfc6abe7195bd006750acd4ef2af79b`。`workspace.css` 的 SHA-256 为 `2e4b9aa0769034e7bcddd754784f2282c62e7f9833fd5f6f74fdf9e5c3349e07`。这些是源码验收指纹，不是将来的提交或发行包摘要。
- Linux quick 最终受控串行运行 **43/43 通过**：35 个交互用例及 8 个 matrix profile（24 张截图），无跳过、非预期失败或 flaky，耗时 101.962 秒。使用锁定 Linux ARM64 镜像、2 CPU / 2 GiB 资源限制、1 worker 和每个 profile 独立浏览器；报告为 `output/independent-064/visual-serial/report.json`。原 PNG、感知阈值 0.02、差异像素容许数 0 与 `updateSnapshots: none` 均保留，未运行 full 配色矩阵。
- 保留此前失败记录：历史 `b05e468` 在同一锁定容器完整 quick 得到 42/43，相同五处侧栏中文也出现字形差异；正式候选的一次 3 workers 复跑为 39/43，其中三个交互超时、一个错误页仍有字形差异。期间主机处于高系统负载，不能仅凭一次独立浏览器实验 43/43 就认定所有并行条件稳定，也没有证实浏览器内部字体缓存机制。
- 正式测试配置将 workers 固定为 1，并保留每个 matrix profile 的独立浏览器，以隔离测试间渲染状态、保持当前共享 harness 与视觉渲染条件一致。未通过修改生产样式、基线、容差或重试消除失败。总控按默认配置完成 matrix repeat2：**16/16 用例、48 张截图通过**，耗时 35.512 秒，无 skipped、unexpected 或 flaky，也没有 `--workers` 覆盖；报告为 `output/independent-064/visual-matrix-repeat/report.json`。此结果与完整 quick 43/43 共同完成本轮 quick CI 验收，不代表 full 配色矩阵或远程 GitHub CI 已执行。
- 最终 wheel 独立验收使用新的隔离 venv、Python 3.13.14 / Django 6.1.3，Demo 和测试仅取自最终 sdist。完整运行 **895 项：892 通过、3 项预期可选集成跳过、0 失败、0 错误**，套件耗时 123.156 秒；33 项验收检查和 5 个子进程全部通过。三项跳过分别为未启用的 CAPTCHA、安全集成和 Slider CAPTCHA，不扩展为这些可选集成已通过。
- 安装验收确认 135 个 runtime 文件、四个组件模板、workspace.css 静态查找、内存数据库迁移及迁移漂移检查；测试结束后所有 Nova 模块仍来自已安装 wheel，仓库源码及 sdist/src 未进入 sys.path，五件发行文件与解压输入的摘要保持不变。公开结果见[最终 wheel 验收摘要](RELEASE_0.6.4_PACKAGE_EVIDENCE.json)，SHA-256 为 `826761e265974331be5bb08cd4e1707dcdba5d63c7d0426c2643deeb958cc974`。当前原始报告及日志位于 `output/independent-064/package/runs/final-ef6a4b887c7f/`，未重复运行浏览器或 Docker。

旧 `/tmp` 独立验收脚本、原始 UI 截图和旧对照日志已随主机恢复清理，不作为当前可用附件。控件 UI 的结构化证据与总控提供的公开版本逐字节一致，SHA-256 为 `9007d0ddc139f2bfc73c5e3124a156d8aa40ba24ba45f1614f71fc11f07ac04a`；实施方原有截图和日志仍在 `output/basic-components/`，不能替代已清理的独立原图。新 CI、正式构建与最终 wheel 验收证据保存在忽略目录 `output/independent-064/`，当前文件摘要均由[最终发行证据](RELEASE_0.6.4_EVIDENCE.json)绑定。真实 Safari 与读屏软件未在本轮验收；Playwright WebKit 不替代这些环境的实测。

## 升级和本地交付

从 0.6.3 升级本版无需新增模型迁移。宿主安装最终 wheel 后，按现有流程执行 `python manage.py collectstatic --noinput` 并更新静态缓存。保持宿主认证、权限、Form 与业务保存逻辑；标准 ModelAdmin 编辑页继续使用 Django 原生字段和模板，无需迁移到新组件。若移除主题安装包，应先替换项目对 Nova 组件模板的引用。

wheel 只包含主题运行资源；Demo、测试和演示文档仍按既有 sdist 合同分发。[本地稳定交付目录](../releases/django-theme/0.6.4/)精确包含以下五件产物：

- `nova_django_admin_theme-0.6.4-py3-none-any.whl`
- `nova_django_admin_theme-0.6.4.tar.gz`
- `nova-static.tar.gz`
- `MANIFEST.json`
- `SHA256SUMS`

构建源码为 `ef6a4b887c7ffe3cc889bf119558a3cbbd3990d4`，与后续产物/最终报告提交分开。干净 detached worktree 位于 `output/independent-064/source-064`；使用 CI 锁定的 Python 3.13.14、build 1.6.1、setuptools 84.0.0、wheel 0.48.0。`SOURCE_DATE_EPOCH=1796230342` 来自该源码提交。现有 `scripts/ci_artifacts.py build` 先生成 sdist，再从 sdist 构建 wheel；build、原输出 verify、发行目录 verify 和校验和检查均退出 0，构建日志及核验回执保存在 `output/independent-064/`。

| 产物 | SHA-256 |
| --- | --- |
| wheel | `ed333b6a1005902a326189d4b0c85bf381842c14925b2d51af9734863a3386ba` |
| sdist | `e8a8c0a6927a6fcec18000b4161639262376e62b9636a976a87414bd657061f4` |
| 静态归档 | `053b3dfd419e7d5971d19f5af47759f1139d9b46220f49cfc07ee505e651a079` |

`MANIFEST.json` 的 SHA-256 为 `365ed13f7b957e56ae7fcfc414c52b15bb8103f24fd7b1edeb0856904f2b072e`，绑定 135 个主题运行文件、531 个 sdist 源文件、783 个静态预览文件。五件文件的完整大小和摘要见[最终发行证据](RELEASE_0.6.4_EVIDENCE.json)。历史 [0.6.3 发布说明](RELEASE_0.6.3_2026-12-02.md)及五件发行产物保持原样。本地发行不包含 push、tag、GitHub Release、PyPI 或下游部署。
