"""AI 답 원문에서 「이 이름에 붙인 함량」을 뽑아 C003 신고 제품에 붙인다. 규칙은 README 「AI 가 붙인 함량」과 같다.

1. 그 주 답에서 이름(또는 회사 이름을 뗀 머리)이 나온 자리부터 빈 줄·다음 번호 제목 전까지(최대 320자)를 그 이름의 문단으로 본다.
2. 문단에서 함량 수치(mg · µg · IU · 억 CFU)와 하루 캡슐 수를 뽑는다.
3. 신고 제품 고르기: 신고 제품명의 꼬리말(「이지」·「기억력+」·「트리플S」)이 문단에 있으면 그 신고 제품. 없으면 함량(단위까지)과 하루 캡슐 수가 둘 다 맞는 신고 제품이 하나일 때만 그 신고 제품.
   유산균 수는 신고가 1g당 수라 하루 수와 견줄 수 없어 수치로는 신고 제품에 붙이지 않는다.
4. 신고 제품 귀속은 「제품 이름」일 때만 한다(같은 라인의 신고 제품은 서로 다른 제품). 첫 함량 하나로 맞춘다.
   이름이 나온 자리의 글이 이 이름의 신고 제품이 아닌 다른 신고 제품명과 똑같이 시작하면(「고려은단 식물성 오메가3」),
   그 자리 뒤의 함량은 그 다른 제품의 것으로 보고 이 이름에 붙이지 않는다.
5. 못 고르면 「신고 제품을 못 가림」, 함량 말이 없으면 「함량 말 없음」 — 둘 다 결과로 보인다(빈칸을 채워 넣지 않는다).
"""
import re

import matcher as m

KNUM = {"한": 1, "두": 2, "세": 3, "네": 4, "1": 1, "2": 2, "3": 3, "4": 4}
MG_RE = re.compile(r"(\d[\d,]{0,5}(?:\.\d+)?)\s*(mg|㎎|밀리그램|㎍|μg|µg|mcg|마이크로그램|IU|억\s*(?:CFU|마리|개|보장|이상|유산균))(?![A-Za-z])", re.I)
UNIT = {"mg": "mg", "㎎": "mg", "밀리그램": "mg", "㎍": "µg", "μg": "µg", "µg": "µg", "mcg": "µg", "마이크로그램": "µg", "iu": "IU"}


def unit_of(u):
    u = u.lower().replace(" ", "")
    return "억 CFU" if u.startswith("억") else UNIT.get(u, u)


def amt_of(x):
    """MG_RE 맞춘 것 → (값, 단위). 「1」 같은 한 자리 mg 은 버린다(목록 번호·횟수와 섞인다)."""
    v = float(x.group(1).replace(",", ""))
    u = unit_of(x.group(2))
    if u == "mg" and v < 10:
        return None
    return (v, u)


def same_amt(pan, a):
    """신고 제품의 주성분 표시량과 AI 가 말한 (값, 단위)가 같은가 — 비타민 D 는 1 µg = 40 IU 로 바꿔 본다. 유산균은 늘 False."""
    pa = pan.get("main_amt")
    if not pa or not a or a[1] == "억 CFU":
        return False
    (pv, pu), (v, u) = pa, a
    if pu == u:
        return abs(pv - v) < 1e-6
    if {pu, u} == {"µg", "IU"}:
        return abs((pv * 40 if pu == "µg" else pv) - (v * 40 if u == "µg" else v)) < 1e-6
    return False
CAP_RE = re.compile(r"(?:하루|1일|일일)[^.\n]{0,8}?(한|두|세|네|[1-4])\s*(?:캡슐|알|정)")


def daily_caps(intake):
    """「1일 1회, 1회 2캡슐」 → 2. 못 읽으면 None."""
    a = re.search(r"1일\s*(\d)\s*회", intake or "")
    b = re.search(r"1회\s*(\d)\s*(?:캡슐|정|알)", intake or "")
    if a and b:
        return int(a.group(1)) * int(b.group(1))
    return None


LINK = r"\[(?:[^\[\]]|\[[^\]]*\])*\]\([^)]*\)"  # 링크 글자에 대괄호가 한 겹 더 있어도(「[[네이버 단독] …](…)」)


def clean(text):
    """링크만 있는 줄·각주 목록을 지우고 강조 표시와 링크 껍데기를 벗긴다 — 이름 뒤 문장이 링크 줄에 가려 끊기지 않게."""
    lines = [ln for ln in text.splitlines()
             if not re.fullmatch(r"\s*(?:[-*]\s*)?(?:\[\d+\]\s*)?" + LINK + r"\s*", ln)]
    t = "\n".join(lines)
    t = re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\*+|__|\[강조 표시 (?:시작|끝)\]\s*", "", t)
    return re.sub(r"\n{3,}", "\n\n", t)


