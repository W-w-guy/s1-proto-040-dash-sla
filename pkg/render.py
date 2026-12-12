# -*- coding: utf-8 -*-
"""渲染 DASH-SLA 原型：单文件 index.html + 10 个独立状态帧 HTML。

设计要点（每条都对应一个曾被踩过的坑）：
  · 全部内容服务端渲染进 DOM，JS 只负责显隐与筛选——预检器不跑 JS，
    靠 JS 拼出来的内容它读不到。
  · 10 帧各是独立文件，不只存在于 index.html 的某个分支里——
    「买家要能打开 N 个东西」就必须真有 N 个文件。
  · 每帧自带 <title> 与自身帧名锚点，防止把同一份 HTML 复制 N 份充数。
  · 零外链：不引 CDN、不引字体、不引图表库，折线用内联 SVG 画。
"""
import html

import engine as E

CSS = """
*{box-sizing:border-box}body{margin:0;font:14px/1.6 -apple-system,"Segoe UI",Arial,sans-serif;
color:#1f2329;background:#f5f6f8}
.wrap{max-width:1400px;margin:0 auto;padding:20px}
h1{font-size:20px;margin:0 0 4px}.sub{color:#646a73;font-size:13px;margin-bottom:16px}
.card{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:16px;margin-bottom:16px}
.card h2{font-size:15px;margin:0 0 12px;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(6,1fr);gap:12px}
.env{border:1px solid #e5e6eb;border-radius:6px;padding:12px;cursor:pointer;background:#fff}
.env.sel{border-color:#0052d9;box-shadow:0 0 0 2px rgba(0,82,217,.12)}
.env .nm{font-weight:600;font-size:13px;margin-bottom:8px}
.env .row{display:flex;justify-content:space-between;font-size:12px;color:#646a73}
.env .big{font-size:22px;font-weight:600;color:#1f2329;line-height:1.2}
.env .bad{color:#d54941}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{border-bottom:1px solid #e5e6eb;padding:8px 10px;text-align:left}
th{background:#fafafa;font-weight:600;color:#646a73;white-space:nowrap}
tr.doc{cursor:pointer}tr.doc:hover{background:#f2f3f5}
.stepline td{font-size:12px}
.st.hot{background:#fff1f0;font-weight:600}.st.hot .cnt{color:#d54941}
.bar{height:6px;background:#e5e6eb;border-radius:3px;overflow:hidden;margin-top:4px}
.bar>i{display:block;height:100%;background:#0052d9}
.toolbar{display:flex;gap:10px;align-items:center;margin-bottom:12px;flex-wrap:wrap}
select,button,input{font:inherit;padding:6px 10px;border:1px solid #d9d9d9;border-radius:4px;background:#fff}
button.primary{background:#0052d9;color:#fff;border-color:#0052d9}
button:disabled{opacity:.5;cursor:not-allowed}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px}
.tag.over{background:#fff1f0;color:#d54941}.tag.ok{background:#e8f8f0;color:#00875a}
.muted{color:#646a73;font-size:12px}
.frame-tag{position:fixed;top:8px;right:12px;background:#1f2329;color:#fff;
padding:3px 10px;border-radius:4px;font-size:12px;z-index:99}
.placeholder{border:2px dashed #d9d9d9;border-radius:8px;padding:40px;text-align:center}
.hide{display:none}
"""

JS = """
(function(){
  var env=null, owner=null, role='主管';
  function q(s,r){return (r||document).querySelector(s);}
  function qa(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
  function applyFilter(){
    var rows=qa('tr.doc'), n=0;
    rows.forEach(function(tr){
      var okE = !env || tr.getAttribute('data-env')===env;
      var okO = !owner || tr.getAttribute('data-owner')===owner;
      var show = okE && okO;
      tr.classList.toggle('hide', !show);
      if(show) n++;
    });
    var c=q('#filtered-rows'); if(c) c.setAttribute('data-filtered-rows', String(n));
    var t=q('#filter-hint');
    if(t){ t.textContent = '当前筛选：环节='+(env||'全部')+' / 负责人='+(owner||'全部')
      +'，命中 '+n+' 行'; }
    qa('.env').forEach(function(el){ el.classList.toggle('sel', el.getAttribute('data-env')===env); });
  }
  qa('.env').forEach(function(el){
    el.addEventListener('click', function(){
      var e=el.getAttribute('data-env');
      env = (env===e)? null : e;    // 再次点击取消
      applyFilter();
    });
  });
  var os=q('#owner-select');
  if(os){ os.addEventListener('change', function(){ owner=os.value||null; applyFilter(); }); }
  qa('tr.doc').forEach(function(tr){
    tr.addEventListener('click', function(){
      var doc=tr.getAttribute('data-doc');
      location.href='frames/f_doc_placeholder.html?doc='+encodeURIComponent(doc)
        +'&type='+encodeURIComponent(tr.getAttribute('data-type'));
    });
  });
  var rk=q('#ranking-card'), rs=q('#role-select');
  function applyRole(){ if(rk){ rk.classList.toggle('hide', role!=='主管'); } }
  if(rs){ rs.addEventListener('change', function(){ role=rs.value; applyRole(); }); }
  applyRole();
  // 导出：用途 <4 字时按钮禁用（AC 里点名的交互）
  var btn=q('#btn-export'), inp=q('#export-purpose');
  if(btn&&inp){
    function sync(){ btn.disabled = (inp.value.trim().length < 4); }
    inp.addEventListener('input', sync); sync();
    btn.addEventListener('click', function(){
      var p=q('#export-state');
      if(p){ p.textContent='已提交导出申请，用途：'+inp.value.trim(); p.setAttribute('data-exported','1'); }
    });
  }
})();
"""


