"""Exercise the deployed FlowFuse pages in Firefox through GeckoDriver."""
import argparse
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "docs/research/mdp_v3"
PAGES = {"monitoring": "Network Monitoring", "research": "Algorithm Comparison"}
METHODS = ("rssi", "saw", "greedy", "mdp")
METRICS = ("J", "quality", "handover", "ping_pong", "outage_s")


def wait(get, timeout=15):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        result = get()
        if result:
            return result
        time.sleep(.1)
    raise AssertionError("Timed out waiting for Firefox page state")


class Firefox:
    def __init__(self, endpoint):
        self.endpoint = endpoint
        self.session = None

    def request(self, method, route, data=None):
        body = None if data is None else json.dumps(data).encode()
        request = Request(self.endpoint + route, data=body, method=method,
                          headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=45) as response:
                return json.load(response)["value"]
        except HTTPError as error:
            raise RuntimeError(error.read().decode()) from error

    def command(self, method, path, data=None):
        return self.request(method, f"/session/{self.session}{path}", data)

    def js(self, code, *args):
        return self.command("POST", "/execute/sync", {"script": code, "args": args})

    def select(self, selector, value):
        self.js("const el=document.querySelector(arguments[0]); el.value=arguments[1];"
                "el.dispatchEvent(new Event('change',{bubbles:true}));", selector, value)

    def click(self, selector):
        self.js("document.querySelector(arguments[0]).click();", selector)

    def viewport(self, width, height):
        frame_width,frame_height = self.js("return [outerWidth-innerWidth,outerHeight-innerHeight]")
        self.command("POST", "/window/rect", {"width": width+frame_width, "height": height+frame_height})
        assert self.js("return [innerWidth,innerHeight]") == [width,height]

    def page(self, url, slug):
        self.command("POST", "/url", {"url": f"{url}/{slug}"})
        wait(lambda: self.js("return document.querySelector('.noc h1')?.textContent.trim()===arguments[0]",
                             PAGES[slug]))
        assert self.js("return document.querySelectorAll('.noc h1').length") == 1
        assert self.js("return document.documentElement.scrollWidth <= innerWidth + 1")
        navigation = self.js("return Array.from(document.querySelectorAll('.v-navigation-drawer a'))"
                             ".map(el=>el.textContent.trim()).filter(Boolean)")
        assert navigation == list(PAGES.values()), navigation

    def screenshot(self, path):
        path.write_bytes(base64.b64decode(self.command("GET", "/screenshot")))


@contextmanager
def firefox(driver, binary):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen([driver, "--port", str(port)], stdout=log, stderr=log,
                                   env={**os.environ, "MOZ_HEADLESS": "1"})
        browser = Firefox(f"http://127.0.0.1:{port}")

        def ready():
            try:
                return browser.request("GET", "/status")["ready"]
            except URLError:
                if process.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read().decode())
                return False

        try:
            wait(ready)
            firefox_options = {"args": ["-headless"]}
            if binary:
                firefox_options["binary"] = binary
            session = browser.request("POST", "/session", {"capabilities": {"alwaysMatch": {
                "browserName": "firefox", "moz:firefoxOptions": firefox_options}}})
            version = session["capabilities"]["browserVersion"]
            assert session["capabilities"]["browserName"] == "firefox"
            browser.session = session["sessionId"]
            print(f"Firefox {version}", flush=True)
            yield browser
        finally:
            try:
                if browser.session:
                    browser.command("DELETE", "")
            finally:
                try:
                    process.terminate()
                    process.wait(timeout=10)
                except PermissionError:
                    # Some Snap policies deny signaling the confined driver. DELETE still closes Firefox.
                    print("GeckoDriver cleanup is restricted by the local Snap policy.", flush=True)


