# RAG 检索层评测报告

- 评测集：18 题（可评分 15，无答案 3）
- 检索方式：BM25，top-5
- **Hit@5**：73.3%
- **文档覆盖率**：83.3%（多跳题只算命中一部分也算部分分）
- **MRR**：0.800

## 分类型

| 类型 | 题数 | 命中 | 命中率 |
|---|---|---|---|
| single | 10 | 9 | 90% |
| multi | 3 | 0 | 0% |
| distractor | 2 | 2 | 100% |

## 逐题

| 题号 | 类型 | 问题 | 期望文档 | 命中 | 实际排名 |
|---|---|---|---|---|---|
| Q01 | single | How to skip a test conditionally? | skipping.rst | ✅ | skipping.rst > markers.rst |
| Q02 | single | How to register a custom marker such as slow? | markers.rst | ✅ | markers.rst > mark.rst > simple.rst |
| Q03 | single | How to assert that a function raises an exception? | assert.rst | ✅ | getting-started.rst > assert.rst > skipping.rst |
| Q04 | single | How to capture print output produced by a test? | capture-stdout-stderr.rst | ✅ | capture-stdout-stderr.rst > output.rst |
| Q05 | single | What scopes does a fixture support and which one is the default? | fixtures.rst | ✅ | adopt.rst > fixtures.rst > writing_plugins.rst > cache.rst |
| Q06 | single | How to use a temporary directory in a test? | tmp_path.rst | ✅ | builtin.rst > tmp_path.rst |
| Q07 | single | How to temporarily change an environment variable or replace a function? | monkeypatch.rst | ✅ | simple.rst > monkeypatch.rst > goodpractices.rst |
| Q08 | single | How to find out which tests are the slowest? | usage.rst | ❌ | simple.rst > plugins.rst > output.rst > pythonpath.rst |
| Q09 | single | How to re-run only the tests that failed in the previous run? | cache.rst | ✅ | cache.rst > usage.rst |
| Q10 | single | How to make examples in documentation run as tests? | doctest.rst | ✅ | doctest.rst > mark.rst > contents.rst > simple.rst > writing_plugins.rst |
| Q11 | multi | How to run only the slow marked tests inside a CI pipeline? | markers.rst, ci.rst | ❌ | ci.rst > simple.rst > usage.rst > mark.rst |
| Q12 | multi | How to provide multiple sets of parameters through a fixture? | parametrize.rst, fixtures.rst | ❌ | parametrize.rst > simple.rst > doctest.rst |
| Q13 | multi | How to skip tests that are not supported on Windows? | skipping.rst, markers.rst | ❌ | skipping.rst > doctest.rst |
| Q17 | distractor | How to skip all tests defined in a class? | skipping.rst | ✅ | skipping.rst > fixtures.rst > unittest.rst > markers.rst |
| Q18 | distractor | How to assert that a specific warning is emitted by a block of code? | capture-warnings.rst | ✅ | capture-warnings.rst > builtin.rst > monkeypatch.rst |

## 失败分析

- **Q08**（How to find out which tests are the slowest?）：期望 ['usage.rst']，实际 ['simple.rst', 'plugins.rst', 'output.rst', 'pythonpath.rst']
- **Q11**（How to run only the slow marked tests inside a CI pipeline?）：期望 ['markers.rst', 'ci.rst']，实际 ['ci.rst', 'simple.rst', 'usage.rst', 'mark.rst']
- **Q12**（How to provide multiple sets of parameters through a fixture?）：期望 ['parametrize.rst', 'fixtures.rst']，实际 ['parametrize.rst', 'simple.rst', 'doctest.rst']
- **Q13**（How to skip tests that are not supported on Windows?）：期望 ['skipping.rst', 'markers.rst']，实际 ['skipping.rst', 'doctest.rst']
