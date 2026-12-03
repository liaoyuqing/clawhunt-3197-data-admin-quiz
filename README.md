# 数据管理员练习题题库（订单 3197）

面向会员空间平台数据管理员的 30 道练习题，覆盖重复判定、导入校验纠错、导出审批、审计日志排查与 AI 清洗建议复核五类场景。题目、素材、覆盖表与自检脚本全部可离线复现，只需 Python 3.11 标准库，无第三方依赖。

## 目录结构

```
bank/
  questions.json        30 道题，每题 8 个字段（交付物 1）
  questions.csv         同内容 CSV，UTF-8 带 BOM（交付物 2）
  knowledge-map.md      知识点覆盖表（交付物 3）
data/
  core.json             单选 8、多选 6、判断 4 的分片源
  scenario.json         情景题 12 道的分片源
  fixtures.json         情景题 -> 素材文件的映射与分类
  personas.json         虚构人名清单（自检用）
fixtures/               情景题使用的虚构记录与日志素材（交付物 4）
  dedup-001 ~ 004、dedup-006.json      5 组查重记录，每组 2 条企业记录
  import-report-001.json               导入校验报告（120 行批次）
  import-report-002.json               导入校验报告（48 行批次）
  export-requests-001.json             导出申请与岗位字段白名单
  export-requests-002.json             导出申请与岗位字段白名单
  audit-log-001.log                    审计日志（9 条记录）
  ai-suggestions-001.json              AI 清洗建议（5 条）
  ai-suggestions-002.json              AI 清洗建议（5 条，含破坏性动作与对外发送）
tools/
  build_bank.py         由 data/ 生成 bank/ 三个文件
  validate_bank.py      题库自检（38 项断言）
  selftest_negative.py  反向对照：故意改坏题库，确认自检会变红
  run_checks.py         依次跑上面三步，把真实输出写进 docs/checks/
docs/
  checks/               自检与构建的真实执行日志
```

`data/` 是题库的唯一手写源，`bank/` 下的三个文件全部由 `tools/build_bank.py` 生成。修改题目请改 `data/`，然后重新构建，避免手改生成物造成 CSV 与 JSON 不一致。

## 环境与依赖

- Python 3.11 及以上（开发与验证使用 3.11.9）
- 仅使用标准库：`json`、`csv`、`argparse`、`pathlib`、`re`、`subprocess`、`tempfile`
- 不连接数据库、不读取环境变量、不发起网络请求

## 构建

```bash
python tools/build_bank.py
```

预期输出（真实执行结果见 `docs/checks/build.log`）：

```
wrote 30 questions: 单选 8, 多选 6, 判断 4, 情景 12
```

## 自检

```bash
python tools/validate_bank.py
```

38 项断言全部通过时打印 `RESULT: PASS` 并以退出码 0 结束；任一项失败打印 `RESULT: FAIL`、退出码 1，失败项集中列在末尾。真实执行结果见 `docs/checks/validate.log`。

加 `--json` 可在末尾追加一行机器可读汇总（`total_checks` / `passed` / `failed` / `result`）。

### 自检覆盖的断言

| 组 | 断言 |
| --- | --- |
| 题数与分布 | 共 30 题；单选 8、多选 6、判断 4、情景 12；question_id 唯一；题干不重复 |
| 字段完整性 | 8 个字段齐备且非空；选项不少于 2 项且无空选项；答案字母在选项范围内；单选单字母、多选至少 2 个字母、判断固定 A/B |
| 情景与素材 | 情景题 12 道；五类分类齐备；查重判定类不少于 5 道（实际 5 道）；AI 复核 2 道；引用的素材文件真实存在；题干出现素材编号；题干中的记录号与代码与素材一致 |
| 查重素材结构 | 每组恰好 2 条记录，含记录号、企业名称、统一社会信用代码、联系人、更新时间 |
| 统一社会信用代码 | 按 GB 32100-2015 加权模 31 复算校验位；`uscc_valid` 声明与实际一致；校验报告里的错误码与取值自洽 |
| CSV 与 JSON | JSON 可被标准 `json` 解析且为数组；CSV 表头顺序正确、行数相等、question_id 一一对应、逐字段一致 |
| 虚构数据 | 素材中的联系人与法定代表人在虚构名单内；邮箱域名统一为 `example.com` |

### 反向对照

```bash
python tools/selftest_negative.py
```