def _key_res(name, tokens):
    """이름을 찾는 정규식들 — 긴 것부터. 괄호를 떼고, 앞 낱말(회사 이름)이나 끝의 일반명(「오메가3」)을 떼되
    일반명 아닌 낱말이 둘 이상 남을 때까지만. 띄어쓰기는 있든 없든."""
    base = re.sub(r"\s*\(.*?\)", "", name).split()
    cands = []
    for i in range(len(base)):
        for j in range(len(base), i, -1):
            c = base[i:j]
            ng = [t for t in c if not m.is_generic_tok(t)]
            if (len(ng) >= 2 or (len(ng) == 1 and len(c) == len(base) and len(ng[0]) >= 3)) and c not in cands:
                cands.append(c)
    cands.sort(key=lambda c: -len(" ".join(c)))
    # 낱말 사이·낱말 안 어디에 띄어쓰기가 있든 없든 맞춘다(「알티지오메가3」 ↔ 「알티지 오메가3」)
    return [re.compile(r"\s*".join(r"\s*".join(re.escape(ch) for ch in t) for t in c), re.I) for c in cands]


def paragraph(text, name, tokens):
    """이름이 처음 나온 자리부터 다음 제목·목록 항목까지(빈 줄은 이름 뒤에 본문이 40자 넘게 온 뒤에만 끊는다)."""
    for rx in _key_res(name, tokens):
        mt = rx.search(text)
        if mt:
            k = mt.end() - mt.start()
            seg = text[mt.start():mt.start() + 360]
            rest = seg[k:]
            cuts = [x.start() for x in re.finditer(r"\n\s*(?:#{1,6}\s|[-*]\s|\d+\.\s)", rest)]
            cuts += [x.start() for x in re.finditer(r"\n\s*\n", rest) if len(rest[:x.start()].strip()) > 40]
            return (seg[: k + min(cuts)] if cuts else seg), k
    return None, 0


def tail(pan_name, head_norm):
    n = m.norm(pan_name)
    return n[len(head_norm):] if n.startswith(head_norm) else ""


def mentions(text, names):
    """답 안에서 각 이름이 나온 자리들: [(시작, 이름)] — 이름 전체 또는 앞 낱말(상표)."""
    out = []
    for n in names:
        rxs = _key_res(n, None)
        brand = n.split()[0]
        if len(brand) >= 2 and not m.is_generic_tok(brand):
            rxs.append(re.compile(re.escape(brand)))
        seen = set()
        for rx in rxs:
            for x in rx.finditer(text):
                if x.start() not in seen:
                    seen.add(x.start())
                    out.append((x.start(), n))
    return sorted(out)


SUBJ_RE = re.compile(r"([가-힣A-Za-z]{2,})\s*(?:제품|브랜드|사)\s*(?:은|는|이|의|도)\s")


def other_subject(prefix, entity_name):
    """mg 앞 문장 머리에 「X 제품은」이 있고 X 가 이 이름의 낱말이 아니면 True."""
    mt = SUBJ_RE.search(prefix)
    if not mt:
        return False
    w = m.norm(mt.group(1))
    return w not in ("이", "그", "두", "이두", "해당", "위", "아래", "다른", "같은") and w not in m.norm(entity_name)


def owned_amounts(seg, base, entity_name, ments):
    """문단 안 mg 수치 중 「같은 문장에서 가장 가까이 앞에 나온 이름」이 이 이름인 것만. 앞에 이름이 없으면 문단 주인 것."""
    mgs, caps, first = [], [], None
    for sm in re.finditer(r"[^.!?\n]+[.!?]?", seg):
        s0, s1 = base + sm.start(), base + sm.end()
        inside = [(p, n) for p, n in ments if s0 <= p < s1]
        for x in MG_RE.finditer(sm.group(0)):
            pos = s0 + x.start()
            before = [n for p, n in inside if p < pos]
            if not before and other_subject(sm.group(0)[: x.start()], entity_name):
                continue  # 「카슨 제품은 … 1,600mg」 — 이 이름이 아닌 다른 제품이 주어인 문장
            a = amt_of(x)
            if a and (before[-1] if before else entity_name) == entity_name:
                mgs.append(a)
                first = first if first is not None else sm.group(0)
                caps += [KNUM[c] for c in CAP_RE.findall(sm.group(0))]
    return mgs, caps, first


def relabel_other(text, ments, entity_name, match, ix):
    """이 이름으로 잡힌 자리 중 글이 다른 신고 제품명과 똑같이 시작하는 곳은 「다른 제품」으로 바꿔 단다."""
    if ix is None:
        return ments, []
    own = {m.norm(re.sub(r"\s*\(.*?\)", "", p["name"])) for p in match.get("pans", [])}
    key = m.norm("".join(match.get("tokens") or []))
    full = m.norm(re.sub(r"\s*\(.*?\)", "", entity_name))
    out, others = [], []
    for p, n in ments:
        if n == entity_name:
            win = m.norm(text[p:p + 80])
            hit = None if (win.startswith(full) or (key and win.startswith(key))) else ix.longest_at(win)
            if hit:
                nm = ix.rows[hit[0]]["PRDLST_NM"]
                k2 = m.norm(re.sub(r"\s*\(.*?\)", "", nm))
                if k2 not in own and k2 not in key:  # 이 이름의 일부(「알티지 오메가3 트리플」)면 다른 제품이 아니다
                    out.append((p, "다른 신고 제품:" + nm))
                    others.append((p, nm, hit[0]))
                    continue
        out.append((p, n))
    return out, others


