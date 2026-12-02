# 原生 Admin 变体：商品专题

“商品专题”把现有商品、会员负责人、执行阶段和协作备注放在同一条选品计划中，展示 Django 原生表单、关系控件和内联行为。入口为 `/admin/catalog/productcollection/`，也可从“业务管理 → 商品示例 → 商品专题”进入。它只管理合成专题计划，保存专题不会付款、扣库存或发布商品。

## 在隔离目录中准备记录

在 `django-theme` 目录、已安装项目依赖的虚拟环境中执行：

```sh
export NOVA_DEMO_WORKSPACE="$(mktemp -d /tmp/nova-native-variants.XXXXXX)"
export DJANGO_SETTINGS_MODULE=config.workflow_demo_settings
export PYTHONPATH="$PWD/src"
.venv/bin/python demo/manage.py migrate --noinput
.venv/bin/python demo/manage.py seed_demo
.venv/bin/python demo/manage.py createsuperuser
.venv/bin/python demo/manage.py runserver 127.0.0.1:8000
```

`createsuperuser` 交互设置个人演示凭据，不提供共享默认密码。需要按职责演示时，使用 [三角色说明](DEMO_ROLES.md) 创建只读、操作、审批账号。数据库位于新目录中的 `workflow-demo.sqlite3`，不使用默认的 `demo/db.sqlite3`。

`seed_demo` 创建以下两条关联计划，每条包含两件已有商品、两个执行阶段和一条协作备注：

| 专题 | 详情入口 | 日期 | 关联商品与负责人 |
| --- | --- | --- | --- |
| 秋日桌面专题 | `/admin/catalog/productcollection/910001/change/` | 2026-09-24 至 2026-10-01 | `NOVA-DEMO-KEYBOARD`、`NOVA-DEMO-ORGANIZER`；会员 `NOVA-DEMO-M001` |
| 轻装出行专题 | `/admin/catalog/productcollection/910002/change/` | 2026-10-08 至 2026-10-15 | `NOVA-DEMO-BACKPACK`、`NOVA-DEMO-POUCH`；会员 `NOVA-DEMO-M002` |

ID `910001`、`910002` 为种子保留位置；已有这些记录时保持原样。重复执行不会覆盖用户编辑、恢复删掉的阶段/备注或重置专题选品。关联商品或会员缺失时跳过对应专题；要恢复完整演示，用新隔离目录重新播种。

## 五种变体和字段

| 原生能力 | 实际位置 | 可操作内容 |
| --- | --- | --- |
| `StackedInline` | “执行阶段”分组 | 新增/删除阶段；填写名称、顺序、会员负责人、计划完成日期和执行说明 |
| `GenericTabularInline` | “协作备注”分组 | 用通用关系把备注关联到当前专题；新增/删除备注主题与协作说明 |
| `filter_vertical` | “商品选择 → 专题商品” | 纵向双列表筛选并选择已有商品，保存 M2M 关系 |
| `date_hierarchy` | 专题列表顶部 | 按开始日期逐层选择年、月、日；两条种子覆盖不同月份 |
| `save_as` | 已有专题底部“保存为新的” | 以当前表单内容创建另一个专题及其子记录 |

“专题安排”填写名称、开始/结束日期和说明；结束日期不得早于开始日期。“商品选择”的可选主推商品使用原生 raw-ID 控件，选定后必须同时包含在“专题商品”中。阶段顺序至少为 1，计划完成日期须落在专题起止日期内。

Nova 深色/浅色使用现有分组 Tab；切换到 Django 原生外观时保留 Django 的原生字段与内联表单。没有 JavaScript 时仍可提交页面已经提供的空白内联行；动态追加行依赖 Django 的 `inlines.js`。

## 另存为的复制合同

打开已有专题，修改名称后点击“保存为新的”。Django 将当前提交的专题字段、专题商品选择、执行阶段、协作备注保存为新记录。新专题和新子记录拥有独立主键；商品、负责人仍引用既有记录，不会复制商品或会员。原专题、原子记录及其商品关系保持原样。被勾选删除的子行不进入新记录。

表单存在错误时不会创建半成品专题，需按字段错误修正后再提交。另存为需要专题的新增权限；各类子行还受对应模型的新增、修改和删除权限约束，不能只授予主记录修改权限就获得子记录写权限。

