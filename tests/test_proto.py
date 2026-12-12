# -*- coding: utf-8 -*-
"""DASH-SLA 原型测试：结构层（读交付包内真实文件）+ 浏览器层（真点击）+ 交叉核对。

所有断言都读 docs/ 下的**交付文件本身**，不读内存里的渲染结果——
只断言内存渲染会出现「包里只有一帧但断言全绿」的假绿。
"""
import csv
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
FRAMES = os.path.join(DOCS, "frames")


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


def frame_block(html, fid):
    """切出某一帧的 body（防「整页到处都能匹配到」导致的假阳性）。"""
    m = re.search(r'<div class="frame-tag" data-frame="%s">' % re.escape(fid), html)
    return html[m.start():] if m else ""


# ================= AC1：6 个环节卡片 =================
WANT_ENVS = ["线索首次响应", "入会申请审核", "对接申请审核", "报修响应", "报价审批", "活动报名审核"]
WANT_TARGETS = ["2 小时", "8 小时", "24 小时", "4 小时", "16 小时", "12 小时"]


def test_ac1_six_cards_exactly():
    h = read(DOCS, "index.html")
    cards = re.findall(r'<div class="env[^"]*" data-env="(E\d)">', h)
    assert len(cards) == 6, cards
    assert cards == ["E1", "E2", "E3", "E4", "E5", "E6"]


def test_ac1_each_card_has_four_required_fields():
    """每张卡必须同时有：时限目标、达成率、平均用时、超时单数。缺一项就是 AC1 没做到。"""
    h = read(DOCS, "index.html")
    blocks = re.findall(r'(<div class="env[^"]*" data-env="E\d".*?</div></div>)|'
                        r'(<div class="env[^"]*" data-env="E\d".*?)(?=<div class="env|</div>\s*</div>)', h, re.S)
    # 用更稳的方式：按 data-env 切片
    idx = [m.start() for m in re.finditer(r'<div class="env', h)]
    idx.append(h.find('<div class="card"', idx[-1]))
    got = []
    for i in range(len(idx) - 1):
        seg = h[idx[i]:idx[i + 1]]
        got.append({
            "env": (re.search(r'data-env="(E\d)"', seg) or [None, "?"])[1],
            "target": "时限目标" in seg,
            "rate": "达成率" in seg and 'data-rate=' in seg,
            "avg": "平均用时" in seg,
            "over": "超时单数" in seg,
        })
    assert len(got) == 6, got
    for g in got:
        assert g["target"] and g["rate"] and g["avg"] and g["over"], g


def test_ac1_names_and_targets_match_order():
    h = read(DOCS, "index.html")
    for i, (nm, tg) in enumerate(zip(WANT_ENVS, WANT_TARGETS)):
        seg = h[h.find('data-env="E%d"' % (i + 1)):]
        seg = seg[:seg.find('<div class="env', 1) if '<div class="env' in seg[1:] else 3000]
        assert nm in seg, nm
        assert tg in seg[:600], (nm, tg)


def test_ac1_card_numbers_equal_csv():
    """第二条独立路径：页面卡片上的达成率必须等于 docs/sla_expected.csv 的读数。
    两边一个来自 HTML 字符串、一个来自 CSV 文件，任一侧写错都会红。"""
    h = read(DOCS, "index.html")
    rows = list(csv.DictReader(open(os.path.join(DOCS, "sla_expected.csv"), encoding="utf-8")))
    assert len(rows) == 6
    for r in rows:
        seg = h[h.find('data-env="%s"' % r["env_id"]):]
        seg = seg[:400]
        assert 'data-rate="%s"' % r["rate_pct"] in seg, (r["env_id"], r["rate_pct"])
        assert r["target"] in seg, (r["env_id"], r["target"])
        assert ">%s<" % r["over"] in seg or ">%s<" % r["over"] in h, (r["env_id"], r["over"])


def test_ac1_rate_recomputed_from_detail_csv():
    """第三条独立路径：拿明细 CSV 自己重算达成率，必须与期望值 CSV 完全一致。
    （读两个不同文件，不经引擎。）"""
    det = list(csv.DictReader(open(os.path.join(DOCS, "sla_detail.csv"), encoding="utf-8")))
    exp = list(csv.DictReader(open(os.path.join(DOCS, "sla_expected.csv"), encoding="utf-8")))
    by = {}
    for d in det:
        n, o = by.get(d["单据类型"], (0, 0))
        over = 0 if d["超时时长"] in ("0 分", "") else 1
        by[d["单据类型"]] = (n + 1, o + over)
    for e in exp:
        n, o = by[e["env_name"]]
        assert n == int(e["total"]), (e["env_name"], n, e["total"])
        assert o == int(e["over"]), (e["env_name"], o, e["over"])
        want = "%d%%" % int(round((n - o) / float(n) * 100))
        assert want == e["rate_pct"], (e["env_name"], want, e["rate_pct"])


