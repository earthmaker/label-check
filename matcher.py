"""GenRank 이 부른 이름 → C003 신고 판. 규칙은 README 「이름 맞추기」와 같다.

1. 회사·인증기관·판매처·정부 이름은 뺀다(손으로 단 목록 + 낱말 규칙). 새 이름은 빌드 보고에 「분류 확인」으로 뜬다.
2. 앞에 붙은 회사 이름과 꾸밈말을 떼고, 남은 낱말을 이어 C003 제품명 「머리」와 맞춘다 — 가장 길게 맞는 깊이를 쓴다.
3. 끝까지 맞고 그 이름 그대로(용량·맛 꼬리만 더 붙은 것 포함)의 신고 제품이 하나는 있으면 「제품 이름」(낱말 하나면 「라인 이름」).
   그런 신고가 없거나(「스텝1」·「이뮨샷」처럼 다른 제품 꼬리뿐) 앞부분만 맞으면 「같은 라인의 신고 제품」.
4. 회사 이름을 떼면 일반명뿐이면 「가릴 수 없음」 — C003 제품명으로는 회사를 못 가린다.
5. 섭취방법이 「원료로 사용」인 행과 「수출용」은 빼고, 제품명이 같으면 제조사가 달라도 한 판으로 묶는다.
6. 기능성 묶음은 문구 글자가 아니라 열쇠말로 비교한다(표현 차이로 「갈림」이 부풀지 않게).
"""
import re
import unicodedata

# 회사·브랜드 하우스·인증기관·판매처·정부 — 「판」을 따질 제품 이름이 아니다(손으로 단 목록).
NOT_PRODUCT = set("""
BSCG|CJ웰케어|ConsumerLab|DSM|Designs for Health|GC녹십자|GOED|Gaia Herbs|Garden of Life|IFOS|
IFOS (International Fish Oil Standards)|Informed-Sport|KD-Pharma|KGC인삼공사 정관장|Kaneka QH|NOW Foods|
NSF (인증 기관)|NSF Certified for Sport|NSF Contents Certified|NSF International|NSF 인증|Nature Made|
Nature's Bounty|Polaris사|Pure Encapsulations|Solgar|Solutex|Sports Research|Thorne|USP|
USP (United States Pharmacopeia)|USP Verified Mark|WCS|Yuhan Corporation|고려은단|고려인삼유통|고려홍삼중앙회|
그린스토어|네이처가든|네이처스웨이|네추럴라이즈|네츄렐로|노르딕 내추럴스 (Nordic Naturals)|녹십자|농협목우촌|
농협중앙회|뉴트리라이트|뉴트리원|뉴트리코어|다이소|닥터린|대웅제약|더리얼 (건강기능식품 브랜드)|더작|동원 천지인|
듀폰 다니스코|라이프 익스텐션 (Life Extension)|론자|블랙모어스|세노비스|순수식품|식약처 건강기능식품 종합정보 서비스|
식품안전나라|식품의약품안전처|아마존 (쇼핑몰 플랫폼)|아이허브|암웨이|애터미|양지 (홍삼 브랜드)|에이치엠엔|일동제약|
자로 포뮬러스|자로우|자로우 포뮬러스 (Jarrow Formulas)|재로우 폼퓰러스|정관장 (KGC인삼공사 브랜드)|종근당|종근당건강|
주영엔에스|천호엔케어|칼슨 (Carlson)|컨슈머랩|쿠팡|풍기인삼농협|에이스바이옴|진생가|닥터베스트|
나딧 알래스카|순하늘|참다한|한뿌리|천지양|천양삼|정원삼|참외삼|풍년보감|아이커스텀|아이커틀|덴프스|마이니|셀티아이|
""".replace("\n", "").split("|"))
NOT_PRODUCT.discard("")

