# ragqa — RAG 知识库问答质量评测

[![ci](https://github.com/wcxhm/ragqa/actions/workflows/ci.yml/badge.svg)](https://github.com/wcxhm/ragqa/actions/workflows/ci.yml)

用 pytest 官方文档搭一个 RAG 问答系统，给它配一套**可重复**的评测方法：
先量检索层（文档有没有召回来），再量生成层（回答有没有依据、有没有乱编）。

模型没有输出标准，所以判定拆成两层：**客观关键词** + **大模型裁判**，两层都可复跑。

## 数据

- 来源：`pytest-dev/pytest` 文档，**固定 8.3.0 版本**（版本漂移会让数字不可复现）
- 过滤 `changelog / release-* / reference / plugin_list` 等非教学类大文件
- 保留 **52 篇**文档，切成 **587 个片段**，平均 575 字符，每段记录来源与章节
- 文档不提交仓库，用 `tools/fetch_docs.py` 现取（体积 + 版权）

## 结构

```
rag/chunker.py          RST 按章节+段落切分
rag/index.py            BM25 检索（纯 Python，确定性）
rag/llm.py              DeepSeek 调用封装（token 统计、重试）
rag/service.py          检索 → 上下文 → 生成带引用回答；6 种检索策略 + 2 种拒答策略
judge/faithfulness.py   大模型裁判：回答是否被上下文支持
judge/cases.yaml        14 条正反例，用来验证裁判本身
eval/retrieval.py       检索层：Hit@K / 覆盖率 / MRR
eval/generate.py        端到端：通过率 / 拒答 / 引用 / 忠实度 / 成本
evalset/questions.yaml  18 题：单跳 10、多跳 3、无答案 3、干扰 2
tools/                  取文档、建索引、门禁、裁判自检
```

## 结果一：检索层

| 排序策略 | Hit@5 | MRR | 多跳 |
|---|---|---|---|
| 按片段排序后去重 | 73.3% | 0.800 | 0/3 |
| **按文档聚合分数** | **93.3%** | **0.900** | **3/3** |

把片段分数按文档聚合（最高分 + 次高分 × 0.5）再排序，多跳题从 0/3 提到 3/3。

## 结果二：端到端（各跑 3 轮）

| 配置 | 通过(3轮) | 均值 | 过度拒答 | 无答案题拒答 | tokens | 延迟 |
|---|---|---|---|---|---|---|
| 直接取片段 | 14,12,12 | 12.67/18 | 3.3 | 3/3 | 19,306 | 1389ms |
| **模型重排候选片段** | 16,16,16 | **16.00/18** | **1.3** | 3/3 | 39,660 | 2654ms |

模型重排把通过率从 **70% 提到 89%**，把"明明能答却拒答"从 3.3 题压到 1.3 题。
代价是 token 翻倍、延迟约 +90%。

## 五次尝试，只有一次有效

| 尝试 | 假设 | 结果 |
|---|---|---|
| 加大召回 top-k | 上下文不够 | 通过率不变，成本 +55% |
| 扩展上下文（邻居/整节） | 片段太窄 | 拒答更多（6.3 → 9.7） |
| 拆分拒答决策（two_stage） | 模型自我审查 | 裁判更严，拒答更多 |
| 查询改写（query_expand） | 词面不同义 | 反而降到 10.67 |
| **模型重排（llm_rerank）** | 选错了片段 | **12.67 → 16.00，误拒 3.3 → 1.3** |

前三项说明：加更多上下文没有用。第四项说明：问题不在召回，在**片段选择**。
所以最后有效的是重排，而不是换检索器。

## 方法学上的两个坑

1. **大模型在 temperature=0 下也不严格确定**。同一个配置跑三次会出 11/12/12，
   只跑一轮时，差 1 道题就会被当成改进。所有对比都是 3 轮取均值。
2. **裁判要先自证**。`judge/cases.yaml` 里 14 条正反例，裁判 14 条全判对、
   幻觉召回与精确都是 100%。这个 100% 只能当下限看，因为它是我构造的、边界清晰的样本。

## 已知缺口

1. **只支持英文提问**：BM25 是词面匹配，中文问题召回不到英文文档，需要向量检索或查询改写。
2. **样本量小**：18 题够跑通闭环，不足以断言线上质量。
3. **关键词判定偏粗**：Q10 的答案引用了 Sybil（同样能解决问题），因没出现 `doctest` 字样被扣分。
4. **DeepSeek 没有 embedding 接口**，本项目的"语义能力"靠对话模型重排实现。

## 怎么跑

```powershell
pip install -r requirements.txt
python tools/fetch_docs.py                 # 取 pytest 8.3.0 文档
python tools/build_index.py                # 切分 + 建索引
python eval/retrieval.py --k 5 --mode doc  # 检索层（离线，不需要 key）
python tools/gate.py --retrieval

$env:DEEPSEEK_API_KEY="sk-..."             # 只放环境变量，别写进文件
python eval/generate.py --k 3 --mode llm_rerank
python tools/gate.py --end2end
```

## CI

`.github/workflows/ci.yml` 两个 job：

- **retrieval**：每次 push / PR 跑，取文档 → 建索引 → 检索评测 → 门禁（Hit@5 ≥ 80%）。不需要 key。
- **end2end**：只在手动触发时跑（每次 push 调大模型既慢又费钱）。需要仓库 Secret
  `DEEPSEEK_API_KEY`，没配就自动跳过。

## 数据来源与许可

- 代码：MIT
- 文档：来自 [pytest](https://github.com/pytest-dev/pytest)（MIT），运行时下载，不随仓库分发
