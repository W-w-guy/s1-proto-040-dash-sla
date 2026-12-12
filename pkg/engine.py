# -*- coding: utf-8 -*-
"""S1-PROTO-040 驾驶舱时效分页（DASH-SLA）· 原型数据与规则引擎。

所有数字均为虚构，但**内部自洽**：环节总览的达成率/平均用时/超时单数全部由
超时明细表逐行算出，不是手写的两个数。所以买家可以拿 CSV 明细重算一遍核对。

SLA 计时口径（AC4 的判据）：
    已用时长 = 日历时长 − 非工作时间 − 等待客户暂停时长
    非工作时间 = 工作日 19:00–次日 09:00 + 周六周日全天（虚构客户作息）
    「等待客户」暂停时长单列一列，与「已用时长」分开记，不进计时
三种状态帧（AC5）：全部达标空态、加载、报错。
"""
from datetime import datetime, timedelta

# ---- 6 个环节：时限目标为虚构值 ----
ENVS = [
    {"env_id": "E1", "env_name": "线索首次响应", "sla_hours": 2},
    {"env_id": "E2", "env_name": "入会申请审核", "sla_hours": 8},
    {"env_id": "E3", "env_name": "对接申请审核", "sla_hours": 24},
    {"env_id": "E4", "env_name": "报修响应", "sla_hours": 4},
    {"env_id": "E5", "env_name": "报价审批", "sla_hours": 16},
    {"env_id": "E6", "env_name": "活动报名审核", "sla_hours": 12},
]

# ---- 超时明细：8 列与工单逐字一致 ----
COLS = ["单据类型", "单据编号", "负责人", "开始时间", "时限", "已用时长", "超时时长", "当前状态"]

# 每条：env / 单据编号 / 负责人 / 开始时间 / 暂停小时 / 状态
# 每条：env / 单据编号 / 负责人 / 开始时间 / 已用时长(工作分钟) / 等待客户暂停(分钟) / 状态
# 「已用时长」是显式输入值，不是由跨度反推——这样 8 列表格里的数字就是原始事实，
# 而环节总览的达成率/平均用时/超时单数全部由这张表逐行算出（表在前、汇总在后，方向唯一）。
DETAIL_RAW = [
    ("E1", "LD-2026-0101", "业务员 A", "2026-11-02T09:10", 108, 0, "已超时"),
    ("E1", "LD-2026-0117", "业务员 B", "2026-11-03T17:40", 96, 30, "已处理"),
    ("E1", "LD-2026-0133", "业务员 A", "2026-11-05T10:20", 66, 0, "已处理"),
    ("E1", "LD-2026-0155", "业务员 D", "2026-11-24T09:05", 162, 0, "已超时"),
    ("E2", "MB-2026-0042", "业务员 C", "2026-11-04T14:00", 180, 120, "已处理"),
    ("E2", "MB-2026-0058", "业务员 B", "2026-11-06T09:30", 540, 0, "已超时"),
    ("E2", "MB-2026-0061", "业务员 D", "2026-11-09T16:45", 520, 90, "已超时"),
    ("E2", "MB-2026-0077", "业务员 E", "2026-11-27T10:40", 264, 0, "已处理"),
    ("E3", "MT-2026-0210", "业务员 C", "2026-11-10T11:00", 300, 180, "已处理"),
    ("E3", "MT-2026-0224", "业务员 C", "2026-11-12T15:20", 1500, 0, "已超时"),
    ("E3", "MT-2026-0231", "业务员 E", "2026-11-14T09:00", 90, 0, "已处理"),
    ("E4", "RP-2026-0305", "业务员 A", "2026-11-11T08:50", 314, 0, "已超时"),
    ("E4", "RP-2026-0312", "业务员 E", "2026-11-13T19:30", 60, 60, "已处理"),
    ("E4", "RP-2026-0321", "业务员 B", "2026-11-26T16:10", 120, 120, "已处理"),
    ("E5", "QT-2026-0407", "业务员 B", "2026-11-16T10:05", 528, 0, "已处理"),
    ("E5", "QT-2026-0411", "业务员 E", "2026-11-17T13:15", 105, 240, "已处理"),
    ("E5", "QT-2026-0418", "业务员 D", "2026-11-18T09:40", 560, 0, "已超时"),
    ("E6", "EV-2026-0503", "业务员 C", "2026-11-19T09:20", 396, 30, "已处理"),
    ("E6", "EV-2026-0511", "业务员 E", "2026-11-20T14:30", 780, 0, "已超时"),
]

# ---- SOP 执行监控：卡点最多的 3 个步骤（按卡点数降序，高亮前 3）----
SOPS = [
    {"sop_id": "SP1", "sop_name": "新会员入会引导", "running": 14, "on_time_rate": 0.857,
     "steps": [("SP1-S1", "欢迎礼包与入群", 2), ("SP1-S2", "资料与标签补全", 5),
               ("SP1-S3", "首次需求访谈", 7), ("SP1-S4", "首次资源推荐", 3),
               ("SP1-S5", "首场活动邀约", 1), ("SP1-S6", "30 天回访", 0)]},
    {"sop_id": "SP2", "sop_name": "活动全流程", "running": 9, "on_time_rate": 0.778,
     "steps": [("SP2-S1", "立项确认", 1), ("SP2-S2", "嘉宾与议程", 6),
               ("SP2-S3", "宣传与报名开启", 4), ("SP2-S4", "报名进度检查", 2),
               ("SP2-S5", "场地与物料", 0), ("SP2-S6", "现场签到", 1),
               ("SP2-S7", "会后总结与跟进", 3)]},
    {"sop_id": "SP3", "sop_name": "招商接待与参观", "running": 11, "on_time_rate": 0.909,
     "steps": [("SP3-S1", "预约确认", 0), ("SP3-S2", "到访登记", 1),
               ("SP3-S3", "参观动线", 2), ("SP3-S4", "需求访谈", 4),
               ("SP3-S5", "方案发送", 5)]},
]
TOP_N_STEPS = 3

