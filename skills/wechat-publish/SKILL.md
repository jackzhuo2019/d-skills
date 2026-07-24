---
name: wechat-publish
description: "微信公众号草稿自动发布技能。当用户说发公众号、发布到公众号、发草稿、公众号发文、帮我发一篇公众号等意图时触发。通过微信公众号API自动将Markdown文章转为草稿，支持表格、代码栏、引用块、行内代码、加粗、列表等专业排版，支持AI生成封面图、自动处理中文编码、自动适配标题摘要长度限制。"
agent_created: true
---

# 微信公众号草稿自动发布技能

## 概述

通过微信公众号开放平台 API，自动将 Markdown 文章发布为草稿箱草稿。全程无需手动登录公众号后台。

## 触发词

- "发公众号" / "发布公众号" / "发一篇公众号"
- "帮我发到公众号" / "发布到微信公众号"
- "公众号草稿" / "存到公众号草稿箱"
- 任何表达将内容发布到微信公众号的意图

## 执行流程

### 第一步：收集必要参数

按顺序向用户收集以下信息（已有则跳过）：

1. **AppID 和 AppSecret**
   - 若用户未提供，提示："请提供微信公众号的 AppID 和 AppSecret（可在 设置与开发 → 基本配置 中查看）"
   - 将凭证临时保存在内存中，不要写入文件

2. **文章内容**
   - 优先查找当前工作区中的 `.md` 文件，列出让用户选择
   - 或询问："请提供文章 Markdown 文件的路径，或直接粘贴文章内容"
   - 若用户粘贴内容，先保存为临时 `.md` 文件再处理

3. **封面图**
   - 询问用户："有封面图吗？可选：1) AI 生成 2) 使用本地图片 3) 跳过（稍后手动上传）"
   - 若选 AI 生成，调用 ImageGen 工具生成，提示词基于文章标题和主题
   - 若选本地图片，确认文件路径

### 第二步：预处理文章

读取 Markdown 文件后：

1. **提取标题**：取第一个 `# 标题` 行，若无则取文件名
2. **提取摘要**：取标题后第一个非空段落，最多 20 个中文字符（见下方限制说明）
3. **转换 HTML**：调用 `scripts/publish.py` 中的 `md_to_wechat_html()` 函数，或直接使用该脚本

### 第三步：调用发布脚本

使用 `scripts/publish.py` 完成 API 调用。运行方式：

```bash
python scripts/publish.py \
  --appid <AppID> \
  --secret <AppSecret> \
  --article <文章.md> \
  --cover <封面图片路径>  (可选)
```

脚本会自动完成：
- 获取 access_token
- 上传封面图（若提供）
- 将 Markdown 转为符合公众号规范的 HTML
- 调用草稿箱 API 创建草稿
- **正确处理中文编码**（使用 `ensure_ascii=False` + UTF-8）

### 第四步：反馈结果

发布成功后，向用户报告：
- ✅ 草稿创建成功
- 草稿 media_id
- 实际使用的标题（若原标题超长被截断，需说明）
- 封面 media_id（若有）
- 提示用户登录 mp.weixin.qq.com → 草稿箱 查看

若失败，报告错误信息并建议排查方向。

## 重要注意事项

### 标题和摘要长度限制

不同公众号类型限制不同：
- **未认证订阅号**：标题 ≤ 11 中文字符，摘要 ≤ 20 中文字符
- **认证订阅号/服务号**：标题 ≤ 64 字，摘要 ≤ 120 字

脚本会自动检测并截断，但最好提前告知用户。若发布后标题被截断，主动说明原因。

### 中文编码问题（关键）

微信公众号 API 要求请求体为 UTF-8 编码的中文原文，**不可**使用 `\uXXXX` Unicode 转义。

错误写法（会出现乱码）：
```python
requests.post(url, json=body)  # json= 默认 ensure_ascii=True
```

正确写法：
```python
body_bytes = json.dumps(body, ensure_ascii=False).encode('utf-8')
headers = {'Content-Type': 'application/json; charset=utf-8'}
requests.post(url, data=body_bytes, headers=headers)
```

`scripts/publish.py` 已包含此修复，直接使用即可。

### 封面图要求

