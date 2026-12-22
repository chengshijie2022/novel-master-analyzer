#!/usr/bin/env python3
"""
scan_ability_mentions.py - 扫描小说文本，输出能力名命中候选清单（供精读标注前查漏）。

两种模式:
  A. 指定能力名清单: --names 烈火诀,御风步,天眼通
     逐词统计命中章节、次数与上下文片段，输出候选段落供确认建档。
  B. 自动候选: 不传 --names，按能力后缀词（诀/功/术/神通/魔法/阵法/符…）
     聚合高频疑似能力名，输出候选频次表，人工确认后再回 A 模式复扫。

用法:
    python scan_ability_mentions.py --input 小说.txt
    python scan_ability_mentions.py --input 章节目录 --names 烈火诀,御风步 --out 候选.md
    python scan_ability_mentions.py --input 小说.txt --csv 候选.csv --context 2

参数:
    --input   TXT/MD 文件或目录（目录递归扫描 .txt/.md）
    --names   逗号分隔的能力名清单（可选；省略则自动候选模式）
    --out     Markdown 报告输出路径（默认 stdout）
    --csv     可选，同时导出 CSV
    --context 命中点前后保留的句子数（默认 2）
    --top     自动候选模式输出前 N 个（默认 50）
    --encoding 文本编码（默认自动尝试 utf-8 / gbk）
"""

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

# 章节标题：第 X 章 / 第X回 / Chapter N
CHAPTER_RE = re.compile(
    r"^\s*(?:第\s*[0-9一二三四五六七八九十百千零两]+\s*[章回卷节]|Chapter\s+\d+)[^\n]*",
    re.IGNORECASE,
)

# 句子切分（中文句读 + 换行）
SENT_SPLIT_RE = re.compile(r"[。！？!?\n]+")

# 自动候选后缀（多字词优先；单字词作补充并收紧长度）
SUFFIX_MULTI = [
    "神通", "法术", "魔法", "武技", "招式", "剑法", "刀法", "拳法", "掌法",
    "身法", "步法", "轻功", "秘术", "禁术", "心法", "功法", "神功", "诀", "阵法",
    "大阵", "符箓", "符咒", "丹术", "召唤", "异能", "光环", "技能", "咒语",
    "印法", "剑诀", "刀诀", "遁术", "幻术", "禁制", "护体罡气", "步", "式",
]
SUFFIX_SINGLE = ["功", "术", "招", "咒", "印", "符", "法"]

# 单字后缀误命中过滤：这些泛用词不立为候选
NOISE = {"方法", "法术", "法则", "法律", "算法", "技术", "艺术", "魔术", "数术", "学术"}

# 前缀截断边界：代词/介词/助词/动词/副词等非名词性字符，遇到即停止向左取字
BOUNDARY_CHARS = set(
    "他她它我你其这那上下中里内前后是了过着地得道招记传给向从把被让又却便就"
    "已正在将要能可会出入起开发打拍逼退听闻说讲修炼运转使用施展成获得掌握学"
    "会见曾刚才即乃遂亦且而与及或因为所以之乎焉哉一招道式番遍次顿场点"
)

CN_RE = re.compile(r"[一-龥]")


def trim_prefix(prefix: str) -> str:
    """从紧贴后缀的位置向左截取名词性前缀；遇边界字截断。"""
    chars = CN_RE.findall(prefix)
    kept = []
    for ch in reversed(chars):
        if ch in BOUNDARY_CHARS:
            break
        kept.append(ch)
    result = "".join(reversed(kept))
    # 去掉残留的孤立字头（门/户等）
    if len(result) == 1 and result[0] in "门户派":
        return ""
    return result


