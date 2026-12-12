#!/usr/bin/env python3
"""
eagle-refs：把 Eagle 灵感库接给 AI 的 MCP 工具（第10期 GUI 课）

AI 用它可以：
  - search_refs   按关键词、文件夹、标签、颜色搜参考图
  - get_ref       看一张参考图的原图、色板、批注和来源
  - copy_refs     把选中的参考图拷进项目文件夹
  - list_folders  看灵感库里有哪些文件夹和标签

读哪些库：
  1. 正在运行的 Eagle 当前打开的库（Eagle 自带的本机接口 127.0.0.1:41595）；
  2. 启动参数 --library 指定的 .library 文件夹（可写多次），或环境变量 EAGLE_LIBRARY。
  两边都有时一起搜。不开 Eagle、甚至没装 Eagle，也能读课上发的“10期GUI灵感库.library”。

只用 Python 自带的库，不用 pip 装任何东西。Python 3.8 以上。

启动（一般由 Codex 自动启动，不用手动跑）：
  python3 server.py --library "/路径/10期GUI灵感库.library"
自测：
  python3 server.py --library "/路径/10期GUI灵感库.library" --selftest
"""
import argparse
import base64
import glob
import json
import os
import shutil
import sys
import time
import urllib.request

SERVER_NAME = "eagle-refs"
SERVER_VERSION = "1.0.0"
EAGLE_API = "http://127.0.0.1:41595"
PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
IMAGE_LIMIT = 3 * 1024 * 1024  # 原图超过 3MB 就改发缩略图
MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}

# 搜索时的同义词：学员常说的中文 → 库里可能出现的写法
SYNONYMS = {
    "落地页": ["官网", "landing", "首页", "hero"],
    "官网": ["落地页", "landing"],
    "工作台": ["后台", "dashboard", "b端", "bento", "管理"],
    "后台": ["工作台", "dashboard", "b端"],
    "手机": ["app", "mobile", "c端", "移动"],
    "app": ["手机", "mobile"],
    "ai": ["对话", "chat", "助手", "智能"],
    "对话": ["ai", "chat"],
    "暗色": ["深色", "dark", "黑"],
    "深色": ["暗色", "dark"],
    "浅色": ["白", "light", "极简"],
    "确认卡": ["approval", "确认"],
    "空状态": ["empty", "四态"],
    "抽屉": ["drawer"],
    "看板": ["数据看板", "dashboard", "指标卡", "图表"],
    "dashboard": ["数据看板", "看板", "工作台"],
    "指标": ["指标卡", "大数字", "kpi"],
    "小组件": ["widget", "卡片", "指标卡"],
    "卡片": ["小组件", "card"],
    "控件": ["组件", "按钮", "滑杆", "开关"],
    "组件": ["控件", "组件库"],
    "车机": ["车机hmi", "hmi", "仪表"],
    "发光": ["光效", "glow", "渐变"],
    "玻璃": ["玻璃质感", "毛玻璃", "glass"],
    "渐变": ["gradient", "发光"],
    "衬线": ["衬线字", "serif"],
    "输入框": ["ai输入框", "搜索"],
    "思考": ["思考中", "ai状态", "thinking"],
    "计划": ["ai计划", "确认"],
    "中文": ["中文"],
    "crm": ["客户", "销售", "线索", "商机", "pipeline", "sales"],
    "简历": ["resume", "cv", "岗位匹配", "招聘"],
    "岗位": ["简历", "岗位匹配", "招聘", "jd"],
    "resume": ["简历", "cv"],
    "改写": ["ai改写", "rewrite", "建议"],
    "客户": ["crm", "联系人", "customer"],
    "销售": ["crm", "sales", "销售管道", "pipeline"],
    "erp": ["进销存", "库存", "采购", "财务", "inventory"],
    "库存": ["inventory", "erp", "仓库", "warehouse"],
    "订单": ["order", "电商", "erp"],
    "财务": ["finance", "账单", "会计", "erp"],
    "中台": ["中后台", "平台", "数据中台", "ai中台", "platform"],
    "agent": ["智能体", "ai员工", "ai中台", "copilot"],
    "智能体": ["agent", "ai员工"],
    "工作流": ["workflow", "流程", "节点"],
    "客服": ["support", "工单", "收件箱", "ai客服"],
    "表格": ["table", "列表"],
    "表单": ["form", "输入"],
    "登录": ["登录页", "login"],
    "设置": ["设置页", "settings"],
}

ARGS = None
_eagle_cache = {"t": 0.0, "path": None}


