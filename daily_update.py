"""每日一次的全量刷新 → 校验 → 导出 → 发布

用法：
    py -3 daily_update.py                # 刷新今天起 7 天，校验通过后导出并推送
    py -3 daily_update.py --days 7       # 同上（显式写天数）
    py -3 daily_update.py --dry-run      # 只打印计划，不连浏览器
    py -3 daily_update.py --no-push      # 刷新并导出，但不 commit/push（排查用）

前置条件（无法在代码里绕过）：
    这台机器能通过 aTrust 访问教务系统，且专用 Edge Profile 里登录态仍有效。
    登录态失效时本脚本立即报错退出，不会拿空数据覆盖线上。

覆盖策略：
    - 只覆盖「今天起未来 N 天」，其他日期不动；
    - 不清理历史数据（线上 130 天是资产）；
    - 先校验每一天的行数，任何一天异常就中止，不导出、不推送。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

STATIC_DATA = os.path.join(ROOT, "static", "data")


def log(msg: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def _db_path(school_id: str) -> str:
    if school_id == "tust":
        from config import DB_PATH

        return DB_PATH
    from campusfree.store import default_db_path

    return default_db_path(ROOT, school_id)


def _run_git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )


def publish_changed() -> int:
    """只在 static/ 真的有变化时 commit + push main + 更新 gh-pages"""
    status = _run_git("status", "--porcelain", "--", "static")
    if status.returncode != 0:
        log(f"git status 失败：{(status.stderr or status.stdout).strip()[:300]}")
        return 1
    if not status.stdout.strip():
        log("静态文件无变化，跳过提交与推送")
        return 0

    _run_git("add", "static")
    commit = _run_git("commit", "-m", f"auto: 每日数据更新 {datetime.now():%Y-%m-%d %H:%M}")
    if commit.returncode != 0:
        log(f"git commit 失败：{(commit.stderr or commit.stdout).strip()[:300]}")
        return 1
    log("git commit 完成")

    push = _run_git("push", "origin", "main")
    if push.returncode != 0:
        log(f"push main 失败：{(push.stderr or push.stdout).strip()[:300]}")
        return 1
    log("main 已推送")

    split = _run_git("subtree", "split", "--prefix=static", "HEAD")
    sha = split.stdout.strip().splitlines()[-1].strip() if split.stdout.strip() else ""
    if split.returncode != 0 or not sha:
        log(f"subtree split 失败：{(split.stderr or split.stdout).strip()[:300]}")
        return 1
    pages = _run_git("push", "origin", f"{sha}:refs/heads/gh-pages", "--force")
    if pages.returncode != 0:
        log(f"gh-pages 推送失败：{(pages.stderr or pages.stdout).strip()[:300]}")
        return 1
    log("gh-pages 已更新（GitHub Pages 约 1-2 分钟内生效）")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="每日一次的空闲教室刷新：校验通过才导出/推送")
    p.add_argument("--school", default="tust", help="学校适配器 ID（默认 tust）")
    p.add_argument("--days", type=int, default=7, help="刷新今天起未来 N 天（默认 7）")
    p.add_argument("--min-rows", type=int, default=50, help="每天的合理最少行数，低于则中止（默认 50）")
    p.add_argument("--dry-run", action="store_true", help="只打印计划，不连浏览器、不写数据")
    p.add_argument("--no-push", action="store_true", help="刷新并导出，但不 commit/push")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.days < 1:
        log("--days 必须 >= 1")
        return 2

    from campusfree.refresh import planned_dates

    dates = planned_dates(args.days)
    log(f"计划刷新 {len(dates)} 天：{dates[0]} ~ {dates[-1]}（覆盖旧值，不删除历史）")
    if args.dry_run:
        log("dry-run：未启动浏览器、未写库")
        return 0

    from campusfree import cdp
    from campusfree.exporter import StaticExporter
    from campusfree.refresh import refresh_days
    from campusfree.registry import get_adapter
    from campusfree.store import RoomStore

    adapter = get_adapter(args.school)
    store = RoomStore(_db_path(args.school))
    spec = adapter.browser

    if not cdp.ensure_browser(spec):
        log(f"无法启动调试模式浏览器：{spec.browser_name}（{spec.exe_path}）")
        return 2

    browser = cdp.connect_cdp(spec)
    try:
        page = cdp.open_entry_page(browser, spec, adapter.profile.entry_url())
        if not adapter.is_logged_in(page):
            log(adapter.login_hint())
            log("登录态无效，本次不抓取、不导出、不推送。请先手动登录一次。")
            return 2

        log("登录态有效，开始刷新（课表可能临时调整，所以逐日覆盖重抓）")
        report = refresh_days(
            adapter,
            store,
            page,
            days=args.days,
            min_rows_per_day=args.min_rows,
            log=lambda m: print(m, flush=True),
        )
    except Exception as exc:  # 异常本身已经导致数据不可信，直接退出
        log(f"刷新过程异常：{exc}")
        return 3
    finally:
        try:
            browser.close()
        except Exception:
            pass
        pw = getattr(browser, "_campusfree_pw", None)
        if pw is not None:
            try:
                pw.stop()
            except Exception:
                pass

    for d, n in report.per_day.items():
        log(f"  {d}：{n} 行")
    for err in report.errors[:10]:
        log(f"  [错误] {err}")
    if report.bad_days:
        log("以下日期行数异常偏低（可能是登录失效/接口变更）：")
        for d, n in report.bad_days:
            log(f"  {d}：仅 {n} 行")
    if not report.ok:
        log("校验未通过：本次不导出、不推送，线上数据保持不变。")
        return 3

    log("校验通过，开始导出静态数据")
    try:
        stats = StaticExporter(store, adapter.profile, STATIC_DATA).export(verbose=True)
    except SystemExit as exc:
        log(f"导出被安全闸门拦下（exit={exc.code}），未推送")
        return 4
    except Exception as exc:
        log(f"导出失败：{exc}")
        return 4
    log(f"导出完成：{stats.get('dates', 0)} 天，{stats.get('rooms', 0)} 间教室")

    if args.no_push:
        log("--no-push：不提交、不推送")
        return 0
    return publish_changed()


if __name__ == "__main__":
    sys.exit(main())