# 앞에 붙는 회사 이름(C003 제품명엔 대개 없다) — 긴 것부터 떼어 본다
PREFIX = sorted(set("""종근당건강 종근당 고려은단 유한양행 대웅제약 일동제약 한미약품 한미 동아제약 일양약품 GC녹십자 녹십자
뉴트리코어 뉴트리원 닥터린 정관장 세노비스 연세 건국유업 대상웰라이프 안국건강 내츄럴플러스 여에스더 솔가 블랙모어스 지큐랩
차일드라이프 마미앤대디 바이오일레븐 아워팜 닥터라인 담백 데이팩 셀티아이 덴프스 GNM자연의품격 GNM 네이처메이드 나우푸드
노르딕내츄럴스 스포츠리서치 캘리포니아골드뉴트리션 네이처스플러스 네이쳐스웨이 아이허브 CJ""".split()), key=len, reverse=True)

# 검색어로는 너무 흔한 낱말 — 첫 검색어로 고르지 않는다(대조할 땐 쓴다)
GENERIC = set("""식물성 오메가3 오메가 알티지 rtg 초임계 프로바이오틱스 유산균 생유산균 비타민 멀티비타민 종합비타민 키즈 어린이
유소아 미니 프리미엄 골드 플러스 맥스 시리즈 영양제 미네랄 칼슘 마그네슘 아연 비타민d 비타민c 츄어블 구미 젤리
캡슐 소형캡슐 성장기 성장발육 온가족 100포 2개월 epa dha 피쉬오일 성인 베이비 프로 pro 올인원 뉴트리션 액상 우먼 맨""".split())

FUNC_KEYS = [  # 인정 기능 묶음 비교용 열쇠말(문구 표현 차이로 K 가 부풀지 않게)
    ("기억력", r"기억력"), ("혈행·중성지질", r"혈행|중성지질|혈중\s*중성"), ("눈 건조", r"건조한\s*눈|눈의\s*건조"),
    ("눈 피로·황반", r"황반|눈\s*피로|눈의\s*피로"), ("면역", r"면역"), ("배변·유산균", r"배변|유해균|유익균"),
    ("뼈", r"뼈"), ("피부", r"피부\s*(건강|보습)|자외선"), ("피로", r"피로\s*개선"), ("간", r"간\s*건강"),
    ("혈당", r"혈당"), ("관절", r"관절"), ("체지방", r"체지방"), ("항산화", r"항산화"),
    ("혈소판·혈류", r"혈소판|혈류"), ("갱년기", r"갱년기"), ("수면", r"수면"), ("긴장", r"긴장"),
    ("콜레스테롤", r"콜레스테롤"), ("혈압", r"혈압"), ("인지", r"인지\s*(능력|기능)"), ("질 건강", r"질\s*건강"),
    ("치아", r"치아"), ("근력", r"근력|근육"), ("성장", r"키\s*성장|뼈\s*성장"), ("철", r"헤모글로빈|적혈구"),
]



FILLER = set("""시리즈 영양제 성장발육 성장기 어린이영양제 2개월 epa dha 피쉬오일 오메가쓰리 호주 작은알 송중기 차태현 조여정
비피더스유산균 유아 키즈칼슘""".split())
GENERIC_RE = re.compile(r"^(비타민[a-z0-9]*|[0-9]+(iu|mg|억|포)?|[a-z]?[0-9]+|칼슘|마그네슘|아연|철분|엽산|루테인|오메가3|키즈|어린이|멀티|미네랄|종합비타민|멀티비타민|비타민d3\+k2|칼슘d|면역|프로바이오틱스|유산균|생유산균|비피더스|포스트바이오틱스|프리바이오틱스)$")
IMPORT_HINT = set("나우푸드 솔가 노르딕 노르딕내츄럴스 캘리포니아 캘리포니아골드뉴트리션 아이허브 스포츠리서치 스포츠 쏜리서치 라이프 차일드라이프 네이처스플러스 네이쳐스 네이쳐스웨이 자로우 컬처렐 바이오가이아 헬시오리진스 블랙모어스 오쏘몰 얼라이브 네이처메이드 덴프스 덴마크".split())
# 손 분류 — 약국 일반의약품으로 알려진 이름(C003 은 건강기능식품만 담는다). 🔴 확인 전 가설: 화면에 쓰기 전에 의약품 허가 원천으로 대조
DRUG_HINT = ["임팩타민", "벤포벨", "벤포스", "비맥스", "아로나민", "메가트루", "텐텐", "엑세라민"]



