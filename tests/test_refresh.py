"""每日刷新测试：覆盖旧日期、不删历史、空数据要报警"""
from datetime import date, datetime, timedelta

from conftest import FakeUrpPage

from campusfree.model import Room
from campusfree.refresh import planned_dates, refresh_days


def _page(rooms):
    return FakeUrpPage(
        campuses=[("02", "泰达")],
        buildings={"02": [("9", "9号楼")]},
        rooms=rooms,
    )


def test_planned_dates_includes_today():
    assert planned_dates(3, date(2026, 12, 15)) == [
        "2026-12-15", "2026-12-16", "2026-12-17"
    ]


def test_refresh_overwrites_existing_day_not_skip(tust_adapter, tmp_store):
    """已有数据的今天也要重抓（原 runner 续传会整天跳过，那是每小时任务不更新的根因）"""
    today = datetime.now().strftime("%Y-%m-%d")
    tmp_store.save_rooms("泰达", [Room("9号楼", "OLD")], 1, today)

    page = _page({(1, 0): [("9号楼", "9-101")]})
    report = refresh_days(
        tust_adapter, tmp_store, page, days=1, building_gap=0,
        min_rows_per_day=1, log=lambda m: None,
    )

    assert report.ok
    rows = tmp_store.iter_day_rows(today)
    rooms = {r["classroom_name"] for r in rows}
    assert "9-101" in rooms
    assert "OLD" not in rooms
    assert report.rows_written >= 1


def test_refresh_keeps_history(tust_adapter, tmp_store):
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    tmp_store.save_rooms("泰达", [Room("9号楼", "9-001")], 1, yesterday)

    page = _page({(1, 0): [("9号楼", "9-101")]})
    refresh_days(tust_adapter, tmp_store, page, days=1, building_gap=0,
                 min_rows_per_day=1, log=lambda m: None)

    assert tmp_store.count_date(yesterday) == 1


def test_refresh_flags_empty_day(tust_adapter, tmp_store):
    """登录失效时教务返回空，刷新必须判失败，不能放行导出"""
    page = _page({})
    report = refresh_days(tust_adapter, tmp_store, page, days=1, building_gap=0,
                          min_rows_per_day=50, log=lambda m: None)

    assert not report.ok
    assert report.bad_days


def test_daily_update_dry_run_ok(capsys):
    import daily_update

    assert daily_update.main(["--dry-run", "--days", "2"]) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out