该脚本在临时目录复制整个工程，分别制造 6 种破坏（情景题少一道、统一社会信用代码校验位改错、题目缺字段、CSV 与 JSON 答案不一致、引用素材被删、JSON 被截断），逐个运行自检并断言退出码非 0。全部 6 例都被捕获时打印 `RESULT: PASS`。真实执行结果见 `docs/checks/selftest-negative.log`。

## 一键复跑全部检查

```bash
python tools/run_checks.py
```

依次执行构建、自检、自检 JSON 汇总与反向对照，把每条命令的完整输出、真实退出码与耗时写进 `docs/checks/` 下的四个日志（`build.log`、`validate.log`、`validate-json.log`、`selftest-negative.log`）。任一步非 0 退出，脚本以该退出码结束。仓库内现有的 `docs/checks/*.log` 就是这条命令的真实产物。

## 逐条验收对照

| 验收标准 | 实现 | 证据 |
| --- | --- | --- |
| 1. 共 30 题，题型数量与本单一致 | `bank/questions.json` 共 30 条，`type` 计数为 single_choice 8、multiple_choice 6、true_false 4、scenario 12 | `docs/checks/validate.log` 中「题数等于 30」与「题型分布 8/6/4/12」两行 |
| 2. 查重判定类情景不少于 5 道，每道附 2 条虚构记录 | S01 至 S05 共 5 道，对应 `fixtures/dedup-001.json` 至 `dedup-006.json`，每组 2 条记录，含名称、统一社会信用代码、联系人、更新时间 | `docs/checks/validate.log` 中「查重判定类情景不少于 5 道」「查重素材各含 2 条记录且字段齐备」两行 |
| 3. 每题都有答案、解析与知识点 | 自检逐题断言 answer / explanation / knowledge_point 非空，解析不少于 40 字，知识点格式为 `KP-nn 名称` | `docs/checks/validate.log` 中「八个字段齐备且非空」「解析长度不少于 40 字」「知识点编号格式」三行；`bank/knowledge-map.md` 列出 12 个知识点与题号 |
| 4. JSON 能被标准解析器解析 | `json.load` 解析 `bank/questions.json`；CSV 侧用 `csv.DictReader` 解析后与 JSON 逐题比对 | `docs/checks/validate.log` 中「questions.json 存在且可被标准 json 解析」「CSV 与 JSON 逐题逐字段一致」两行 |

## 题型与情景分布

| 类别 | 题号 | 素材 |
| --- | --- | --- |
| 查重判定（5 道） | S01 - S05 | dedup-001 ~ 004、dedup-006 |
| 导入校验报告纠错（2 道） | S06 - S07 | import-report-001、import-report-002 |
| 导出申请审批（2 道） | S08 - S09 | export-requests-001、export-requests-002 |
| 审计日志排查（1 道） | S10 | audit-log-001.log |
| AI 清洗建议复核（2 道） | S11 - S12 | ai-suggestions-001、ai-suggestions-002 |

5 组查重记录覆盖了五种结论形态：代码相同名称不同（确定重复，考察更名）、代码缺失但名称地址法人一致（确定重复，须核对营业执照）、字号相同主体不同（不重复，登记为关联企业）、曾用名与现用名交叉（疑似重复，须调取更名证明）、第 18 位校验位被人工补录错误（确定重复并修正代码）。题干只引用素材编号与关键字段，完整记录在 `fixtures/` 中。

两道 AI 复核情景题分别考察「可采纳的确定性规则」与「必须拦下的破坏性动作、合并动作与对外发送」：S11 的判断依据是动作性质而非置信度，S12 追加了「前 17 位相同不等于同一主体」这一容易被置信度掩盖的陷阱。

## 数据声明

题库与素材中的全部企业名称、统一社会信用代码、人名、电话、地址、批次号、审批单号均为虚构，不指向任何真实登记主体或自然人。统一社会信用代码按 GB 32100-2015 的规则构造：18 位、字符集为 31 个字符、校验位按加权模 31 计算，因此格式合法但不对应任何真实企业。`fixtures/dedup-006.json` 中 R-71556 的代码是一个故意不通过校验位的反例，已在 `uscc_valid` 字段与题干中标注，并由自检脚本单独断言。

## 对接点

本单不依赖其他工单，也不含接口调用。若后续把这套题库接入培训系统，题目读取点为 `bank/questions.json`（每题 8 个字段，`type` 取值 single_choice / multiple_choice / true_false / scenario），素材读取点为 `fixtures/` 下同名文件，情景题到素材的对应关系见 `data/fixtures.json`。