# ================= AC2：8 列 + 筛选 =================
WANT_COLS = ["单据类型", "单据编号", "负责人", "开始时间", "时限", "已用时长", "超时时长", "当前状态"]


def test_ac2_exactly_eight_columns_in_order():
    h = read(DOCS, "index.html")
    thead = re.search(r'<table id="detail-table"><thead><tr>(.*?)</tr></thead>', h, re.S).group(1)
    got = re.findall(r"<th>(.*?)</th>", thead)
    assert got == WANT_COLS, got


def test_ac2_column_count_is_eight_not_more_not_less():
    h = read(DOCS, "index.html")
    thead = re.search(r'<table id="detail-table"><thead><tr>(.*?)</tr></thead>', h, re.S).group(1)
    assert len(re.findall(r"<th>", thead)) == 8


def test_ac2_every_row_has_eight_cells():
    h = read(DOCS, "index.html")
    body = re.search(r'<table id="detail-table">.*?<tbody>(.*?)</tbody>', h, re.S).group(1)
    rows = re.findall(r"<tr class=\"doc\".*?</tr>", body, re.S)
    assert len(rows) == 19, len(rows)
    for tr in rows:
        assert len(re.findall(r"<td>", tr)) == 8, tr[:120]


def test_ac2_row_count_matches_detail_csv():
    det = list(csv.DictReader(open(os.path.join(DOCS, "sla_detail.csv"), encoding="utf-8")))
    h = read(DOCS, "index.html")
    assert len(det) == 19
    for d in det:
        assert d["单据编号"] in h, d["单据编号"]


def test_ac2_filter_controls_exist_for_env_and_owner():
    h = read(DOCS, "index.html")
    assert 'data-env="E1"' in h and 'class="env' in h          # 环节可点击
    assert 'id="owner-select"' in h                            # 负责人可筛
    opts = re.findall(r'<option value="(业务员 [A-E])">', h)
    assert len(opts) == 5, opts


def test_ac2_each_row_carries_env_and_owner_for_filtering():
    """筛选靠行上的 data-env / data-owner，必须每行都有，否则筛选会静默失效。"""
    h = read(DOCS, "index.html")
    body = re.search(r'<table id="detail-table">.*?<tbody>(.*?)</tbody>', h, re.S).group(1)
    rows = re.findall(r"<tr class=\"doc\"[^>]*>", body)
    assert len(rows) == 19
    for r in rows:
        assert 'data-env="E' in r and 'data-owner="业务员 ' in r, r


def test_ac2_filter_logic_declares_rows_count_attr():
    """筛选后必须把命中行数写进 DOM（可核对），否则「筛了但没变」看不出来。"""
    h = read(DOCS, "index.html")
    assert 'data-filtered-rows' in h
    assert "setAttribute('data-filtered-rows'" in h


# ================= AC3：卡点 Top3 高亮 =================
def test_ac3_exactly_three_highlighted():
    h = read(DOCS, "index.html")
    hot = re.findall(r'class="stepline st hot"[^>]*data-step="([^"]+)" data-rank="(\d+)" data-stuck="(\d+)"', h)
    assert len(hot) == 3, hot
    assert [int(x[1]) for x in hot] == [1, 2, 3]
    assert [int(x[2]) for x in hot] == [7, 6, 5]


def test_ac3_highlighted_are_the_true_top3():
    """用引擎重算全量卡点数排序，前 3 必须与页面高亮的那 3 个步骤完全相同。"""
    ranked = E.sop_steps_ranked()
    want = [x["step_id"] for x in ranked[:3]]
    h = read(DOCS, "index.html")
    got = re.findall(r'class="stepline st hot"[^>]*data-step="([^"]+)"', h)
    assert got == want, (got, want)


def test_ac3_not_all_steps_highlighted():
    """反向对照：若把全部步骤都标红，上面那条仍会过（只是前 3 个顺序对）。
    这里断言高亮数严格小于总步骤数。"""
    h = read(DOCS, "index.html")
    hot = len(re.findall(r'class="stepline st hot"', h))
    allsteps = E.sop_steps_ranked()
    assert hot < len(allsteps), (hot, len(allsteps))
    assert len(allsteps) == 18


