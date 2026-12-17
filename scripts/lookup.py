"""在技能文件夹或其他目录离线查询研究卡，Python 3.9+，只使用标准库。"""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SEARCH = ("name", "en", "tags", "group", "question", "mechanism", "need",
          "use", "observe", "boundary", "source")
LEVELS = ("个体", "团队", "组织", "组织间", "政策", "社会")
ARCHIVE = ROOT / "assets/socialmedicineskills.zip"
INDEX = "socialmedicineskills/assets/data/learning-110.json"
STUDIES = {"P": "papers", "L": "literature", "D": "degrees"}
LABELS = {"papers": "实证导读", "literature": "文献题录", "degrees": "博士论文题录"}


def json_block(block):
    """只读取图谱中指定的 JSON 数据，不运行网页脚本。"""
    path = ROOT / "docs/index.html"
    if not path.is_file() and block == "data":
        path = ROOT / "assets/atlas.html"
    html = path.read_text(encoding="utf-8")
    opening = re.search(r"""<script\b[^>]*\bid\s*=\s*["']""" + re.escape(block)
                        + r"""["'][^>]*>""", html, re.I)
    end = html.find("</script>", opening.end()) if opening else -1
    if end < 0:
        raise ValueError(f"{path.name} 中缺少 {block} 数据段")
    return json.loads(html[opening.end():end])


def cards():
    return json_block("data")


def library():
    with ZipFile(ARCHIVE, "r") as archive:
        return json.loads(archive.read(INDEX))


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold().strip()


def compact(text):
    return re.sub(r"[\s·.\-–—_/()]+", "", normalize(text))


def find(items, terms, group=None, level=None, kind=None):
    """多个编号取并集，关键词与筛选条件取交集。"""
    tokens = [s for s in re.split(r"[\s,、;]+", normalize(" ".join(terms))) if s]
    ids = {s.zfill(3) for s in tokens if re.fullmatch(r"[0-9]{1,3}", s)}
    words = [s for s in tokens if not re.fullmatch(r"[0-9]{1,3}", s) and compact(s)]

    def matches(c, word):
        if re.fullmatch(r"[a-z]{1,3}", word):
            return any(re.search(r"(?<![a-z])" + word + r"(?![a-z])", normalize(c[f]))
                       for f in SEARCH if f != "group")
        key = compact(word)
        return any(key in compact(c[f]) for f in SEARCH)

    return [c for c in items if (not ids or c["id"] in ids)
            and (not group or c["group"].split()[0] == group)
            and (not level or level in c["level"].split("、"))
            and (not kind or c["type"] == kind)
            and all(matches(c, w) for w in words)]


def study(index, ref):
    """P/L/D 后接各自原始列表中的零基下标，保留博士论文原有 id。"""
    if not re.fullmatch(r"[PLD][0-9]+", ref):
        raise ValueError(f"关联研究编号无效 {ref}")
    section = STUDIES[ref[0]]
    number = int(ref[1:])
    if number >= len(index[section]):
        raise ValueError(f"关联研究编号越界 {ref}")
    return dict(index[section][number], ref=ref, collection=section)


def packets(items, links, index):
    by_id = {m["id"]: m for m in index["cards"]}
    results = []
    for card in items:
        link = links[card["id"]]
        method_ids = link["methods"]
        if len(method_ids) != 2 or len(set(method_ids)) != 2:
            raise ValueError(f'{card["id"]} 需关联两张不同的方法卡')
        methods = [{k: by_id[mid][k] for k in
                    ("id", "title", "data", "steps", "check", "deliverable")}
                   for mid in method_ids]
        results.append({**card, **link, "method_ids": method_ids, "methods": methods,
                        "study_id": link["study"], "study": study(index, link["study"])})
    return results


def search_library(index, section, terms):
    """同库编号可并查，另给的主题词须逐个匹配。"""
    tokens = [t for t in re.split(r"[\s,、;]+", normalize(" ".join(terms))) if t]
    prefix = next((k for k, v in STUDIES.items() if v == section), "")
    if prefix:
        refs = {t for t in tokens if re.fullmatch(prefix.lower() + r"\d+", t)}
    else:
        known_ids = {normalize(m["id"]) for m in index["cards"]}
        refs = set(tokens) & known_ids
    keys = [compact(t) for t in tokens if t not in refs]
    results = []
    for i, item in enumerate(index[section]):
        ref = f"{prefix}{i}" if prefix else item["id"]
        if refs and normalize(ref) not in refs:
            continue
        # 避免因长链接、附带文献或相关卡片的关键词误命中。
        fields = [v for k, v in item.items() if k not in
                  ("url", "extraUrl", "refs", "related", "papers")]
        corpus = compact(str(fields))
        if all(key in corpus for key in keys):
            results.append(dict(item, ref=ref, collection=section))
    return results


