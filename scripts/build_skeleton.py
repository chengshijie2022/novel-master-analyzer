#!/usr/bin/env python3
"""
novel-master-analyzer 档案骨架生成脚本。

用法：
    python build_skeleton.py <书名> [--out <输出根目录>]

示例：
    python build_skeleton.py "斗破苍穹"
    python build_skeleton.py "斗破苍穹" --out "D:/拆解库"

行为：
    在 <输出根目录>/拆解库/《书名》/ 下按五大模块复制模板，替换书名占位，
    并生成总览报告、待核对清单、进度文件与原文目录。
    已存在的文件不会被覆盖（避免冲掉已有分析成果）。
"""

import argparse
import sys
from pathlib import Path

# 模板 -> 输出文件名（00-总览报告由辅助模板生成，不在此列）
TEMPLATE_MAP = [
    ("01-世界背景.md", "01-世界背景.md"),
    ("02-势力组织.md", "02-势力组织.md"),
    ("03-资源经济.md", "03-资源经济.md"),
    ("04-知识体系.md", "04-知识体系.md"),
    ("05-人物档案.md", "05-人物档案.md"),
    ("06-人物消长轨迹.md", "06-人物消长轨迹.md"),
    ("07-人物关系网络.md", "07-人物关系网络.md"),
    ("08-人物弧光.md", "08-人物弧光.md"),
    ("09-剧情走向.md", "09-剧情走向.md"),
    ("10-编年史时间线.md", "10-编年史时间线.md"),
    ("11-场景流.md", "11-场景流.md"),
    ("12-爽点与节奏.md", "12-爽点与节奏.md"),
    ("13-情感四线.md", "13-情感四线.md"),
    ("14-力量体系.md", "14-力量体系.md"),
    ("15-实力跃迁时间线.md", "15-实力跃迁时间线.md"),
    ("16-能力总表.md", "16-能力总表.md"),
    ("17-应用段落台账.md", "17-应用段落台账.md"),
    ("18-克制连携关系.md", "18-克制连携关系.md"),
]

OVERVIEW_TEMPLATE = """# 《{book}》分析总览报告

## 一、作品定位
- 题材：【】
- 一句话主线：【】
- 篇幅 / 叙事视角：【】
- 分析深度：【精简/标准/深度】
- 是否修炼/成长类：【是/否】

## 二、模块索引
| 模块 | 档案 | 状态 |
| --- | --- | --- |
| A1 世界背景 | 01-世界背景.md | 【未开始/进行中/完成】 |
| A2 势力组织 | 02-势力组织.md | 【】 |
| A3 资源经济 | 03-资源经济.md | 【】 |
| A4 知识体系 | 04-知识体系.md | 【】 |
| B1 人物档案 | 05-人物档案.md | 【】 |
| B2 人物消长轨迹 | 06-人物消长轨迹.md | 【】 |
| B3 关系网络 | 07-人物关系网络.md | 【】 |
| B4 人物弧光 | 08-人物弧光.md | 【】 |
| C1 剧情走向 | 09-剧情走向.md | 【】 |
| C2 编年史时间线 | 10-编年史时间线.md | 【】 |
| C3 场景流 | 11-场景流.md | 【】 |
| C4 爽点与节奏 | 12-爽点与节奏.md | 【】 |
| D 情感四线 | 13-情感四线.md | 【】 |
| E1 力量体系 | 14-力量体系.md | 【不适用/】 |
| E2 实力跃迁线 | 15-实力跃迁时间线.md | 【】 |
| E3 能力总表 | 16-能力总表.md | 【】 |
| E4 能力详档 | 能力详档/ | 【】 |
| E5 应用台账 | 17-应用段落台账.md | 【】 |
| E6 克制连携 | 18-克制连携关系.md | 【】 |

## 三、核心结论
- 主线结局：【】
- 主角终局状态：【】
- 主要情感关系结局：【】
- 主要人物去向：【】

## 四、遗留待核对项
【见 99-待核对清单.md】
"""

CHECKLIST_TEMPLATE = """# 《{book}》待核对清单

| 编号 | 类别 | 存疑内容 | 涉及档案 | 当前处理 | 建议核对方向 |
| --- | --- | --- | --- | --- | --- |
| C01 | 【人物/时间线/体系/剧情/关系/能力/场景/设定缺失】 | 【】 | 【】 | 【并列保留/待补】 | 【回看章节】 |
"""

PROGRESS_TEMPLATE = """# 分析进度（_progress.md）

- 书名：{book}
- 已读章节批次：【】
- 已完成模块：【】
- 待办：【】
- 遗留问题：【】
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="生成小说全维度分析档案骨架")
    parser.add_argument("book", help="书名")
    parser.add_argument("--out", default=".", help="输出根目录（默认当前目录）")
    args = parser.parse_args()

    book = args.book.strip()
    if not book:
        print("❌ 书名不能为空")
        return 1

    skill_root = Path(__file__).resolve().parent.parent
    templates_dir = skill_root / "assets" / "templates"
    if not templates_dir.is_dir():
        print(f"❌ 模板目录不存在：{templates_dir}")
        return 1

    root = Path(args.out).resolve() / "拆解库" / f"《{book}》"
    (root / "原文").mkdir(parents=True, exist_ok=True)
    (root / "能力详档").mkdir(parents=True, exist_ok=True)

    created, skipped = [], []

    for tpl_name, out_name in TEMPLATE_MAP:
        tpl_path = templates_dir / tpl_name
        out_path = root / out_name
        if not tpl_path.is_file():
            print(f"⚠️  缺少模板：{tpl_name}")
            continue
        if out_path.exists():
            skipped.append(out_name)
            continue
        text = tpl_path.read_text(encoding="utf-8").replace("【书名】", book)
        out_path.write_text(text, encoding="utf-8")
        created.append(out_name)

    helpers = {
        "00-总览报告.md": OVERVIEW_TEMPLATE.format(book=book),
        "99-待核对清单.md": CHECKLIST_TEMPLATE.format(book=book),
        "_progress.md": PROGRESS_TEMPLATE.format(book=book),
    }
    for name, content in helpers.items():
        out_path = root / name
        if out_path.exists():
            skipped.append(name)
            continue
        out_path.write_text(content, encoding="utf-8")
        created.append(name)

    print(f"✅ 档案骨架已生成：{root}")
    print(f"   新建 {len(created)} 个文件：{', '.join(created)}")
    if skipped:
        print(f"   跳过已存在 {len(skipped)} 个：{', '.join(skipped)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