# 손 검수(12-23): 끝까지 맞았지만 다른 회사 제품에 맞은 이름 — 제품 이름 셈에서 뺀다
MANUAL_FALSE = {
    "세노비스 키즈 멀티비타민미네랄": "회사 이름을 떼면 일반명 — 맞은 판은 다른 회사 제품",
    "네이처메이드 슈퍼 rTG 오메가3": "수입 브랜드 — 맞은 「슈퍼 알티지」 판들은 다른 국내 제조사 제품",
}



ORG_RE = re.compile(r"NSF|USP|IFOS|GOED|BSCG|Informed|인증|식약처|식품안전나라|식품의약품안전처|컨슈머랩|ConsumerLab")
# 판매처는 이름 전체가 판매처일 때만 뺀다 — 「아이허브 캘리포니아 골드 뉴트리션 오메가3」는 제품 이름이다
SHOP_RE = re.compile(r"^(쿠팡|아이허브|아마존|다이소|그린스토어)(\s*\(.*\))?$")


def norm(s):
    s = unicodedata.normalize("NFC", s).lower().replace("rtg", "알티지").replace("오메가-3", "오메가3").replace("omega-3", "오메가3")
    return re.sub(r"[\s\-·/,()\[\]+&.'’]", "", s)


def tokens(name):
    n = re.sub(r"\(.*?\)", " ", unicodedata.normalize("NFC", name))
    for p in PREFIX:
        if n.startswith(p + " ") or n.startswith(p):
            n = n[len(p):]
            break
    n = n.replace("-", " ").replace(",", " ")
    return [t for t in n.split() if t and norm(t) not in FILLER]


def is_generic_tok(t):
    return norm(t) in GENERIC or bool(GENERIC_RE.match(norm(t)))


IMPORT_BRANDS = IMPORT_HINT | {"스포츠리서치", "sportsresearch", "lifeextension", "라이프익스텐션", "doctorsbest", "thorne", "nowfoods", "pureencapsulations"}


def is_import(name):
    n = norm(name)
    return any(norm(h) in n for h in IMPORT_BRANDS if len(norm(h)) >= 3)


def kind_of_entity(name):
    if name in NOT_PRODUCT or ORG_RE.search(name) or SHOP_RE.match(name):
        return "제외"
    return None


def func_keys(text):
    return sorted(k for k, pat in FUNC_KEYS if re.search(pat, text or ""))


AMT_RE = re.compile(r"([^:：\n]{1,60}?)\s*[:：]\s*표시량\s*\(((?:[^()]|\([^()]*\))*)\)")
BRACKETS = str.maketrans("[]{}［］｛｝【】（）", "()()()()()()")
NUM_RE = re.compile(r"^\s*(?:\(\s*\d+\s*\)|\d+\s*[).]|[\u2460-\u2473]|[-·•])\s*")


def label_amounts(std):
    """기준규격 문장에서 (성분, 표시량) 쌍을 뽑는다 — 「EPA와 DHA의 합 : 표시량(600 mg/0.8g)」.
    번호 꼴(「(1)」·「1)」·「①」·없음)을 가리지 않고, 표시량 안의 겹괄호(「(40억)」)도 받는다."""
    out = []
    std = (std or "").translate(BRACKETS)
    for line in re.split(r"\n|(?=\s\(\d+\)\s)|(?=\s\d+\)\s)|(?=[\u2460-\u2473])", std):
        for m in AMT_RE.finditer(line):
            comp = re.sub(r"\s+", " ", NUM_RE.sub("", m.group(1))).strip()
            if not comp or "성상" in comp:
                continue
            out.append((comp, re.sub(r"\s+", " ", m.group(2)).strip()))
    return out


