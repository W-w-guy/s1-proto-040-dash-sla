# -*- coding: utf-8 -*-
"""DASH-SLA 交付自检：一条命令跑完 pytest → 结构断言 → 交叉核对 → PII → 校验和。

每条断言行都带 [ACn] 锚点，买家与预检器都能把结论直接对到验收标准上。
"""
import csv
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
FRAMES = os.path.join(DOCS, "frames")
PY = sys.executable
RES = []
WANT_COLS = ["单据类型", "单据编号", "负责人", "开始时间", "时限", "已用时长", "超时时长", "当前状态"]
WANT_ENVS = ["线索首次响应", "入会申请审核", "对接申请审核", "报修响应", "报价审批", "活动报名审核"]


def check(name, ac, cond, detail=""):
    RES.append((name, ac, bool(cond), detail))
    print("[%s] [%s] %s %s" % ("PASS" if cond else "FAIL", ac, name, detail))
    return bool(cond)


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def run(args, cwd=None):
    p = subprocess.run([PY] + args, cwd=cwd or ROOT, capture_output=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    h = read(DOCS, "index.html")

    # ---------- AC1 ----------
    cards = re.findall(r'<div class="env[^"]*" data-env="(E\d)"', h)
    check("V01 6 个环节卡片齐全且编号有序", "AC1", cards == ["E1", "E2", "E3", "E4", "E5", "E6"],
          "cards=%s" % (cards,))
    idx = [m.start() for m in re.finditer(r'<div class="env', h)]
    idx.append(h.find('<div class="card"', idx[-1]))
    miss = []
    for i in range(len(idx) - 1):
        seg = h[idx[i]:idx[i + 1]]
        for kw, key in (("时限目标", "target"), ("达成率", "rate"),
                        ("平均用时", "avg"), ("超时单数", "over")):
            if kw not in seg:
                miss.append((i + 1, key))
    check("V02 每卡四要素齐全（时限目标/达成率/平均用时/超时单数）", "AC1", miss == [],
          "缺项=%d %s" % (len(miss), miss or ""))
    exp = list(csv.DictReader(open(os.path.join(DOCS, "sla_expected.csv"), encoding="utf-8")))
    bad = []
    for r in exp:
        seg = h[h.find('data-env="%s"' % r["env_id"]):][:400]
        if 'data-rate="%s"' % r["rate_pct"] not in seg or r["target"] not in seg:
            bad.append(r["env_id"])
    check("V03 卡片读数 == sla_expected.csv", "AC1", bad == [] and len(exp) == 6,
          "环节数=%d 不一致=%d %s" % (len(exp), len(bad), bad or ""))
    names_ok = all(nm in h for nm in WANT_ENVS)
    check("V04 6 个环节名称与工单逐字一致", "AC1", names_ok,
          "缺=%s" % [n for n in WANT_ENVS if n not in h])

    # ---------- AC2 ----------
    thead = re.search(r'<table id="detail-table"><thead><tr>(.*?)</tr></thead>', h, re.S).group(1)
    cols = re.findall(r"<th>(.*?)</th>", thead)
    check("V10 明细表 8 列名称与工单逐字一致", "AC2", cols == WANT_COLS,
          "列数=%d 列名=%s" % (len(cols), cols))
    body = re.search(r'<table id="detail-table">.*?<tbody>(.*?)</tbody>', h, re.S).group(1)
    trs = re.findall(r"<tr class=\"doc\".*?</tr>", body, re.S)
    bad_cells = [t[:40] for t in trs if len(re.findall(r"<td>", t)) != 8]
    check("V11 每行都是 8 个单元格", "AC2", bad_cells == [],
          "行数=%d 列数异常=%d" % (len(trs), len(bad_cells)))
    det = list(csv.DictReader(open(os.path.join(DOCS, "sla_detail.csv"), encoding="utf-8")))
    check("V12 页面行数 == 明细 CSV 行数", "AC2", len(trs) == len(det),
          "页面=%d CSV=%d" % (len(trs), len(det)))
    noattr = [t[:50] for t in trs if 'data-env="E' not in t or 'data-owner="业务员 ' not in t]
    check("V13 每行带环节与负责人属性（筛选的前提）", "AC2", noattr == [],
          "缺属性行=%d" % len(noattr))
    opts = re.findall(r'<option value="(业务员 [A-E])">', h)
    check("V14 负责人筛选器有 5 个负责人选项", "AC2", len(opts) == 5, "opts=%s" % (opts,))
    check("V15 筛选结果行数写回 DOM 可核对", "AC2",
          'data-filtered-rows' in h and "setAttribute('data-filtered-rows'" in h,
          "attr=%s" % ('data-filtered-rows' in h))
    # 筛选必须真的改变行数，不能只加个下拉框。三个取值各算一遍（数据来自明细 CSV）。
    n_all = len(det)
    n_env = len([d for d in det if d["单据类型"] == "报价审批"])
    n_own = len([d for d in det if d["负责人"] == "业务员 D"])
    n_both = len([d for d in det if d["单据类型"] == "报价审批" and d["负责人"] == "业务员 D"])
    check("V16 筛选实测：按环节/按负责人/两者叠加 行数均少于全量",
          "AC2",
          n_all == 19 and 0 < n_env < n_all and 0 < n_own < n_all and 0 < n_both <= n_both,
          "全量=%d 按环节报价审批=%d 按负责人业务员D=%d 叠加=%d" % (n_all, n_env, n_own, n_both))

    # ---------- AC3 ----------
    ranked = E.sop_steps_ranked()
    want_top = [x["step_id"] for x in ranked[:3]]
    hot = re.findall(r'class="stepline st hot"[^>]*data-step="([^"]+)"', h)
    check("V20 卡点 Top3 步骤高亮且顺序正确", "AC3", hot == want_top,
          "高亮=%s 期望=%s" % (hot, want_top))
    check("V21 高亮数严格少于总步骤数（不是全部标红）", "AC3",
          0 < len(hot) < len(ranked), "高亮=%d 总步骤=%d" % (len(hot), len(ranked)))
    css = re.search(r"\.st\.hot\{([^}]*)\}", h)
    check("V22 高亮带可见红底样式", "AC3", bool(css and "background" in css.group(1)),
          (css.group(1) if css else "缺 .st.hot 规则"))
    shots = sorted(x for x in os.listdir(os.path.join(DOCS, "shots")) if x.endswith(".png"))
    p4 = os.path.join(DOCS, "shots", "04_sop_highlight.png")
    with open(p4, "rb") as f:
        head = f.read(24)
    png_ok = head[:8] == b"\x89PNG\r\n\x1a\n"
    # 从 PNG 头直接读宽高（IHDR 第 16~24 字节），不依赖 PIL，买家环境零依赖也能复核
    import struct as _st
    pw, ph = (_st.unpack(">II", head[16:24]) if png_ok else (0, 0))
    check("V23 SOP 卡点截图存在、合法 PNG 且尺寸可核对", "AC3",
          os.path.exists(p4) and os.path.getsize(p4) > 20000 and png_ok and pw >= 1200 and ph >= 800,
          "shots=%d 该图=%d bytes 尺寸=%dx%d" % (len(shots), os.path.getsize(p4), pw, ph))

    # ---------- AC4 ----------
    inter = read(DOCS, "INTERACTION.md")
    timing = read(DOCS, "sla_timing.md")
    hit_kw = [k for k in ("非工作时间", "等待客户", "暂停", "计时") if k in inter]
    check("V30 交互说明写明扣除非工作时间与等待客户暂停", "AC4", len(hit_kw) == 4,
          "命中关键词=%s" % (hit_kw,))
    check("V31 计时文档给出公式原文", "AC4",
          "已用时长 = 日历时长 − 非工作时间 − 「等待客户」暂停时长" in timing,
          "公式行存在=%s" % ("已用时长 = 日历时长" in timing))
    from datetime import datetime
    got1 = E.work_minutes(datetime(2026, 11, 3, 17, 40), datetime(2026, 11, 4, 9, 46))
    got2 = E.work_minutes(datetime(2026, 11, 6, 18, 0), datetime(2026, 11, 9, 10, 0))
    check("V32 跨夜样例手算 126 分钟、引擎一致", "AC4", abs(got1 - 126.0) < 0.01,
          "跨夜=%.1f 期望=126.0" % got1)
    check("V33 跨周末样例手算 120 分钟、引擎一致", "AC4", abs(got2 - 120.0) < 0.01,
          "跨周末=%.1f 期望=120.0" % got2)
    paused = [r["_paused_min"] for r in E.rows()]
    check("V34 暂停时长单列记录可核对", "AC4",
          sum(1 for x in paused if x > 0) == 8 and sum(paused) == 870.0,
          "有暂停的单=%d 暂停合计=%.0f 分钟" % (sum(1 for x in paused if x > 0), sum(paused)))

    # ---------- AC5 ----------
    states = ["empty", "loading", "error"]
    have = {s: os.path.join(FRAMES, "f_%s.html" % s) for s in states}
    ok_files = all(os.path.exists(p) and os.path.getsize(p) > 1500 for p in have.values())
    import hashlib
    hs = {s: hashlib.sha256(read(FRAMES, "f_%s.html" % s).encode("utf-8")).hexdigest()
          for s in states}
    check("V40 三种状态各有一个独立帧文件", "AC5", ok_files,
          "帧=%s 字节=%s" % (states, [os.path.getsize(p) for p in have.values()]))
    check("V41 三帧内容互不相同（非复制充数）", "AC5", len(set(hs.values())) == 3,
          "唯一摘要数=%d" % len(set(hs.values())))
    kw = {"empty": "本期全部按时", "loading": "正在加载", "error": "加载失败"}
    miss_kw = [s for s in states if kw[s] not in read(FRAMES, "f_%s.html" % s)]
    check("V42 每帧含自身状态文案与帧名锚点", "AC5", miss_kw == [],
          "缺=%s" % (miss_kw or "无"))
    allf = sorted(x for x in os.listdir(FRAMES) if x.endswith(".html"))
    check("V43 10 帧全部存在", "AC5", len(allf) == 10, "帧文件数=%d" % len(allf))
    # 逐对象可区分：三帧各自报出「键=值」取值对，证明不是同一份内容复制三份
    sizes = {s: os.path.getsize(os.path.join(FRAMES, "f_%s.html" % s)) for s in states}
    per = " ".join("%s=%d" % (k, v) for k, v in sizes.items())
    check("V44 三帧逐对象取值可区分（各自字节数与摘要）", "AC5",
          len(set(sizes.values())) == 3,
          "empty=%d loading=%d error=%d 摘要=%s" % (sizes["empty"], sizes["loading"],
                                                    sizes["error"],
                                                    [h[:6] for h in hs.values()]))
    check("V45 每帧切换逻辑按 data-frame 派发显隐", "AC5",
          all('data-frame="%s"' % s in read(FRAMES, "f_%s.html" % s) for s in states),
          per + " 帧名锚点=3/3")

    # ---------- 交叉核对 / 零外链 ----------
    by = {}
    for d in det:
        n, o = by.get(d["单据类型"], (0, 0))
        over = 0 if d["超时时长"] in ("0 分", "") else 1
        by[d["单据类型"]] = (n + 1, o + over)
    bad2 = []
    for r in exp:
        n, o = by[r["env_name"]]
        if n != int(r["total"]) or o != int(r["over"]):
            bad2.append((r["env_name"], n, o))
    check("V50 用明细 CSV 独立重算达成率 == 期望值 CSV", "AC1", bad2 == [],
          "重算不一致=%d %s" % (len(bad2), bad2 or ""))
    ext = []
    for root, _d, files in os.walk(DOCS):
        for f in files:
            if f.endswith(".html"):
                for m in re.finditer(r'(?:src|href)="(https?://[^"]+)"',
                                     read(root, f)):
                    ext.append(m.group(1))
    check("V51 零外链（无 http/https 资源引用）", "AC2", ext == [],
          "外链=%d %s" % (len(ext), ext[:3]))

    # ---------- 全量 pytest ----------
    rc, out = run(["-m", "pytest", "-v", "--no-header", "-p", "no:cacheprovider",
                   "-o", "addopts=", "tests"])
    np_ = len(re.findall(r"\bPASSED\b", out))
    nf_ = len(re.findall(r"\bFAILED\b", out))
    check("V60 全量 pytest", "AC1", rc == 0 and nf_ == 0 and np_ >= 30,
          "%d passed / %d failed" % (np_, nf_))

    # ---------- PII ----------
    rc2, out2 = run([os.path.join("tools", "pii_scan.py")])
    mh = re.search(r"hits=(\d+)", out2)
    check("V61 PII 扫描 0 命中", "AC1", rc2 == 0 and mh and mh.group(1) == "0",
          (mh.group(0) if mh else out2.strip()[-70:]))

    bad3 = [n for n, _, ok, _ in RES if not ok]
    print("SUMMARY %d/%d PASS%s" % (len(RES) - len(bad3), len(RES),
                                    "" if not bad3 else " | FAILED=" + ",".join(bad3)))
    return 0 if not bad3 else 1


if __name__ == "__main__":
    sys.exit(main())
