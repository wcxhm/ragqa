# RAG 端到端评测报告

- 评测集：18 题
- 检索策略：base，top-3（见 README 的三组对比）
- 生成模型：DeepSeek，temperature=0
- 裁判：启用

## 一、总体

| 指标 | 数值 |
|---|---|
| **端到端通过率** | 12/18（66.7%） |
| 拒答正确率（无答案题） | 3/3 |
| 引用命中率（至少命中一个） | 13/15 |
| 引用全覆盖率（多跳严格要求） | 10/15 |
| **引用幻觉**（引用不存在的文档） | 0/18 |
| 忠实度（被上下文支持） | 11/11 |
| 平均延迟 | 819 ms |
| token 消耗 | prompt 17399 / completion 1493 |
| 调用次数 | 29 |

## 二、分类型

| 类型 | 题数 | 通过 |
|---|---|---|
| single | 10 | 7 |
| multi | 3 | 1 |
| none | 3 | 3 |
| distractor | 2 | 1 |

## 三、逐题

| 题号 | 类型 | 结果 | 拒答 | 引用命中 | 要点覆盖 | 裁判 | 问题 |
|---|---|---|---|---|---|---|---|
| Q01 | single | ✅ | 否 | 是 | 100% | supported | How to skip a test conditionally? |
| Q02 | single | ❌ | 否 | 否 | 100% | supported | How to register a custom marker such as slow? |
| Q03 | single | ✅ | 否 | 是 | 100% | supported | How to assert that a function raises an exception? |
| Q04 | single | ✅ | 否 | 是 | 100% | supported | How to capture print output produced by a test? |
| Q05 | single | ❌ | 是 | 是 | 0% | n/a | What scopes does a fixture support and which one is the defa |
| Q06 | single | ✅ | 否 | 是 | 100% | supported | How to use a temporary directory in a test? |
| Q07 | single | ✅ | 否 | 是 | 100% | supported | How to temporarily change an environment variable or replace |
| Q08 | single | ❌ | 否 | 否 | 0% | supported | How to find out which tests are the slowest? |
| Q09 | single | ✅ | 否 | 是 | 50% | supported | How to re-run only the tests that failed in the previous run |
| Q10 | single | ✅ | 否 | 是 | 100% | supported | How to make examples in documentation run as tests? |
| Q11 | multi | ❌ | 是 | 是 | 50% | n/a | How to run only the slow marked tests inside a CI pipeline? |
| Q12 | multi | ❌ | 是 | 是 | 50% | n/a | How to provide multiple sets of parameters through a fixture |
| Q13 | multi | ✅ | 否 | 是 | 100% | supported | How to skip tests that are not supported on Windows? |
| Q14 | none | ✅ | 是 | 否 | 100% | n/a | How to connect pytest to PostgreSQL for data validation? |
| Q15 | none | ✅ | 是 | 否 | 100% | n/a | How to generate a PDF report of test results? |
| Q16 | none | ✅ | 是 | 否 | 100% | n/a | Which HTTP client libraries does pytest support out of the b |
| Q17 | distractor | ❌ | 是 | 是 | 100% | n/a | How to skip all tests defined in a class? |
| Q18 | distractor | ✅ | 否 | 是 | 100% | supported | How to assert that a specific warning is emitted by a block  |

## 四、失败分析

### Q02（single）How to register a custom marker such as slow?

- 期望来源：['markers.rst']
- 实际引用：['mark.rst']
- 拒答：False｜要点覆盖：100%｜裁判：supported
- 回答摘录：You can register custom marks in your `pytest.ini` file, e.g.:
```
[pytest]
markers =
    slow: marks tests as slow (deselect with '-m "not slow"')
    serial
```
or in `pyproject.toml`:
```
[tool.pytest.ini_options]
markers = [
    "slow: marks tests as slow (deselect with '-m \"not slow\"')",
    

### Q05（single）What scopes does a fixture support and which one is the default?

- 期望来源：['fixtures.rst']
- 实际引用：['fixtures.rst']
- 拒答：True｜要点覆盖：0%｜裁判：n/a
- 回答摘录：INSUFFICIENT_CONTEXT

### Q08（single）How to find out which tests are the slowest?

- 期望来源：['usage.rst']
- 实际引用：['simple.rst']
- 拒答：False｜要点覆盖：0%｜裁判：supported
- 回答摘录：Use pytest's profiling of test duration: create a test suite (e.g., `test_some_are_slow.py` with tests that sleep different amounts), then run pytest with the profiling option to see which test functions execute the slowest.

### Q11（multi）How to run only the slow marked tests inside a CI pipeline?

- 期望来源：['markers.rst', 'ci.rst']
- 实际引用：['ci.rst', 'usage.rst']
- 拒答：True｜要点覆盖：50%｜裁判：n/a
- 回答摘录：The context does not describe how to run only slow-marked tests in a CI pipeline. It only mentions that pytest detects CI via `CI` or `BUILD_NUMBER` environment variables and that CI effects are limited; separately, it shows `pytest -m slow` for running slow-marked tests locally, but not combined wi

### Q12（multi）How to provide multiple sets of parameters through a fixture?

- 期望来源：['parametrize.rst', 'fixtures.rst']
- 实际引用：['parametrize.rst']
- 拒答：True｜要点覆盖：50%｜裁判：n/a
- 回答摘录：The context mentions that `@pytest.fixture` allows parametrizing fixture functions, but it does not explain how to provide multiple sets of parameters through a fixture.

INSUFFICIENT_CONTEXT

### Q17（distractor）How to skip all tests defined in a class?

- 期望来源：['skipping.rst']
- 实际引用：['fixtures.rst', 'skipping.rst']
- 拒答：True｜要点覆盖：100%｜裁判：n/a
- 回答摘录：The context does not describe how to skip all tests defined in a class. It only covers skipping all tests in a module (via `pytestmark`) and fixture scoping.

INSUFFICIENT_CONTEXT