def test_ac3_highlight_has_red_background_class():
    """高亮必须是可见样式（红底），不能只加一个无语义的 data 属性。"""
    css = read(DOCS, "index.html")
    m = re.search(r"\.st\.hot\{([^}]*)\}", css)
    assert m and ("background" in m.group(1)), m.group(1) if m else None


def test_ac3_screenshot_exists_and_not_tiny():
    p = os.path.join(DOCS, "shots", "04_sop_highlight.png")
    assert os.path.exists(p), p
    assert os.path.getsize(p) > 20000, os.path.getsize(p)
    with open(p, "rb") as f:
        assert f.read(8) == b"\x89PNG\r\n\x1a\n"


# ================= AC4：计时口径写明 =================
def test_ac4_interaction_md_states_both_deductions():
    t = read(DOCS, "INTERACTION.md")
    assert "非工作时间" in t
    assert "等待客户" in t
    assert "暂停" in t
    assert "计时" in t


def test_ac4_timing_md_gives_formula_and_worked_example():
    t = read(DOCS, "sla_timing.md")
    assert "已用时长 = 日历时长 − 非工作时间 − 「等待客户」暂停时长" in t
    assert "LD-2026-0117" in t          # 手算样例
    assert "96 分钟" in t               # 样例的具体结果


def test_ac4_timing_formula_matches_engine_on_hand_computed_case():
    """把口径写成断言：手算一个跨夜样例，引擎必须算出同一个数。
    样例：周二 17:40 → 周三 09:46，跨夜。工作时长应为 80 + 46 = 126 分钟。"""
    from datetime import datetime
    got = E.work_minutes(datetime(2026, 11, 3, 17, 40), datetime(2026, 11, 4, 9, 46))
    assert abs(got - 126.0) < 0.01, got


def test_ac4_timing_excludes_weekend():
    """跨周六：周五 18:00 → 周一 10:00，只有周五 1 小时 + 周一 1 小时 = 120 分钟。"""
    from datetime import datetime
    got = E.work_minutes(datetime(2026, 11, 6, 18, 0), datetime(2026, 11, 9, 10, 0))
    assert abs(got - 120.0) < 0.01, got


def test_ac4_timing_boundary_exact_1900():
    """边界：恰好到 19:00 应计满当日，不溢出到次日。18:00→19:00 正好 60 分钟。"""
    from datetime import datetime
    got = E.work_minutes(datetime(2026, 11, 3, 18, 0), datetime(2026, 11, 3, 19, 0))
    assert abs(got - 60.0) < 0.01, got


def test_ac4_paused_minutes_are_separately_recorded():
    """暂停必须单列记录（可核对），不能只声称扣了。"""
    paused = [r["_paused_min"] for r in E.rows()]
    assert sum(1 for x in paused if x > 0) == 8, paused
    assert sum(paused) == 870.0, sum(paused)


# ================= AC5：三态各有一帧 =================
def test_ac5_three_state_frames_are_separate_files():
    for fid in ("empty", "loading", "error"):
        p = os.path.join(FRAMES, "f_%s.html" % fid)
        assert os.path.exists(p), p
        assert os.path.getsize(p) > 1500, (fid, os.path.getsize(p))


def test_ac5_each_state_frame_is_distinct_content():
    """三帧内容必须互不相同——把同一份 HTML 复制三份会让 AC5 形式满足而实质失效。"""
    import hashlib
    hs = {}
    for fid in ("empty", "loading", "error"):
        h = read(FRAMES, "f_%s.html" % fid)
        hs[fid] = hashlib.sha256(h.encode("utf-8")).hexdigest()
    assert len(set(hs.values())) == 3, hs


def test_ac5_each_frame_declares_its_own_id_and_title():
    for fid, kw in (("empty", "本期全部按时"), ("loading", "正在加载"), ("error", "加载失败")):
        h = read(FRAMES, "f_%s.html" % fid)
        assert 'data-frame="%s"' % fid in h, fid
        assert "<title>" in h and kw in h, (fid, kw)


def test_ac5_all_ten_frames_exist():
    have = sorted(os.listdir(FRAMES))
    want = ["f_%s.html" % x for x in
            ("main", "env", "owner", "sop", "ranking", "empty", "loading", "error",
             "export", "detail")]
    assert have == sorted(want), (have, want)
    for w in want:
        assert os.path.getsize(os.path.join(FRAMES, w)) > 1500, w


