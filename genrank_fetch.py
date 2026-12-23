"""GenRank.com API v2 에서 이 사이트가 쓰는 것만 받는다.

쓰는 경로(README 에도 같은 목록):
  GET /runs?language=ko                                  — 최신 완료 주
  GET /categories/{key}/questions?language=ko            — 카테고리의 질문 목록
  GET /questions/results?slugs=a,b,...&language=ko       — 질문별 AI 답 원문·엔티티(활성 질문만)
  GET /categories/{key}?language=ko                      — 카테고리 이름·공개 주소

키는 환경변수 GENRANK_API_KEY 로만 받는다(저장소·페이지에 넣지 않는다).
받은 응답은 캐시 폴더에 주 단위로 둔다 — 같은 주를 다시 빌드하면 API 를 다시 부르지 않는다.
"""
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://www.genrank.com/api/v2"
SITE = "https://www.genrank.com/ko-kr"  # 공개 페이지: /c/{카테고리 key} · /q/{질문 slug} · /e/{엔티티 slug}(12-23 Chrome 실측)
CATEGORIES = ["products-health-vitamins"]


def _ctx():
    """맥의 python.org 판은 시스템 인증서를 안 읽는다 — certifi 가 있으면 그것을 쓴다(CI 리눅스는 기본으로 된다)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


CTX = _ctx()


class GenRankError(Exception):
    pass


def _get(path, params, key, tries=4):
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "User-Agent": "same-name-diff-pan/1.0"})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60, context=CTX) as r:
                body = json.load(r)
                stale = r.headers.get("X-GenRank-Stale")
                if stale:
                    body.setdefault("meta", {})["_stale"] = stale
                return body
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and i < tries - 1:
                time.sleep(int(e.headers.get("Retry-After") or 20))
                continue
            raise GenRankError(f"{path} → HTTP {e.code} {e.read()[:200]!r}") from e
        except urllib.error.URLError as e:
            if i < tries - 1:
                time.sleep(10)
                continue
            raise GenRankError(f"{path} → {e}") from e
    raise GenRankError(path)


def latest_completed_week(key):
    runs = _get("/runs", {"language": "ko", "scope": "national"}, key)
    weeks = [r for r in runs.get("runs", []) if r.get("status") == "completed"]
    if not weeks:
        raise GenRankError("/runs 에 완료된 주가 없다")
    return max(w["week_start"] for w in weeks), runs


def fetch(cache_dir, key=None):
    """최신 완료 주의 카테고리·질문·답을 cache_dir/<주>/ 에 둔다. 돌려주는 값: (주, 묶음 dict)."""
    key = key or os.environ.get("GENRANK_API_KEY")
    if not key:  # 키 없는 개발자·CI 재빌드: 캐시의 가장 최근 주로
        d = os.path.join(cache_dir, "genrank")
        weeks = sorted(w for w in (os.listdir(d) if os.path.isdir(d) else []) if os.path.exists(os.path.join(d, w, "bundle.json")))
        if not weeks:
            raise GenRankError("GENRANK_API_KEY 가 없고 캐시도 없다")
        return weeks[-1], json.load(open(os.path.join(d, weeks[-1], "bundle.json")))
    week, runs = latest_completed_week(key)
    d = os.path.join(cache_dir, "genrank", week)
    fp = os.path.join(d, "bundle.json")
    if os.path.exists(fp):
        return week, json.load(open(fp))
    bundle = {"week": week, "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "categories": {}, "questions": {}, "stale": []}
    for ck in CATEGORIES:
        cat = _get(f"/categories/{ck}", {"language": "ko"}, key)
        qs = _get(f"/categories/{ck}/questions", {"language": "ko", "limit": 200}, key)
        active = [q for q in qs["questions"] if q.get("status") == "active"]
        bundle["categories"][ck] = {"category": cat.get("category", cat), "questions": [q["slug"] for q in active]}
        for i in range(0, len(active), 10):
            slugs = [q["slug"] for q in active[i:i + 10]]
            res = _get("/questions/results", {"slugs": ",".join(slugs), "language": "ko"}, key)
            if (res.get("meta") or {}).get("_stale"):  # X-GenRank-Stale — 빌드 보고와 화면 아래에 남긴다
                bundle["stale"].append(res["meta"]["_stale"])
            for item in res.get("results", []):
                bundle["questions"][item["question"]["slug"]] = item
    os.makedirs(d, exist_ok=True)
    json.dump(bundle, open(fp, "w"), ensure_ascii=False)
    return week, bundle
