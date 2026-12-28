"""식품안전나라 OpenAPI C003(건강기능식품 품목제조신고) — 전체 스냅숏 + 변경일자 증분.

한도(2026-12-22 실측): 검색 조건만 주면 1시간에 100회(INFO-320). 변경일자(CHNG_DT) 조건은 호출일 기준 7일 안만(ERROR-303).
그래서 처음 한 번 전체(1,000행씩 약 47회)를 받고, 그 뒤엔 마지막으로 받은 날부터 증분만 받는다.
마지막으로 받은 지 7일이 넘었으면 전체를 다시 받는다.

키는 환경변수 FOODSAFETY_KEY 로만 받는다.
"""
import datetime as dt
import glob
import json
import os
import shutil
import time
import urllib.request

API = "https://openapi.foodsafetykorea.go.kr/api/{key}/C003/json/{a}/{b}"
FIELDS = ("PRDLST_REPORT_NO", "PRDLST_NM", "BSSH_NM", "PRIMARY_FNCLTY", "NTK_MTHD", "STDR_STND",
          "IFTKN_ATNT_MATR_CN", "PRMS_DT", "LAST_UPDT_DTM", "PRDT_SHAP_CD_NM", "POG_DAYCNT")


class C003Error(Exception):
    pass


# 🔴 2026-12-28 실측: 포털이 답하지 않자 Actions 빌드가 30분 넘게 묶였다(옛 값 12회 × 120초).
# 망 오류는 몇 번만 다시 묻고, 그래도 안 되면 load() 가 캐시로 짓는다.
TRIES = 4


def _call(key, a, b, extra=""):
    url = API.format(key=key, a=a, b=b) + extra
    for _ in range(TRIES):
        try:
            d = json.load(urllib.request.urlopen(url, timeout=60))["C003"]
        except Exception as e:  # noqa: BLE001 — 망 오류는 잠깐 쉬고 다시
            print("C003 망 오류, 30초 뒤 다시:", e, flush=True)
            time.sleep(30)
            continue
        code = d["RESULT"]["CODE"]
        if code in ("INFO-000", "INFO-200"):
            return d
        if code == "INFO-320":
            print("C003 시간당 한도 — 10분 쉼", flush=True)
            time.sleep(600)
            continue
        raise C003Error(f"{a}-{b}{extra}: {d['RESULT']}")
    raise C003Error("C003 이 계속 답하지 않는다")


def _slim(r):
    return {k: (r.get(k) or "").strip() for k in FIELDS}


def full(key, d):
    os.makedirs(d, exist_ok=True)
    total = int(_call(key, 1, 1)["total_count"])
    for a in range(1, total + 1, 1000):
        fp = os.path.join(d, f"page_{a:06d}.json")
        if os.path.exists(fp):
            continue
        rows = _call(key, a, min(a + 999, total)).get("row", [])
        json.dump([_slim(r) for r in rows], open(fp, "w"), ensure_ascii=False)
        print("C003", a, len(rows), flush=True)
    return total


def load(cache_dir, key=None, today=None):
    """C003 행 목록(신고번호 기준 한 행)과 기준일을 돌려준다."""
    key = key or os.environ.get("FOODSAFETY_KEY")
    today = today or dt.date.today()
    d = os.path.join(cache_dir, "c003")
    meta_fp = os.path.join(d, "meta.json")
    meta = json.load(open(meta_fp)) if os.path.exists(meta_fp) else {}
    last = dt.date.fromisoformat(meta["as_of"]) if meta.get("as_of") else None
    try:
        if key and (last is None or (today - last).days >= 7):
            new = d + "_new"
            if os.path.isdir(new):
                shutil.rmtree(new)
            total = full(key, new)
            os.makedirs(d, exist_ok=True)
            for f in glob.glob(os.path.join(d, "page_*.json")) + glob.glob(os.path.join(d, "delta_*.json")):
                os.remove(f)
            for f in glob.glob(os.path.join(new, "page_*.json")):
                shutil.move(f, os.path.join(d, os.path.basename(f)))
            shutil.rmtree(new)
            meta = {"as_of": today.isoformat(), "total": total, "mode": "full"}
            json.dump(meta, open(meta_fp, "w"))
        elif key and last < today:
            rows, a = [], 1
            while True:
                dd = _call(key, a, a + 999, f"/CHNG_DT={last.strftime('%Y%m%d')}")
                rows += [_slim(r) for r in dd.get("row", [])]
                if a + 999 >= int(dd.get("total_count") or 0):
                    break
                a += 1000
            json.dump(rows, open(os.path.join(d, f"delta_{today.isoformat()}.json"), "w"), ensure_ascii=False)
            meta.update({"as_of": today.isoformat(), "last_delta": len(rows)})
            json.dump(meta, open(meta_fp, "w"))
    except C003Error as e:
        if not meta:
            raise
        print(f"C003 갱신 실패, 캐시({meta.get('as_of')})로 짓는다:", e, flush=True)
    if not meta:
        raise C003Error("FOODSAFETY_KEY 도 없고 캐시도 없다")
    by_no = {}
    for f in sorted(glob.glob(os.path.join(d, "page_*.json"))) + sorted(glob.glob(os.path.join(d, "delta_*.json"))):
        for r in json.load(open(f)):
            r = _slim(r)
            by_no[r["PRDLST_REPORT_NO"] or r["PRDLST_NM"]] = r
    return list(by_no.values()), meta.get("as_of")


def seed_from(src_dir, cache_dir, as_of):
    """이미 받아 둔 전체 쪽(page_*.json)을 캐시로 옮겨 심는다 — 같은 날 47회를 다시 부르지 않으려고."""
    d = os.path.join(cache_dir, "c003")
    os.makedirs(d, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(src_dir, "page_*.json"))):
        json.dump([_slim(r) for r in json.load(open(f))], open(os.path.join(d, os.path.basename(f)), "w"), ensure_ascii=False)
    json.dump({"as_of": as_of, "mode": "seed"}, open(os.path.join(d, "meta.json"), "w"))