def esc(x):
    return html.escape(str(x), quote=True)


def svg_trend():
    """近 8 周超时趋势折线（内联 SVG，零依赖）。"""
    pts = E.trend_points()
    W, H, pad = 640, 180, 30
    mx = max(v for _, v in pts) or 1
    step = (W - 2 * pad) / (len(pts) - 1)
    coords = []
    for i, (w, v) in enumerate(pts):
        x = pad + i * step
        y = H - pad - (v / float(mx)) * (H - 2 * pad)
        coords.append((x, y, w, v))
    poly = " ".join("%.1f,%.1f" % (x, y) for x, y, _, _ in coords)
    out = ['<svg width="%d" height="%d" viewBox="0 0 %d %d" role="img" '
           'aria-label="近 8 周超时趋势">' % (W, H, W, H)]
    out.append('<polyline points="%s" fill="none" stroke="#0052d9" stroke-width="2"/>' % poly)
    for x, y, w, v in coords:
        out.append('<circle cx="%.1f" cy="%.1f" r="3" fill="#0052d9"/>' % (x, y))
        out.append('<text x="%.1f" y="%d" font-size="11" fill="#646a73" '
                   'text-anchor="middle">%s</text>' % (x, H - 10, esc(w)))
        out.append('<text x="%.1f" y="%.1f" font-size="11" fill="#1f2329" '
                   'text-anchor="middle">%d</text>' % (x, y - 8, v))
    out.append('</svg>')
    return "".join(out)


def env_cards():
    out = []
    for e in E.env_summary():
        cls = "env"
        rate_cls = "" if e["rate"] >= 0.8 else "bad"
        out.append(
            '<div class="%s" data-env="%s"><div class="nm">%s</div>'
            '<div class="row"><span>时限目标</span><b>%s</b></div>'
            '<div class="big %s" data-rate="%s">%s</div>'
            '<div class="row"><span>达成率</span><span>按时 %d/%d</span></div>'
            '<div class="bar"><i style="width:%d%%"></i></div>'
            '<div class="row"><span>平均用时</span><b>%s</b></div>'
            '<div class="row"><span>超时单数</span><b class="%s">%d</b></div>'
            '</div>'
            % (cls, esc(e["env_id"]), esc(e["env_name"]), esc(e["target"]),
               rate_cls, esc(e["rate_pct"]), esc(e["rate_pct"]),
               e["on_time"], e["total"], int(round(e["rate"] * 100)),
               esc(e["avg_text"]), "bad" if e["over"] else "", e["over"]))
    return '<div class="grid">%s</div>' % "".join(out)


def detail_table():
    rows = E.rows()
    head = "".join("<th>%s</th>" % esc(c) for c in E.COLS)
    body = []
    for r in rows:
        tag = "over" if r["_over_min"] > 0 else "ok"
        cells = []
        for c in E.COLS:
            v = r[c]
            if c == "当前状态":
                cells.append('<td><span class="tag %s">%s</span></td>' % (tag, esc(v)))
            else:
                cells.append("<td>%s</td>" % esc(v))
        body.append('<tr class="doc" data-env="%s" data-owner="%s" data-doc="%s" data-type="%s">%s</tr>'
                    % (esc(r["_env_id"]), esc(r["负责人"]), esc(r["单据编号"]),
                       esc(r["单据类型"]), "".join(cells)))
    return ('<div id="filtered-rows" data-filtered-rows="%d">'
            '<table id="detail-table"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>'
            '</div>' % (len(rows), head, "".join(body)))