def log(*a):
    print("[eagle-refs]", *a, file=sys.stderr, flush=True)


# ── 读库 ─────────────────────────────────────────

def rgb_to_hex(rgb):
    if not isinstance(rgb, (list, tuple)) or len(rgb) < 3:
        return ""
    return "#{:02X}{:02X}{:02X}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


def flatten_folders(folders, prefix="", out=None):
    if out is None:
        out = {}
    for f in folders or []:
        full = f"{prefix}/{f.get('name', '未命名')}" if prefix else f.get("name", "未命名")
        if f.get("id"):
            out[f["id"]] = {"name": full, "description": f.get("description") or ""}
        flatten_folders(f.get("children"), full, out)
    return out


def running_eagle_library():
    """Eagle 开着就返回它当前库的路径；没开返回 None。结果缓存 15 秒，免得每次都等超时。"""
    now = time.time()
    if now - _eagle_cache["t"] < 15:
        return _eagle_cache["path"]
    path = None
    try:
        with urllib.request.urlopen(f"{EAGLE_API}/api/library/info", timeout=0.8) as r:
            data = json.loads(r.read().decode("utf-8"))
        if data.get("status") == "success":
            p = (data.get("data") or {}).get("library", {}).get("path") or ""
            if p and os.path.isdir(p):
                path = p
    except Exception:
        path = None
    _eagle_cache.update(t=now, path=path)
    return path


def library_paths():
    paths = []
    p = running_eagle_library()
    if p:
        paths.append((p, "Eagle 正在打开的库"))
    configured = list(ARGS.library or [])
    env = os.environ.get("EAGLE_LIBRARY", "")
    configured += [x for x in env.split(os.pathsep) if x.strip()]
    for c in configured:
        c = os.path.abspath(os.path.expanduser(c.strip()))
        if os.path.isdir(c):
            paths.append((c, "课程灵感库" if "10期" in os.path.basename(c) else "指定的库"))
        else:
            log("找不到库：", c)
    seen, out = set(), []
    for p, label in paths:
        key = os.path.realpath(p)
        if key not in seen:
            seen.add(key)
            out.append((p, label))
    return out


