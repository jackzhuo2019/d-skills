#!/usr/bin/env python3
"""
微信公众号草稿自动发布脚本
用法：python publish.py --appid <AppID> --secret <AppSecret> --article <文章.md> [--cover <封面图>] [--title <标题>] [--digest <摘要>]
"""

import argparse
import json
import os
import re
import requests
import sys


# ─────────────────────────────────────────────
# 配置
# ─────────────────────────────────────────────
ACCESS_TOKEN_CACHE = {}


def get_access_token(appid, secret, force_refresh=False):
    """获取 access_token（带内存缓存，有效期内的不重复请求）"""
    cache_key = f"{appid}:{secret}"
    if not force_refresh and cache_key in ACCESS_TOKEN_CACHE:
        return ACCESS_TOKEN_CACHE[cache_key]

    url = "https://api.weixin.qq.com/cgi-bin/token"
    params = {
        "grant_type": "client_credential",
        "appid": appid,
        "secret": secret,
    }
    resp = requests.get(url, params=params, timeout=10)
    data = resp.json()
    if "access_token" not in data:
        raise Exception(f"获取 access_token 失败：{data}")
    token = data["access_token"]
    ACCESS_TOKEN_CACHE[cache_key] = token
    return token


def upload_cover(token, image_path):
    """上传封面图，返回 media_id"""
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"封面图不存在：{image_path}")

    url = f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={token}&type=image"
    with open(image_path, "rb") as f:
        files = {"media": f}
        resp = requests.post(url, files=files, timeout=30)
    data = resp.json()
    if "media_id" not in data:
        raise Exception(f"封面上传失败：{data}")
    return data["media_id"]


def _escape_html(text):
    """转义 HTML 敏感字符（用于代码块等不应被浏览器解析的地方）"""
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    text = text.replace('"', "&quot;")
    return text


