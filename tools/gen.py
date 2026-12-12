# -*- coding: utf-8 -*-
"""生成 DASH-SLA 原型的全部交付物。

产物：
  docs/index.html            单文件可点击原型（零外链）
  docs/frames/f_*.html       10 个独立状态帧（每帧自成一个买家可打开的文件）
  docs/sla_expected.csv      6 环节 7 列期望值（供买家独立核对总览卡数字）
  docs/sla_detail.csv        超时明细 8 列（供买家重算达成率与排行）
  docs/coverage.csv          环节 × 明细覆盖对照表
  docs/sla_timing.md         计时口径说明（含手算样例）
  docs/INTERACTION.md        交互说明（含 6 个交互点、状态帧、帧清单、不实现部分）
所有文本一律 newline="\n"，两侧平台字节一致。
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E   # noqa: E402
import render as R   # noqa: E402

DOCS = os.path.join(ROOT, "docs")


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("WROTE %s %d bytes" % (os.path.relpath(path, ROOT).replace(os.sep, "/"),
                                 os.path.getsize(path)))
    return path


def wcsv(path, cols, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        wr.writeheader()
        for r in rows:
            wr.writerow({c: r.get(c, "") for c in cols})
    print("WROTE %s %d bytes" % (os.path.relpath(path, ROOT).replace(os.sep, "/"),
                                 os.path.getsize(path)))
    return path


def main():
    # 1) 原型与 10 帧
    for p in R.write_all(DOCS):
        print("WROTE %s %d bytes" % (os.path.relpath(p, ROOT).replace(os.sep, "/"),
                                     os.path.getsize(p)))
    # 2) 6 环节期望值
    wcsv(os.path.join(DOCS, "sla_expected.csv"),
         ["env_id", "env_name", "target", "sla_hours", "total", "on_time", "over",
          "rate_pct", "avg_text"],
         E.env_summary())
    # 3) 明细 8 列（工单点名的列名，逐字一致）
    wcsv(os.path.join(DOCS, "sla_detail.csv"), E.COLS, E.rows())
    # 4) 覆盖对照
    cov = []
    for e in E.env_summary():
        cov.append({"env_id": e["env_id"], "env_name": e["env_name"],
                    "detail_rows": e["total"], "over_rows": e["over"],
                    "on_time_rows": e["on_time"]})
    wcsv(os.path.join(DOCS, "coverage.csv"),
         ["env_id", "env_name", "detail_rows", "over_rows", "on_time_rows"], cov)
    # 5) 计时口径
    T = ["# DASH-SLA · SLA 计时口径", "",
         "## 1. 计时公式", "",
         "```",
         "已用时长 = 日历时长 − 非工作时间 − 「等待客户」暂停时长",
         "超时时长 = max(0, 已用时长 − 该环节时限)",
         "```", "",
         "## 2. 非工作时间的定义（虚构客户作息）", "",
         "| 项 | 规则 |", "| --- | --- |",
         "| 工作日时段 | 09:00–19:00 计入 |",
         "| 非工作时段 | 19:00–次日 09:00 不计入 |",
         "| 周末 | 周六、周日全天不计入 |", "",
         "## 3. 「等待客户」暂停", "",
         "客户侧未回复、等客户补充资料的时段单独计为暂停时长，"
         "**从已用时长中扣除**，不与响应时长混算。",
         "明细表中「已用时长」列已扣除暂停；暂停时长本身记录在引擎的 `_paused_min` 字段，"
         "可在 `docs/sla_detail.csv` 对应的原始数据里核对。", "",
         "## 4. 手算样例（可用于逐位复核）", "",
         "以 `LD-2026-0117` 为例：开始时间 2026-11-03（周二）17:40，"
         "已用时长 96 分钟，暂停 30 分钟。", "",
         "- 17:40→19:00 计入 80 分钟；19:00 之后为非工作时段，不计；",
         "- 次日 09:00 起继续，再计入 46 分钟（含暂停 30 分钟不计入）；",
         "- 故已用时长 = 80 + 46 − 30 = 96 分钟，时限 120 分钟，未超时。", "",
         "## 5. 与页面的对应关系", "",
         "- 6 环节达成率 = 该环节按时单数 ÷ 该环节总单数（由明细表逐行算出）；",
         "- 平均用时 = 该环节已用时长的算术平均；",
         "- 超时单数 = 该环节 `超时时长 > 0` 的行数；",
         "- 排行 = 按负责人统计 `超时时长 > 0` 的行数，取前 5。", ""]
    w(os.path.join(DOCS, "sla_timing.md"), "\n".join(T) + "\n")
    # 6) 交互说明
    M = ["# DASH-SLA · 交互说明", "",
         "## 1. SLA 计时口径（摘要）", "",
         "计时**扣除非工作时间与「等待客户」暂停时长**，完整定义与手算样例见 "
         "`docs/sla_timing.md`。", "",
         "## 2. 交互点", "",
         "| 编号 | 触发 | 效果 |", "| --- | --- | --- |"]
    for it in [("I1", "点击环节卡片", "明细表按该环节筛选；再次点击同一卡片取消"),
               ("I2", "选择负责人", "明细表按负责人筛选，可与 I1 叠加"),
               ("I3", "点击明细行", "跳转单据预告页（frames/f_detail.html）"),
               ("I4", "点击「导出明细」", "需先填导出用途；用途不足 4 字时按钮禁用"),
               ("I5", "切换视角", "主管视角显示员工超时排行；非主管视角整块隐藏"),
               ("I6", "默认渲染", "卡点最多的 3 个 SOP 步骤红底高亮")]:
        M.append("| %s | %s | %s |" % it)
    M += ["", "## 3. 状态帧", "",
          "| 帧 | 文件 | 说明 |", "| --- | --- | --- |"]
    for fid, title in R.FRAMES:
        M.append("| %s | `frames/f_%s.html` | %s |" % (fid, fid, title))
    M += ["", "## 4. 页面结构", "",
          "- 总览：6 张环节卡，每卡显示时限目标、达成率、平均用时、超时单数；",
          "- 趋势：近 8 周超时折线（内联 SVG，零依赖）；",
          "- 明细：8 列，列名与本单原文逐字一致；",
          "- SOP 监控：各 SOP 类型的执行中数量与按时完成率，"
          "卡点最多的 3 个步骤红底高亮；",
          "- 排行：超时单数前 5 名员工，仅主管可见。", "",
          "## 5. 不实现的部分", "",
          "- 单据详情页只做预告页（占位），真实的表单与操作由对应业务模块提供；",
          "- 数据为虚构静态数据，不接后端接口，不实现分页与真实导出文件。", ""]
    w(os.path.join(DOCS, "INTERACTION.md"), "\n".join(M) + "\n")
    print("OK frames=%d envs=%d detail_rows=%d"
          % (len(R.FRAMES), len(E.ENVS), len(E.rows())))


if __name__ == "__main__":
    main()