def first_mg(s):
    m = re.search(r"([\d,]+(?:\.\d+)?)\s*(mg|g|㎎)", s or "", re.I)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    return v * 1000 if m.group(2).lower() == "g" else v


def first_amt(comp, s):
    """표시량 → (값, 단위). 단위는 mg · µg · IU · 억 CFU/g(유산균은 1g당 수로 신고된다). 못 읽으면 None.
    값 칸이 숫자뿐이면 성분 칸의 단위(「비타민C(㎎/2000㎎)」)를 쓴다."""
    s = s or ""
    v = first_mg(s)
    if v is not None:
        return (v, "mg")
    x = re.search(r"([\d,]+(?:\.\d+)?)\s*(?:㎍|μg|µg|mcg)", s)
    if x:
        return (float(x.group(1).replace(",", "")), "µg")
    x = re.search(r"([\d,]+(?:\.\d+)?)\s*IU(?!/)", s)
    if x:
        return (float(x.group(1).replace(",", "")), "IU")
    x = re.search(r"([\d,]{5,})\s*(?:\([^)]*\))?\s*CFU", s) or re.search(r"([\d,.]+)\s*억\s*CFU", s)
    if x:
        n = float(x.group(1).replace(",", ""))
        return ((n / 1e8) if n >= 1e6 else n, "억 CFU/g")
    if re.fullmatch(r"\s*[\d,]+(?:\.\d+)?\s*", s):
        u = re.search(r"\((㎎|mg|㎍|μg|µg)\s*/", comp or "")
        if u:
            return (float(s.replace(",", "")), "mg" if u.group(1) in ("㎎", "mg") else "µg")
    return None


def amt_text(v, u):
    """(600.0, 'mg') → 「600 mg」."""
    if v is None:
        return "—"
    t = ("%d" % v) if float(v).is_integer() else ("%g" % v)
    return t + ("" if u.startswith("억") else " ") + u


import bisect  # noqa: E402


class Index:
    """C003 제품명 머리 맞추기 색인 — 정규화한 제품명(괄호 뺀 것·그대로 둘 다)을 정렬해 접두 범위를 이분 탐색한다."""

    def __init__(self, rows):
        self.rows = [r for r in rows if "원료로 사용" not in r.get("NTK_MTHD", "") and "수출용" not in r.get("PRDLST_NM", "")]
        keys = []
        for i, r in enumerate(self.rows):
            nm = r["PRDLST_NM"]
            for k in {norm(re.sub(r"\(.*?\)", "", nm)), norm(nm)}:
                if k:
                    keys.append((k, i))
        keys.sort()
        self.keys = [k for k, _ in keys]
        self.idx = [i for _, i in keys]

    def exact(self, k):
        """정규화한 제품명이 k 와 똑같은 행 번호들."""
        lo = bisect.bisect_left(self.keys, k)
        out = []
        while lo < len(self.keys) and self.keys[lo] == k:
            out.append(self.idx[lo])
            lo += 1
        return out

    def longest_at(self, window, min_len=6):
        """정규화한 글 조각 window 의 앞부분과 똑같은 제품명 중 가장 긴 것(행 번호 하나) — 없으면 None."""
        for L in range(min(len(window), 60), min_len - 1, -1):
            ids = self.exact(window[:L])
            if ids:
                return ids[0], L
        return None

    def head(self, h):
        lo = bisect.bisect_left(self.keys, h)
        hi = bisect.bisect_left(self.keys, h + "\uffff")
        return sorted({self.idx[j] for j in range(lo, hi)})


