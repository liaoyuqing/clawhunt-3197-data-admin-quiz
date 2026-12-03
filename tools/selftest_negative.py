#!/usr/bin/env python3
"""反向对照：故意把题库改坏，确认 validate_bank.py 会变红（防止检查形同虚设）。

只读 bank/、data/、fixtures/，在临时目录复制后改动，最后清理。
断言每条破坏都能被 validate_bank.py 捕获，输出 each case 的退出码与命中的 FAIL 行。
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent

# 子进程统一用 UTF-8 输出：Windows 中文环境下管道默认走本地代码页，
# 直接按 utf-8 解码会抛 UnicodeDecodeError，让对照结果失真。
CHILD_ENV = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')


def run_case(name: str, mutate) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp) / 'repo'
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        mutate(work)
        proc = subprocess.run(
            [sys.executable, str(work / 'tools' / 'validate_bank.py')],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            env=CHILD_ENV, cwd=str(work),
        )
        fails = [ln for ln in proc.stdout.splitlines() if ln.startswith('[FAIL]')]
        ok = proc.returncode != 0 and (bool(fails) or 'RESULT: FAIL' in proc.stdout)
        detail = fails[0] if fails else 'RESULT: FAIL, 无 [FAIL] 行'
        return ok, detail


def drop_one_scenario(work: pathlib.Path) -> None:
    p = work / 'bank' / 'questions.json'
    items = json.loads(p.read_text(encoding='utf-8'))
    items = [q for q in items if q['question_id'] != 'S12']
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding='utf-8')


def break_uscc(work: pathlib.Path) -> None:
    old_code, new_code = '91330106MAH8HEG4LN', '91330106MAH8HEG4LA'
    p = work / 'fixtures' / 'dedup-001.json'
    data = json.loads(p.read_text(encoding='utf-8'))
    for rec in data['records']:
        if rec['uscc'] == old_code:
            rec['uscc'] = new_code
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    q = work / 'bank' / 'questions.json'
    items = json.loads(q.read_text(encoding='utf-8'))
    for item in items:
        item['stem'] = item['stem'].replace(old_code, new_code)
    q.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding='utf-8')


def drop_field(work: pathlib.Path) -> None:
    p = work / 'bank' / 'questions.json'
    items = json.loads(p.read_text(encoding='utf-8'))
    del items[0]['explanation']
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding='utf-8')


def break_csv(work: pathlib.Path) -> None:
    p = work / 'bank' / 'questions.csv'
    text = p.read_text(encoding='utf-8-sig').replace(',B,', ',C,', 1)
    p.write_text(text, encoding='utf-8-sig')


def missing_fixture(work: pathlib.Path) -> None:
    (work / 'fixtures' / 'audit-log-001.log').unlink()


def corrupt_json(work: pathlib.Path) -> None:
    p = work / 'bank' / 'questions.json'
    p.write_text(p.read_text(encoding='utf-8')[:-20], encoding='utf-8')


CASES = [
    ('情景题少一道', drop_one_scenario),
    ('统一社会信用代码校验位被改错', break_uscc),
    ('题目缺字段', drop_field),
    ('CSV 答案与 JSON 不一致', break_csv),
    ('引用的素材文件被删', missing_fixture),
    ('JSON 被截断', corrupt_json),
]


def main() -> int:
    failed = 0
    for name, fn in CASES:
        ok, detail = run_case(name, fn)
        print(('[CAUGHT] ' if ok else '[MISSED] ') + name + ' :: ' + detail)
        if not ok:
            failed += 1
    print('-' * 60)
    print(f'negative cases: {len(CASES)}, caught: {len(CASES) - failed}, missed: {failed}')
    print('RESULT: ' + ('PASS' if failed == 0 else 'FAIL'))
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())