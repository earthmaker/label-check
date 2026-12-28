"""휴대폰 화면 점검 — 빌드한 사이트를 휴대폰 폭 셋(360·390·430)으로 열어 재고 표로 찍는다.

재는 것(페이지 × 폭마다):
  가로 넘침   문서나 본문 요소가 화면 폭을 넘는 px (0 이어야 한다)
  눌린 칸     글자가 다섯 자 넘는 표 칸이 40px 보다 좁게 눌린 수 (0 이어야 한다)
  끊긴 낱말   표 칸 안의 한글·영문·숫자로만 된 2~6자 낱말이 두 줄에 걸친 수 — 「없/음」 (0 이어야 한다)
  작은 단추   단추·입력칸·접기 머리·단추꼴 링크 중 높이가 44px(--tap) 보다 낮은 수 (0 이어야 한다)
  가장 작은 글자  화면에 보이는 글의 가장 작은 글자 크기 (13px 이상이어야 한다)
  입력칸 글자  입력칸 글자가 16px 아래면 아이폰이 누를 때 화면을 확대한다 (16 이상이어야 한다)

    python3 build.py --out dist
    (cd dist && python3 -m http.server 8765) &
    python3 check_mobile.py --site dist --base http://127.0.0.1:8765

GitHub Actions 가 매일 빌드 뒤 같은 점검을 돌려 결과 표를 실행 요약에 남긴다(.github/workflows/pages.yml).

Chrome 과 websocket-client 가 있어야 한다. 하나라도 기준을 넘으면 종료코드 1.
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket  # websocket-client

CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
WIDTHS = (360, 390, 430)
TAP, MIN_FONT, INPUT_FONT = 44, 13, 16

MEASURE = r"""(() => {
  const W = innerWidth;
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && !e.closest('[hidden]'); };
  const right = Math.max(document.documentElement.scrollWidth,
    ...[...document.querySelectorAll('main *')].filter(vis).map(e => Math.ceil(e.getBoundingClientRect().right)));
  const squeezed = [...document.querySelectorAll('td,th')].filter(vis)
    .filter(e => e.textContent.trim().length > 5 && e.clientWidth < 40).length;
  // 끊긴 낱말: 표 칸 안의 띄어쓰기 없는 짧은 낱말(2~6자 — 칸 폭에 넉넉히 들어가는 길이)이 두 줄에 걸치면 「없/음」「기억/력」처럼 읽힌다
  let broken = 0; const brokenEx = [];
  for (const c of [...document.querySelectorAll('td,th')].filter(vis)) {
    const tw = document.createTreeWalker(c, NodeFilter.SHOW_TEXT);
    while (tw.nextNode()) { const n = tw.currentNode; const re = /(?<!\S)[0-9A-Za-z가-힣]{2,6}(?!\S)/g; let mm;
      while ((mm = re.exec(n.textContent))) { const rg = document.createRange();
        rg.setStart(n, mm.index); rg.setEnd(n, mm.index + mm[0].length);
        const tops = new Set([...rg.getClientRects()].filter(r => r.width > 0).map(r => Math.round(r.top)));
        if (tops.size > 1) { broken++; if (brokenEx.length < 3) brokenEx.push(mm[0].slice(0, 10)); } } } }
  // 누르는 자리: 단추·입력·접기 머리, 그리고 단추처럼 그린 링크(테두리가 있는 링크). 문장 속 밑줄 링크는 글줄 높이라 뺀다
  const taps = [...document.querySelectorAll('button,input:not([type=hidden]),textarea,select,summary,a')].filter(vis)
    .filter(e => e.tagName !== 'A' || parseFloat(getComputedStyle(e).borderTopWidth) > 0);
  const small = taps.filter(e => e.getBoundingClientRect().height < %TAP% - 0.5)
    .map(e => (e.tagName + ' ' + (e.innerText || e.value || e.placeholder || '').trim().slice(0, 16)));
  let minFont = 99;
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) { const n = walk.currentNode; if (!n.textContent.trim()) continue;
    const e = n.parentElement; if (!e || !vis(e) || e.closest('noscript,script,style')) continue;
    minFont = Math.min(minFont, parseFloat(getComputedStyle(e).fontSize)); }
  const inputs = [...document.querySelectorAll('input:not([type=hidden]),textarea')].filter(vis)
    .map(e => parseFloat(getComputedStyle(e).fontSize));
  return {over: Math.max(0, right - W), squeezed, broken, brokenEx, small, minFont,
          inputFont: inputs.length ? Math.min(...inputs) : null, taps: taps.length};
})()""".replace("%TAP%", str(TAP))


class CDP:
    def __init__(self, port):
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                break
            except OSError:
                time.sleep(0.2)
        page = next(t for t in tabs if t["type"] == "page")
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=60)
        self.i = 0

    def call(self, method, **params):
        self.i += 1
        self.ws.send(json.dumps({"id": self.i, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.i:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def eval(self, expr):
        return self.call("Runtime.evaluate", expression=expr, returnByValue=True)["result"].get("value")


def pages(site, prefix=""):
    """첫 화면에서 갈래마다 하나씩 고른다: 첫 화면 · 이름 찾기(결과) · 이름 · 질문 · 뒷면 카드 · 지난 주 · 만든 방법."""
    idx = open(os.path.join(site, "index.html"), encoding="utf-8").read()
    hrefs = [h[len(prefix):] if prefix and h.startswith(prefix + "/") else h for h in re.findall(r'href="(/[^"#]*)"', idx)]
    out = [("첫 화면", "/")]
    q = re.search(r'class="try" href="' + re.escape(prefix) + r'(/search/\?q=[^"]+)"', idx)
    if q:
        out.append(("이름 찾기 결과", q.group(1)))
    for label, pre in (("이름", "/n/"), ("질문", "/q/"), ("뒷면 카드", "/p/"), ("지난 주", "/w/"), ("만든 방법", "/about/")):
        h = next((h for h in hrefs if h.startswith(pre)), None)
        d = os.path.join(site, pre.strip("/"))
        if not h and os.path.isdir(d):  # 첫 화면이 안 가리키는 갈래는 빌드 폴더에서 하나 고른다
            sub = sorted(x for x in os.listdir(d) if os.path.isfile(os.path.join(d, x, "index.html")))
            h = pre + sub[0] + "/" if sub else (pre if os.path.isfile(os.path.join(d, "index.html")) else None)
        if h:
            out.append((label, h))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--base", default="http://127.0.0.1:8765")
    ap.add_argument("--prefix", default="", help="build.py --base 로 지었으면 같은 값(예: /label-check)")
    a = ap.parse_args()
    with socket.socket() as so:  # 빈 포트 — 앞 실행의 Chrome 이 아직 쥐고 있는 포트에 붙지 않게
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    prof = tempfile.mkdtemp(prefix="mobilecheck-")
    proc = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={prof}",
                             "--no-first-run", "--hide-scrollbars", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bad = 0
    try:
        cdp = CDP(port)
        print("| 페이지 | 폭 | 가로 넘침 | 눌린 칸 | 끊긴 낱말 | 작은 단추 | 가장 작은 글자 | 입력칸 글자 |")
        print("|---|---|---|---|---|---|---|---|")
        for label, path in pages(a.site, a.prefix.rstrip("/")):
            for w in WIDTHS:
                cdp.call("Emulation.setDeviceMetricsOverride", width=w, height=800, deviceScaleFactor=2, mobile=True)
                cdp.call("Page.navigate", url=a.base.rstrip("/") + path)
                t0 = time.time()
                while time.time() - t0 < 30:
                    time.sleep(0.3)
                    if cdp.eval("document.readyState") == "complete":
                        break
                # 이름 찾기는 브라우저 안에서 결과를 그린다 — 결과가 올 때까지 기다린다
                if path.startswith("/search/"):
                    t0 = time.time()
                    while time.time() - t0 < 30 and not cdp.eval("!!document.querySelector('#results .pan, #results li')"):
                        time.sleep(0.5)
                time.sleep(0.4)
                r = cdp.eval(MEASURE)
                ok = (r["over"] == 0 and r["squeezed"] == 0 and r["broken"] == 0 and not r["small"] and r["minFont"] >= MIN_FONT
                      and (r["inputFont"] is None or r["inputFont"] >= INPUT_FONT))
                bad += not ok
                small = f'{len(r["small"])} / {r["taps"]}' + (f' ({", ".join(r["small"][:3])})' if r["small"] else "")
                inp = "—" if r["inputFont"] is None else f'{r["inputFont"]:g}px'
                brk = f'{r["broken"]}' + (f' ({", ".join(r["brokenEx"])})' if r["brokenEx"] else "")
                print(f'| {label} `{path[:28]}` | {w} | {r["over"]}px | {r["squeezed"]} | {brk} | {small} | {r["minFont"]:g}px | {inp} |')
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    print(f"\n기준을 넘은 줄: {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