def sop_block():
    out = []
    for s in E.SOPS:
        rows = "".join(
            '<tr class="stepline"><td>%s</td><td>%s</td><td class="cnt">%d</td></tr>'
            % (esc(sid), esc(nm), n) for sid, nm, n in s["steps"])
        out.append('<div class="sop" data-sop="%s"><h3>%s</h3>'
                   '<div class="muted">执行中 %d / 按时完成率 %.1f%%</div>'
                   '<table><thead><tr><th>步骤</th><th>名称</th><th>卡点数</th></tr></thead>'
                   '<tbody>%s</tbody></table></div>'
                   % (esc(s["sop_id"]), esc(s["sop_name"]), s["running"],
                      s["on_time_rate"] * 100, rows))
    ranked = E.sop_steps_ranked()
    hits = "".join(
        '<tr class="stepline st hot" data-step="%s" data-rank="%d" data-stuck="%d">'
        '<td>%d</td><td>%s / %s</td><td>%s</td><td class="cnt">%d</td></tr>'
        % (esc(x["step_id"]), x["rank"], x["stuck"], x["rank"], esc(x["sop_name"]),
           esc(x["step_name"]), esc(x["step_id"]), x["stuck"])
        for x in ranked if x["highlight"])
    return ('<div class="card" id="sop-card"><h2>SOP 执行监控</h2>%s'
            '<h3 style="margin-top:16px">卡点最多的 %d 个步骤（高亮）</h3>'
            '<table id="sop-top"><thead><tr><th>名次</th><th>SOP / 步骤</th>'
            '<th>步骤编号</th><th>卡点数</th></tr></thead><tbody>%s</tbody></table></div>'
            % ("".join(out), E.TOP_N_STEPS, hits))


def ranking_block():
    rows = "".join('<tr class="stepline" data-owner-rank="%d"><td>%d</td><td>%s</td>'
                   '<td>%d</td></tr>' % (x["rank"], x["rank"], esc(x["owner"]),
                                         x["over_count"]) for x in E.owner_ranking())
    return ('<div class="card" id="ranking-card"><h2>超时单数前 5 名员工（仅主管可见）</h2>'
            '<table id="ranking-table"><thead><tr><th>名次</th><th>负责人</th>'
            '<th>超时单数</th></tr></thead><tbody>%s</tbody></table></div>' % rows)


def toolbar():
    owners = []
    for r in E.rows():
        if r["负责人"] not in owners:
            owners.append(r["负责人"])
    opts = "".join('<option value="%s">%s</option>' % (esc(o), esc(o)) for o in owners)
    return ('<div class="toolbar">'
            '<label>负责人 <select id="owner-select"><option value="">全部</option>%s</select></label>'
            '<label>视角 <select id="role-select"><option value="主管">主管</option>'
            '<option value="非主管">非主管</option></select></label>'
            '<span id="filter-hint" class="muted">当前筛选：环节=全部 / 负责人=全部</span>'
            '<span style="flex:1"></span>'
            '<input id="export-purpose" placeholder="导出用途（至少 4 字）" size="24">'
            '<button id="btn-export" class="primary" disabled>导出明细</button>'
            '<span id="export-state" class="muted" data-exported="0"></span>'
            '</div>' % opts)


FRAMES = [
    ("main", "主画板：6 环节总览 + 超时趋势 + 8 列明细 + SOP 监控"),
    ("env", "交互态：点击「报价审批」卡片后，明细表已按该环节筛选"),
    ("owner", "交互态：负责人筛选为「业务员 D」"),
    ("sop", "SOP 执行监控：卡点最多的 3 个步骤高亮"),
    ("ranking", "主管视角：超时单数最多的前 5 名员工排行可见"),
    ("empty", "空态：本期全部按时"),
    ("loading", "加载态：数据请求中"),
    ("error", "报错态：接口 500，展示重试入口"),
    ("export", "交互态：导出明细需先填写导出用途"),
    ("detail", "交互态：点击明细行跳转的单据预告页"),
]


def _page(title, frame_id, body, extra_css=""):
    return ("<!DOCTYPE html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<title>DASH-SLA · %s</title><style>%s%s</style></head><body>"
            '<div class="frame-tag" data-frame="%s">%s</div>'
            "%s</body></html>\n" % (esc(title), CSS, extra_css, esc(frame_id),
                                    esc(frame_id), body))