## 动态行与通用关系隔离

在秋日桌面专题的“执行阶段”点击新增，完整填写新行，并把完成日期设为 `2026-10-02`。保存时该行的日期字段应报告超出专题区间，并保留其他已填内容。改为 `2026-09-28` 后可继续保存。协作备注新增行只填主题、不填说明，也会得到该行的必填错误。新动态行可直接移除；已有行通过“删除”勾选框在成功保存时删除。

通用备注按 `content_type + object_id` 共同确定父记录。不同父类型即便主键相同，也不能互读备注；另一个专题的备注同样不出现在当前表单。服务端回归还向当前表单伪造外来备注/阶段 ID 及 DELETE，确认其他父记录的数据保持不变。沿用 Django 原生 formset 的处理结果，外来 ID 可能被忽略后重定向，而不是保证每种伪造提交都返回 403。

服务端错误回显与浏览器自动切换错误 Tab、聚焦字段是两层验证。下方测试覆盖前者；后者必须以真实浏览器的新增行、提交错误、修正保存链确认。

## 原生关系 popup

**普通 ForeignKey：执行阶段负责人。** 在负责人下拉旁点击新增，弹出会员表单；填写姓名、唯一会员编号、加入日期并保存，popup 应关闭，新会员应回填该阶段的负责人。保存专题后重新打开，负责人关系应仍指向新会员。显示新增入口要求 `catalog.add_memberprofile`，后台仍会校验权限。

**Select2：已有商品的分类。** 在 `/admin/catalog/product/add/` 的分类旁点击新增，保存新分类后应关闭 popup，并同时更新底层分类值和 Select2 显示名称。保存商品后重新进入确认关联。此路径复用现有商品表单，不为专题另造分类入口。

**raw-ID：专题主推商品。** 点击主推商品旁的查找图标，在商品 popup 中选取已有记录，回填其 ID；若该商品已经在专题商品中，可以直接保存专题。有商品新增权限时，也可从查找 popup 顶部进入新增商品，保存后关闭 popup 并回填新 ID。验证时须确认回填值是新商品的 ID，不能仅检查它是数字。

从 raw-ID popup 新建商品后，原页面的专题商品候选仍是打开页面时的内容。若直接保存，主推商品与专题选品的校验会提示补选；错误页重新加载候选后，把新商品移入已选列表再保存。也可先通过专题商品控件的新增入口创建并选中商品，再为其设置主推 ID。回填成功不等于专题已保存，最终应重新打开记录核对关系。

查找、查看、修改和新增关联对象仍由 Django 原生关系控件与对应模型权限控制。三角色演示中，操作员可编辑专题和两类内联，也有商品/会员新增权限；只读和审批角色只能查看专题。两类内联不作为独立后台入口，不能通过隐藏入口来替代服务端权限检查。

## 复验与证据边界

在 `django-theme` 目录运行服务端回归：

```sh
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" \
  .venv/bin/python demo/manage.py test tests.test_native_collections \
  --settings=config.settings --noinput --verbosity=1
```

实施自测的 15 项用例已通过，使用 Django 创建并销毁的隔离测试库。覆盖三种外观下的原生控件与模板、父子/M2M 保存、另存为、日期层级、动态内联提交与删除、字段错误、跨父记录隔离、伪造 ID/DELETE、只读与内联权限，以及种子重复执行保持用户改动。`catalog` 迁移漂移检查和 Django 系统检查通过。

这些结果属于服务端实施自测，不代表总控独立验收或真实浏览器已通过。真实 popup 打开/关闭/回填、动态行 JavaScript、错误 Tab/焦点、键盘操作、窄屏和各浏览器引擎，由总控运行 `scripts/demo_workflow_server.py` 与 `scripts/test-demo-browser.mjs`，按实际报告单独列出。未产生成功报告的浏览器或步骤保持未验收状态。

实现位于 `demo/catalog/collection_models.py`、`collection_admin.py`、`seed_collections.py`；数据库结构由 `0014_native_collection_variants` 增量迁移提供。Demo 与此指南属于 sdist，wheel 仍只安装主题运行文件。