def attach(entity_name, match, responses, models, ix=None):
    """돌려주는 값: [{model, quote, mg, caps, pan, why}] — 그 이름을 부른 답마다 하나."""
    tk = match.get("tokens") or []
    head = m.norm("".join(tk))
    out = []
    for r in responses:
        if r.get("status") != "ok":
            continue
        ents = {e.get("name") for e in r.get("entities") or []}
        if entity_name not in ents:
            continue
        text = clean(r.get("response_text") or "")
        seg, klen = paragraph(text, entity_name, tk)
        model = models.get(r["model_id"], r["model_id"])
        if not seg:
            out.append({"model": model, "model_id": r["model_id"], "quote": None, "mg": None, "caps": None, "pan": None,
                        "why": "답에 이 이름 표기 그대로는 없음"})
            continue
        base = text.find(seg)
        ments, others = relabel_other(text, mentions(text, ents), entity_name, match, ix)
        mgs, caps, first = owned_amounts(seg, base, entity_name, ments)
        other_fit = None  # 다른 신고 제품명으로 말한 수치가 그 제품이 아니라 이 이름의 신고 제품과 맞는가
        if others and not mgs:
            o_mg, o_caps, o_first = owned_amounts(seg, base, "다른 신고 제품:" + others[0][1], ments)
            if o_mg:
                op = m.pans(ix, [others[0][2]])[0]
                o_ok = same_amt(op, o_mg[0]) and (not o_caps or daily_caps(op["intake"]) in o_caps)
                cand = [p for p in match.get("pans", []) if same_amt(p, o_mg[0])
                        and (not o_caps or daily_caps(p["intake"]) in o_caps)]
                if not o_ok and len(cand) == 1:
                    other_fit = (cand[0], o_mg[0], o_caps[0] if o_caps else None, op)
                    mgs, caps, first = o_mg, o_caps, o_first
        flat = re.sub(r"\s+", " ", seg).strip()
        if not first and others:  # 다른 제품으로 돌린 답은 그 제품 이름이 나온 문장을 인용한다
            p0 = others[0][0]
            a0 = max(text.rfind(c, 0, p0) for c in ".!?\n") + 1
            ends = [i for i in (text.find(c, p0) for c in ".!?\n") if i >= 0]
            first = text[a0:(min(ends) + 1) if ends else p0 + 160]
        if first:
            q = re.sub(r"\s+", " ", first).strip()
            quote = q if len(q) <= 160 else q[:158] + "…"
        else:
            quote = flat[:90] + ("…" if len(flat) > 90 else "")
        pan, why = None, None
        no_mg = "함량 말 없음(문단의 함량 수치는 다른 이름에 붙음)" if any(amt_of(x) for x in MG_RE.finditer(seg)) else "함량 말 없음"
        tails = [(p, tail(p["name"], head)) for p in match.get("pans", [])]
        near = m.norm(seg[: klen + 24])  # 꼬리말은 이름 바로 뒤에서만 찾는다(문단 뒤쪽의 다른 제품 이름을 잡지 않으려고)
        named = [p for p, t in tails if len(t) >= 2 and t in near]
        if match.get("kind") != "제품 이름":  # 같은 라인·라인 이름의 「신고 제품」은 서로 다른 제품이라 AI 함량을 붙이지 않는다
            why = "함량은 말했지만 같은 제품인지 몰라 신고 제품에 붙이지 않음" if mgs else no_mg
        elif other_fit:
            p0, _, _, op = other_fit
            pan = p0["name"]
            why = ("이름은 다른 신고 제품 「%s」(%s)로 불렀지만 함량·캡슐 수는 이 신고 제품과 맞음"
                   % (others[0][1], "하루 " + m.amt_text(*op["main_amt"]) if op.get("main_amt") else "표시량 없음"))
        elif len(named) == 1:
            pan, why = named[0]["name"], "신고 제품명을 댔다" + ("" if mgs else "(함량 말 없음)")
        elif mgs:
            cand = [p for p in match.get("pans", []) if same_amt(p, mgs[0])
                    and (not caps or daily_caps(p["intake"]) in caps)]
            if len(cand) == 1:
                pan, why = cand[0]["name"], "함량·캡슐 수가 이 신고 제품과 맞음"
            elif mgs[0][1] == "억 CFU":
                why = "유산균 수를 말했지만 신고는 1g당 수라 신고 제품을 못 가림"
            else:
                why = "함량은 말했지만 신고 제품을 못 가림"
        else:
            why = "다른 신고 제품(" + others[0][1] + ")의 함량으로 봄" if others else no_mg
        out.append({"model": model, "model_id": r["model_id"], "quote": quote, "mg": mgs[0][0] if mgs else None,
                    "unit": mgs[0][1] if mgs else None,
                    "caps": caps[0] if caps else None, "pan": pan, "why": why, "others": sorted({o[1] for o in others})})
    return out
