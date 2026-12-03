#!/usr/bin/env python3
"""依次执行构建、自检与反向对照，把真实输出落到 docs/checks/ 下的日志文件。

每条命令都记录命令本身、stdout/stderr 与真实退出码，日志末尾固定一行 `EXIT=<code>`。
任一命令非 0 退出时本脚本以该退出码结束，避免日志与结论不一致。
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHECKS = ROOT / 'docs' / 'checks'

# 子进程强制 UTF-8 输出：Windows 中文环境下管道默认走本地代码页，
# 按 utf-8 解码会抛 UnicodeDecodeError 并让日志失真。
CHILD_ENV = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')

STEPS = [
    ('build.log', [sys.executable, 'tools/build_bank.py']),
    ('validate.log', [sys.executable, 'tools/validate_bank.py']),
    ('validate-json.log', [sys.executable, 'tools/validate_bank.py', '--json']),
    ('selftest-negative.log', [sys.executable, 'tools/selftest_negative.py']),
]


def main() -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    worst = 0
    for log_name, argv in STEPS:
        started = time.time()
        proc = subprocess.run(
            argv, cwd=str(ROOT), capture_output=True, text=True,
            encoding='utf-8', errors='replace', env=CHILD_ENV,
        )
        elapsed = int((time.time() - started) * 1000)
        body = (proc.stdout or '') + (proc.stderr or '')
        lines = [
            '$ python ' + ' '.join(str(a) for a in argv[1:]),
            body.rstrip('\n'),
            f'EXIT={proc.returncode}',
            f'DURATION_MS={elapsed}',
            '',
        ]
        (CHECKS / log_name).write_text('\n'.join(lines), encoding='utf-8', newline='\n')
        print(f'{log_name}: exit={proc.returncode} ({elapsed} ms)')
        if proc.returncode != 0 and worst == 0:
            worst = proc.returncode
    return worst


if __name__ == '__main__':
    sys.exit(main())