def manuals(terms, full=False):
    """检索原包的 Markdown 文件名和正文。只在内存读取，禁止写出成员。"""
    words = [normalize(s).replace("\\", "/") for s in terms if s.strip()]
    exact = {w.removeprefix("socialmedicineskills/") for w in words if w.endswith(".md")}
    words = [w for w in words if not w.endswith(".md")]
    results = []
    with ZipFile(ARCHIVE, "r") as archive:
        for path in archive.namelist():
            if not path.casefold().endswith(".md"):
                continue
            name = path.removeprefix("socialmedicineskills/")
            if exact and normalize(name) not in exact:
                continue
            text = archive.read(path).decode("utf-8-sig")
            body_words = [w for w in words if w not in normalize(name)]
            body = normalize(text)
            if not all(w in body for w in body_words):
                continue
            lines = text.splitlines()
            first = next((i for i, s in enumerate(lines)
                          if any(w in normalize(s) for w in body_words)), 0)
            row = {"path": name, "line": first + 1,
                   "snippet": lines[first][:220] if lines else ""}
            if full:
                row["text"] = text
            results.append(row)
    return sorted(results, key=lambda x: (not all(w in normalize(x["path"]) for w in words),
                                          len(x["path"]), x["path"]))


def print_method(m):
    print(f'{m["id"]} {m["title"]}')
    print("  所需资料　" + m["data"])
    for step in m["steps"]:
        print("  · " + step)
    print("  核查　" + m["check"])
    print("  产出　" + m["deliverable"])


def print_study(row, full=False):
    label = LABELS[row["collection"]]
    meta = " · ".join(str(x) for x in (row.get("author"), row.get("year"),
                                      row.get("journal") or row.get("school")) if x)
    print(f'{row["ref"]} {label}　{row["title"]}')
    print(" ", meta)
    if row.get("url"):
        print(" ", row["url"])
    if full and row.get("caseText"):
        print(" ", row["caseText"])


def print_packet(row):
    print(f'\n## {row["id"]} {row["name"]} · {row["en"]}')
    print(f'{row["group"]} · {row["level"]} · {row["type"]}')
    for label, field in (("研究问题", "question"), ("适用条件", "fit"),
                         ("必要性", "need"), ("实用性", "use"), ("概念路径", "path"),
                         ("核心机制", "mechanism"), ("观察与取证", "observe"),
                         ("边界与竞争解释", "boundary"), ("来源署名", "author"),
                         ("来源文献", "work")):
        print(label + "　" + row[field])
    print(row["url"])
    print("\n### 方法卡取证提示")
    for m in row["methods"]:
        print_method(m)
    print("\n### 关联研究（供借鉴，不据此认定原文采用该理论）")
    print_study(row["study"], full=True)
    print("借鉴点　" + row["note"])
    print("\n### 论文论证示例\n" + row["paper"])
    print("\n### 标书设计示例\n" + row["grant"])


def main():
    p = argparse.ArgumentParser(description="离线检索理论、研究方法及文献。多个关键词须同时命中。")
    p.add_argument("terms", nargs="*", help="如 003 010，或 家庭医生 履约")
    p.add_argument("--group", type=str.upper, choices=list("ABCDEFGHIJKL"))
    p.add_argument("--level", choices=LEVELS)
    p.add_argument("--type", choices="理论 视角 框架 模型 研究领域 实践方法 待辨析".split())
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--packet", action="store_true", help="含适用性、方法、研究线索、论文与标书示例")
    mode.add_argument("--library", choices=["cards", *STUDIES.values()],
                      help="查询原技能的方法卡、实证导读、题录或博士论文，如 --library papers P4")
    mode.add_argument("--manual", action="store_true", help="用相对路径精确读取 .md，或按文件名及正文关键词搜索")
    p.add_argument("--full", action="store_true", help="展开卡片、研究导读或手册全文")
    p.add_argument("--json", action="store_true", help="输出结构化结果")
    a = p.parse_intermixed_args()
    if (a.library or a.manual) and (a.group or a.level or a.type):
        p.error("--group、--level 和 --type 仅用于理论检索")
    try:
        if a.library:
            found = search_library(library(), a.library, a.terms)
        elif a.manual:
            found = manuals(a.terms, a.full)
        else:
            found = find(cards(), a.terms, a.group, a.level, a.type)
            if found and a.packet:
                found = packets(found, json_block("links"), library())
    except (BadZipFile, OSError, ValueError, KeyError) as exc:
        p.error(f"无法读取本地资料，请检查技能文件是否完整。{exc}")
    if a.json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
    elif not found:
        print("未匹配。可减少关键词、检查编号或取消筛选。", file=sys.stderr)
    else:
        for c in found:
            if a.packet:
                print_packet(c)
            elif a.manual:
                print(f'{c["path"]} · 第 {c["line"]} 行')
                print(c["text"] if a.full else c["snippet"])
            elif a.library == "cards":
                if a.full:
                    print_method(c)
                else:
                    print(c["id"], c["title"], "·", c["question"])
            elif a.library:
                print_study(c, a.full)
            else:
                path = Path("references/cards") / (c["id"] + ".md")
                if a.full:
                    print((ROOT / path).read_text(encoding="utf-8"))
                else:
                    print(c["id"], c["name"], "·", c["group"], "·", c["level"], "·", c["type"])
                    print(" ", c["need"], path.as_posix())
    return 0 if found else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