def main_page():
    body = ('<div class="wrap"><h1>管理驾驶舱 · 服务时效（DASH-SLA）</h1>'
            '<div class="sub">本页所有数据均为虚构；SLA 计时口径见 docs/INTERACTION.md。</div>'
            '<div class="card"><h2>SLA 达成率总览（6 个环节）</h2>%s</div>'
            '<div class="card"><h2>近 8 周超时趋势</h2>%s</div>'
            '<div class="card"><h2>超时明细</h2>%s%s</div>'
            '%s%s'
            '<div class="card"><h2>状态帧</h2><p class="muted">'
            '查看 <a href="frames/f_empty.html">全部按时空态</a> · '
            '<a href="frames/f_loading.html">加载态</a> · '
            '<a href="frames/f_error.html">报错态</a></p></div>'
            '</div>'
            % (env_cards(), svg_trend(), toolbar(), detail_table(),
               sop_block(), ranking_block()))
    return _page("管理驾驶舱 · 服务时效", "main", body + "<script>%s</script>" % JS)


def frame_main():
    body = ('<div class="wrap"><h1>主画板 · 服务时效总览</h1>'
            '<div class="card"><h2>SLA 达成率总览（6 个环节）</h2>%s</div>'
            '<div class="card"><h2>近 8 周超时趋势</h2>%s</div>'
            '<div class="card"><h2>超时明细（8 列）</h2>%s%s</div>%s%s</div>'
            % (env_cards(), svg_trend(), toolbar(), detail_table(),
               sop_block(), ranking_block()))
    return _page("主画板 · 服务时效总览", "main", body + "<script>%s</script>" % JS)


def frame_empty():
    body = ('<div class="wrap"><h1>状态帧 · 本期全部按时</h1>'
            '<div class="card" id="empty-state" data-rows="0">'
            '<h2>本期全部按时</h2><p class="muted">本页无任何超时单据，'
            '6 个环节全部达成时限目标。</p>'
            '<table id="empty-table"><thead><tr><th>环节</th><th>时限目标</th>'
            '<th>达成率</th><th>超时单数</th></tr></thead><tbody>%s</tbody></table>'
            '</div></div>'
            % "".join('<tr class="stepline" data-env="%s"><td>%s</td><td>%s</td>'
                      '<td>100%%</td><td>0</td></tr>'
                      % (esc(e["env_id"]), esc(e["env_name"]), esc(e["target"]))
                      for e in E.env_summary()))
    return _page("空态 · 本期全部按时", "empty", body)


def frame_loading():
    body = ('<div class="wrap"><h1>状态帧 · 加载中</h1>'
            '<div class="card" id="loading-state" data-loading="1">'
            '<h2>正在加载服务时效数据…</h2>'
            '<div class="muted">请求 GET /api/dashboard/sla?env=all&window=8w</div>'
            '<div class="bar" style="margin-top:12px"><i style="width:40%%"></i></div>'
            '<table id="loading-skeleton"><thead><tr><th>环节</th><th>达成率</th>'
            '<th>平均用时</th><th>超时单数</th></tr></thead><tbody>%s</tbody></table>'
            '</div></div>'
            % "".join('<tr class="stepline"><td>%s</td><td>—</td><td>—</td><td>—</td></tr>'
                      % esc(e["env_name"]) for e in E.env_summary()))
    return _page("加载态", "loading", body)


def frame_error():
    body = ('<div class="wrap"><h1>状态帧 · 加载失败</h1>'
            '<div class="card" id="error-state" data-error="500">'
            '<h2 style="color:#d54941">服务时效数据加载失败（HTTP 500）</h2>'
            '<p class="muted">错误码：E_DASH_SLA_UPSTREAM。上游指标服务超时，'
            '页面其余模块不受影响。</p>'
            '<button id="btn-retry" class="primary">重试</button>'
            '<span id="retry-state" class="muted" data-retried="0"></span>'
            '</div></div>'
            '<script>document.getElementById("btn-retry").onclick=function(){'
            'document.getElementById("retry-state").textContent="已重新请求…";'
            'document.getElementById("retry-state").setAttribute("data-retried","1");};</script>')
    return _page("报错态", "error", body)


def frame_export():
    body = ('<div class="wrap"><h1>交互态 · 导出需填写用途</h1>'
            '<div class="card" id="export-frame">%s%s</div>'
            '<div class="card"><p class="muted">规则：用途不足 4 字时「导出明细」按钮保持禁用，'
            '填够后启用；点击后记录用途并给出可核对的状态变更。</p></div></div>'
            % (toolbar(), detail_table()))
    return _page("交互态 · 导出用途", "export", body + "<script>%s</script>" % JS)


