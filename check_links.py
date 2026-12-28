"""GenRank 링크 점검 — 빌드한 사이트에서 GenRank 데이터를 보이는 자리마다 GenRank.com 원 페이지 링크가 붙었는지 센다.

센 것(페이지마다):
  데이터 덩어리   `<section>` 중 AI 답·GenRank 이름·질문을 말하는 것(「AI 답」「GenRank」「AI 가 부른」이 글에 있는 것)
  링크 빠짐       그 덩어리 안에 GenRank.com 카테고리·브랜드·이름·질문 페이지(/c/ · /e/ · /q/) 링크가 하나도 없는 수 (0 이어야 한다)
  AI 답 줄        AI 답 표(`table.said`)의 줄 수와, 그중 GenRank 답 링크가 없는 줄 수 (0 이어야 한다)
  홈 링크         GenRank.com 첫 화면으로만 가는 링크 수 (0 이어야 한다 — 데이터가 나온 페이지로 보낸다)

    python3 build.py --out dist
    python3 check_links.py --site dist

하나라도 넘으면 종료코드 1. GitHub Actions 가 매일 빌드 뒤 돌려 결과 표를 실행 요약에 남긴다.
"""
import argparse
import glob
import os
import re
import sys

DATA = re.compile(r"AI 답|GenRank|AI 가 부른")
GR = re.compile(r'href="https://www\.genrank\.com/[a-z-]+/(c|e|q)/[^"]+"')
HOME = re.compile(r'href="https://www\.genrank\.com/?(?:[a-z]{2}-[a-z]{2}/?)?"')


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


def check(path):
    s = open(path, encoding="utf-8").read()
    body = s[s.find("<body"):]
    body = re.sub(r"<script.*?</script>|<noscript.*?</noscript>", "", body, flags=re.S)
    # 숨김 상자(지켜보는 이름 — 브라우저가 채운다)는 첫 HTML 에 데이터가 없다
    secs = [m.group(0) for m in re.finditer(r"<section\b(?![^>]*\bhidden\b).*?</section>", body, re.S)]
    data = [x for x in secs if DATA.search(text(x))]
    miss = [text(x)[:40].strip() for x in data if not GR.search(x)]
    rows = re.findall(r"<tr>.*?</tr>", " ".join(re.findall(r'<table class="said".*?</table>', body, re.S)), re.S)
    rows = [r for r in rows if "<td" in r]
    rmiss = sum(1 for r in rows if not GR.search(r))
    return {"links": len(GR.findall(body)), "data": len(data), "miss": miss, "rows": len(rows), "rmiss": rmiss,
            "home": len(HOME.findall(body))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    a = ap.parse_args()
    groups = [("첫 화면", ["index.html"]), ("이름 찾기", ["search/index.html"]), ("이름", ["n/*/index.html"]),
              ("질문", ["q/*/index.html"]), ("카테고리", ["c/*/index.html"]), ("지난 주", ["w/index.html"])]
    bad = 0
    print("| 페이지 | 쪽 수 | GenRank 링크 | 데이터 덩어리 | 링크 빠짐 | AI 답 줄 | 링크 없는 줄 | 홈 링크 |")
    print("|---|---|---|---|---|---|---|---|")
    for label, pats in groups:
        files = sorted(f for p in pats for f in glob.glob(os.path.join(a.site, p)))
        if not files:
            continue
        rs = [check(f) for f in files]
        miss = [m for r in rs for m in r["miss"]]
        tot = {k: sum(r[k] for r in rs) for k in ("links", "data", "rows", "rmiss", "home")}
        bad += bool(miss) + bool(tot["rmiss"]) + bool(tot["home"])
        ex = f' ({"; ".join(miss[:2])})' if miss else ""
        print(f'| {label} | {len(files)} | {tot["links"]} | {tot["data"]} | {len(miss)}{ex} | {tot["rows"]} | {tot["rmiss"]} | {tot["home"]} |')
    print(f"\n기준을 넘은 칸: {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
