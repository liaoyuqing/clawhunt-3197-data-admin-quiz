#!/usr/bin/env python3
"""把 data/ 下的分片题库拼装成 bank/questions.json、bank/questions.csv 与 bank/knowledge-map.md。

数据源：data/core.json（单选/多选/判断）与 data/scenario.json（情景题），
输出：
  bank/questions.json         题目数组，每题 8 个字段
  bank/questions.csv          同内容 CSV，UTF-8 带 BOM，便于 Excel 直接打开
  bank/knowledge-map.md       知识点覆盖表（知识点 -> 题号、题数、难度分布）

CSV 列固定为：question_id,type,stem,options,answer,explanation,knowledge_point,difficulty
options 在 CSV 中用 " | " 连接，避免与中文标点冲突。
"""
from __future__ import annotations

import csv
import io
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
BANK = ROOT / 'bank'
FIELDS = ['question_id', 'type', 'stem', 'options', 'answer', 'explanation', 'knowledge_point', 'difficulty']
OPTION_SEP = ' | '
TYPE_ORDER = {'single_choice': 0, 'multiple_choice': 1, 'true_false': 2, 'scenario': 3}
TYPE_LABEL = {'single_choice': '单选', 'multiple_choice': '多选', 'true_false': '判断', 'scenario': '情景'}


def load_part(name: str) -> list[dict]:
    with open(DATA / name, encoding='utf-8') as fh:
        return json.load(fh)


def atomic_write_text(path: pathlib.Path, text: str, encoding: str = 'utf-8') -> None:
    """先写同目录下的临时文件，fsync 落盘后再 os.replace 覆盖目标。

    这样即使中途断电或进程被杀，目标文件也只会是旧版本或新版本，不会是半截内容；
    临时文件与目标同目录，os.replace 才是同文件系统内的原子改名，不会出现 EXDEV。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', encoding=encoding, newline='') as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def main() -> int:
    items = load_part('core.json') + load_part('scenario.json')
    items.sort(key=lambda q: (TYPE_ORDER[q['type']], q['question_id']))
    BANK.mkdir(parents=True, exist_ok=True)

    atomic_write_text(BANK / 'questions.json', json.dumps(items, ensure_ascii=False, indent=2) + '\n')

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator='\r\n')
    writer.writeheader()
    for q in items:
        row = {k: q[k] for k in FIELDS}
        row['options'] = OPTION_SEP.join(q['options'])
        writer.writerow(row)
    atomic_write_text(BANK / 'questions.csv', buffer.getvalue(), encoding='utf-8-sig')

    build_knowledge_map(items)
    counts = {}
    for q in items:
        counts[q['type']] = counts.get(q['type'], 0) + 1
    summary = ', '.join(f'{TYPE_LABEL[t]} {counts.get(t, 0)}' for t in TYPE_ORDER)
    print(f'wrote {len(items)} questions: {summary}')
    return 0


def build_knowledge_map(items: list[dict]) -> None:
    groups: dict[str, list[dict]] = {}
    for q in items:
        key = q['knowledge_point']
        groups.setdefault(key, []).append(q)
    lines = [
        '# 知识点覆盖表',
        '',
        '由 tools/build_bank.py 依据 data/ 下的分片题库生成，修改题库后重新运行即可刷新。',
        '',
        '| 知识点 | 题数 | 题号 | 题型分布 | 难度分布 |',
        '| --- | --- | --- | --- | --- |',
    ]
    for key in sorted(groups):
        qs = groups[key]
        ids = '、'.join(q['question_id'] for q in qs)
        types = {t: 0 for t in TYPE_ORDER}
        diffs: dict[str, int] = {}
        for q in qs:
            types[q['type']] += 1
            diffs[q['difficulty']] = diffs.get(q['difficulty'], 0) + 1
        tdesc = '、'.join(f'{TYPE_LABEL[t]}×{types[t]}' for t in TYPE_ORDER if types[t])
        ddesc = '、'.join(f'{k}×{v}' for k, v in sorted(diffs.items()))
        lines.append(f'| {key} | {len(qs)} | {ids} | {tdesc} | {ddesc} |')
    covered = len(groups)
    lines += ['', f'合计 {len(items)} 题，覆盖 {covered} 个知识点。', '']
    atomic_write_text(BANK / 'knowledge-map.md', '\n'.join(lines))


if __name__ == '__main__':
    raise SystemExit(main())