def _inline_format(text):
    """处理行内格式：加粗、行内代码、链接（不使用 font-family，微信会过滤）"""
    code_blocks = []

    def _save_code(m):
        code_blocks.append(m.group(1))
        return f"\x00CODE{len(code_blocks) - 1}\x00"

    text = re.sub(r"`([^`]+?)`", _save_code, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2" style="color:#576b95;">\1</a>', text)

    for i, code in enumerate(code_blocks):
        escaped = _escape_html(code)
        text = text.replace(
            f"\x00CODE{i}\x00",
            f'<code style="background-color:#f0f0f0;padding:2px 4px;border-radius:2px;font-size:14px;">{escaped}</code>',
        )

    return text


def md_to_wechat_html(md_text):
    """
    将 Markdown 转为公众号兼容的 HTML。
    支持：代码块、表格、引用、列表、标题、分页线、加粗、行内代码、链接。
    返回 (title, html) 元组。
    """
    lines = md_text.split("\n")

    # ── 提取标题（第一个 # 行） ──
    title = ""
    for idx, line in enumerate(lines):
        if line.startswith("# ") and not line.startswith("## "):
            title = line[2:].strip()
            break
    if not title:
        title = "公众号文章"

    # ── 逐行解析 ──
    html_parts = []
    i = 0
    in_list = False
    list_type = None

    # 表格 / 代码块临时缓冲区
    table_lines = []
    code_lines = []
    code_lang = ""
    in_code_block = False

    # ── 列表计数器（用于有序列表编号） ──
    ol_counter = 0

    def flush_list():
        nonlocal in_list, list_type, ol_counter
        if in_list:
            # 微信编辑器对 <ul>/<ol>/<li> 渲染异常（重复 bullet），
            # 改用 <p> + 自定义符号，不使用原生列表标签
            in_list = False
            list_type = None
            ol_counter = 0

    def is_table_sep(line):
        """检查是否为表格分割行，如 | --- | :--- | ---: |"""
        return bool(re.match(r"^\|[\s\-:|]+\|$", line))

    def flush_table():
        nonlocal table_lines
        if not table_lines:
            return
        # 分类：header / separator / data
        header_cells = None
        alignments = []
        data_rows = []

        for row in table_lines:
            if is_table_sep(row):
                # 分隔行 → 解析对齐
                parts = row.strip("|").split("|")
                for c in parts:
                    c = c.strip()
                    if c.startswith(":") and c.endswith(":"):
                        alignments.append("center")
                    elif c.endswith(":"):
                        alignments.append("right")
                    else:
                        alignments.append("left")
            elif header_cells is None:
                header_cells = [c.strip() for c in row.strip("|").split("|")]
            else:
                data_rows.append([c.strip() for c in row.strip("|").split("|")])

        if header_cells is None:
            table_lines = []
            return

        html = '<table style="border-collapse:collapse;width:100%;margin:16px 0;font-size:14px;">'
        html += '<tbody>'
        # 表头行
        html += '<tr>'
        for ci, cell in enumerate(header_cells):
            a = alignments[ci] if ci < len(alignments) else "left"
            cell_html = _inline_format(cell)
            html += f'<th style="border:1px solid #ddd;padding:8px 10px;text-align:{a};background-color:#f5f5f5;color:#333;font-weight:bold;">{cell_html}</th>'
        html += '</tr>'
        # 数据行
        for row in data_rows:
            html += '<tr>'
            for ci, cell in enumerate(row):
                a = alignments[ci] if ci < len(alignments) else "left"
                cell_html = _inline_format(cell)
                html += f'<td style="border:1px solid #ddd;padding:8px 10px;text-align:{a};color:#555;">{cell_html}</td>'
            html += '</tr>'
        html += '</tbody></table>'
        html_parts.append(html)
        table_lines = []

    def flush_code():
        nonlocal code_lines, code_lang
        if not code_lines:
            return
        # 微信兼容写法：不用 font-family，section 前置语言标签
        if code_lang:
            lang_tag = f'<span style="color:#888;font-size:12px;">{code_lang}</span>\n'
        else:
            lang_tag = ""
        code_text = "\n".join(code_lines)
        escaped = _escape_html(code_text)
        # 关键：微信 <pre> 不保留换行和缩进，必须显式处理
        # 每行前缩进用 &nbsp; 替代空格；每行用 <span style="display:block"> 换行（<br/> 会多出空行）
        br_lines = []
        for cl in code_text.split("\n"):
            # 行首缩进：每 1 空格 → 1 个 &nbsp;
            indent = ""
            stripped = cl
            if len(cl) != len(cl.lstrip(" ")):
                leading_spaces = len(cl) - len(cl.lstrip(" "))
                indent = "&nbsp;" * leading_spaces
                stripped = cl[leading_spaces:]
            br_lines.append(indent + _escape_html(stripped))
        body_html = "".join(f'<span style="display:block;">{line}</span>' for line in br_lines)
        html = (
            f'<section style="background-color:#282c34;border-radius:4px;margin:16px 0;padding:10px 14px;">'
            f'{lang_tag}'
            f'<code style="color:#abb2bf;font-size:13px;line-height:1.7;">{body_html}</code>'
            f'</section>'
        )
        html_parts.append(html)
        code_lines = []
        code_lang = ""

    def is_table_row(line):
        """检查是否为表格数据行（不含分隔行）"""
        if not line.startswith("|") or not line.endswith("|"):
            return False
        return not is_table_sep(line)

    while i < len(lines):
        line = lines[i]

        # ── 跳过标题行 ──
        if line.startswith("# ") and not line.startswith("## "):
            i += 1
            continue

        # ── 代码块 (```) ──
        if line.strip().startswith("```"):
            if in_code_block:
                # 代码块结束
                flush_code()
                in_code_block = False
            else:
                # 代码块开始
                flush_list()
                flush_table()
                code_lang = line.strip()[3:].strip()
                in_code_block = True
            i += 1
            continue

        if in_code_block:
            code_lines.append(line)
            i += 1
            continue

        # ── 表格（数据行或分割行） ──
        if line.startswith("|") and line.endswith("|"):
            flush_list()
            # 表格中：数据行 or 分割行 → 统统暂存，由 flush_table 统一处理
            if not table_lines:
                table_lines.append(line)
            else:
                table_lines.append(line)
            # peek next line: 如果还是表格行/分割行，继续暂存
            if i + 1 < len(lines) and (lines[i + 1].startswith("|") and lines[i + 1].endswith("|")):
                i += 1
                continue
            else:
                flush_table()
                i += 1
                continue

        # ── 如果之前有缓存的表格行（到达非表格行），先 flush ──
        if table_lines:
            flush_table()

        # ── 引用块 (> ) ──
        if line.startswith("> "):
            flush_list()
            text = line[2:].strip()
            text = _inline_format(text)
            html_parts.append(
                f'<blockquote style="margin:12px 0;padding:8px 16px;border-left:4px solid #576b95;background-color:#f7f8fa;font-size:14px;"><p style="margin:0;">{text}</p></blockquote>'
            )
            i += 1
            continue

        # ── 小标题 ## ──
        if line.startswith("## "):
            flush_list()
            text = line[3:].strip()
            text = _inline_format(text)
            html_parts.append(f'<h2 style="margin:24px 0 12px;font-size:18px;font-weight:bold;">{text}</h2>')
            i += 1
            continue

        # ── 三级标题 ### ──
        if line.startswith("### "):
            flush_list()
            text = line[4:].strip()
            text = _inline_format(text)
            html_parts.append(f'<h3 style="margin:20px 0 10px;font-size:16px;font-weight:bold;">{text}</h3>')
            i += 1
            continue

        # ── 分隔线 ──
        if re.match(r"^---+$", line.strip()):
            flush_list()
            html_parts.append('<hr style="border:none;border-top:1px solid #eee;margin:24px 0;">')
            i += 1
            continue

        # ── 无序列表 ──
        if re.match(r"^\s*[-*]\s+", line):
            if not in_list or list_type != "ul":
                flush_list()
                in_list = True
                list_type = "ul"
            text = re.sub(r"^\s*[-*]\s+", "", line)
            text = _inline_format(text)
            # 使用 <p> + • 符号，不用 <ul><li>（微信会重复渲染 bullet）
            html_parts.append(f'<p style="margin:6px 0;padding-left:1em;text-indent:-1em;">• {text}</p>')
            i += 1
            continue

        # ── 有序列表 ──
        if re.match(r"^\s*\d+\.\s+", line):
            if not in_list or list_type != "ol":
                flush_list()
                ol_counter = 0
                in_list = True
                list_type = "ol"
            text = re.sub(r"^\s*\d+\.\s+", "", line)
            text = _inline_format(text)
            ol_counter += 1
            # 使用 <p> + 数字，不用 <ol><li>
            html_parts.append(f'<p style="margin:6px 0;padding-left:2em;text-indent:-2em;">{ol_counter}. {text}</p>')
            i += 1
            continue

        # ── 结束列表（列表后空行） ──
        if in_list and line.strip() == "":
            flush_list()
            html_parts.append("<br/>")
            i += 1
            continue

        # ── 空行 → 段落分隔 ──
        if line.strip() == "":
            flush_list()
            html_parts.append("<br/>")
            i += 1
            continue

        # ── 普通段落 ──
        flush_list()
        line_fmt = _inline_format(line)
        html_parts.append(f'<p style="margin:8px 0;">{line_fmt}</p>')
        i += 1

    # ── 收尾 ──
    flush_list()
    flush_table()
    flush_code()

    content_html = "\n".join(html_parts)
    return title, content_html


def generate_digest(md_text, max_len=20):
    """从文章开头提取摘要（默认限制 20 中文字符，适配未认证订阅号）"""
    lines = md_text.strip().split("\n")
    content_lines = []
    started = False
    for line in lines:
        if line.startswith("# "):
            started = True
            continue
        if not started:
            continue
        if line.startswith("## "):
            break
        if line.strip() and not line.startswith("#"):
            # 去掉加粗标记
            clean = re.sub(r"\*\*(.+?)\*\*", r"\1", line.strip())
            content_lines.append(clean)
        if content_lines and line.strip() == "":
            break

    digest = "".join(content_lines)
    if len(digest) > max_len:
        digest = digest[:max_len]
    return digest


def create_draft(token, title, digest, content_html, thumb_media_id):
    """
    创建草稿，返回 API 响应 dict。
    关键：使用 ensure_ascii=False + UTF-8 编码，防止中文变 \\uXXXX。
    """
    article = {
        "title": title,
        "author": "",
        "digest": digest,
        "content": content_html,
        "content_source_url": "",
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
    }
    body = {"articles": [article]}

    url = f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}"
    # 关键：手动序列化，确保中文不被转义
    body_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    resp = requests.post(url, data=body_bytes, headers=headers, timeout=15)
    return resp.json()