def read_text(path: Path, encoding: str | None) -> str:
    encodings = [encoding] if encoding else ["utf-8", "gbk", "utf-16"]
    for enc in encodings:
        try:
            return path.read_text(encoding=enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def split_chapters(text: str):
    """返回 [(chapter_title, [sentence, ...]), ...]"""
    chapters = []
    current_title = "未分章"
    current = []
    for line in text.splitlines():
        if CHAPTER_RE.match(line):
            if current:
                chapters.append((current_title, current))
            current_title = line.strip()
            current = []
        else:
            current.append(line)
    if current:
        chapters.append((current_title, current))

    result = []
    for title, lines in chapters:
        sentences = []
        for line in lines:
            for s in SENT_SPLIT_RE.split(line):
                s = s.strip()
                if s:
                    sentences.append(s)
        result.append((title, sentences))
    return result


def collect_files(input_path: Path) -> list[Path]:
    if input_path.is_file():
        return [input_path]
    return sorted(
        p for p in input_path.rglob("*") if p.suffix.lower() in {".txt", ".md"}
    )


def context_snippet(sentences: list[str], idx: int, context: int, max_chars: int) -> str:
    lo = max(0, idx - context)
    hi = min(len(sentences), idx + context + 1)
    snippet = " …… ".join(sentences[lo:hi])
    if len(snippet) > max_chars:
        snippet = snippet[:max_chars] + "……"
    return snippet


def scan_by_names(chapters, names, context):
    """返回 {name: [(chapter, snippet), ...]}"""
    hits = defaultdict(list)
    for title, sentences in chapters:
        for idx, sent in enumerate(sentences):
            for name in names:
                if name and name in sent:
                    hits[name].append(
                        (title, context_snippet(sentences, idx, context, 300))
                    )
    return hits


def extract_candidates(chapters, top_n: int):
    """自动候选：返回 [(name, count, example_chapter, example_sentence), ...]"""
    freq = defaultdict(int)
    example = {}
    for title, sentences in chapters:
        for sent in sentences:
            covered = []  # 多字后缀已覆盖的字符区间，单字后缀跳过
            for suf in SUFFIX_MULTI:
                start = 0
                while True:
                    pos = sent.find(suf, start)
                    if pos == -1:
                        break
                    end = pos + len(suf)
                    covered.append((pos, end))
                    prefix = trim_prefix(sent[max(0, pos - 8):pos])
                    cand = prefix[-min(len(prefix), 7):] + suf
                    if len(cand) >= 3 and cand not in NOISE:
                        freq[cand] += 1
                        example.setdefault(cand, (title, sent[:120]))
                    start = end
            for suf in SUFFIX_SINGLE:
                pos = sent.find(suf)
                while pos != -1:
                    in_covered = any(lo <= pos < hi for lo, hi in covered)
                    if not in_covered:
                        prefix = trim_prefix(sent[max(0, pos - 8):pos])
                        cand = prefix[-min(len(prefix), 7):] + suf
                        # 单字后缀要求候选名长度 ≥4，且不在噪声表
                        if len(cand) >= 4 and cand not in NOISE:
                            freq[cand] += 1
                            example.setdefault(cand, (title, sent[:120]))
                    pos = sent.find(suf, pos + 1)
    ranked = sorted(freq.items(), key=lambda kv: -kv[1])[:top_n]
    return [(name, count, *example[name]) for name, count in ranked]


def _emit(lines, out):
    text = "\n".join(lines)
    if out is None:
        sys.stdout.write(text + "\n")
    else:
        Path(out).write_text(text, encoding="utf-8")


def write_markdown_by_names(hits, names, out):
    lines = ["# 能力名命中候选清单", ""]
    for name in names:
        records = hits.get(name, [])
        lines.append(f"## {name}（命中 {len(records)} 次）")
        if not records:
            lines.append("- 未命中")
            lines.append("")
            continue
        chapter_count = defaultdict(int)
        for chapter, _ in records:
            chapter_count[chapter] += 1
        lines.append("**章节分布**：" + "；".join(f"{c}×{n}" for c, n in chapter_count.items()))
        lines.append("")
        for i, (chapter, snippet) in enumerate(records, 1):
            lines.append(f"{i}. [{chapter}]")
            lines.append(f"   > {snippet}")
        lines.append("")
    _emit(lines, out)


def write_markdown_candidates(candidates, out):
    lines = ["# 疑似能力名候选（自动扫描，需人工确认）", ""]
    lines.append("| # | 候选名 | 频次 | 示例章节 | 示例句 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for i, (name, count, chapter, sent) in enumerate(candidates, 1):
        sent = sent.replace("|", "/")
        lines.append(f"| {i} | {name} | {count} | {chapter} | {sent} |")
    lines.append("")
    lines.append("> 确认后的能力名可用 `--names` 复扫，生成命中段落清单。")
    _emit(lines, out)


def write_csv(hits_or_cands, path, mode):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if mode == "names":
            w.writerow(["name", "chapter", "context"])
            for name, records in hits_or_cands.items():
                for chapter, snippet in records:
                    w.writerow([name, chapter, snippet])
        else:
            w.writerow(["candidate", "count", "example_chapter", "example_sentence"])
            for name, count, chapter, sent in hits_or_cands:
                w.writerow([name, count, chapter, sent])


def main():
    ap = argparse.ArgumentParser(description="扫描小说文本中的能力名命中候选")
    ap.add_argument("--input", required=True, help="TXT/MD 文件或目录")
    ap.add_argument("--names", help="逗号分隔能力名清单；省略则自动候选模式")
    ap.add_argument("--out", help="Markdown 报告输出路径（默认 stdout）")
    ap.add_argument("--csv", help="可选 CSV 导出路径")
    ap.add_argument("--context", type=int, default=2, help="前后保留句数")
    ap.add_argument("--top", type=int, default=50, help="自动候选 Top N")
    ap.add_argument("--encoding", help="文本编码（默认自动）")
    args = ap.parse_args()

    in_path = Path(args.input)
    files = collect_files(in_path)
    if not files:
        print("未找到 .txt/.md 文件", file=sys.stderr)
        sys.exit(1)

    chapters = []
    for fp in files:
        text = read_text(fp, args.encoding)
        for title, sents in split_chapters(text):
            chapters.append((f"{fp.name} / {title}", sents))

    if args.names:
        names = [n.strip() for n in args.names.split(",") if n.strip()]
        hits = scan_by_names(chapters, names, args.context)
        total = sum(len(v) for v in hits.values())
        if args.out:
            write_markdown_by_names(hits, names, args.out)
            print(f"✅ 报告已写出：{args.out}（命中 {total} 处）")
        else:
            write_markdown_by_names(hits, names, None)
        if args.csv:
            write_csv(hits, Path(args.csv), "names")
            print(f"✅ CSV 已导出：{args.csv}")
    else:
        candidates = extract_candidates(chapters, args.top)
        if args.out:
            write_markdown_candidates(candidates, args.out)
            print(f"✅ 候选清单已写出：{args.out}（{len(candidates)} 个候选）")
        else:
            write_markdown_candidates(candidates, None)
        if args.csv:
            write_csv(candidates, Path(args.csv), "cands")
            print(f"✅ CSV 已导出：{args.csv}")


if __name__ == "__main__":
    main()
