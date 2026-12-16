"""静态页前端验收：只测用户看得见的行为（DOM / localStorage / 拖拽）。

接缝说明：
- 页面本身是公开接口，测 DOM 与持久化结果，不测内部函数怎么实现。
- 不覆盖数据采集、导出和 Python 侧逻辑；那部分由既有 tests/ 负责。
"""

import functools
import http.server
import os
import socketserver
import threading

import pytest
from playwright.sync_api import sync_playwright

STATIC_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static"
)


def room_item(n):
    return {
        "campus": "泰达",
        "building": "9-",
        "room": "%d阶梯(d)" % n,
        "label": "9号楼 %d阶梯" % n,
    }


@pytest.fixture(scope="module")
def base_url():
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=STATIC_DIR
    )
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield "http://127.0.0.1:%d/" % httpd.server_address[1]
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.fixture
def page(base_url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context()
        pg = context.new_page()
        errors = []
        pg.on("pageerror", lambda err: errors.append(str(err)))
        pg.goto(base_url, wait_until="domcontentloaded")
        pg.wait_for_function("index !== null", timeout=20000)
        yield pg
        assert not errors, "页面脚本报错: %s" % errors
        context.close()
        browser.close()


def seed(page, key, items):
    page.evaluate(
        "([k, v]) => localStorage.setItem(k, JSON.stringify(v))", [key, items]
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("index !== null", timeout=20000)


def saved_row(page, label):
    return page.locator(".saved-row", has=page.locator(".saved-label", has_text=label))


def test_recent_rooms_keep_only_three(page):
    """最近查看最多显示三个教室，旧的多余记录也不许漏出来。"""
    seed(page, "tust_recent_rooms", [room_item(i) for i in range(8)])
    row = saved_row(page, "最近")
    assert row.locator(".saved-chip:not(.del)").count() == 3


def test_favorites_are_one_scrollable_row_and_reorderable(page):
    """收藏只占一横排，可横向延展，拖动能交换位置，行内不挂删除按钮。"""
    seed(page, "tust_fav_rooms", [room_item(i) for i in range(1, 4)])
    row = saved_row(page, "收藏")
    chips = row.locator(".saved-chip.fav")
    assert chips.count() == 3
    assert row.locator(".saved-chip.del").count() == 0, "收藏芯片后面不该有删除按钮"

    boxes = [chips.nth(i).bounding_box() for i in range(3)]
    assert len({round(b["y"]) for b in boxes}) == 1, "收藏换行了，不是一横排"
    assert row.evaluate("el => getComputedStyle(el).flexWrap") == "nowrap"

    before = [chips.nth(i).inner_text() for i in range(3)]
    chips.nth(0).drag_to(chips.nth(2))
    page.wait_for_timeout(200)
    after = [chips.nth(i).inner_text() for i in range(3)]
    assert after != before, "拖动后收藏顺序没变"


def test_github_index_sits_at_page_end(page):
    """GitHub 入口在整个界面末尾的署名行，不塞进收藏横排。"""
    seed(page, "tust_fav_rooms", [room_item(i) for i in range(1, 4)])
    assert saved_row(page, "收藏").locator("a.github-index").count() == 0, "GitHub 不该在收藏排里"

    link = page.locator(".footer a.github-index")
    assert link.count() == 1, "页尾缺 GitHub 入口"
    assert "github.com/huanweide/tust-classroom" in (link.get_attribute("href") or "")
    assert page.evaluate(
        """() => {
          const brand = document.querySelector('.footer .brand');
          const gh = document.querySelector('a.github-index');
          return !!(brand && gh && brand.contains(gh));
        }"""
    ), "GitHub 不在署名行（页面末尾）"
    assert page.locator(".footer .notes a[href='https://github.com/huanweide/tust-classroom']").count() == 0, "页尾源码链接重复"


def test_install_hint_sits_below_results_and_appears_only_once(page):
    """装到桌面的提示放页面下方，且看一次就记住，不再打扰。"""
    assert page.evaluate(
        """() => {
          const bar = document.getElementById('install-bar');
          const results = document.getElementById('results');
          return !!(results.compareDocumentPosition(bar)
                    & Node.DOCUMENT_POSITION_FOLLOWING);
        }"""
    ), "安装提示必须在结果区之后（页面下方）"

    page.evaluate("window.dispatchEvent(new Event('beforeinstallprompt'))")
    assert page.locator("#install-bar").is_visible()

    page.reload(wait_until="domcontentloaded")
    page.wait_for_function("index !== null", timeout=20000)
    page.evaluate("window.dispatchEvent(new Event('beforeinstallprompt'))")
    assert not page.locator("#install-bar").is_visible(), "提示出现了第二次"


def test_footer_drops_star_pitch(page):
    """页尾不再出现 Star / Fork 这类求赞文案。"""
    text = page.locator(".footer").inner_text()
    assert "Star" not in text
    assert "Fork" not in text