def main():
    parser = argparse.ArgumentParser(description="微信公众号草稿自动发布")
    parser.add_argument("--appid", required=True, help="微信公众号 AppID")
    parser.add_argument("--secret", required=True, help="微信公众号 AppSecret")
    parser.add_argument("--article", required=True, help="文章 Markdown 文件路径")
    parser.add_argument("--cover", default=None, help="封面图路径（可选）")
    parser.add_argument("--title", default=None, help="覆盖文章标题（可选）")
    parser.add_argument("--digest", default=None, help="覆盖摘要（可选）")
    parser.add_argument("--digest-len", type=int, default=20, help="摘要最大长度（字符，默认 20）")
    args = parser.parse_args()

    print("=" * 60)
    print("  微信公众号草稿自动发布")
    print("=" * 60)

    # 1. 获取 access_token
    print("\n[1/4] 正在获取 access_token ...")
    try:
        token = get_access_token(args.appid, args.secret)
        print(f"  [OK] access_token 获取成功")
    except Exception as e:
        print(f"  [FAIL] {e}")
        sys.exit(1)

    # 2. 读取并转换文章
    print("\n[2/4] 正在读取并转换文章 ...")
    try:
        with open(args.article, "r", encoding="utf-8") as f:
            md_text = f.read()
        title, content_html = md_to_wechat_html(md_text)
        if args.title:
            title = args.title
        # 标题安全截断（适配各种公众号限制，默认 64）
        if len(title) > 64:
            title = title[:64]
        digest = args.digest if args.digest else generate_digest(md_text, max_len=args.digest_len)
        print(f"  [OK] 标题: {title}")
        print(f"  [OK] 摘要: {digest}")
        print(f"  [OK] 正文 HTML 长度: {len(content_html)} 字符")
        # 微信公众号正文（含 HTML 标签/排版代码）整体上限约 5 万字符，超过会发布失败
        MAX_CONTENT_LEN = 50000
        if len(content_html) > MAX_CONTENT_LEN:
            print(f"  [WARN] 正文超 {MAX_CONTENT_LEN} 字符限制（{len(content_html)}），将截断！")
            # 在最后一个完整段落处截断
            trunc_at = content_html.rfind("</p>", 0, MAX_CONTENT_LEN)
            if trunc_at > 0:
                content_html = content_html[:trunc_at + 4]  # include </p>
            else:
                content_html = content_html[:MAX_CONTENT_LEN]
            print(f"  [WARN] 截断后长度: {len(content_html)} 字符")
    except Exception as e:
        print(f"  [FAIL] {e}")
        sys.exit(1)

    # 3. 上传封面
    thumb_media_id = ""
    if args.cover:
        print("\n[3/4] 正在上传封面图 ...")
        try:
            thumb_media_id = upload_cover(token, args.cover)
            print(f"  [OK] 封面上传成功，media_id: {thumb_media_id}")
        except Exception as e:
            print(f"  [FAIL] 封面上传失败：{e}")
            print("  [WARN] 将继续创建草稿（无封面）")
    else:
        print("\n[3/4] 未提供封面图，跳过上传")
        print("  [WARN] 草稿将无封面，请登录后台手动上传")

    # 4. 创建草稿
    print("\n[4/4] 正在创建草稿 ...")
    try:
        result = create_draft(token, title, digest, content_html, thumb_media_id)
    except Exception as e:
        print(f"  [FAIL] 请求异常: {e}")
        sys.exit(1)

    if "media_id" in result:
        print("\n" + "=" * 60)
        print(f"  [SUCCESS] 草稿创建成功！")
        print(f"  草稿 media_id : {result['media_id']}")
        print(f"  标题          : {title}")
        print(f"  摘要          : {digest}")
        if thumb_media_id:
            print(f"  封面 media_id: {thumb_media_id}")
        print(f"\n  请登录 mp.weixin.qq.com → 草稿箱 查看")
        print("=" * 60)
        # 保存结果
        result_file = os.path.join(os.path.dirname(args.article), "publish_result.json")
        with open(result_file, "w", encoding="utf-8") as f:
            json.dump({
                "status": "success",
                "draft_media_id": result["media_id"],
                "title": title,
                "digest": digest,
                "cover_media_id": thumb_media_id,
            }, f, ensure_ascii=False, indent=2)
        print(f"\n  结果已保存至: {result_file}")
        sys.exit(0)
    else:
        print("\n" + "=" * 60)
        print(f"  [FAIL] 创建草稿失败")
        print(f"  错误: {json.dumps(result, ensure_ascii=False)}")
        print("=" * 60)
        sys.exit(1)


if __name__ == "__main__":
    main()