def check_monitor(browser, live, stale):
    wait(lambda: browser.js("return document.querySelectorAll('.noc-zone').length===3"))
    dimensions = browser.js("""
        const svg=document.querySelector('.noc-map-canvas'), area=svg.getBoundingClientRect();
        const circles=Array.from(svg.querySelectorAll('.noc-zone'),el=>el.getBoundingClientRect());
        return {viewBox:svg.getAttribute('viewBox'),width:area.width,height:area.height,
            circleWidth:circles[0].width, dx:(circles[0].left+circles.at(-1).right)/2-area.left-area.width/2};
    """)
    assert dimensions["viewBox"] == "0 0 620 420", dimensions
    assert dimensions["width"] > 300 and dimensions["height"] > 200
    assert dimensions["circleWidth"] > dimensions["height"] / 3 and abs(dimensions["dx"]) < 100, dimensions
    assert browser.js("return document.querySelectorAll('.noc-link-table tr').length") == 4
    if live:
        wait(lambda: browser.js("return document.querySelector('.noc-algorithm strong').textContent.includes('MDP v3')"
                                " && document.querySelector('.noc-uav')!==null"
                                " && document.querySelectorAll('.noc-component em.Online').length===6"
                                " && document.querySelector('.noc-link-table tbody tr td').textContent.trim()!=='N/A'"))
        browser.select(".noc-event-source", "Central ACK")
        wait(lambda: browser.js("return document.querySelector('.noc-events tbody')?.textContent.includes('Đã xác nhận')"))
        assert browser.js("return Array.from(document.querySelectorAll('.noc-events tbody tr'))"
                          ".every(row=>row.textContent.includes('Central ACK'))")
        browser.select(".noc-event-source", "")
        browser.select(".noc-live-metric", "rtt")
        wait(lambda: browser.js("return document.querySelector('.noc-trend path[stroke-width]')!==null"))
        browser.select(".noc-live-metric", "rssi")
    else:
        wait(lambda: browser.js("return document.querySelector('.noc-uav')===null"
                                " && Array.from(document.querySelectorAll('.noc-link-table tbody td'))"
                                ".every(td=>td.textContent.trim()==='N/A')"))
        assert browser.js("return document.querySelector('.noc-algorithm strong').textContent.trim()") == "Unknown"
    if stale:
        wait(lambda: browser.js("return document.querySelector('.noc-heading-status .noc-badge').textContent.includes('Stale')"))


def compare_benchmark(browser, group, benchmark):
    browser.select(".noc-study-group", group)
    expected = [[f"{benchmark['means'][group][method][metric]:.{5 if metric in ('J','quality') else 3}f}"
                 for metric in METRICS] for method in METHODS]
    wait(lambda: browser.js("return JSON.stringify(Array.from(document.querySelectorAll('.noc-results-table tbody tr'),"
                            "tr=>Array.from(tr.querySelectorAll('td'),td=>td.textContent.trim())))===JSON.stringify(arguments[0])",
                            expected))
    assert browser.js("return document.querySelectorAll('.noc-ci-row').length") == 3
    assert str(benchmark["group_sizes"][group]) in browser.js("return document.querySelector('.noc-bars .noc-quiet').textContent")


def check_research(browser, benchmark, sitl):
    compare_benchmark(browser, "all", benchmark)
    compare_benchmark(browser, "nlos", benchmark)
    browser.select(".noc-study-metric", "outage_s")
    wait(lambda: browser.js("return document.querySelector('.noc-bars h2').textContent.includes('Mất kết nối')"))
    compare_benchmark(browser, "clean", benchmark)
    browser.click(".noc-segments button:last-child")
    wait(lambda: browser.js("return document.querySelector('.noc-sitl-table')!==null"))
    values = browser.js("return Array.from(document.querySelectorAll('.noc-sitl-table tbody tr'),"
                        "tr=>Array.from(tr.querySelectorAll('td'),td=>td.textContent.trim()))")
    assert values[0] == [str(sitl[m]["lap_count"]) for m in ("rssi", "mdp")]
    assert values[1] == [str(sitl[m]["total"]["handover"]) for m in ("rssi", "mdp")]
    assert values[4] == [f"{sitl[m]['total']['plr']*100:.2f}" for m in ("rssi", "mdp")]
    assert browser.js("return document.querySelectorAll('.noc-ci-row').length") == 0
    browser.click(".noc-segments button:first-child")
    compare_benchmark(browser, "all", benchmark)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:1880/px4-dashboard")
    parser.add_argument("--driver", default="geckodriver")
    parser.add_argument("--binary", help="Optional explicit Firefox binary")
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--stale", action="store_true")
    parser.add_argument("--single-size", action="store_true", help="Use 1440x960 only")
    options = parser.parse_args()
    benchmark = json.loads((RESEARCH/"results.json").read_text())
    sitl = json.loads((RESEARCH/"sitl/summary.json").read_text())
    sizes = [(1440,960)] if options.single_size else [(1280,720),(1440,960),(1920,1080)]
    with firefox(options.driver, options.binary) as browser:
        for width,height in sizes:
            browser.viewport(width,height)
            browser.page(options.url, "monitoring")
            check_monitor(browser, options.live, options.stale)
            if options.screenshots and width==1440:
                options.screenshots.mkdir(parents=True, exist_ok=True)
                browser.screenshot(options.screenshots/"network-monitoring.png")
            print(f"PASS {width}×{height} Network Monitoring", flush=True)
            browser.page(options.url, "research")
            check_research(browser, benchmark, sitl)
            if options.screenshots and width==1440:
                browser.screenshot(options.screenshots/"algorithm-comparison.png")
            print(f"PASS {width}×{height} Algorithm Comparison", flush=True)


if __name__ == "__main__":
    main()
