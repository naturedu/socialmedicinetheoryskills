"""在技能文件夹或其他目录离线查询研究卡，Python 3.9+，只使用标准库。"""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
SEARCH = ("name", "en", "tags", "group", "question", "mechanism", "need",
          "use", "observe", "boundary", "source")
LEVELS = ("个体", "团队", "组织", "组织间", "政策", "社会")


def cards():
    html = (ROOT / "assets/atlas.html").read_text(encoding="utf-8")
    data = html.split('<script id="data" type="application/json">', 1)[1]
    return json.loads(data.split("</script>", 1)[0])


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


def main():
    items = cards()
    p = argparse.ArgumentParser(description="按编号、关键词、主题、层次和类型检索。多个关键词须同时命中。")
    p.add_argument("terms", nargs="*", help="如 003 010，或 家庭医生 履约")
    p.add_argument("--group", type=str.upper, choices=sorted({c["group"][0] for c in items}))
    p.add_argument("--level", choices=LEVELS)
    p.add_argument("--type", choices=sorted({c["type"] for c in items}))
    output = p.add_mutually_exclusive_group()
    output.add_argument("--full", action="store_true", help="显示完整卡片")
    output.add_argument("--json", action="store_true", help="输出结构化结果")
    a = p.parse_args()
    found = find(items, a.terms, a.group, a.level, a.type)
    if a.json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
    elif not found:
        print("未匹配。可减少关键词、检查编号或取消筛选。", file=sys.stderr)
    else:
        for c in found:
            path = Path("references/cards") / (c["id"] + ".md")
            if a.full:
                print((ROOT / path).read_text(encoding="utf-8"))
            else:
                print(c["id"], c["name"], "·", c["group"], "·", c["level"], "·", c["type"])
                print(" ", c["need"], path.as_posix())
    return 0 if found else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