# 제품명에 든 낱말 → 「하루 함량」으로 먼저 보일 성분(기준규격 첫 성분이 비타민E 같은 부원료일 때가 있다)
MAIN_COMP = [(r"오메가|알티지|rtg|epa|dha|크릴|피쉬", r"EPA|DHA|오메가"), (r"홍삼|인삼|진생", r"진세노사이드|Rg1|Rb1"),
             (r"유산균|프로바이오|락토|비피더스|생균", r"유산균|생균|프로바이오"), (r"루테인|지아잔틴", r"루테인|지아잔틴"),
             (r"비타민\s*c|비타민씨", r"비타민\s*C"), (r"비타민\s*d", r"비타민\s*D"), (r"칼슘", r"칼슘"),
             (r"마그네슘", r"마그네슘"), (r"밀크씨슬|실리마린", r"실리마린"), (r"코엔자임|코큐텐|q10", r"코엔자임"),
             (r"쏘팔메토|쏘팔", r"로르산|쏘팔"), (r"아연", r"아연"), (r"철분", r"철")]


def main_first(name, amts):
    """제품명에 맞는 기능 성분의 표시량을 맨 앞으로(없으면 원래 순서)."""
    for name_pat, comp_pat in MAIN_COMP:
        if re.search(name_pat, name, re.I):
            hit = [a for a in amts if re.search(comp_pat, a[0], re.I)]
            if hit:
                return hit + [a for a in amts if a not in hit]
    return amts


def pans(index, row_ids):
    """행 묶음 → 판(같은 제품명은 한 판) 목록."""
    by = {}
    for i in row_ids:
        r = index.rows[i]
        by.setdefault(norm(r["PRDLST_NM"]), []).append(r)  # 띄어쓰기만 다른 같은 이름은 한 판(「알티지 오메가3」/「알티지오메가3」)
    out = []
    for _, rs in by.items():
        rs.sort(key=lambda r: r.get("PRMS_DT", ""), reverse=True)
        nm = rs[0]["PRDLST_NM"]
        fn = " ".join(r["PRIMARY_FNCLTY"] for r in rs)
        amts = main_first(nm, label_amounts(rs[0]["STDR_STND"]))
        out.append({
            "name": nm, "reports": [r["PRDLST_REPORT_NO"] for r in rs], "makers": sorted({r["BSSH_NM"] for r in rs}),
            "func_text": rs[0]["PRIMARY_FNCLTY"], "func_keys": func_keys(fn), "intake": re.sub(r"[\s,，]+$", "", rs[0]["NTK_MTHD"] or ""),
            "amounts": amts, "main_amt": first_amt(*amts[0]) if amts else None,
            "reported": rs[-1].get("PRMS_DT", ""), "updated": rs[0].get("LAST_UPDT_DTM", ""),
            "caution": rs[0].get("IFTKN_ATNT_MATR_CN", ""),
        })
    for p in out:
        p["main_mg"] = p["main_amt"][0] if p["main_amt"] else None  # 정렬·화면용 값(단위는 main_amt[1])
        p["main_unit"] = p["main_amt"][1] if p["main_amt"] else None
    out.sort(key=lambda p: (p["main_mg"] or 0, p["name"]))
    return out


# 이름 뒤에 붙어도 같은 제품으로 보는 꼬리 — 용량·함량·맛·향·제형(「메가도스C 비타민C 1000 mg」, 「… 딸기맛」)
TRIVIAL_TAIL = re.compile(r"^(?:\d+(?:mg|억|정|캡슐|포|g)?|츄어블|캡슐|소프트겔|정|[가-힣]{1,4}(?:맛|향)|프로바이오틱스)+$")


def same_product(pan_name, key):
    """판 이름이 이 이름 그대로이거나, 용량·맛 같은 꼬리만 더 붙었는가(「스텝2」·「이뮨샷」 같은 다른 제품 꼬리는 아니다)."""
    n = norm(re.sub(r"\(.*?\)", "", pan_name))
    return n == key or (n.startswith(key) and bool(TRIVIAL_TAIL.match(n[len(key):])))