- 格式：JPG/PNG
- 建议尺寸：2.35:1（公众号推荐比例）
- 若使用 ImageGen 生成，提示词应包含"横向构图"、"2.35:1 比例适用于公众号封面"

## 脚本说明

`scripts/publish.py` 是可执行脚本，也包含可被 import 的函数：

| 函数 | 用途 |
|------|------|
| `get_access_token(appid, secret)` | 获取 access_token |
| `upload_cover(token, image_path)` | 上传封面，返回 media_id |
| `md_to_wechat_html(md_text)` | Markdown → 公众号 HTML |
| `create_draft(token, title, digest, content, thumb_media_id)` | 创建草稿 |
| `main()` | 命令行入口 |

### Markdown 转换支持

`md_to_wechat_html()` 支持以下 Markdown 语法转换为公众号兼容 HTML：

| 语法 | 效果 |
|------|------|
| `## 标题` / `### 标题` | 小标题（18px/16px 加粗） |
| `**加粗**` | 粗体字 |
| `` `行内代码` `` | 灰底等宽字体 |
| `[文字](url)` | 超链接（蓝色） |
| `` ```语言 ``` `` | 代码栏（深色背景，含语言标签） |
| `\| col \| col \|` | 专业表格（带边框、表头底色） |
| `> 引用` | 引用块（蓝左边框） |
| `- 项目` / `1. 项目` | 无序/有序列表 |
| `---` | 分隔线 |

命令行参数：
- `--appid`：微信公众号 AppID（必填）
- `--secret`：微信公众号 AppSecret（必填）
- `--article`：文章 Markdown 文件路径（必填）
- `--cover`：封面图路径（可选）
- `--title`：覆盖文章标题（可选，默认从 Markdown 提取）
- `--digest`：覆盖摘要（可选，默认自动提取）

## 公众号编辑器兼容性要点

这些是踩坑后总结的规则，写文章时注意遵循：

### 代码块

- 公众号编辑器里 `<pre>` 和 `<ul>/<ol>/<li>` 标签**渲染异常**（`<pre>` 不保留缩进，`<li>` 会重复 bullet/数字）
- **代码块正确写法**：外层用 `<section>` 深色背景，内层用 `<code>`（不用 `<pre>`）
- 换行用 `<span style="display:block;">` 包裹每行（**不要用 `<br/>`**，会导致行间距加倍）
- 缩进用 `&nbsp;` 替代空格（`&emsp;` 太宽、`&ensp;` 太窄）
- 示例：
```html
<section style="background-color:#282c34;border-radius:4px;margin:16px 0;padding:10px 14px;">
  <span style="color:#888;font-size:12px;">bash</span>
  <code style="color:#abb2bf;font-size:13px;line-height:1.7;">
    <span style="display:block;">&nbsp;&nbsp;echo "hello"</span>
    <span style="display:block;">echo "world"</span>
  </code>
</section>
```

### 列表（有序/无序）

- **不要用 `<ul>/<ol>/<li>`**，公众号会重复渲染 bullet 和数字
- **正确写法**：用 `<p>` + 自定义符号模拟列表
  - 无序列表：`<p style="margin:6px 0;padding-left:1em;text-indent:-1em;">• 列表项</p>`
  - 有序列表：`<p style="margin:6px 0;padding-left:2em;text-indent:-2em;">1. 列表项</p>`
  - 计数器在 `md_to_wechat_html()` 中用 `ol_counter` 变量维护

### 正文长度

- 微信公众号 `content` 字段限制约 **50,000 字符**，超限会被静默截断导致格式错乱
- 脚本会在超 50,000 字符时告警并自动截断

### 样式限制

- 公众号会过滤 `font-family`、`overflow-x` 等 CSS 属性
- 不要用复杂样式，只用 `color`、`font-size`、`background-color`、`border`、`padding`、`margin`、`text-align` 等基础属性

## 参考资料

微信公众号 API 文档：
- 获取 access_token：https://developers.weixin.qq.com/doc/offiaccount/Basic_Information/Get_access_token.html
- 上传素材：https://developers.weixin.qq.com/doc/offiaccount/Asset_Management/New_temporary_materials.html
- 草稿箱 API：https://developers.weixin.qq.com/doc/offiaccount/Draft_Box/Add_draft.html
