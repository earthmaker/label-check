"""식품안전나라 건강기능식품 상세 화면으로 가는 직접 링크.

상세 화면(searchHomeHFDetail.do)은 신고번호가 아니라 포털이 따로 매기는 대장번호(prdlstReportLedgNo)로만 열린다.
대장번호는 C003 공공데이터에 없어서, 화면에 카드로 싣는 신고 제품만 포털 검색으로 대장번호를 얻는다(2026-12-23 실측).
얻은 번호는 캐시에 두고 다시 묻지 않는다. 못 얻으면 링크 없이 신고번호 안내만 남긴다.
"""
import http.cookiejar
import json
import os
import ssl
import time
import urllib.parse
import urllib.request

BASE = "https://www.foodsafetykorea.go.kr/portal/healthyfoodlife/"
DETAIL = BASE + "searchHomeHFDetail.do?prdlstReportLedgNo={}"
# 🔴 2026-12-23 실측: 0.5초 간격으로 약 360회 부르자 포털이 그 IP 를 하루 동안 막았다(「반복적인 동일기능 호출」).
# 그래서 한 빌드에 새로 묻는 수를 작게 두고 천천히 부른다. 받은 번호는 캐시에서 다시 쓰므로 매주 새 제품만 묻는다.
MAX_NEW = 50       # 한 빌드에 새로 묻는 제품 수 상한
PAUSE = 3.0        # 호출 사이 쉼(초)


def detail_url(ledger_no):
    return DETAIL.format(ledger_no)


def _opener():
    try:
        import certifi
        sslctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        sslctx = ssl.create_default_context()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                     urllib.request.HTTPSHandler(context=sslctx))
    op.addheaders = [("User-Agent", "Mozilla/5.0 (label-check build)")]
    op.open(BASE + "searchHomeHF.do", timeout=30).read()  # 세션 쿠키
    return op


def _search(op, name):
    data = urllib.parse.urlencode({"menu_no": "2823", "menu_grp": "MENU_NEW01", "prdlst_nm": name, "bssh_nm": "",
                                   "show_cnt": "50", "start_idx": "1"}).encode()
    rq = urllib.request.Request(BASE + "searchHomeHFProc.do", data=data, headers={
        "X-Requested-With": "XMLHttpRequest", "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Referer": BASE + "searchHomeHF.do"})
    t = op.open(rq, timeout=30).read().decode("utf-8", "replace")
    if "이용이 제한" in t:
        raise Blocked(t)
    return json.loads(t)


class Blocked(Exception):
    pass


def lookup(cache_dir, items):
    """items: [(제품명, 신고번호), …] → {신고번호: 대장번호}. 못 찾은 것은 빈 문자열로 캐시한다."""
    path = os.path.join(cache_dir, "fsk_ledger.json")
    got = json.load(open(path)) if os.path.exists(path) else {}
    todo = [(n, no) for n, no in dict((no, (n, no)) for n, no in items).values() if no not in got][:MAX_NEW]
    if todo:
        try:
            op = _opener()
        except Exception as e:  # noqa: BLE001 — 포털이 안 열리면 이번 빌드는 링크 없이
            print("식품안전나라 포털 접속 실패, 원문 링크 생략:", type(e).__name__)
            todo = []
        fails = 0
        for name, no in todo:
            try:
                rows = _search(op, name)
            except Blocked:
                print("식품안전나라가 이 IP 의 검색을 제한함 — 이번 빌드는 받은 번호만 쓴다")
                break
            except Exception:  # noqa: BLE001
                fails += 1
                if fails >= 5:
                    print("식품안전나라 검색 실패가 이어져 중단")
                    break
                continue
            hit = {r.get("prdlst_report_no"): r.get("prdlst_report_ledg_no") for r in rows}
            for r_no, l_no in hit.items():
                if r_no and l_no:
                    got[r_no] = l_no
            got.setdefault(no, "")
            time.sleep(PAUSE)
        json.dump(got, open(path, "w"), ensure_ascii=False)
    return {no: got[no] for _, no in items if got.get(no)}