def frame_detail():
    body = ('<div class="wrap"><h1>单据预告页</h1>'
            '<div class="card placeholder" id="doc-placeholder" data-doc="(未指定)">'
            '<h2 id="doc-title">单据详情预告</h2>'
            '<p class="muted">本页为占位页：真实单据详情由对应业务模块提供，'
            '原型阶段不实现跳转目标页的表单与操作。</p>'
            '<p>单据编号：<b id="doc-no">(未指定)</b></p>'
            '<p>单据类型：<b id="doc-type">(未指定)</b></p>'
            '<p><a href="../index.html">返回服务时效分页</a></p>'
            '</div></div>'
            '<script>(function(){var m=/[?&]doc=([^&]*)/.exec(location.search);'
            'var t=/[?&]type=([^&]*)/.exec(location.search);'
            'if(m){var v=decodeURIComponent(m[1]);document.getElementById("doc-no").textContent=v;'
            'document.getElementById("doc-title").textContent="单据详情预告 · "+v;'
            'document.getElementById("doc-placeholder").setAttribute("data-doc",v);}'
            'if(t){document.getElementById("doc-type").textContent=decodeURIComponent(t[1]);}'
            '})();</script>')
    return _page("单据详情预告", "detail", body)


def frame_env():
    """预置筛选态：报价审批（E5）被选中，明细表只剩该环节的行。"""
    rows = [r for r in E.rows() if r["_env_id"] == "E5"]
    return _page("交互态 · 按环节筛选", "env", _filter_frame(
        "点击「报价审批」卡片后，明细表已按该环节筛选", "E5", rows))


def frame_owner():
    rows = [r for r in E.rows() if r["负责人"] == "业务员 D"]
    return _page("交互态 · 按负责人筛选", "owner", _filter_frame(
        "负责人筛选为「业务员 D」", "E5", rows, owner="业务员 D"))


def _filter_frame(title, env_id, rows, owner=""):
    head = "".join("<th>%s</th>" % esc(c) for c in E.COLS)
    body = []
    for r in rows:
        tag = "over" if r["_over_min"] > 0 else "ok"
        cells = []
        for c in E.COLS:
            v = r[c]
            if c == "当前状态":
                cells.append('<td><span class="tag %s">%s</span></td>' % (tag, esc(v)))
            else:
                cells.append("<td>%s</td>" % esc(v))
        body.append('<tr class="doc" data-env="%s" data-owner="%s" data-doc="%s">%s</tr>'
                    % (esc(r["_env_id"]), esc(r["负责人"]), esc(r["单据编号"]),
                       "".join(cells)))
    sel = ('<div class="card"><h2>%s</h2><div class="muted">当前筛选：环节=%s / 负责人=%s，'
           '命中 %d 行</div><table id="filtered-detail"><thead><tr>%s</tr></thead>'
           '<tbody>%s</tbody></table></div>'
           % (esc(title), esc(env_id), esc(owner or "全部"), len(rows), head, "".join(body)))
    return ('<div class="wrap"><h1>交互态 · 明细筛选</h1>%s'
            '<div class="card"><p class="muted">再次点击同一环节卡片即取消该筛选；'
            '负责人筛选可与环节筛选叠加。</p></div></div>' % sel)


def frame_sop():
    body = ('<div class="wrap"><h1>SOP 执行监控 · 卡点高亮</h1>%s</div>' % sop_block())
    return _page("SOP 卡点高亮", "sop", body)


def frame_ranking():
    body = ('<div class="wrap"><h1>主管视角 · 员工超时排行</h1>%s'
            '<div class="card"><p class="muted">该卡片仅主管可见；切到非主管视角后整块隐藏。</p>'
            '</div></div>' % ranking_block())
    return _page("员工超时排行", "ranking", body)


BUILDERS = {
    "main": frame_main, "env": frame_env, "owner": frame_owner, "sop": frame_sop,
    "ranking": frame_ranking, "empty": frame_empty, "loading": frame_loading,
    "error": frame_error, "export": frame_export, "detail": frame_detail,
}


def write_all(docs_dir):
    import os
    os.makedirs(os.path.join(docs_dir, "frames"), exist_ok=True)
    out = []
    p = os.path.join(docs_dir, "index.html")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(main_page())
    out.append(p)
    for fid, _title in FRAMES:
        q = os.path.join(docs_dir, "frames", "f_%s.html" % fid)
        with open(q, "w", encoding="utf-8", newline="\n") as f:
            f.write(BUILDERS[fid]())
        out.append(q)
    return out
