"""一键全自动更新 — 等待 URP 登录后执行每日刷新

流程:
1. 拉起专用 CDP Edge(若未运行)
2. 打开 URP 登录页,置前
3. 每 5 秒轮询登录状态(最多等 30 分钟)
4. 检测到登录成功 → 调用 daily_update.py（刷新今天起 7 天 → 校验 → 导出 → 推送）

用法: py -3 wait_and_crawl.py
"""
import subprocess
import sys
import time
from datetime import datetime

from playwright.sync_api import sync_playwright

import config
from edge_cdp import CDP_ENDPOINT, URP_LOGIN_URL, ensure_edge_debug

FREE_INDEX = f"{config.BASE_URL}/student/teachingResources/freeClassroom/index"
WAIT_LOGIN_TIMEOUT = 30 * 60  # 最多等 30 分钟
POLL_INTERVAL = 5


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def is_logged_in(page):
    """检查当前会话是否已登录 URP(访问空闲教室页不被重定向到 CAS)"""
    try:
        page.goto(FREE_INDEX, timeout=15000)
        page.wait_for_timeout(1000)
        url = page.url.lower()
        return "authserver" not in url and "login" not in url
    except Exception as e:
        log(f"[探测] 访问异常: {e}")
        return False


def main():
    log("=== 一键全自动更新启动 ===")

    if not ensure_edge_debug():
        log("[错误] 无法启动 Edge 调试实例")
        sys.exit(1)
    log("[CDP] Edge 调试实例就绪")

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP_ENDPOINT)
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        page = ctx.new_page()

        if is_logged_in(page):
            log("[登录] 检测到已有登录态,跳过等待")
        else:
            log("[登录] 打开登录页,等待用户登录(最多等 30 分钟)...")
            page.goto(URP_LOGIN_URL, timeout=20000)
            try:
                page.bring_to_front()
            except Exception:
                pass

            deadline = time.time() + WAIT_LOGIN_TIMEOUT
            ok = False
            while time.time() < deadline:
                time.sleep(POLL_INTERVAL)
                if is_logged_in(page):
                    ok = True
                    break
            if not ok:
                log("[超时] 30 分钟内未检测到登录,退出")
                sys.exit(1)
            log("[登录] 登录成功!")

        browser.close()

    # ── 登录完成后交给每日更新脚本：刷新今天起 7 天 → 校验 → 导出 → 推送 ──
    log("[更新] 登录成功，交由 daily_update.py 执行每日刷新...")
    r = subprocess.run([sys.executable, "daily_update.py", "--days", "7"])
    if r.returncode != 0:
        log(f"[错误] daily_update.py 失败 exit={r.returncode}")
        sys.exit(r.returncode)

    log("=== 全部完成! 手机访问: https://huanweide.github.io/tust-classroom/ ===")


if __name__ == "__main__":
    main()
