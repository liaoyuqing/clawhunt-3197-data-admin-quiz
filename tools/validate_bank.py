#!/usr/bin/env python3
"""题库自检：断言题数、题型分布、情景题素材、字段完整性、CSV/JSON 一致性与统一社会信用代码校验位。

用法：
    python tools/validate_bank.py            # 自检当前 bank/ 与 data/
    python tools/validate_bank.py --json     # 额外输出机器可读汇总

退出码：全部通过 0；任一断言失败 1。
脚本只读 bank/、data/、fixtures/，不写任何文件。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURES = ROOT / 'fixtures'
BANK = ROOT / 'bank'
DATA = ROOT / 'data'

FIELDS = ['question_id', 'type', 'stem', 'options', 'answer', 'explanation', 'knowledge_point', 'difficulty']
OPTION_SEP = ' | '
EXPECTED_TYPES = {'single_choice': 8, 'multiple_choice': 6, 'true_false': 4, 'scenario': 12}
SCENARIO_CATEGORIES = {'dedup', 'import', 'export', 'audit', 'ai'}
MIN_DEDUP_SCENARIOS = 5
DEDUP_FIELDS = ['record_id', 'enterprise_name', 'uscc', 'contact_name', 'updated_at']

CHARS = '0123456789ABCDEFGHJKLMNPQRTUWXY'
WEIGHTS = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28]
USCC_RE = re.compile(r'^[0-9A-HJ-NPQRTUWXY]{18}$')


class Checker:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.passes = 0

    def check(self, name: str, ok: bool, detail: str = '') -> bool:
        status = 'PASS' if ok else 'FAIL'
        line = f'[{status}] {name}'
        if detail and not ok:
            line += f' :: {detail}'
        print(line)
        if ok:
            self.passes += 1
        else:
            self.failures.append(f'{name} :: {detail}' if detail else name)
        return ok


def uscc_check_digit(prefix: str) -> str:
    total = sum(CHARS.index(c) * WEIGHTS[i] for i, c in enumerate(prefix))
    rem = 31 - (total % 31)
    return CHARS[0 if rem == 31 else rem]


def uscc_is_valid(code: str) -> bool:
    if not USCC_RE.match(code):
        return False
    return uscc_check_digit(code[:17]) == code[17]


def load_json(path: pathlib.Path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def load_fixture(name: str):
    path = FIXTURES / name
    if path.suffix == '.json':
        return load_json(path)
    return path.read_text(encoding='utf-8')


def check_distribution(ck: Checker, questions: list[dict]) -> None:
    ck.check('题数等于 30', len(questions) == 30, f'实际 {len(questions)}')
    counts = {t: 0 for t in EXPECTED_TYPES}
    unexpected = []
    for q in questions:
        if q.get('type') in counts:
            counts[q['type']] += 1
        else:
            unexpected.append(q.get('question_id'))
    ck.check('题型取值合法', not unexpected, f'非法类型题号 {unexpected}')
    ck.check(
        '题型分布 8/6/4/12',
        counts == EXPECTED_TYPES,
        '实际 ' + ', '.join(f'{k}={v}' for k, v in counts.items()),
    )
    ids = [q['question_id'] for q in questions]
    ck.check('question_id 唯一', len(ids) == len(set(ids)), f'重复 {sorted({i for i in ids if ids.count(i) > 1})}')
    stems = [q['stem'].strip() for q in questions]
    ck.check('题干不重复', len(stems) == len(set(stems)), '存在完全相同的题干')


def check_fields(ck: Checker, questions: list[dict]) -> None:
    missing_value = []
    bad_shape = []
    bad_answer = []
    for q in questions:
        for f in FIELDS:
            if f not in q:
                bad_shape.append(f'{q.get("question_id")}.{f} 缺字段')
                continue
            if f == 'options':
                continue
            if not str(q[f]).strip():
                missing_value.append(f'{q.get("question_id")}.{f}')
        opts = q.get('options')
        if not isinstance(opts, list) or len(opts) < 2:
            bad_shape.append(f'{q.get("question_id")}.options 少于 2 项')
        elif any(not isinstance(o, str) or not o.strip() for o in opts):
            missing_value.append(f'{q.get("question_id")}.options 含空选项或非字符串元素')
        answer = str(q.get('answer', ''))
        letters = list(answer)
        upper = ''.join(sorted(set(letters)))
        if not answer or any(ch not in 'ABCDEFGH' for ch in letters) or len(upper) != len(letters):
            bad_answer.append(f'{q.get("question_id")} answer={answer!r}')
        elif isinstance(opts, list) and any(ord(ch) - 65 >= len(opts) for ch in letters):
            bad_answer.append(f'{q.get("question_id")} answer 超出选项范围')
    ck.check('八个字段齐备且非空', not missing_value, '缺失 ' + ', '.join(missing_value[:8]))
    ck.check('字段与选项结构合法', not bad_shape, '; '.join(bad_shape[:8]))
    ck.check('答案格式合法', not bad_answer, '; '.join(bad_answer[:8]))

    single = [q for q in questions if q['type'] == 'single_choice']
    ck.check(
        '单选题答案均为单个字母',
        all(len(q['answer']) == 1 for q in single),
        '异常 ' + str([q['question_id'] for q in single if len(q['answer']) != 1]),
    )
    multi = [q for q in questions if q['type'] == 'multiple_choice']
    ck.check(
        '多选题答案均含 2 个及以上字母',
        all(len(q['answer']) >= 2 for q in multi),
        '异常 ' + str([q['question_id'] for q in multi if len(q['answer']) < 2]),
    )
    tf = [q for q in questions if q['type'] == 'true_false']
    ck.check(
        '判断题固定两个选项且答案在 A/B 内',
        all(len(q['options']) == 2 and q['answer'] in ('A', 'B') for q in tf),
        '异常 ' + str([q['question_id'] for q in tf if not (len(q['options']) == 2 and q['answer'] in ('A', 'B'))]),
    )
    kp_bad = [q['question_id'] for q in questions if not re.match(r'^KP-\d{2} \S+', q['knowledge_point'])]
    ck.check('知识点编号格式为 KP-nn 加名称', not kp_bad, f'异常 {kp_bad}')
    diff_bad = [q['question_id'] for q in questions if q['difficulty'] not in ('easy', 'medium', 'hard')]
    ck.check('难度取值在 easy/medium/hard 内', not diff_bad, f'异常 {diff_bad}')
    short = [q['question_id'] for q in questions if len(q['explanation']) < 40]
    ck.check('解析长度不少于 40 字', not short, f'过短 {short}')


def check_scenarios(ck: Checker, questions: list[dict]) -> None:
    mapping = load_json(DATA / 'fixtures.json')['scenarios']
    scenarios = [q for q in questions if q['type'] == 'scenario']
    ck.check('情景题 12 道', len(scenarios) == 12, f'实际 {len(scenarios)}')
    ids = {q['question_id'] for q in scenarios}
    ck.check('情景题均有素材映射', set(mapping) == ids, f'多余 {sorted(set(mapping) - ids)} 缺少 {sorted(ids - set(mapping))}')

    cats = {v['category'] for v in mapping.values()}
    ck.check('五类情景齐备', cats == SCENARIO_CATEGORIES, f'实际 {sorted(cats)}')

    dedup = [q for q in scenarios if mapping[q['question_id']]['category'] == 'dedup']
    ck.check(
        f'查重判定类情景不少于 {MIN_DEDUP_SCENARIOS} 道',
        len(dedup) >= MIN_DEDUP_SCENARIOS,
        f'实际 {len(dedup)} 道: ' + ', '.join(q['question_id'] for q in dedup),
    )

    missing_files = []
    missing_ref = []
    bad_records = []
    for q in scenarios:
        qid = q['question_id']
        entry = mapping[qid]
        for name in entry['fixtures']:
            path = FIXTURES / name
            if not path.is_file():
                missing_files.append(f'{qid}:{name}')
                continue
            fixture_id = path.stem
            if fixture_id not in q['stem']:
                missing_ref.append(f'{qid} 题干未引用 {fixture_id}')
        if entry['category'] == 'dedup':
            for name in entry['fixtures']:
                path = FIXTURES / name
                if not path.is_file():
                    continue
                data = load_json(path)
                records = data.get('records', [])
                if len(records) != 2:
                    bad_records.append(f'{name} 记录数 {len(records)}')
                    continue
                for rec in records:
                    for f in DEDUP_FIELDS:
                        if f not in rec:
                            bad_records.append(f'{name}.{rec.get("record_id")} 缺 {f}')
                    if not rec.get('contact_name', '').strip():
                        bad_records.append(f'{name}.{rec.get("record_id")} 联系人为空')
                    if not re.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$', rec.get('updated_at', '')):
                        bad_records.append(f'{name}.{rec.get("record_id")} 更新时间格式非法')
    ck.check('情景题引用的素材文件全部存在', not missing_files, ', '.join(missing_files))
    ck.check('题干中出现素材编号', not missing_ref, '; '.join(missing_ref))
    ck.check('查重素材各含 2 条记录且字段齐备', not bad_records, '; '.join(bad_records[:10]))

    drift = []
    for q in dedup:
        for name in mapping[q['question_id']]['fixtures']:
            path = FIXTURES / name
            if not path.is_file():
                continue
            for rec in load_json(path).get('records', []):
                if rec['record_id'] not in q['stem']:
                    drift.append(f'{q["question_id"]} 题干缺记录号 {rec["record_id"]}')
                if rec['uscc'] and rec['uscc'] not in q['stem']:
                    drift.append(f'{q["question_id"]} 题干缺代码 {rec["uscc"]}')
    ck.check('题干与查重素材的记录号、代码一致', not drift, '; '.join(drift[:8]))


def check_uscc(ck: Checker) -> None:
    invalid_expected = []
    bad_valid_flag = []
    checked = 0
    for path in sorted(FIXTURES.glob('*.json')):
        data = load_json(path)
        recs = data.get('records', []) if isinstance(data, dict) else []
        for rec in recs:
            code = rec.get('uscc', '')
            if not code:
                continue
            checked += 1
            actual = uscc_is_valid(code)
            declared = rec.get('uscc_valid')
            if declared is not None and declared != actual:
                bad_valid_flag.append(f'{path.name}.{rec.get("record_id")} 声明 {declared} 实际 {actual}')
            if actual is False and declared is not False:
                invalid_expected.append(f'{path.name}.{rec.get("record_id")} {code}')
    ck.check(f'查重素材中的统一社会信用代码校验位正确（共校验 {checked} 条）', not invalid_expected, '; '.join(invalid_expected))
    ck.check('uscc_valid 声明与实际一致', not bad_valid_flag, '; '.join(bad_valid_flag))

    report_mismatch = []
    for name in ('import-report-001.json', 'import-report-002.json'):
        data = load_json(FIXTURES / name)
        for failure in data['failures']:
            code = failure.get('value', '')
            err = failure['error_code']
            if err == 'USCC_CHECK_DIGIT' and uscc_is_valid(code):
                report_mismatch.append(f'{name} 第 {failure["row"]} 行标为校验位错误但代码合法')
            if err == 'USCC_LENGTH_INVALID' and len(code) == 18:
                report_mismatch.append(f'{name} 第 {failure["row"]} 行标为长度错误但为 18 位')
            if err == 'EXISTS_IN_DB' and not uscc_is_valid(code):
                report_mismatch.append(f'{name} 第 {failure["row"]} 行标为已存在但代码本身不合法')
    ck.check('校验报告的错误码与素材取值自洽', not report_mismatch, '; '.join(report_mismatch))


def check_csv_json(ck: Checker, questions: list[dict]) -> None:
    json_path = BANK / 'questions.json'
    csv_path = BANK / 'questions.csv'
    ck.check('questions.json 存在且可被标准 json 解析', json_path.is_file())
    if not json_path.is_file():
        return
    parsed = load_json(json_path)
    ck.check('questions.json 顶层为数组', isinstance(parsed, list), type(parsed).__name__)
    ck.check('questions.json 与分片题库题数一致', len(parsed) == len(questions), f'{len(parsed)} vs {len(questions)}')

    ck.check('questions.csv 存在', csv_path.is_file())
    if not csv_path.is_file():
        return
    raw = csv_path.read_bytes()
    ck.check('CSV 以 UTF-8 BOM 开头（Excel 可直接打开）', raw.startswith(b'\xef\xbb\xbf'))
    text = raw.decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(text))
    ck.check('CSV 表头字段顺序正确', reader.fieldnames == FIELDS, str(reader.fieldnames))
    rows = list(reader)
    ck.check('CSV 行数等于题数', len(rows) == len(questions), f'{len(rows)} vs {len(questions)}')

    json_by_id = {q['question_id']: q for q in parsed}
    csv_by_id = {r['question_id']: r for r in rows}
    ck.check('CSV 与 JSON 的 question_id 一一对应', set(json_by_id) == set(csv_by_id), f'仅 JSON {sorted(set(json_by_id) - set(csv_by_id))} 仅 CSV {sorted(set(csv_by_id) - set(json_by_id))}')

    diffs = []
    for qid in sorted(set(json_by_id) & set(csv_by_id)):
        jq, cr = json_by_id[qid], csv_by_id[qid]
        for f in ('type', 'stem', 'answer', 'explanation', 'knowledge_point', 'difficulty'):
            if str(jq[f]) != cr[f]:
                diffs.append(f'{qid}.{f}')
        if OPTION_SEP.join(jq['options']) != cr['options']:
            diffs.append(f'{qid}.options')
    ck.check('CSV 与 JSON 逐题逐字段一致', not diffs, ', '.join(diffs[:10]))

    ck.check('CSV 行尾统一为 CRLF', '\r\n' in text and text.count('\n') == text.count('\r\n'), '存在裸 LF 行尾')
    ck.check('bank/ 下无残留 .tmp 临时文件', not list(BANK.glob('*.tmp')), '存在 ' + str([p.name for p in BANK.glob('*.tmp')]))


def check_no_real_names(ck: Checker) -> None:
    personas = set(load_json(DATA / 'personas.json')['persons'])
    unknown: list[str] = []
    for path in sorted(FIXTURES.glob('*.json')):
        data = load_json(path)
        for rec in data.get('records', []) if isinstance(data, dict) else []:
            for f in ('contact_name', 'legal_person'):
                name = rec.get(f, '')
                if name and name not in personas:
                    unknown.append(f'{path.name}.{rec.get("record_id")}.{f}={name}')
    ck.check('素材中的联系人/法人在虚构名单内', not unknown, '; '.join(unknown))

    bad_domain = []
    for path in sorted(FIXTURES.glob('*')):
        text = path.read_text(encoding='utf-8') if path.suffix != '.json' else json.dumps(load_json(path), ensure_ascii=False)
        for mail in re.findall(r'[\w.+-]+@[\w.-]+', text):
            if not mail.endswith('@example.com'):
                bad_domain.append(f'{path.name}:{mail}')
    ck.check('邮箱域名统一为 example.com', not bad_domain, '; '.join(bad_domain))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='题库自检')
    parser.add_argument('--json', action='store_true', help='额外输出机器可读汇总')
    args = parser.parse_args(argv)

    ck = Checker()
    try:
        questions = load_json(BANK / 'questions.json')
    except FileNotFoundError:
        print('[FAIL] bank/questions.json 不存在 :: 先运行 python tools/build_bank.py')
        print('RESULT: FAIL')
        return 1
    except json.JSONDecodeError as exc:
        print(f'[FAIL] bank/questions.json 不是合法 JSON :: {exc}')
        print('RESULT: FAIL')
        return 1
    if not questions:
        print('[FAIL] bank/questions.json 为空数组')
        print('RESULT: FAIL')
        return 1

    check_distribution(ck, questions)
    check_fields(ck, questions)
    check_scenarios(ck, questions)
    check_uscc(ck)
    check_csv_json(ck, questions)
    check_no_real_names(ck)

    total = ck.passes + len(ck.failures)
    print('-' * 60)
    print(f'checks: {total}, passed: {ck.passes}, failed: {len(ck.failures)}')
    if ck.failures:
        for f in ck.failures:
            print(f'  - {f}')
    print('RESULT: ' + ('PASS' if not ck.failures else 'FAIL'))
    if args.json:
        summary = {
            'total_checks': total,
            'passed': ck.passes,
            'failed': len(ck.failures),
            'failures': ck.failures,
            'result': 'PASS' if not ck.failures else 'FAIL',
        }
        print(json.dumps(summary, ensure_ascii=False))
    return 0 if not ck.failures else 1


if __name__ == '__main__':
    sys.exit(main())