def load_library(lib_path, label):
    folder_map = {}
    root_meta = os.path.join(lib_path, "metadata.json")
    if os.path.exists(root_meta):
        with open(root_meta, encoding="utf-8") as f:
            folder_map = flatten_folders(json.load(f).get("folders"))
    lib_name = os.path.basename(lib_path.rstrip("/\\"))
    items = []
    for info_dir in sorted(glob.glob(os.path.join(lib_path, "images", "*.info"))):
        mpath = os.path.join(info_dir, "metadata.json")
        if not os.path.exists(mpath):
            continue
        try:
            with open(mpath, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            continue
        if meta.get("isDeleted"):
            continue
        name, ext = meta.get("name", "untitled"), (meta.get("ext") or "png").lower()
        original = os.path.join(info_dir, f"{name}.{ext}")
        if not os.path.exists(original):
            pics = [p for p in glob.glob(os.path.join(info_dir, "*.*"))
                    if not p.endswith("metadata.json") and "_thumbnail." not in p]
            original = pics[0] if pics else original
        thumbs = glob.glob(os.path.join(info_dir, "*_thumbnail.*"))
        colors = []
        for p in (meta.get("palettes") or [])[:6]:
            c = rgb_to_hex(p.get("color"))
            r = p.get("ratio")
            if c and (len(colors) < 3 or not isinstance(r, (int, float)) or r >= 1):  # 占比不到 1% 的不列
                colors.append({"hex": c, "ratio": round(r) if isinstance(r, (int, float)) else None})
        items.append({
            "id": meta.get("id") or os.path.basename(info_dir)[:-5],
            "name": name,
            "ext": ext,
            "path": original,
            "thumbnail": thumbs[0] if thumbs else "",
            "folders": [folder_map.get(fid, {}).get("name", fid) for fid in (meta.get("folders") or [])] or ["未分类"],
            "tags": meta.get("tags") or [],
            "annotation": (meta.get("annotation") or "").strip(),
            "url": meta.get("url") or "",
            "rating": meta.get("star") or meta.get("rating") or 0,
            "colors": colors,
            "size": [meta.get("width"), meta.get("height")],
            "library": lib_name,
            "source": label,
            "mtime": meta.get("modificationTime") or meta.get("mtime") or 0,
        })
    return items, folder_map


def load_all():
    items, folders = [], []
    for p, label in library_paths():
        its, fm = load_library(p, label)
        items += its
        lib_name = os.path.basename(p.rstrip("/\\"))
        for v in fm.values():
            folders.append({"library": lib_name, "name": v["name"], "description": v["description"]})
    return items, folders


# ── 搜索 ─────────────────────────────────────────

def hex_to_rgb(h):
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return None


COLOR_WORDS = {"红": "#DC2626", "橙": "#EA580C", "黄": "#EAB308", "绿": "#16A34A", "青": "#0891B2",
               "蓝": "#2563EB", "紫": "#7C3AED", "粉": "#EC4899", "黑": "#0A0A0A", "白": "#FFFFFF",
               "灰": "#9CA3AF", "米": "#F5EFE3", "棕": "#92400E"}


def color_distance(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def expand_terms(query):
    terms = []
    for t in query.lower().replace("，", " ").replace(",", " ").replace("、", " ").split():
        group = [t] + SYNONYMS.get(t, [])
        terms.append(group)
    return terms


def score_item(it, groups):
    hay = " ".join([it["name"], " ".join(it["tags"]), " ".join(it["folders"]), it["annotation"], it["url"]]).lower()
    score = 0
    for group in groups:
        hit = 0
        for i, word in enumerate(group):
            if word and word in hay:
                hit = max(hit, 3 if i == 0 else 2)
                if word in it["name"].lower() or any(word in t.lower() for t in it["tags"]):
                    hit += 1
        if hit == 0:
            # 中文长词拆开再试：比如“暗色工作台”
            if len(group[0]) >= 4 and not group[0].isascii():
                halves = [group[0][:2], group[0][2:]]
                hit = sum(1 for h in halves if h in hay)
        score += hit
    return score


def summarize(it, with_path=True):
    out = {
        "id": it["id"],
        "name": it["name"],
        "folders": it["folders"],
        "tags": it["tags"],
        "colors": " ".join(f"{c['hex']}({c['ratio']}%)" if c["ratio"] is not None else c["hex"] for c in it["colors"]),
        "note": it["annotation"],
        "url": it["url"],
        "library": it["library"],
    }
    if with_path:
        out["path"] = it["path"]
    return out


def tool_search_refs(args):
    items, _ = load_all()
    if not items:
        return text_result(no_library_hint(), error=True)
    query = (args.get("query") or "").strip()
    folder = (args.get("folder") or "").strip().lower()
    tag = (args.get("tag") or "").strip().lower()
    color = (args.get("color") or "").strip()
    limit = max(1, min(int(args.get("limit") or 8), 30))

    pool = items
    if folder:
        pool = [it for it in pool if any(folder in f.lower() for f in it["folders"])]
    if tag:
        pool = [it for it in pool if any(tag in t.lower() for t in it["tags"])]

    target = None
    if color:
        target = hex_to_rgb(COLOR_WORDS.get(color[:1], color)) if not color.startswith("#") else hex_to_rgb(color)

    groups = expand_terms(query) if query else []
    ranked = []
    for it in pool:
        s = score_item(it, groups) if groups else 1
        if groups and s == 0:
            continue
        if target:
            dists = [color_distance(target, hex_to_rgb(c["hex"])) for c in it["colors"] if hex_to_rgb(c["hex"])]
            best = min(dists) if dists else 999
            if best > 120:
                continue
            s += max(0, 3 - best / 40)
        star = 1 if "精选" in it["tags"] else 0  # 课程库里手写过批注的精选图，同分时排前面
        ranked.append((s, star, it["rating"], it["mtime"], it))
    ranked.sort(key=lambda x: (x[0], x[1], x[2], x[3]), reverse=True)
    hits = [summarize(r[-1]) for r in ranked[:limit]]

    if not hits:
        cnt = {}
        for it in items:
            for t in it["tags"]:
                cnt[t] = cnt.get(t, 0) + 1
        tags = sorted(cnt, key=lambda t: -cnt[t])[:50]  # 库大了，只列最常用的 50 个
        fl = sorted({f for it in items for f in it["folders"]})
        return text_result(
            f"没搜到。库里共 {len(items)} 张图。\n可用的文件夹：{'、'.join(fl)}\n常用的标签：{'、'.join(tags)}\n"
            "换个关键词，或者只按文件夹 / 标签搜。")
    head = f"找到 {len(ranked)} 张，按相关度列前 {len(hits)} 张。要看原图用 get_ref，传 id。"
    return text_result(head + "\n" + json.dumps(hits, ensure_ascii=False, indent=1))


def find_item(items, ref_id):
    ref_id = str(ref_id).strip()
    for it in items:
        if it["id"] == ref_id:
            return it
    for it in items:
        if ref_id and (ref_id in it["name"] or it["name"] in ref_id):
            return it
    return None


def tool_get_ref(args):
    items, _ = load_all()
    it = find_item(items, args.get("id", ""))
    if not it:
        return text_result(f"没有 id 为 {args.get('id')} 的图。先用 search_refs 搜出 id。", error=True)
    info = summarize(it)
    info["size"] = it["size"]
    content = [{"type": "text", "text": json.dumps(info, ensure_ascii=False, indent=1) +
                "\n借的时候只借色、排、形，图里的文字和 Logo 不要照抄。"}]
    want_image = args.get("include_image", True)
    pic = it["path"] if os.path.exists(it["path"]) else ""
    if pic and os.path.getsize(pic) > IMAGE_LIMIT and it["thumbnail"]:
        pic = it["thumbnail"]
    if want_image and pic and os.path.getsize(pic) <= IMAGE_LIMIT:
        ext = pic.rsplit(".", 1)[-1].lower()
        if ext in MIME:
            with open(pic, "rb") as f:
                content.append({"type": "image", "data": base64.b64encode(f.read()).decode("ascii"),
                                "mimeType": MIME[ext]})
    return {"content": content}


def tool_copy_refs(args):
    items, _ = load_all()
    ids = args.get("ids") or []
    if isinstance(ids, str):
        ids = [ids]
    dest = args.get("dest") or ""
    if not dest:
        return text_result("要给 dest：拷到哪个文件夹（用绝对路径，比如项目里的 refs 文件夹）。", error=True)
    dest = os.path.abspath(os.path.expanduser(dest))
    os.makedirs(dest, exist_ok=True)
    done, missing = [], []
    for ref_id in ids:
        it = find_item(items, ref_id)
        if not it or not os.path.exists(it["path"]):
            missing.append(str(ref_id))
            continue
        safe = "".join(c for c in it["name"] if c not in '\\/:*?"<>|').strip() or it["id"]
        target = os.path.join(dest, f"{safe}.{it['ext']}")
        shutil.copy2(it["path"], target)
        done.append({"id": it["id"], "file": target, "colors": summarize(it)["colors"], "note": it["annotation"]})
    msg = f"拷好 {len(done)} 张到 {dest}"
    if missing:
        msg += f"；找不到：{'、'.join(missing)}"
    return text_result(msg + "\n" + json.dumps(done, ensure_ascii=False, indent=1))


def tool_list_folders(args):
    items, folders = load_all()
    libs = library_paths()
    if not libs:
        return text_result(no_library_hint(), error=True)
    count = {}
    for it in items:
        for f in it["folders"]:
            count[(it["library"], f)] = count.get((it["library"], f), 0) + 1
    rows = []
    for f in folders:
        rows.append({"library": f["library"], "folder": f["name"], "count": count.get((f["library"], f["name"]), 0),
                     "description": f["description"]})
    for (lib, f), n in count.items():
        if not any(r["library"] == lib and r["folder"] == f for r in rows):
            rows.append({"library": lib, "folder": f, "count": n, "description": ""})
    tags = {}
    for it in items:
        for t in it["tags"]:
            tags[t] = tags.get(t, 0) + 1
    out = {
        "libraries": [{"path": p, "source": label} for p, label in libs],
        "total": len(items),
        "folders": rows,
        "tags": sorted(tags.items(), key=lambda x: -x[1])[:60],
    }
    return text_result(json.dumps(out, ensure_ascii=False, indent=1))


def no_library_hint():
    return ("没有可读的灵感库：Eagle 没开，也没有用 --library 指定 .library 文件夹。"
            "请打开 Eagle，或在 MCP 配置里给 server.py 加上 --library \"/路径/10期GUI灵感库.library\"。")


def text_result(text, error=False):
    r = {"content": [{"type": "text", "text": text}]}
    if error:
        r["isError"] = True
    return r


TOOLS = [
    {
        "name": "search_refs",
        "title": "搜灵感库",
        "description": ("在 Eagle 灵感库里搜界面参考图。做页面前先用它找 1–2 张参考。"
                        "query 写界面类型和风格，比如“工作台”“落地页 暗色”“AI 确认卡”“手机 卡片”。"
                        "返回每张图的 id、文件夹、标签、色板色号、批注（好在哪、借什么）、来源网址和原图路径。"),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "关键词，空格分开。可以留空，只按文件夹、标签或颜色筛"},
                "folder": {"type": "string", "description": "只在名字包含这几个字的文件夹里找，比如“工作台”"},
                "tag": {"type": "string", "description": "只找带这个标签的，比如“暗色极客”“精选”"},
                "color": {"type": "string", "description": "按主色找：色号如 #10B981，或一个字如 蓝、绿、黑、米"},
                "limit": {"type": "integer", "description": "最多返回几张，默认 8"},
            },
        },
    },
    {
        "name": "get_ref",
        "title": "看一张参考图",
        "description": "按 id 取一张参考图：返回原图（AI 能直接看到）、色板、批注和来源。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "search_refs 返回的 id，也可以写图的名字"},
                "include_image": {"type": "boolean", "description": "要不要带上图片本身，默认要"},
            },
            "required": ["id"],
        },
    },
    {
        "name": "copy_refs",
        "title": "把参考图拷进项目",
        "description": "把选中的参考图拷到项目里的某个文件夹（比如 refs），方便网页引用或交作业时附上参考清单。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ids": {"type": "array", "items": {"type": "string"}, "description": "要拷的图的 id 列表"},
                "dest": {"type": "string", "description": "目标文件夹，用绝对路径"},
            },
            "required": ["ids", "dest"],
        },
    },
    {
        "name": "list_folders",
        "title": "看灵感库目录",
        "description": "列出正在读的灵感库、每个文件夹有几张图、有哪些标签。不知道搜什么时先看这个。",
        "inputSchema": {"type": "object", "properties": {}},
    },
]
HANDLERS = {"search_refs": tool_search_refs, "get_ref": tool_get_ref, "copy_refs": tool_copy_refs,
            "list_folders": tool_list_folders}

