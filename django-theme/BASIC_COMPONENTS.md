# 基础控件

Nova 提供按钮、Django 字段和表单网格，用于自定义后台工作页。组件随主题安装包分发，复用现有工作页样式；演示业务表单仅属于 Demo。标准 ModelAdmin 编辑页继续使用 Django 原生模板与表单，不必为接入组件改写。

## 体验入口

在商品列表打开“商品工具 → 基础控件”，或访问 `/admin/catalog/product/workspace/components/`。路由名为 `catalog_product_components`，反向解析时使用当前 AdminSite 命名空间。登录且有商品查看或修改权限即可进行会话内演练；没有这两项权限的员工 GET、POST 均被拒绝。

页面是一张真实的补货申请演练表单，包含文本、数字、金额、密码、长文本、单选下拉、复选框、单选组、日期、时间、本地日期时间、文件以及服务端固定字段。表单保留 required、帮助文字、字段错误和非字段错误。`novalidate` 使演示提交到服务端，便于观察 Django 校验结果。

可按下列步骤复验：

1. 将申请名称清空、数量改为 `0` 后提交，观察字段错误及输入值回显。选择“加急补货”并填 `11` 件，观察非字段业务错误；预约日期早于到货日期时观察预约字段错误。
2. 恢复有效数据，分别点击“生成演练回执”“核对申请”和“忙碌态提交示例”。成功 POST 重定向到同一地址的 `?receipt=1`，回执分别显示 `action / preview`、`action / validate`、`action / busy-preview`。忙碌按钮仍可提交。
3. 上传最多 8 KiB 的 UTF-8 纯文本文件。回执只显示大小、类型和编码。错误类型、超限、无效 UTF-8 或含 NUL 的内容会被拒绝。
4. 查看固定仓库和只读处理范围；即使伪造这些字段的 POST 值，服务器仍使用固定初值。换账号、管理站点或新会话，不能读取原回执。
5. 使用右上角现有外观菜单切换明暗、配色与原生模式。页面同时提供常规与显式紧凑按钮；全站密度沿用现有设置。无 JS 的服务器表单在原生模式仍可提交。

回执只保留当前账号、当前管理站点的最近一次有效申请。错误提交不会覆盖上次有效回执。演示不创建采购、库存、通知或其他业务记录，使用现有 Django session backend 保存清洗后的有限数据。演练口令不保存、不回显；上传内容和原文件名不保存、不进入回执。上传使用 Django 标准 `request.FILES` 和临时上传生命周期，演示不调用文件存储保存接口。请使用合成资料，不填写真实密码。

从仓库的 `django-theme/` 目录启动隔离 Demo，避免接触已有演示数据库：

```sh
export NOVA_DEMO_WORKSPACE="$(mktemp -d /tmp/nova-components-demo.XXXXXX)"
export DJANGO_SETTINGS_MODULE=config.workflow_demo_settings
export PYTHONPATH="$PWD/src:$PWD/../output/visual/python"
.venv/bin/python demo/manage.py migrate
.venv/bin/python demo/manage.py seed_demo
.venv/bin/python demo/manage.py createsuperuser
.venv/bin/python demo/manage.py runserver 127.0.0.1:8127
```

`output/visual/python` 仅用于本仓库已准备好的隔离依赖环境；正常安装后使用项目自己的 Python 环境即可。账号密码由操作者设置，不提供共享默认密码。多角色账号配置见 [DEMO_ROLES.md](DEMO_ROLES.md)。

## 可复制的工作页

```django
{% extends "nova_admin/workspace.html" %}
{% load nova_components %}

{% block extrahead %}
  {{ block.super }}
  {{ form.media }}
{% endblock %}

{% block workspace_body %}
  <section class="nova-workspace__panel">
    <h2>补货申请</h2>
    <form method="post" enctype="multipart/form-data" novalidate>
      {% csrf_token %}
      {% include "nova_admin/components/form.html" with form=form readonly=False only %}
      <div class="nova-workspace__actions nova-workspace__actions--form">
        {% nova_button '保存' type='submit' variant='primary' name='action' value='save' %}
        {% nova_button '返回列表' href=return_url %}
      </div>
    </form>
  </section>
{% endblock %}
```

视图负责创建和绑定 Form、验证权限与 POST、调用 `is_valid()`、执行自己的业务处理并重定向。沿用 `admin_site.admin_view()`、`each_context(request)`、当前站点的 `reverse()` 和 CSRF。组件不提供业务权限、保存或防重放机制。使用上传时，保留 `enctype="multipart/form-data"` 并将 `request.FILES` 传给 Form。

同一个 form 包含多个面板时，在 form 上使用已有的 `nova-workspace__stack`，每个区块使用 `nova-workspace__panel`，可保留一致的纵向间距。单个面板内的操作区使用 `nova-workspace__actions nova-workspace__actions--form`。这些类只作用于显式接入的工作页。

