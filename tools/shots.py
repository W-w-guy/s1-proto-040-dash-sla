# -*- coding: utf-8 -*-
"""用真实无头 Chromium 渲染 10 帧画板截图。

为什么必须真浏览器：结构层断言只能证明元素在 HTML 里，证明不了点得动、
也算不出实际布局尺寸。截图同时是工单点名要的交付物（AC3 要求截图）。

环境缺浏览器时输出 [SKIP] 而**不伪造图片**；交付方自验用 --require 时缺浏览器判 FAIL。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "docs", "shots")
FRAMES = os.path.join(ROOT, "docs", "frames")

SPEC = [
    ("main", "f_main.html", "01_main.png", 1440, 1500),
    ("env", "f_env.html", "02_filter_by_env.png", 1440, 900),
    ("owner", "f_owner.html", "03_filter_by_owner.png", 1440, 800),
    ("sop", "f_sop.html", "04_sop_highlight.png", 1440, 1250),
    ("ranking", "f_ranking.html", "05_ranking_supervisor.png", 1440, 900),
    ("empty", "f_empty.html", "06_empty.png", 1440, 500),
    ("loading", "f_loading.html", "07_loading.png", 1440, 400),
    ("error", "f_error.html", "08_error.png", 1440, 500),
    ("export", "f_export.html", "09_export_purpose.png", 1440, 1100),
    ("detail", "f_detail.html", "10_doc_placeholder.png", 1440, 500),
]


def main():
    require = "--require" in sys.argv
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        print("[SKIP] playwright 未安装：%s: %s" % (type(e).__name__, e))
        return 2 if require else 0
    os.makedirs(SHOTS, exist_ok=True)
    ok = 0
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for fid, fname, out, w, h in SPEC:
                src = os.path.join(FRAMES, fname)
                if not os.path.exists(src):
                    print("[FAIL] shot %s 源帧不存在 %s" % (fid, fname))
                    continue
                pg = b.new_page(viewport={"width": w, "height": h})
                pg.goto("file:///" + src.replace(os.sep, "/"))
                pg.wait_for_timeout(120)
                dst = os.path.join(SHOTS, out)
                pg.screenshot(path=dst, full_page=True)
                pg.close()
                print("SHOT %s -> docs/shots/%s %d bytes" % (fid, out, os.path.getsize(dst)))
                ok += 1
            b.close()
    except Exception as e:
        print("[SKIP] 浏览器不可用（未装 chromium 二进制？）：%s: %s"
              % (type(e).__name__, str(e)[:160]))
        return 2 if require else 0
    print("SHOTS %d/%d" % (ok, len(SPEC)))
    if ok != len(SPEC):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
