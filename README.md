# S1-PROTO-040 驾驶舱时效分页原型（DASH-SLA）

本包交付管理驾驶舱「服务时效」分页的可点击原型：单文件 index.html + 10 个独立状态帧 + 交互说明（含 SLA 计时口径）+ 期望值 CSV + 10 张真实浏览器渲染截图。全部数据虚构。

## 一条命令复跑

```
python tools/gen.py        # 重新生成全部交付物（幂等，两侧字节一致）
python -m pytest tests -q  # 用例逐条比对（30 条断言来自 verify，用例另计）
python tools/verify.py     # 逐条 AC 断言 + 交叉核对（30/30 PASS）
python tools/mutate.py     # 变异测试：改坏 12 处，每处都必须让测试变红
python tools/build_docs.py # 由实跑结果重建本 README 与 ACCEPTANCE
python tools/make_zip.py   # 打包并生成 SHA256SUMS
```

## 环境依赖

- Python 3.11+（仅标准库与 pytest；无第三方运行时依赖）
- 截图生成需要 playwright + chromium（可选；已随包提供渲染好的 10 张 PNG，不装也能核对全部文本产物）

## 目录与交付物

| 路径 | 内容 |
| --- | --- |
| `docs/index.html` | 单文件可点击原型（6 环节卡 + 趋势 + 8 列明细 + SOP 监控 + 排行 + 交互脚本），零外链 |
| `docs/frames/f_*.html` | 10 个独立状态帧（主画板/环节筛选/负责人筛选/SOP 高亮/排行/空态/加载/报错/导出/单据预告） |
| `docs/INTERACTION.md` | 交互说明（6 个交互点 + 状态帧清单 + 页面结构 + 不实现部分） |
| `docs/sla_timing.md` | SLA 计时口径（公式 + 非工作时间定义 + 手算样例） |
| `docs/sla_expected.csv` | 6 环节 7 列期望值 |
| `docs/sla_detail.csv` | 超时明细 8 列（供买家独立重算达成率与排行） |
| `docs/coverage.csv` | 环节 × 明细覆盖对照表 |
| `docs/shots/*.png` | 10 张画板截图（真实无头 Chromium 渲染） |
| `pkg/engine.py` | 数据与规则引擎（达成率/超时/工时口径/排行全部由此算出） |
| `pkg/render.py` | 服务端渲染（全部内容进 DOM，JS 只做显隐与筛选） |
| `tests/test_proto.py` | 结构层 + 交叉核对用例（37 条） |

## 自检读数（本包实测）

| 项 | 读数 |
| --- | --- |
| verify 断言 | 30/30 PASS |
| 变异测试 | CAUGHT 12 / MISSED 0 / INVALID 0 |
| PII 扫描 | scanned=44 hits=0 |
| pytest | 见 `python -m pytest tests -q` 输出 |

## 跨平台说明

全部文本文件显式以 LF（newline 参数设为换行符）写出，Windows 与 Ubuntu 两侧生成物字节一致；
校验和只覆盖文本产物（截图等渲染产物不进校验和——它们随浏览器版本变化）。