`nova_field` 保留自定义 widget 的渲染，但不会自动加载它的 `Media`。使用自带 JS/CSS 的控件时，宿主须在原有 `extrahead` 等区块保留 `block.super`，渲染 `form.media` 或继续加载该控件原本的资源，并遵循宿主 CSP。原生字段不因此引入新依赖。

`workspace.html` 已引入样式。保留其他父模板时可在 `extrastyle` 中复用资源，不需要复制 Demo CSS：

```django
{% block extrastyle %}
  {{ block.super }}
  {% include "nova_admin/components/assets.html" %}
{% endblock %}
```

原生外观或关闭 Nova 外观时仍保留语义 HTML。关闭外观不等于卸载模板；若卸载 Nova，应先替换项目中引用这些组件的模板。

## 按钮

```django
{% load nova_components %}
{% nova_button '保存' variant='primary' type='submit' name='action' value='save' %}
{% nova_button '取消' href=return_url %}
{% nova_button '删除' variant='danger' type='submit' name='action' value='delete' %}
{% nova_button '查看详情' variant='text' href=detail_url %}
{% nova_button '紧凑操作' size='compact' %}
{% nova_button '查看商品' href=products_url icon='lucide:package' icon_only=True %}
{% nova_button '暂不可用' disabled=True %}
{% nova_button '暂不可访问' href=detail_url disabled=True %}
{% nova_button '正在提交' loading=True type='submit' name='action' value='save' %}
```

| 参数 | 行为 |
| --- | --- |
| 首个 `label` | 可见文字；图标按钮也必须提供有意义的可访问名称 |
| `variant` | `primary`、`secondary`（默认）、`danger`、`text` |
| `size` | `regular`（默认）、`compact` |
| `type` | `button`（默认）、`submit`、`reset`；表单提交需显式指定 |
| `href` | 提供时渲染导航链接；使用当前站点反向解析的地址 |
| `icon` / `icon_only` | 使用主题已收录的图标标识；纯图标按钮仍需 label |
| `disabled` | 按钮使用原生禁用属性；禁用链接不带 href |
| `loading` | 输出忙碌提示，不自动禁用；保留原有 name/value |
| `name` / `value` | 保留原生提交按钮语义，由实际点击的按钮随表单提交 |
| `id` / `form` | 原生元素标识和表单关联，用于定位或外置提交按钮 |

`loading` 不是防重复提交机制。需要防重放的业务应继续在服务端使用事务、状态约束和幂等键；如果产品要求忙碌时不能再次点击，可由宿主显式使用 `disabled`，同时考虑原生禁用按钮不参与提交的行为。

按钮高度沿用站点密度 token。显式 compact 尺寸最低为 32px，因此在全站紧凑密度下可与 regular 同高；手机视口保持至少 44px 的操作区域。

## 字段与表单

```django
{% load nova_components %}
{% nova_field form.title %}
{% nova_field form.notes %}
{% nova_field protected_form.scope readonly=True %}
```

`nova_field` 接收 Django `BoundField`，保留原 widget 的名称、值、required、disabled、错误与帮助说明。复选框、单选组、日期控件、文件控件仍由 Django widget 渲染，校验仍由原生 Field 和 Form 执行。密码不回显；文件与密码的只读展示不输出其原值。

`nova_admin/components/form.html` 接收 `form` 和可选 `readonly`（默认普通字段展示），依次输出隐藏字段、非字段错误和可见字段网格；不创建 `<form>`，也不生成 CSRF token。组件不会修改原 Form 的字段或 widget 配置。

只读展示必须同时启用服务端保护，否则模板会明确报错：

```python
class ProtectedForm(forms.Form):
    scope = forms.CharField(
        label="演练范围",
        initial="当前账号的会话预览",
        disabled=True,
    )
```

```django
{% nova_field protected_form.scope readonly=True %}
```

Django 的 `field.disabled=True` 在校验时采用初值、忽略伪造提交值。仅添加 HTML `readonly` 或 `disabled` 属性不等于这项服务端保护。对整个表单使用 `readonly=True` 时，每个可见字段都必须按该约定禁用。

帮助文字遵循 Django 原有信任约定：开发者提供的 `help_text` 视作受信任 HTML，组件保留此行为。不要直接把未清洗的用户输入放入 `help_text`。普通字段值和演练回执继续按模板自动转义；组件不替代宿主的内容清洗与业务校验。

## 验证

Demo 专项使用隔离测试数据库，可从 `django-theme/` 运行：

```sh
PYTHONPATH="$PWD/../output/visual/python:$PWD/src:$PWD" \
  .venv/bin/python demo/manage.py test tests.test_component_demo --noinput --verbosity=1
```

覆盖真实 Admin GET/POST、权限、CSRF、原生控件、字段与业务错误、有效提交 PRG、三种 submit name/value、固定字段防篡改、上传限制、秘密不回显、只写 session、账号/会话/站点隔离和原生外观回退。组件核心及真实浏览器的最终结果以对应测试和本轮验收记录为准，不将演示自测当成独立验收。