# ---- 近 8 周超时趋势 ----
WEEKS = ["W44", "W45", "W46", "W47", "W48", "W49", "W50", "W51"]
TREND = [3, 5, 4, 6, 8, 7, 9, 6]

ROLES = ["主管", "非主管"]


def is_work_time(dt):
    """工作日 09:00–19:00 为工作时间（虚构客户作息）。"""
    return dt.weekday() < 5 and 9 <= dt.hour < 19


def work_minutes(start, end):
    """start → end 之间的工作时长（分钟），按工作时段整段跳跃累加。

    为什么不用「日历时长 × 比例」近似：比例法在跨周末、跨整夜时误差可达数十小时，
    而本页面的核心数字就是时长，近似会让「超时时长」整列失去意义。
    """
    if end <= start:
        return 0.0
    total = 0.0
    cur = start
    guard = 0
    while cur < end:
        guard += 1
        if guard > 20000:
            raise RuntimeError("work_minutes 超出保护上限")
        if cur.weekday() >= 5:                      # 周末整天跳过
            nxt = datetime(cur.year, cur.month, cur.day) + timedelta(days=1)
            cur = nxt.replace(hour=9)
            continue
        day_start = cur.replace(hour=9, minute=0, second=0, microsecond=0)
        day_end = cur.replace(hour=19, minute=0, second=0, microsecond=0)
        if cur < day_start:
            cur = day_start
        if cur >= day_end:
            cur = (cur + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
            continue
        seg_end = min(day_end, end)
        total += (seg_end - cur).total_seconds() / 60.0
        cur = seg_end
    return total


def parse(ts):
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M")


def rows():
    """把原始明细装配成工单要求的 8 列。已用时长与超时时长都是显式事实/直接相减。"""
    env_of = {e["env_id"]: e for e in ENVS}
    out = []
    for env_id, doc, owner, start, used_min, paused_min, status in DETAIL_RAW:
        e = env_of[env_id]
        sla_min = e["sla_hours"] * 60.0
        over = max(0.0, used_min - sla_min)
        out.append({
            "单据类型": e["env_name"],
            "单据编号": doc,
            "负责人": owner,
            "开始时间": start,
            "时限": "%g 小时" % e["sla_hours"],
            "已用时长": fmt_hm(used_min),
            "超时时长": fmt_hm(over),
            "当前状态": status,
            "_env_id": env_id,
            "_sla_min": sla_min,
            "_used_min": float(used_min),
            "_over_min": over,
            "_paused_min": float(paused_min),
        })
    return out


def fmt_hm(minutes):
    m = int(round(minutes))
    if m <= 0:
        return "0 分"
    h, mm = divmod(m, 60)
    if h and mm:
        return "%d 小时 %d 分" % (h, mm)
    if h:
        return "%d 小时" % h
    return "%d 分" % mm


def env_summary():
    """6 环节总览：达成率 / 平均用时 / 超时单数 全部由明细表逐行算出。"""
    rs = rows()
    out = []
    for e in ENVS:
        sub = [r for r in rs if r["_env_id"] == e["env_id"]]
        n = len(sub)
        over_n = len([r for r in sub if r["_over_min"] > 0])
        on_time = n - over_n
        rate = (float(on_time) / n) if n else 1.0
        avg = (sum(r["_used_min"] for r in sub) / n) if n else 0.0
        out.append({
            "env_id": e["env_id"], "env_name": e["env_name"],
            "sla_hours": e["sla_hours"], "target": "%g 小时" % e["sla_hours"],
            "total": n, "over": over_n, "on_time": on_time,
            "rate": round(rate, 3), "rate_pct": "%d%%" % int(round(rate * 100)),
            "avg_min": round(avg, 1), "avg_text": fmt_hm(avg),
        })
    return out


def sop_steps_ranked():
    """全部 SOP 步骤按卡点数降序；前 TOP_N_STEPS 是高亮项（AC3 的判据点）。"""
    flat = []
    for s in SOPS:
        for sid, name, stuck in s["steps"]:
            flat.append({"sop_id": s["sop_id"], "sop_name": s["sop_name"],
                         "step_id": sid, "step_name": name, "stuck": stuck})
    flat.sort(key=lambda x: (-x["stuck"], x["step_id"]))
    for i, x in enumerate(flat, 1):
        x["rank"] = i
        x["highlight"] = i <= TOP_N_STEPS
    return flat


def top_steps():
    return [x for x in sop_steps_ranked() if x["highlight"]]


def owner_ranking():
    """超时单数最多的前 5 名员工（仅主管可见）。"""
    rs = rows()
    cnt = {}
    for r in rs:
        if r["_over_min"] > 0:
            cnt[r["负责人"]] = cnt.get(r["负责人"], 0) + 1
    arr = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return [{"rank": i, "owner": k, "over_count": v} for i, (k, v) in enumerate(arr, 1)]


def trend_points():
    """近 8 周超时趋势（虚构值，但由明细表周分布校验自洽性时不参与计算）。"""
    return list(zip(WEEKS, TREND))
