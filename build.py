"""정적 사이트 빌더 — GenRank 최신 완료 주 + 식품안전나라 C003 → dist/.

    GENRANK_API_KEY=… FOODSAFETY_KEY=… python3 build.py --out dist --cache .cache

GENRANK_API_KEY 가 없으면 캐시의 가장 최근 주로 짓는다(캐시도 없으면 멈춘다). C003 은 캐시가 있으면 키 없이 읽는다. 출력 폴더는 미리 있어야 한다(빌더가 만들지 않는다).
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import amounts  # noqa: E402
import c003_fetch  # noqa: E402
import fsk_link  # noqa: E402
import genrank_fetch  # noqa: E402
import matcher as m  # noqa: E402
import render as R  # noqa: E402

# 첫 화면 주인공은 데이터에서 고른다: 이번 주 AI 답이 서로 다른 신고 제품 2개 이상에 붙은 「제품 이름」 중 신고 제품이 가장 많이 갈린 것.
# 없으면 이번 주 신고 제품마다 기능성이 갈리는 제품 이름(기억력 갈림 우선) — 그때는 AI 표 없이 신고 제품만 보인다.
PURPOSES = ["혈행·중성지질", "눈 건조", "기억력", "배변·유산균", "면역", "뼈", "피로", "눈 피로·황반"]
SHOWN = ("제품 이름", "라인 이름", "같은 라인")


def eid(e):
    return e["id"][:8]


def pan_public(p):
    """화면·조각에 싣는 신고 제품 정보(필요한 칸만)."""
    return {
        "name": p["name"], "makers": p["makers"], "reports": p["reports"], "func": p["func_text"],
        "keys": p["func_keys"], "intake": p["intake"], "amounts": p["amounts"], "mg": p["main_mg"], "unit": p["main_unit"],
        "reported": p["reported"], "updated": p["updated"], "caution": p["caution"],
    }


def findings(ents, matches, attach, in_week):
    """GenRank 의 AI 답(이름·함량)과 식약처 신고 목록을 이어서만 셀 수 있는 수. 이름은 네 주 창, 함량을 말한 답(attach)은 이번 주."""
    prod = [n for n in ents if matches[n]["kind"] == "제품 이름"]
    multi = sorted([n for n in prod if len(matches[n]["pans"]) >= 2], key=lambda n: -len(matches[n]["pans"]))
    gaps = []
    for n in multi:
        by = {}  # 같은 성분 이름 · 같은 단위끼리만 견준다(대표 성분이 제품마다 다르면 견주지 않는다)
        for p in matches[n]["pans"]:
            # 균 수(「프로바이오틱스 수」 등 CFU)는 무게가 아니라 견주지 않는다
            # 표시량 칸 「9.6ug/1,790mg」 의 뒤는 1회 섭취량이라 「/」 앞만 읽는다
            if p.get("amounts") and not p["amounts"][0][0].endswith("수"):
                a = m.first_amt(p["amounts"][0][0], p["amounts"][0][1].split("/")[0])
                if a and a[0]:
                    by.setdefault((p["amounts"][0][0], a[1]), []).append((a[0], p["name"]))
        for (ing, unit), vs in by.items():
            lo, hi = min(vs), max(vs)
            if len(vs) >= 2 and hi[0] > lo[0]:
                txt = {pp["name"]: pp["amounts"][0][1] for pp in matches[n]["pans"] if pp.get("amounts")}
                gaps.append({"name": n, "ing": ing, "lo": lo[0], "lo_pan": lo[1], "lo_txt": txt.get(lo[1]), "hi": hi[0], "hi_pan": hi[1], "hi_txt": txt.get(hi[1]), "unit": unit,
                             "x": round(hi[0] / lo[0], 1), "pans": len(matches[n]["pans"]), "same": len(vs)})
    gaps.sort(key=lambda g: -g["x"])
    said = [a for n in multi for a in attach.get(n, []) if a.get("mg")]
    narrowed = [a for a in said if a.get("pan")]
    return {"prod": len(prod), "multi": len(multi), "multi_names": [(n, len(matches[n]["pans"]), bool(matches[n].get("split"))) for n in multi],
            "func_split": sum(1 for n in multi if matches[n].get("split")),
            "gaps": gaps, "gap_names": len(gaps), "said_mg": len(said), "narrowed": len(narrowed)}


def build(out, cache, base="", site_url=""):
    if not os.path.isdir(out):
        raise SystemExit(f"출력 폴더가 없다: {out} — mkdir -p 로 먼저 만드세요")
    for sub in ("n", "p", "q", "c", "w", "og", "about", "search", "data", "assets"):
        if os.path.isdir(os.path.join(out, sub)):
            shutil.rmtree(os.path.join(out, sub))  # 지난 빌드의 페이지가 남아 새 빌드를 가리지 않게
    week, bundle = genrank_fetch.fetch(cache)
    rows, c003_asof = c003_fetch.load(cache)
    ix = m.Index(rows)

    # 1) 이름 모으기 — 네 주 창 사전(entities)과 이번 주 답에 실제로 나온 이름
    ents, in_week = {}, defaultdict(set)
    q_models = {}
    for slug, q in bundle["questions"].items():
        q_models[slug] = {x["model_id"]: x["name"] for x in q["models"]}
        for e in q.get("entities") or []:
            ents.setdefault(e["name"], e)
        for r in q["responses"]:
            for e in r.get("entities") or []:
                ents.setdefault(e["name"], e)
                in_week[e["name"]].add(slug)
    matches = {n: m.match_name(ix, n) for n in ents}
    # 제품 이름 → 그 이름의 머리에 붙은 GenRank 브랜드 엔티티(가장 긴 것). 「고려은단 멀티비타민 올인원」 → 「고려은단」
    brand = {}
    for n in ents:
        cands = [x for x in ents if x != n and n.startswith(x) and n[len(x):len(x) + 1] in (" ", "(") and ents[x].get("slug")]
        if cands:
            x = max(cands, key=len)
            brand[n] = (x, ents[x]["slug"])

    # 2) 셈 — 첫 화면 숫자와 같은 정의(네 주 창). K = 신고 제품이 둘 이상이고 신고 제품 사이 기능 열쇠말이 갈리는 「제품 이름」
    def tally(names):
        c = Counter(matches[n]["kind"] for n in names)
        prod = [n for n in names if matches[n]["kind"] == "제품 이름"]
        k = [n for n in prod if len(matches[n]["pans"]) >= 2 and matches[n].get("split")]
        mem = [n for n in k if "기억력" in matches[n]["split"]]
        return {"all": len(names), "kinds": dict(c), "N": len(names) - c["제외"], "prod": len(prod),
                "K": len(k), "K_names": sorted(k), "mem": sorted(mem)}
    stat4 = tally(list(ents))
    in_week = {n: v for n, v in in_week.items() if v}  # 조회만 해도 키가 생기는 사전이라 여기서 굳힌다
    statw = tally([n for n in ents if n in in_week])

    # 3) 이번 주 AI 답의 함량 귀속 · 이 이름을 부른 모델(귀속을 안 하는 분류에도 「불렸다」는 보이려고)
    called = defaultdict(set)
    for slug, q in bundle["questions"].items():
        for r in q["responses"]:
            if r.get("status") == "ok":
                for e in r.get("entities") or []:
                    called[e["name"]].add(q_models[slug].get(r["model_id"], r["model_id"]))
    attach = defaultdict(list)
    for slug, q in bundle["questions"].items():
        for n in {e["name"] for r in q["responses"] for e in r.get("entities") or []}:
            mt = matches[n]
            if mt["kind"] in SHOWN and mt["pans"]:
                for a in amounts.attach(n, mt, q["responses"], q_models[slug], ix):
                    a["q"] = slug
                    attach[n].append(a)

    # 4) 브라우저 검색 색인 + 신고 제품 조각(C003 전체, 제품명 단위)
    groups = defaultdict(list)
    for i, r in enumerate(ix.rows):
        groups[r["PRDLST_NM"]].append(i)
    gnames = sorted(groups)
    gid = {n: i for i, n in enumerate(gnames)}
    keys = []
    for n in gnames:
        for k in {m.norm(re.sub(r"\(.*?\)", "", n)), m.norm(n)}:
            if k:
                keys.append((k, gid[n]))
    keys.sort()
    dd = os.path.join(out, "data")
    if os.path.isdir(dd):
        shutil.rmtree(dd)
    os.makedirs(os.path.join(dd, "p"))
    linked = {p["name"]: eid(ents[n]) for n, mt in matches.items() if mt["kind"] in SHOWN for p in mt["pans"]}
    # 이번 주 AI 답이 이 신고 제품에 붙인 함량 — 검색 결과 위 띠에 「어느 AI 가 이 신고 제품을 말했나」로 띄운다
    said_pan = defaultdict(list)
    for n, v in attach.items():
        for a in v:
            if a["pan"]:
                said_pan[a["pan"]].append(a["model"] + (" · " + m.amt_text(a["mg"], a.get("unit") or "mg") if a["mg"] else ""))
    json.dump({"k": [k for k, _ in keys], "g": [g for _, g in keys], "n": gnames, "asof": c003_asof,
               "link": {str(gid[k]): v for k, v in linked.items() if k in gid},
               "said": {str(gid[k]): v for k, v in said_pan.items() if k in gid}},
              open(os.path.join(dd, "names.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    shard = defaultdict(dict)
    for n in gnames:
        p = m.pans(ix, groups[n])[0]
        shard[gid[n] // 256][gid[n]] = pan_public(p)
    for s, d in shard.items():
        json.dump(d, open(os.path.join(dd, "p", f"{s}.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"prefix": m.PREFIX, "filler": sorted(m.FILLER), "generic": sorted(m.GENERIC),
               "generic_re": m.GENERIC_RE.pattern, "purposes": PURPOSES,
               "func_keys": [[k, p] for k, p in m.FUNC_KEYS]},
              open(os.path.join(dd, "rules.json"), "w"), ensure_ascii=False)
    # AI 답 붙여 넣기용 — 최근 네 주 AI 답에 나온 영양제 이름(신고 제품이 붙는 분류만). 붙여 넣은 답에서 이 이름부터 찾는다
    json.dump(sorted(n for n in matches if matches[n]["kind"] in SHOWN),
              open(os.path.join(dd, "ai_names.json"), "w"), ensure_ascii=False)

    # 5) 페이지
    ctx = R.Ctx(out=out, week=week, c003_asof=c003_asof, method=next(iter(bundle["questions"].values()))["methodology_version"],
                window=next(iter(bundle["questions"].values()))["cells_4w"], built=dt.date.today().isoformat(),
                base=base.rstrip("/"), site_url=site_url.rstrip("/"), stale=bundle.get("stale", []))
    cat_key = genrank_fetch.CATEGORIES[0]
    ctx.brand = brand
    cat = bundle["categories"][cat_key]
    def pick_hero():
        best = []
        for n, v in attach.items():
            pans_hit = {a["pan"] for a in v if a["pan"]}
            if matches[n]["kind"] == "제품 이름" and len(pans_hit) >= 2:
                best.append((len(pans_hit), len(v), n))
        if best:
            return max(best)[2], True
        cand = [n for n in statw["K_names"]]
        cand.sort(key=lambda n: ("기억력" not in matches[n]["split"], -len(matches[n]["pans"]), n))
        return (cand[0], False) if cand else (None, False)
    hero, hero_split_ai = pick_hero()
    # 카드로 싣는 신고 제품만 식품안전나라 원문 링크용 대장번호를 얻는다(fsk_link).
    # 한 빌드에 새로 묻는 수가 작으니 첫 화면 주인공의 신고 제품, 그 주 기능성이 갈리는 이름의 신고 제품부터 묻는다.
    first = [hero] if hero else []
    first += [n for n in statw["K_names"] if n not in first]
    order = first + [n for n in matches if n not in first]
    ctx.ledger = fsk_link.lookup(cache, [(p["name"], p["reports"][0]) for n in order
                                         if n in matches and matches[n]["kind"] in SHOWN for p in matches[n]["pans"]])
    # 발견 — 이 서비스가 두 공공 자료를 이어서야 보이는 사실(네 주 창, 첫 화면 「이번 달 발견」)
    fd = findings(ents, matches, attach, in_week)
    print("발견: 제품 이름 %d · 신고 둘 이상 %d · 기능성 갈림 %d · 표시량 다름 %d · 함량 말한 답 %d(좁혀짐 %d)" % (
        fd["prod"], fd["multi"], fd["func_split"], fd["gap_names"], fd["said_mg"], fd["narrowed"]))
    n_pan_ai = sum(1 for v in attach.values() for a in v if a["pan"])
    n_ai_mg = sum(1 for v in attach.values() for a in v if a["mg"])
    n_pan_mg = sum(1 for v in attach.values() for a in v if a["pan"] and a["mg"])
    qtext = {s_: q["question"]["text"] for s_, q in bundle["questions"].items()}
    # 이번 주 예가 「AI 답 여럿이 각자 다른 신고 제품」이 아니면, 그런 어긋남을 찾은 가장 최근 주를 첫 화면에 함께 보인다
    found = None
    _ad = os.path.join(cache, "archive")
    if not hero_split_ai and os.path.isdir(_ad):
        for f in sorted(os.listdir(_ad), reverse=True):
            if not f.endswith(".json") or f == f"{week}.json":
                continue
            w_ = json.load(open(os.path.join(_ad, f)))
            if len({s_["pan_short"] for s_ in w_.get("said", [])}) >= 2:
                found = dict(w_, id=eid(ents[w_["hero"]]) if w_["hero"] in ents and matches.get(w_["hero"], {}).get("kind") != "제외" else None,
                             slug=ents[w_["hero"]].get("slug") if w_["hero"] in ents else None)
                # 옛 보관본에는 답의 질문 슬러그가 없다 — 그 주 GenRank 묶음에서 그 모델이 이 이름을 부른 질문을 찾아 메운다
                _bp = os.path.join(cache, "genrank", w_["week"], "bundle.json")
                if os.path.exists(_bp) and any(not s_.get("q") for s_ in found["said"]):
                    _ob = json.load(open(_bp))
                    for s_ in found["said"]:
                        if s_.get("q"):
                            continue
                        for qs, qq in _ob["questions"].items():
                            mid = {mm["model_id"]: mm["name"] for mm in qq.get("models", [])}
                            if any(mid.get(rr["model_id"]) == s_["model"] and any(e["name"] == w_["hero"] for e in rr.get("entities") or [])
                                   for rr in qq["responses"]):
                                s_["q"] = qs
                                break
                break
    R.index(ctx, hero, eid(ents[hero]) if hero else None, matches.get(hero, {}), attach.get(hero, []), stat4, statw, PURPOSES,
            hero_split_ai, {"split_week": [(n, eid(ents[n]), matches[n]["split"], ents[n].get("slug")) for n in statw["K_names"]],
             "hero_slug": ents[hero].get("slug") if hero else None, "found": found,
             # 이번 주 AI 답이 부른 「제품 이름」 중 같은 이름으로 따로 신고된 제품이 많은 순 — 첫 화면 맞혀 보기
             "many": sorted([(n, eid(ents[n]), len(matches[n]["pans"]), ents[n].get("slug")) for n in in_week
                             if n in matches and matches[n]["kind"] == "제품 이름" and len(matches[n]["pans"]) >= 2],
                            key=lambda x: (-x[2], x[0]))[:5],
             "fd": dict(fd, link={n: (eid(ents[n]), ents[n].get("slug")) for n in [x[0] for x in fd["multi_names"]] + [g["name"] for g in fd["gaps"]]}),
             "pan": n_pan_ai, "pan_mg": n_pan_mg, "mg": n_ai_mg, "questions": len(cat["questions"]), "cat": cat["category"].get("name_ko", cat_key)})
    # 주간 보관 — 캐시 폴더에 그 주 예를 남기고(주 1회 자동 빌드는 캐시를 이어 쓴다) 모든 주를 /w/ 에 보인다
    ad = os.path.join(cache, "archive")
    os.makedirs(ad, exist_ok=True)
    if hero:
        hp = [p["name"] for p in matches[hero]["pans"]]
        said = [a for a in attach.get(hero, []) if a["pan"]]
        sp = matches[hero].get("split") or []
        json.dump({"week": week, "hero": hero,
                   "lead": ("AI 답들이 서로 다른 %d개 신고 제품의 함량을 말했습니다." % len({a["pan"] for a in said})) if hero_split_ai
                   else "이 이름 아래 기능성 문구가 다른 제품이 따로 신고돼 있습니다.",
                   "said": [{"model": a["model"], "mg": a["mg"], "unit": a.get("unit"), "caps": a.get("caps"), "pan_short": R.short_pan(a["pan"], hp), "q": a.get("q")} for a in said],
                   "point": " ".join("%s 문구는 %s에만 있습니다." % (k, ", ".join(R.short_pan(p["name"], hp) for p in matches[hero]["pans"] if k in p["func_keys"])) for k in sp)},
                  open(os.path.join(ad, f"{week}.json"), "w"), ensure_ascii=False)
    # 지난 주 예의 이름이 지금 창에도 있으면 이름 페이지와 GenRank 이름 페이지로 잇는다(창을 벗어난 이름은 글자만)
    links = {n: (eid(ents[n]) if mt["kind"] != "제외" else None, ents[n]["slug"]) for n, mt in matches.items()}
    R.archive_page(ctx, [json.load(open(os.path.join(ad, f))) for f in sorted(os.listdir(ad)) if f.endswith(".json")], links)
    pages = 0
    for n, mt in matches.items():
        if mt["kind"] == "제외":
            continue
        R.name_page(ctx, n, ents[n], eid(ents[n]), mt, attach.get(n, []), [(q, qtext[q]) for q in sorted(in_week.get(n, ()))], PURPOSES,
                    sorted(called.get(n, ())))
        pages += 1
        if mt["kind"] in SHOWN:
            for p in mt["pans"]:
                R.pan_page(ctx, p, n, eid(ents[n]))
    for slug, q in bundle["questions"].items():
        R.question_page(ctx, q, matches, {n: eid(e) for n, e in ents.items()}, q_models[slug])
    R.category_page(ctx, cat_key, cat, bundle["questions"], matches, {n: eid(e) for n, e in ents.items()}, in_week)
    R.about_page(ctx, stat4, statw)
    R.search_page(ctx)
    R.not_found(ctx)
    R.pan_shell(ctx)
    R.assets(ctx)
    R.sitemap(ctx)

    # 6) 빌드 보고 — 새 이름은 「분류 확인」으로
    known = set(m.NOT_PRODUCT) | set(m.MANUAL_FALSE)
    report = {
        "week": week, "c003_asof": c003_asof, "c003_rows": len(rows), "names": len(ents), "name_pages": pages,
        "stat_4w": stat4, "stat_week": statw,
        "attach": Counter(a["why"] for v in attach.values() for a in v),
        "hero": hero, "hero_split_ai": hero_split_ai,
        "genrank_stale": bundle.get("stale", []),
        # 손 판정용 — 함량을 말했거나 신고 제품에 붙은 답 전부(README 「함량 연결 판정」)
        "attach_rows": [{"name": n, "q": a["q"], "model": a["model"], "mg": a["mg"], "unit": a.get("unit"), "caps": a["caps"], "pan": a["pan"],
                         "why": a["why"], "quote": a["quote"]} for n, v in sorted(attach.items()) for a in v if a["mg"] or a["pan"]],
        "check_kind": sorted(n for n in ents if n in in_week and n not in known and matches[n]["kind"] in ("못 찾음", "수입 후보", "의약품 후보")),
    }
    # 진단 보고는 사이트 밖(캐시 폴더)에 둔다 — 공개 사이트에 답 인용 목록이 따로 실리지 않게
    json.dump(report, open(os.path.join(cache, "build_report.json"), "w"), ensure_ascii=False, indent=1)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.join(HERE, ".cache"))
    ap.add_argument("--base", default="", help="사이트가 하위 경로에 올라갈 때 접두(예: /genrank-label)")
    ap.add_argument("--site-url", default="", help="sitemap·og 용 절대 주소(예: https://example.github.io)")
    a = ap.parse_args()
    rep = build(os.path.abspath(a.out), os.path.abspath(a.cache), a.base, a.site_url)
    s = rep["stat_4w"]
    print(f"주 {rep['week']} · C003 {rep['c003_rows']}행({rep['c003_asof']}) · 이름 {rep['names']} · 이름 페이지 {rep['name_pages']}")
    print(f"네 주 창: N {s['N']} · 제품 이름 {s['prod']} · K {s['K']}(기억력 갈림 {len(s['mem'])}) · 이번 주 제품 이름 {rep['stat_week']['prod']} · K {rep['stat_week']['K']}")
    print("함량 귀속:", dict(rep["attach"]))
    if rep["check_kind"]:
        print("분류 확인:", len(rep["check_kind"]), "건 — 캐시 폴더 build_report.json")