INSTRUCTIONS = ("Eagle 灵感库。做界面前先 search_refs 找 1–2 张参考，用 get_ref 看原图和色板，"
                "按“借色、借排、借形、去皮”借用，不照抄图里的文字和 Logo；交付时告诉用户借了哪张。")


# ── MCP 协议（stdio，一行一条 JSON） ────────────────

def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    params = msg.get("params") or {}
    if mid is None:
        return None  # 通知，不用回
    if method == "initialize":
        asked = params.get("protocolVersion")
        return ok(mid, {
            "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "title": "Eagle 灵感库", "version": SERVER_VERSION},
            "instructions": INSTRUCTIONS,
        })
    if method == "ping":
        return ok(mid, {})
    if method == "tools/list":
        return ok(mid, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        fn = HANDLERS.get(name)
        if not fn:
            return err(mid, -32602, f"没有这个工具：{name}")
        try:
            return ok(mid, fn(params.get("arguments") or {}))
        except Exception as e:
            log("出错：", repr(e))
            return ok(mid, text_result(f"工具出错了：{e}", error=True))
    if method in ("resources/list", "prompts/list"):
        return ok(mid, {method.split("/")[0]: []})
    return err(mid, -32601, f"不支持的方法：{method}")


def ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def err(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def serve():
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    log("已启动，读这些库：", [p for p, _ in library_paths()] or "（暂时没有）")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            sys.stdout.write(json.dumps(err(None, -32700, "不是合法的 JSON")) + "\n")
            sys.stdout.flush()
            continue
        batch = msg if isinstance(msg, list) else [msg]
        replies = [r for r in (handle(m) for m in batch) if r is not None]
        for r in replies:
            sys.stdout.write(json.dumps(r, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def selftest():
    libs = library_paths()
    print("读到的库：", libs or "没有")
    items, _ = load_all()
    print(f"共 {len(items)} 张图")
    r = tool_search_refs({"query": "工作台", "limit": 3})
    print(r["content"][0]["text"][:800])
    if items:
        g = tool_get_ref({"id": items[0]["id"]})
        print("get_ref 返回：", [c["type"] for c in g["content"]])
    print("自测完成" if items else "自测失败：没有读到图")


def main():
    global ARGS
    ap = argparse.ArgumentParser(description="Eagle 灵感库 MCP 工具")
    ap.add_argument("--library", action="append", help="Eagle 的 .library 文件夹路径，可写多次")
    ap.add_argument("--selftest", action="store_true", help="不启动服务，只检查能不能读到库")
    ARGS = ap.parse_args()
    if ARGS.selftest:
        selftest()
    else:
        serve()


if __name__ == "__main__":
    main()