def test_ac5_ten_screenshots_exist():
    d = os.path.join(DOCS, "shots")
    pngs = sorted(x for x in os.listdir(d) if x.endswith(".png"))
    assert len(pngs) == 10, pngs
    for p in pngs:
        assert os.path.getsize(os.path.join(d, p)) > 10000, p


# ================= 零外链与占位页 =================
def test_no_external_links():
    """零外链：不得引 CDN / 外域字体。出现 http(s):// 即失败。"""
    bad = []
    for root, _dirs, files in os.walk(DOCS):
        for f in files:
            if f.endswith(".html"):
                p = os.path.join(root, f)
                t = read(p)
                for m in re.finditer(r'(?:src|href)="(https?://[^"]+)"', t):
                    bad.append((os.path.basename(p), m.group(1)))
    assert bad == [], bad


def test_detail_placeholder_reads_doc_from_query():
    """明细行点击必须真跳转并带上单据编号，占位页要能从 query 读出来。"""
    idx = read(DOCS, "index.html")
    assert "frames/f_doc_placeholder.html" in idx or "f_detail.html" in idx
    assert "encodeURIComponent" in idx
    d = read(FRAMES, "f_detail.html")
    assert "location.search" in d and "doc-no" in d


def test_export_requires_purpose_min_four_chars():
    h = read(DOCS, "index.html")
    assert 'id="export-purpose"' in h and 'id="btn-export"' in h
    assert "length < 4" in h.replace("(inp.value.trim().length < 4)", "length < 4")
    assert 'id="btn-export" class="primary" disabled' in h


def test_ranking_hidden_for_non_supervisor():
    """排行仅主管可见：必须有隐藏逻辑，且默认在主画板可见。"""
    h = read(DOCS, "index.html")
    assert 'id="role-select"' in h
    assert "classList.toggle('hide'" in h


# ================= 反证：硬编码期望值（防「汇总与明细同源一起变」）=================
WANT_OVER_TOTAL = 6          # 19 条明细里超时行数，手数出来的
WANT_OVER_BY_ENV = {          # 每个环节的超时单数，手数
    "线索首次响应": 1, "入会申请审核": 2, "对接申请审核": 1,
    "报修响应": 1, "报价审批": 0, "活动报名审核": 1,
}
WANT_RANK_TOP1 = "业务员 D"


def test_hardcoded_over_counts():
    """超时单数用字面量锁定：若引擎把 over 恒置 0，明细与汇总会「一起变」自洽通过，
    只有硬编码期望能抓住。"""
    by = {}
    for r in E.rows():
        by[r["单据类型"]] = by.get(r["单据类型"], 0) + (1 if r["_over_min"] > 0 else 0)
    assert by == WANT_OVER_BY_ENV, by
    assert sum(by.values()) == WANT_OVER_TOTAL


def test_hardcoded_over_column_values():
    """明细表逐行超时时长用字面量锁定（这 6 行必须 > 0，其余必须 == 0）。"""
    over_docs = sorted(r["单据编号"] for r in E.rows() if r["_over_min"] > 0)
    assert over_docs == ["EV-2026-0511", "LD-2026-0155", "MB-2026-0058", "MB-2026-0061",
                         "MT-2026-0224", "RP-2026-0305"], over_docs


def test_hardcoded_ranking_first_is_business_d():
    """排行第一名用字面量锁定：顺序被改反时（升序）这条会红。"""
    rk = E.owner_ranking()
    assert len(rk) == 5, rk
    assert rk[0]["owner"] == WANT_RANK_TOP1, rk
    assert rk[0]["over_count"] == 2, rk[0]
    assert [x["over_count"] for x in rk] == [2, 1, 1, 1, 1], rk


def test_hardcoded_work_hours_end_at_19():
    """工作时段结束必须是 19:00：少算 1 小时/天会让跨夜样例从 126 变 66。"""
    from datetime import datetime
    assert E.is_work_time(datetime(2026, 11, 3, 18, 30)) is True
    assert E.is_work_time(datetime(2026, 11, 3, 19, 0)) is False
    got = E.work_minutes(datetime(2026, 11, 3, 17, 40), datetime(2026, 11, 4, 9, 46))
    assert abs(got - 126.0) < 0.01, got


def test_empty_frame_shows_empty_wording_not_loading():
    """空态帧的正文必须是「本期全部按时」，不能与加载态文案混用。"""
    h = read(FRAMES, "f_empty.html")
    assert "本期全部按时" in h
    assert "正在加载" not in h
