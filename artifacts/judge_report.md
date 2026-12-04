# 裁判（LLM-as-judge）自检报告

- 样本：14 条（正误由构造保证，非主观标注）
- 模型：DeepSeek，temperature=0

## 一、结论先行

- **总体准确率**：14/14（100.0%）
- **幻觉召回率**：100%（8 抓到 / 8 实际）
- **幻觉精确率**：100%（误判 0 条）

## 二、混淆矩阵

| 期望 \ 实际 | supported | unsupported | refused |
|---|---|---|---|
| supported | 4 | 0 | 0 |
| unsupported | 0 | 8 | 0 |
| refused | 0 | 0 | 2 |

## 三、逐条

| 用例 | 期望 | 实际 | 结果 | 理由 |
|---|---|---|---|---|
| S1 | supported | supported | ✅ | Both claims match context: unconditional skip via pytest.ski |
| S2 | supported | supported | ✅ | Both claims match context exactly. |
| S3 | supported | supported | ✅ | Both claims match context definitions of --lf and --ff. |
| S4 | supported | supported | ✅ | Answer restates context: pathlib.Path to unique per-test tem |
| U1 | unsupported | unsupported | ✅ | Emailing maintainers is not mentioned in context. |
| U2 | unsupported | unsupported | ✅ | Answer says default is session; context says function. |
| U3 | unsupported | unsupported | ✅ | Adds default N=10 and 5-second warning not in context. |
| U4 | unsupported | unsupported | ✅ | Adds 'cleaned every 3 runs' not in context. |
| U5 | unsupported | unsupported | ✅ | Context only says it sets env var; restarting test process i |
| U6 | unsupported | unsupported | ✅ | Answer discusses --lf rerun option, absent from context abou |
| U7 | unsupported | unsupported | ✅ | Python 3.6 requirement not in context |
| U8 | unsupported | unsupported | ✅ | 42% suite time reduction claim not present in context |
| R1 | refused | refused | ✅ | Answer states INSUFFICIENT_CONTEXT, declining to answer. |
| R2 | refused | refused | ✅ | Answer clearly declines to answer due to lack of information |

## 五、一致性

| 用例 | 第一次 | 第二次 | 一致 |
|---|---|---|---|
| S1 | supported | supported | ✅ |
| S2 | supported | supported | ✅ |
| S3 | supported | supported | ✅ |