def match_name(index, name):
    """GenRank 이름 하나를 판 목록으로. 돌려주는 값: dict(kind, depth, tokens, pans)."""
    if kind_of_entity(name) == "제외":
        return {"kind": "제외", "tokens": [], "pans": []}
    if name in MANUAL_FALSE:
        return {"kind": "가릴 수 없음", "why": MANUAL_FALSE[name], "tokens": tokens(name), "pans": []}
    tk = tokens(name)
    # 신고 제품명이 회사 이름으로 시작하면(「고려은단 멀티비타민 올인원」·「정관장 아이칼슘」) 회사 이름째로 먼저 맞춘다.
    # 낱말 둘 이상일 때만 — 브랜드 한 낱말(「여에스더」)까지 이러면 수백 장짜리 라인 페이지가 생긴다.
    keep = [t for t in re.sub(r"\(.*?\)", " ", unicodedata.normalize("NFC", name)).replace("-", " ").replace(",", " ").split()
            if t and norm(t) not in FILLER]
    if len(keep) >= 2 and norm("".join(keep)) != norm("".join(tk)) and index.head(norm("".join(keep))):
        tk = keep
    if not tk:
        return {"kind": "못 찾음", "tokens": [], "pans": []}
    if all(is_generic_tok(t) for t in tk):
        return {"kind": "가릴 수 없음", "why": "회사 이름을 떼면 일반명뿐", "tokens": tk, "pans": []}
    first = next((i for i, t in enumerate(tk) if not is_generic_tok(t)), 0)
    for j in range(len(tk), first, -1):
        ids = index.head(norm("".join(tk[:j])))
        if ids:
            ps = pans(index, ids)
            if j < len(tk):
                if j == 1:  # 낱말 하나만 맞았으면 그 낱말이 제품명의 첫 낱말 전체일 때만(「더리얼」 → 「더리얼신바이오틱스」를 막으려고)
                    w = norm(tk[0])
                    ps = [p for p in ps if norm(p["name"].split()[0]) == w]
                    ing = [norm(t) for t in tk[1:] if is_generic_tok(t)]  # 「헤라클레스 비타민C」 → 비타민C 가 든 제품만
                    if ing:
                        ps = [p for p in ps if any(g in norm(p["name"]) for g in ing)]
                    if not ps:
                        continue
                kind = "같은 라인"
                if is_import(name):  # 수입 브랜드 이름의 앞 낱말이 국산 제품명과 겹친 것(무작위 표본 12-23: 노르딕·라이프·트리플·캘리포니아)
                    return {"kind": "수입 후보", "tokens": tk, "pans": []}
            elif len(tk) == 1:
                kind = "라인 이름"
            elif not any(same_product(p["name"], norm("".join(tk))) for p in ps):
                # 끝까지 맞았어도 그 이름 그대로의 신고가 없으면 다른 제품의 머리를 잡은 것일 수 있다(표본에서 본 예: 덴마크 유산균이야기)
                if is_import(name):
                    return {"kind": "수입 후보", "tokens": tk, "pans": []}
                kind = "같은 라인"
            else:
                kind = "제품 이름"
            allk = set().union(*[set(p["func_keys"]) for p in ps]) if ps else set()
            split = sorted(k for k in allk if not all(k in p["func_keys"] for p in ps))
            return {"kind": kind, "depth": j, "tokens": tk, "pans": ps, "split": split}
    if any(h in name for h in DRUG_HINT):
        return {"kind": "의약품 후보", "tokens": tk, "pans": []}
    if re.search(r"[A-Za-z]{3,}", name) or name.split()[0] in IMPORT_HINT:
        return {"kind": "수입 후보", "tokens": tk, "pans": []}
    return {"kind": "못 찾음", "tokens": tk, "pans": []}
