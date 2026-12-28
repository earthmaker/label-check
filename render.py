"""페이지 렌더 — 문자열 틀만. 데이터 판단은 build.py·matcher.py·amounts.py 가 한다."""
import json
import os
import shutil
import urllib.parse
from dataclasses import dataclass, field

from html import escape as E

import genrank_fetch
import fsk_link
import matcher as m

SITE_NAME = "같은 이름, 다른 제품"
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
KIND_NOTE = {
    "제품 이름": "AI 가 부른 이름 그대로(용량·맛 표기만 더 붙은 것 포함) 식약처에 신고된 제품이 있습니다. 아래 신고 제품들은 회사 이름을 뗀 그 이름으로 시작하는 신고 제품입니다.",
    "라인 이름": "AI 가 브랜드 라인 이름 하나로 불렀습니다. 아래는 한 제품이 아니라 그 라인의 서로 다른 신고 제품입니다.",
    "같은 라인": "AI 가 부른 이름 전체로는 신고 제품명이 없고, 앞부분이 같은 신고 제품만 있습니다. 같은 제품이라고 단정하지 마세요.",
    "가릴 수 없음": "회사 이름을 떼면 일반명만 남아, 신고 제품명만으로는 어느 회사 제품인지 가릴 수 없습니다.",
    "의약품 후보": "건강기능식품 신고 목록에 없습니다. 약국에서 파는 일반의약품일 수 있습니다(아직 의약품 허가 목록과 대조하지 않았습니다).",
    "수입 후보": "국내 제조 건강기능식품 신고 목록에서 찾지 못했습니다. 이 목록은 국내 제조 신고라 수입 제품(해외 직구 포함)은 없습니다.",
    "못 찾음": "건강기능식품 신고 목록에서 찾지 못했습니다.",
}


@dataclass
class Ctx:
    out: str
    week: str
    c003_asof: str
    method: str
    window: dict
    built: str
    base: str = ""
    site_url: str = ""
    stale: list = field(default_factory=list)
    urls: list = field(default_factory=list)
    brand: dict = field(default_factory=dict)  # 제품 이름 → (GenRank 브랜드 이름, slug)
    ledger: dict = field(default_factory=dict)  # 신고번호 → 식품안전나라 대장번호(fsk_link)


def u(ctx, path):
    return ctx.base + path


def gr_entity(slug):
    return f"{genrank_fetch.SITE}/e/{urllib.parse.quote(slug)}"


def gr_brand(ctx, name):
    """제품 이름 옆에 그 브랜드의 GenRank 페이지 링크(이름 머리에 붙은 브랜드 엔티티가 있을 때만)."""
    b = getattr(ctx, "brand", {}).get(name)
    return f' <a class="gr" href="{gr_entity(b[1])}">GenRank 브랜드 {E(b[0])}</a>' if b else ""


def gr_question(slug):
    return f"{genrank_fetch.SITE}/q/{slug}"


def shop_url(name):
    # 결과 뒤 다음 걸음: 신고 제품명 그대로 쇼핑 검색 — 판매 페이지 뒷면 사진의 신고번호와 대조하러 간다
    return "https://search.shopping.naver.com/search/all?query=" + urllib.parse.quote(name)


_CSS = None


def inline_css():
    """첫 HTML 에 스타일을 그대로 싣는다 — 휴대폰 첫 화면이 CSS 파일을 기다리지 않고, 화면 설계(색·여백·글꼴)가 HTML 한 장에서 읽힌다."""
    global _CSS
    if _CSS is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "site.css"), encoding="utf-8") as f:
            _CSS = f.read()
    return _CSS


def write(ctx, path, title, body, desc="", og="/og.png"):
    """path 는 '/n/abcd1234/' 꼴. 폴더 아래 index.html 로 쓴다."""
    fp = os.path.join(ctx.out, path.strip("/"), "index.html") if path != "/" else os.path.join(ctx.out, "index.html")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    ctx.urls.append(path)
    full_title = f"{title} · {SITE_NAME}" if title != SITE_NAME else SITE_NAME
    page = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#111111">
<meta name="format-detection" content="telephone=no">
<link rel="manifest" href="{u(ctx, '/manifest.webmanifest')}">
<link rel="icon" href="{u(ctx, '/icon-192.png')}" sizes="192x192">
<link rel="apple-touch-icon" href="{u(ctx, '/apple-touch-icon.png')}">
<title>{E(full_title)}</title>
<meta name="description" content="{E(desc or '영양제 이름 하나에 식약처에 신고된 제품이 여럿일 때, AI 가 말한 함량이 어느 신고 제품의 것인지 맞대 봅니다.')}">
<meta property="og:title" content="{E(full_title)}">
<meta property="og:image" content="{E((ctx.site_url or '') + u(ctx, og))}">
{f'<link rel="canonical" href="{E(ctx.site_url + u(ctx, path))}"><meta property="og:url" content="{E(ctx.site_url + u(ctx, path))}">' if ctx.site_url else ''}
<meta property="og:description" content="{E(desc or '영양제 이름 하나에 식약처에 신고된 제품이 여럿일 때, AI 가 말한 함량이 어느 신고 제품의 것인지 맞대 봅니다.')}">
<style>{inline_css()}</style>
</head><body data-base="{E(ctx.base)}" data-week="{E(ctx.week)}">
<header class="top"><a class="brand" href="{u(ctx, '/')}">{SITE_NAME}</a>
<nav><a href="{u(ctx, '/search/')}">이름 찾기</a><a href="{u(ctx, '/c/products-health-vitamins/')}">이번 주 질문</a><a href="{u(ctx, '/about/')}">만든 방법</a></nav></header>
<main>{body}</main>
<footer class="src">
<p>AI 답 출처: <a href="{genrank_fetch.SITE}/c/products-health-vitamins">GenRank.com</a> (측정 주 {E(ctx.week)}, 방법론 {E(ctx.method)})</p>
{f'<p class="stale">GenRank 가 이 주 자료에 지연 표시(X-GenRank-Stale: {E(", ".join(sorted(set(ctx.stale))))})를 달았습니다. 일부 답이 지난 측정일 수 있습니다.</p>' if ctx.stale else ''}
<p>신고 정보 출처: 식품의약품안전처 식품안전나라 건강기능식품 품목제조신고 (기준일 {E(ctx.c003_asof)})</p>
<p>신고 제품 맞추기와 함량 연결은 이 사이트가 계산했습니다. 의사·약사 상담을 대신하지 않습니다.</p>
</footer>
<script src="{u(ctx, '/assets/app.js')}" defer></script>
</body></html>
"""
    with open(fp, "w") as f:
        f.write(page)


def chips(keys, purposes, on=()):
    return "".join(f'<span class="chip{" on" if k in on else ""}">{E(k)}</span>' for k in keys if k in purposes or True)


def amount_line(p):
    if not p["amounts"]:
        return '<span class="muted">하루 함량 정보 없음</span>'
    comp, amt = p["amounts"][0]
    return f"{E(comp)} <b>{E(amt)}</b>"


def pan_card(ctx, p, ai=(), purposes=()):
    keys = " ".join(p["func_keys"])
    ai_html = "".join(
        f'<li><span class="model">{E(a["model"])}</span> {E(a["quote"] or "")} '
        + ('' if a.get("mg") else '<span class="note">(함량 없이 제품명만)</span> ')
        + f'<a href="{gr_question(a["q"])}">GenRank 답</a></li>' for a in ai)
    no = p["reports"][0]
    return f"""<article class="pan" data-keys="{E(keys)}">
<h3>{E(p['name'])}</h3>
<p class="maker">제조업소 {E(', '.join(p['makers']))}</p>
<dl><dt>하루 함량</dt><dd>{amount_line(p)}</dd>
<dt>섭취 방법</dt><dd>{E(p['intake'] or '정보 없음')}</dd>
<dt>기능성</dt><dd class="keys">{''.join(f'<span class="key">{E(k)}</span>' for k in p['func_keys']) or '<span class="muted">분류된 기능성 없음</span>'}</dd></dl>
<details><summary>기능성 문구 원문</summary><p class="func">{E(p['func_text'])}</p></details>
{f'<div class="ai"><h4>이 제품을 말한 AI</h4><ul>{ai_html}</ul></div>' if ai else ''}
<p class="no">신고번호 <a href="{u(ctx, f'/p/{no}/')}">{E(no)}</a>{f' 외 {len(p["reports"]) - 1}건' if len(p['reports']) > 1 else ''}</p>
<p class="next"><a href="{u(ctx, f'/p/{no}/')}">판매자에게 물을 문장 복사</a> <a href="{shop_url(p['name'])}" rel="noopener">이 신고 제품명으로 쇼핑 검색</a></p>
</article>"""


def purpose_bar(pans, purposes):
    # 신고 제품을 가르는 열쇠말만 칩으로 — 모든 신고 제품에 같은 문구면 눌러도 달라지는 것이 없다
    have = [k for k in purposes if any(k in p["func_keys"] for p in pans) and not all(k in p["func_keys"] for p in pans)]
    if not have:
        return ""
    return ('<div class="purpose" role="group" aria-label="목적">'
            '<span class="lab">무엇 때문에 사나요? <small>누르면 그 문구가 있는 제품만 또렷해집니다</small></span>'
            + "".join(f'<button type="button" class="chip" data-key="{E(k)}">{E(k)}</button>' for k in have)
            + "</div>")


def ai_list(ctx, ai, link_pan=True, called=(), slug=None):
    # 함량을 붙일 답이 없어도 「AI 답」을 말하는 자리이므로 그 이름의 GenRank 페이지를 단다
    gr = f' <a class="gr" href="{gr_entity(slug)}">GenRank 에서 이 이름의 AI 답 보기</a>' if slug else ""
    if not ai:
        if called:  # 불렸지만 함량 귀속을 하지 않는 분류(수입 후보·가릴 수 없음·못 찾음 …)
            return (f'<p>이번 주 이 이름을 부른 AI: <b>{E(", ".join(called))}</b>. '
                    f'함량 연결은 식약처 신고 제품이 있는 이름에만 합니다.{gr}</p>')
        return f'<p class="muted">이번 주 AI 답에서 이 이름은 나오지 않았습니다.{gr}</p>'
    li = []
    for a in ai:
        target = (f'<b>{E(a["pan"])}</b> 신고 제품과 맞음' if a["pan"] else E(a["why"]))
        if a["pan"] and (a["why"].startswith("이름은") or not a.get("mg")):
            target += f' <span class="note">({E(a["why"])})</span>'
        q = f'「{E(a["quote"])}」' if a["quote"] else ""
        li.append(f'<li><span class="model">{E(a["model"])}</span> {q}<br><span class="to">→ {target}</span> '
                  f'<a href="{gr_question(a["q"])}">GenRank 답 보기</a></li>')
    return f'<ul class="ailist">{"".join(li)}</ul>'


def short_pan(name, names):
    """신고 제품명에서 신고 제품끼리 같은 앞부분을 뗀 꼬리(「이지」·「기억력+」). 꼬리가 없으면 「기본」."""
    pre = os.path.commonprefix(list(names))
    t = name[len(pre):].strip() if len(pre) >= 2 else name
    return t or "기본"


NEXT_STEPS = """<ol class="steps3">
<li><b>고르기</b> 사려는 까닭(기억력·혈행 …)의 기능성 문구가 있는 신고 제품을 위 표에서 고릅니다.</li>
<li><b>묻기</b> 그 제품 카드의 「판매자에게 물을 문장 복사」로 신고번호·표시량 확인 문장을 판매자 문의 칸에 붙여 넣습니다.</li>
<li><b>대조하기</b> 상품 페이지의 뒷면 사진에서 신고번호와 하루 함량이 카드와 같은지 봅니다.</li>
</ol>"""


def index(ctx, hero, hero_id, hm, hero_ai, s4, sw, purposes, split_ai, ex):
    w = ctx.window
    # 입력칸 예시는 이번 주 AI 답이 말한 신고 제품명 — 붙여 넣으면 첫 화면과 같은 결과(AI 띠 포함)가 나온다
    ex_q = next((a["pan"] for a in (hero_ai or []) if a.get("pan")), "") or "퓨어 알티지 오메가3 60캡슐"
    find = f"""<section class="hero">
<h1>장바구니 그 이름,<br>내가 찾는 제품 맞나요?</h1>
<p class="lead">AI 가 추천한 영양제를 장바구니에 담았다면, 결제하기 전에 상품명을 붙여 넣으세요. 같은 이름으로 식약처에 따로 신고된 제품들을 한 줄로 세워, 담은 것이 AI 가 말한 그 함량의 제품인지 10초 안에 봅니다.</p>
<p class="diff">성분을 풀이하거나 먹는 법을 경고하는 도구가 아닙니다. <b>한 이름 아래 신고 제품이 몇 개인지</b>, AI 답의 함량이 <b>그중 어느 제품의 것인지</b>를 가립니다.</p>
<form class="find" action="{u(ctx, '/search/')}" method="get">
<label for="q">제품 이름</label>
<input id="q" name="q" type="search" placeholder="예: {E(ex_q)}" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="search">
<button type="submit">제품 찾기</button></form>
<form class="paste" id="paste">
<label for="ans">AI 답을 통째로 붙여 넣기</label>
<textarea id="ans" rows="4" placeholder="ChatGPT·Gemini·Claude 에게 받은 영양제 추천 답을 그대로 붙여 넣으세요. 답 속 제품 이름마다 식약처 신고 제품이 몇 개인지, 답이 말한 함량이 그중 어느 제품의 것인지 한 번에 가려냅니다."></textarea>
<button type="submit">답 속 제품 가려내기</button>
<p class="muted">붙여 넣은 글은 이 브라우저 안에서만 읽고 어디로도 보내지 않습니다.</p>
</form>
<div id="pasteout" aria-live="polite"></div>
{try_chips(ctx, hero, ex)}
</section>
<section class="label watch" id="watch" hidden>
<h2>지켜보는 이름 <small>이 기기에만 저장</small></h2>
<div id="watchlist"></div>
<p class="muted">찾아본 결과에서 「이 이름 지켜보기」를 누르면 여기 남습니다. 올 때마다 식약처 신고 제품이 새로 붙었는지, 이번 주 AI 답이 그중 어느 제품을 말했는지를 지난번과 견줘 보입니다.</p>
</section>"""
    hero_html = ""
    if hero:
        pans = hm["pans"]
        names = [p["name"] for p in pans]
        said = [a for a in hero_ai if a["pan"]]
        rows = "".join(
            f'<tr><td>{E(a["model"])}</td><td>「{E(a["quote"])}」 <a href="{gr_question(a["q"])}">답</a>'
            + (f'<br><span class="note">{E(a["why"])}</span>' if a["why"].startswith("이름은") else "")
            + f'</td><td><b>{E(short_pan(a["pan"], names))}</b></td></tr>' for a in said)
        rows += "".join(
            f'<tr><td>{E(a["model"])}</td><td>「{E(a["quote"] or "")}」 <a href="{gr_question(a["q"])}">답</a>'
            f'<br><span class="note">{E(a["why"])}</span></td><td>다른 제품</td></tr>' for a in hero_ai if not a["pan"] and a.get("others"))
        split = hm.get("split") or []
        only = {k: [p for p in pans if k in p["func_keys"]] for k in split}
        point = " ".join(
            f'{E(k)} 문구는 {len(pans)}개 신고 제품 중 <b>{E(", ".join(short_pan(p["name"], names) for p in v))}</b>에만 있습니다.'
            for k, v in only.items() if v)
        hero_a = f'<a class="gr" href="{gr_entity(ex["hero_slug"])}">{E(hero)}</a>' if ex.get("hero_slug") else E(hero)
        if split_ai:
            lead = (f"「{hero_a}」. AI 답을 매주 모으는 GenRank 가 한 이름으로 센 이번 주({E(ctx.week)}) AI 답들이 실은 서로 다른 "
                    f"{len({a['pan'] for a in said})}개 신고 제품의 함량을 말했습니다."
                    + next((f" 그중 한 답은 다른 신고 제품명으로 불렀지만, 이 사이트가 함량·캡슐 수로 「{E(short_pan(a['pan'], names))}」 제품에 맞췄습니다."
                        for a in said if a["why"].startswith("이름은")), ""))
            table = f'<table class="said"><thead><tr><th>AI</th><th>답에서 한 말</th><th>맞는 제품</th></tr></thead><tbody>{rows}</tbody></table>'
            head = "AI 답 여럿, 제품 여럿"
        else:
            lead = f"「{hero_a}」. 이번 주({E(ctx.week)}) <a class=\"gr\" href=\"{genrank_fetch.SITE}/c/products-health-vitamins\">GenRank {E(ex['cat'])} 질문</a>의 AI 답이 부른 이 이름 아래 기능성 문구가 다른 제품이 따로 신고돼 있습니다."
            table = ""
            head = "같은 이름, 다른 제품"
        hero_html = f"""<section class="label">
<h2>{head}</h2>
<p>{lead}</p>
{table}
<p class="point">{point}</p>
{compare_table(pans, names, split)}
<details class="more"><summary>제품 카드 {len(pans)}장 펴기(기능성 문구 원문 · 뒷면 확인 카드)</summary>
{purpose_bar(pans, purposes)}
<div class="pans">{''.join(pan_card(ctx, p, [a for a in hero_ai if a['pan'] == p['name']], purposes) for p in pans)}</div>
</details>
<h3>담기 전에 할 일</h3>
{NEXT_STEPS}
<p><a href="{u(ctx, f'/n/{hero_id}/')}">이 이름 페이지</a>{f' · <a class="gr" href="{gr_entity(ex["hero_slug"])}">GenRank 에서 「{E(hero)}」 보기</a>' if ex.get("hero_slug") else ""}{gr_brand(ctx, hero)} · 이 예는 이번 주 데이터에서 자동으로 골랐습니다.</p>
</section>"""
    body = find + quiz_box(ctx, ex.get("many") or []) + finding_box(ctx, ex.get("fd"), ex) + found_box(ctx, ex.get("found")) + hero_html + f"""<section class="fact">
<p>AI 가 부른 제품 이름 {s4['prod']}개 중 <b>{s4['K']}개</b>는 같은 이름 아래 기능성 문구가 다른 제품이 따로 신고돼 있습니다(<a class="gr" href="{genrank_fetch.SITE}/c/products-health-vitamins">GenRank {E(ex['cat'])} 질문</a>, 최근 네 주 {E(w['from_week'])}~{E(w['to_week'])}).</p>
<p>이 사이트가 이번 주 <a class="gr" href="{genrank_fetch.SITE}/c/products-health-vitamins">GenRank {E(ex['cat'])} 질문</a>의 AI 답에서 읽어 낸 함량(mg·µg·IU·유산균 수)은 {ex['mg']}건이고, 그중 {ex['pan_mg']}건은 신고 제품명이나 함량·하루 캡슐 수로 어느 신고 제품인지 가려졌습니다. 못 가린 나머지 답은 이름 페이지에 까닭과 함께 그대로 보입니다{f"(함량 없이 신고 제품명만 댄 답 {ex['pan'] - ex['pan_mg']}건이 더 있습니다)" if ex['pan'] > ex['pan_mg'] else ""}.</p>
{split_list(ctx, ex)}
<p><a href="{u(ctx, '/about/')}">만든 방법</a> · <a href="{u(ctx, '/c/products-health-vitamins/')}">이번 주 질문 {ex['questions']}개</a>(<a class="gr" href="{genrank_fetch.SITE}/c/products-health-vitamins">GenRank</a>) · <a href="{u(ctx, '/w/')}">지난 주들의 예</a></p>
</section>"""
    write(ctx, "/", SITE_NAME, body)


def caps_text(intake):
    import amounts
    c = amounts.daily_caps(intake)
    return f"하루 {c}캡슐" if c else "—"


def compare_table(pans, names, split):
    """신고 제품끼리 한 줄씩: 하루 함량 · 캡슐 수 · 갈리는 기능성 유무 — 카드 세 장을 읽기 전에 차이가 보이게."""
    if len(pans) < 2:
        return ""
    hd = "".join(f"<th>{E(k)}</th>" for k in split)
    rows = "".join(
        f'<tr><th>{E(short_pan(p["name"], names))}</th><td data-label="하루 함량">{E(m.amt_text(*p["main_amt"])) if p.get("main_amt") else "—"}</td>'
        f'<td data-label="캡슐">{E(caps_text(p["intake"]))}</td>' + "".join(f'<td data-label="{E(k)} 문구">{"있음" if k in p["func_keys"] else "없음"}</td>' for k in split) + "</tr>"
        for p in pans)
    return f'<div class="cmpwrap"><table class="cmp"><thead><tr><th>제품</th><th>하루 함량</th><th>캡슐</th>{hd}</tr></thead><tbody>{rows}</tbody></table></div>'


def share_btn(ctx, path, text):
    """공유 단추 — 휴대폰은 시스템 공유 창(Web Share), 아니면 문장과 주소를 복사한다(app.js wireShare)."""
    url = (ctx.site_url or "") + u(ctx, path)
    return f'<button type="button" class="share" data-share-url="{E(url)}" data-share-text="{E(text)}">이 결과 공유</button>'


def quiz_box(ctx, many):
    """맞혀 보기: AI 가 부른 이름 하나에 식약처 신고 제품이 몇 개일지 먼저 짐작하게 하고, 답과 이번 주 순위를 연다."""
    if not many:
        return ""
    n, i, k, sl = many[0]
    opts = sorted({1, k, max(2, k // 2) if k > 3 else k + 2})
    btns = "".join(f'<button type="button" class="guess" data-n="{o}">{o}개</button>' for o in opts)
    rows = ""
    for n_, i_, k_, sl_ in many:
        gr = f' <a class="gr" href="{gr_entity(sl_)}">GenRank</a>' if sl_ else ""
        rows += f'<li><a href="{u(ctx, "/n/%s/" % i_)}">{E(n_)}</a> <b>신고 제품 {k_}개</b>{gr}{gr_brand(ctx, n_)}</li>'
    text = f"AI 가 추천한 「{n}」, 식약처에 따로 신고된 제품이 {k}개입니다. 장바구니에 담은 건 어느 것일까요?"
    npath = "/n/%s/" % i
    return f"""<section class="quiz" data-answer="{k}">
<h2>맞혀 보기: 이번 주 AI 답이 부른 이 이름, 식약처 신고 제품은 몇 개?</h2>
<p class="qname">「{E(n)}」</p>
<p class="meta">{f'<a class="gr" href="{gr_entity(sl)}">GenRank 에서 이 이름 보기</a>' if sl else ""}{gr_brand(ctx, n)}</p>
<p class="guesses">{btns}</p>
<div class="reveal" hidden>
<p class="ans">정답은 <b>{k}개</b>입니다. 이름은 하나인데 식약처에는 제품이 따로따로 신고돼 있고, 하루 함량이나 기능성 문구가 제품마다 다를 수 있습니다. AI 답이 함량을 말했다면 그것은 이 중 하나의 것입니다.</p>
<h3>이번 주 AI 답이 부른 이름, 신고 제품이 많은 순 <small>{E(ctx.week)} 주</small></h3>
<ol class="many">{rows}</ol>
<p class="next"><a href="{u(ctx, npath)}">「{E(n)}」 신고 제품 {k}개 보기</a>{share_btn(ctx, npath, text)}</p>
</div>
<noscript><style>.quiz .reveal{{display:block!important}}.quiz .guesses{{display:none}}</style></noscript>
</section>"""


def finding_box(ctx, fd, ex):
    """발견 — GenRank 의 AI 답 이름과 식약처 신고 목록을 이어서만 나오는 수(네 주 창). 근거 표와 내려받을 자료를 함께 둔다."""
    if not fd or not fd.get("prod"):
        return ""
    w, link = ctx.window, fd.get("link", {})
    def nm(n):
        i, sl = link.get(n, (None, None))
        a = f'<a href="{u(ctx, "/n/%s/" % i)}">{E(n)}</a>' if i else E(n)
        return a + (f' <a class="gr" href="{gr_entity(sl)}">GenRank</a>' if sl else "")
    def amt(v, unit):
        return f"{v:g} {unit}"
    rows = "".join(f"<tr><td>{nm(n)}</td><td>{k}개</td><td>{'갈림' if sp else '같음'}</td></tr>" for n, k, sp in fd["multi_names"])
    grow = "".join(f'<tr><th>{nm(g["name"])}</th><td data-label="성분">{E(g["ing"])}</td><td data-label="가장 적은 제품">{E(amt(g["lo"], g["unit"]))}<br><span class="muted">{E(g["lo_pan"])}</span></td>'
                   f'<td data-label="가장 많은 제품">{E(amt(g["hi"], g["unit"]))}<br><span class="muted">{E(g["hi_pan"])}</span></td></tr>' for g in fd["gaps"])
    gtab = (f'<h3>대표 성분의 표시량이 제품마다 다른 이름 {fd["gap_names"]}개</h3><div class="cmpwrap"><table class="fdg"><thead><tr><th>이름</th><th>성분</th><th>가장 적은 제품</th><th>가장 많은 제품</th></tr></thead><tbody>{grow}</tbody></table></div>') if grow else ""
    # 근거 자료 — 같은 수를 누구나 다시 셀 수 있게 내려받는 파일로
    d = os.path.join(ctx.out, "data")
    os.makedirs(d, exist_ok=True)
    pub = {k: v for k, v in fd.items() if k != "link"}
    pub["window"] = [w["from_week"], w["to_week"]]
    json.dump(pub, open(os.path.join(d, "findings.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(d, "findings.csv"), "w", encoding="utf-8-sig") as fh:
        fh.write("이름,신고 제품 수,기능성 문구\n")
        for n, k, sp in fd["multi_names"]:
            fh.write('"%s",%d,%s\n' % (n.replace('"', '""'), k, "갈림" if sp else "같음"))
    pct = round(100 * fd["multi"] / fd["prod"])
    return f"""<section class="label finding">
<h2>발견: AI 가 추천한 제품 이름 {fd["prod"]}개 중 {fd["multi"]}개({pct}%)는 같은 이름으로 식약처에 제품이 둘 이상 신고돼 있습니다</h2>
<p>최근 네 주({E(w['from_week'])}~{E(w['to_week'])}) GenRank 가 모은 <a class="gr" href="{genrank_fetch.SITE}/c/products-health-vitamins">{E(ex['cat'])} 질문</a>의 AI 답에서 나온 제품 이름을 식약처 건강기능식품 품목제조신고 목록과 하나씩 맞춰 셌습니다. GenRank 는 이름이 몇 번 불렸는지를, 식약처는 신고 제품을 따로따로 셀 뿐이라 두 자료를 잇기 전에는 이 수가 어디에도 없습니다.</p>
<ul class="fdl">
<li>그중 <b>{fd["func_split"]}개</b>는 제품마다 기능성 문구가 다릅니다(예: 기억력 문구가 한 제품에만 있음).</li>
<li><b>{fd["gap_names"]}개</b>는 같은 성분의 표시량이 제품마다 다릅니다.</li>
<li>이번 주({E(ctx.week)}) <a class="gr" href="{genrank_fetch.SITE}/c/products-health-vitamins">GenRank 질문</a>의 AI 답이 이 이름들의 함량을 말한 것은 {fd["said_mg"]}번이고, 그 함량으로 신고 제품 하나를 가려낼 수 있었던 것은 {fd["narrowed"]}번입니다. 나머지 답의 함량은 같은 이름의 어느 제품 것인지 답만으로는 정해지지 않습니다.</li>
</ul>
{gtab}
<details class="more"><summary>신고 제품이 둘 이상인 이름 {fd["multi"]}개 전부</summary>
<table class="fdt"><thead><tr><th>이름</th><th>신고 제품</th><th>기능성 문구</th></tr></thead><tbody>{rows}</tbody></table></details>
<p class="muted">근거 자료: <a href="{u(ctx, '/data/findings.csv')}">findings.csv</a> · <a href="{u(ctx, '/data/findings.json')}">findings.json</a>. 매일 정오 빌드가 새 신고와 새 주 AI 답으로 다시 셉니다.</p>
</section>"""


def found_box(ctx, f):
    """이 서비스가 데이터에서 찾은 어긋남(같은 이름을 AI 답 여럿이 각자 다른 신고 제품의 함량으로 말함)을 주와 무관하게 첫 화면에 둔다."""
    if not f:
        return ""
    def amt(a):
        return f'{a["mg"]:g} {a.get("unit") or "mg"}' + (f' · 하루 {a["caps"]}캡슐' if a.get("caps") else "")
    rows = "".join(
        f'<tr><td>{E(a["model"])}</td><td>{E(amt(a))}'
        + (f' <a class="gr" href="{gr_question(a["q"])}">GenRank 답</a>' if a.get("q") else "")
        + f'</td><td><b>{E(a["pan_short"])}</b></td></tr>' for a in f["said"])
    n = len({a["pan_short"] for a in f["said"]})
    fid, fslug, fhero, fweek, said = f.get("id"), f.get("slug"), f["hero"], f["week"], f["said"]
    nurl = u(ctx, "/n/%s/" % fid)
    name = f'<a href="{nurl}">{E(fhero)}</a>' if fid else E(fhero)
    gr = (f' <a class="gr" href="{gr_entity(fslug)}">GenRank 에서 이 이름 보기</a>' if fslug else "") + gr_brand(ctx, fhero)
    wurl = u(ctx, "/w/")
    point = E(f.get("point") or "")
    return f"""<section class="label found">
<h2>찾은 것: 한 이름, AI 답 {len(said)}개, 신고 제품 {n}개</h2>
<p>{E(fweek)} 주에 GenRank 가 「{name}」 한 이름으로 센 AI 답들은 실은 이 이름 아래 따로 신고된 서로 다른 {n}개 제품의 함량을 말했습니다. 어느 답을 믿고 샀느냐에 따라 받는 제품의 하루 함량과 기능성 문구가 달라집니다.{gr}</p>
<table class="said"><thead><tr><th>AI</th><th>답에서 말한 함량</th><th>맞는 신고 제품</th></tr></thead><tbody>{rows}</tbody></table>
<p class="point">{point}</p>
<p class="muted">AI 답의 함량을 신고 제품의 표시량·하루 캡슐 수와 맞춰 가렸습니다. 매주 이런 어긋남을 찾으면 <a href="{wurl}">지난 주들의 예</a>에 남깁니다.</p>
</section>"""


def try_chips(ctx, hero, ex):
    """첫 화면에서 설명 없이 바로 눌러 보는 이름: 이번 주 AI 답이 부른, 신고 제품이 갈리는 이름. 누르면 이름 찾기 결과가 바로 뜬다."""
    names = ([hero] if hero else []) + [n for n, *_ in ex.get("split_week", []) if n != hero]
    if not names:
        return ""
    slug = {n: sl for n, _i, _s, sl in ex.get("split_week", [])}
    if hero and ex.get("hero_slug"):
        slug[hero] = ex["hero_slug"]
    li = "".join(f'<span class="tryone"><a class="try" href="{u(ctx, "/search/")}?q={urllib.parse.quote(n)}">{E(n)}</a>'
                 + (f' <a class="gr" href="{gr_entity(slug[n])}">GenRank</a>' if slug.get(n) else "") + "</span>" for n in names[:6])
    return (f'<p class="tryhead">이번 주 AI 답이 부른 이름으로 바로 해 보기</p><p class="tries">{li}</p>'
            f'<p class="muted again">AI 답은 매주 새로 모읍니다. 같은 이름이 다음 주에 다른 제품의 함량으로 불릴 수 있어, 살 때마다 다시 볼 수 있게 지난 주들의 예를 <a href="{u(ctx, "/w/")}">모아 둡니다</a>. 찾은 결과에서 「이 이름 지켜보기」를 누르면 다음에 이 화면을 열 때 새로 신고된 제품과 그 주 AI 답이 말한 제품을 지난번과 견줘 보여 줍니다.</p>')


def split_list(ctx, ex):
    li = "".join(f'<li><a href="{u(ctx, f"/n/{i}/")}">{E(n)}</a> <span class="muted">({E(", ".join(sp))})</span>'
                 + (f' <a class="gr" href="{gr_entity(sl)}">GenRank</a>' if sl else "") + gr_brand(ctx, n) + "</li>"
                 for n, i, sp, sl in ex.get("split_week", []))
    return f'<h3>이번 주 답에 나온, 신고 제품마다 기능성이 갈리는 이름</h3><ul class="splits">{li}</ul>' if li else ""


def archive_page(ctx, weeks, links=None):
    """주마다 첫 화면 예를 남긴다 — 다음 주 빌드가 첫 화면을 바꿔도 지난 발견이 사라지지 않게."""
    secs = []
    for w in sorted(weeks, key=lambda x: x["week"], reverse=True):
        pid, slug = (links or {}).get(w["hero"], (None, None))
        # 줄마다 그 답이 나온 GenRank 질문(없으면 이 이름의 GenRank 페이지)으로 잇는다
        def src(a):
            if a.get("q"):
                return f' <a class="gr" href="{gr_question(a["q"])}">GenRank 질문</a>'
            return f' <a class="gr" href="{gr_entity(slug)}">GenRank</a>' if slug else ""
        rows = "".join(f'<tr><td>{E(a["model"])}{src(a)}</td><td>{E(m.amt_text(a["mg"], a.get("unit") or "mg")) if a.get("mg") else "—"}{E(" · 하루 %d캡슐" % a["caps"]) if a.get("caps") else ""}</td><td>{E(a["pan_short"])}</td></tr>'
                       for a in w["said"])
        hero = f'<a href="{u(ctx, f"/n/{pid}/")}">{E(w["hero"])}</a>' if pid else E(w["hero"])
        gr = f'<p class="meta"><a href="{gr_entity(slug)}">GenRank 에서 이 이름 보기</a></p>' if slug else ""
        secs.append(f'<section class="label"><h2>{E(w["week"])} 주 · 「{hero}」</h2>{gr}<p>{E(w["lead"])}</p>'
                    + (f'<table class="said"><thead><tr><th>AI</th><th>말한 함량·캡슐</th><th>맞는 제품</th></tr></thead><tbody>{rows}</tbody></table>' if rows else "")
                    + f'<p class="point">{E(w["point"])}</p></section>')
    body = "<h1>지난 주들의 예</h1><p>매주 자료를 새로 반영할 때마다 그 주 첫 화면의 예를 여기 남깁니다. GenRank 측정 주 기준입니다.</p>" + "".join(secs)
    write(ctx, "/w/", "지난 주들의 예", body)


def name_page(ctx, name, ent, eid, mt, ai, weeks_q, purposes, called=()):
    kind = mt["kind"]
    pans = mt.get("pans") or []
    split = mt.get("split") or []
    qlinks = " · ".join('<a href="%s">「%s」</a> (<a href="%s">GenRank</a>)' % (u(ctx, "/q/%s/" % q), E(t), gr_question(q)) for q, t in weeks_q) or "없음"
    head = "같은 이름의 신고 제품" if kind == "제품 이름" else "같은 라인의 신고 제품"
    note = KIND_NOTE[kind]
    if kind == "제품 이름" and split:
        note += f" 신고 제품마다 갈리는 기능성: {', '.join(split)}."
    share_p = ""
    if kind == "제품 이름" and len(pans) >= 2:
        share_p = '<p class="next">' + share_btn(ctx, "/n/%s/" % eid, f"AI 가 부른 「{name}」, 식약처에 따로 신고된 제품이 {len(pans)}개입니다. 장바구니에 담은 건 어느 것일까요?") + "</p>"
    body = f"""<p class="kind">{E(kind)}</p>
<h1>{E(name)}</h1>
<p>{E(note)}</p>
<p class="meta"><a href="{gr_entity(ent['slug'])}">GenRank 에서 이 이름 보기</a>{gr_brand(ctx, name)} · 이번 주 이 이름이 나온 질문: {qlinks}</p>
{share_p}
<section><h2>이 이름에 AI 가 붙인 함량 <small>{E(ctx.week)} 주</small></h2>{ai_list(ctx, ai, called=called, slug=ent.get('slug'))}</section>"""
    if pans:
        body += f"""<section><h2>{head} {len(pans)}개</h2>{purpose_bar(pans, purposes)}
<div class="pans">{''.join(pan_card(ctx, p, [a for a in ai if a['pan'] == p['name']], purposes) for p in pans)}</div></section>"""
    og = "/og.png"
    if pans:
        names = [p["name"] for p in pans]
        lines = [f'{short_pan(p["name"], names)} · {m.amt_text(*p["main_amt"]) if p.get("main_amt") else "?"} · {caps_text(p["intake"])}' for p in pans[:4]]
        lines.append(f"신고 {len(pans)}개" + (f" · 갈리는 기능성: {', '.join(split)}" if split else ""))
        if name_og(os.path.join(ctx.out, "og", "n", f"{eid}.png"), name, lines):
            og = f"/og/n/{eid}.png"
    write(ctx, f"/n/{eid}/", name, body, f"{name} — 식약처 신고 제품 {len(pans)}개와 AI 가 말한 함량", og)


def pan_page(ctx, p, from_name, from_id):
    no = p["reports"][0]
    if os.path.exists(os.path.join(ctx.out, "p", no, "index.html")):
        return
    data = json.dumps({"name": p["name"], "no": no, "keys": p["func_keys"], "amounts": p["amounts"],
                       "intake": p["intake"]}, ensure_ascii=False).replace("</", "<\\/")
    body = card_html(ctx, p, no) + f"""<p><a href="{u(ctx, f'/n/{from_id}/')}">← {E(from_name)}</a></p>
<script type="application/json" id="card-data">{data}</script>"""
    write(ctx, f"/p/{no}/", p["name"], body, f"{p['name']} 뒷면 확인 카드")


def ymd(s):
    s = (s or "").replace("-", "")[:8]
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s.isdigit() else "?"


def src_line(ctx, no):
    led = (ctx.ledger or {}).get(no)
    if led:
        return (f'<a href="{E(fsk_link.detail_url(led))}" rel="noopener">식품안전나라에서 이 신고의 원문 보기</a>'
                ' (식품안전나라 화면이 바뀌면 신고번호로 건강기능식품 검색에서 찾을 수 있습니다).')
    return "신고번호로 식품안전나라(foodsafetykorea.go.kr) 건강기능식품 검색에서 원문을 다시 볼 수 있습니다."


def card_html(ctx, p, no):
    amts = "".join(f"<tr><th>{E(c)}</th><td>{E(a)}</td></tr>" for c, a in p["amounts"]) or '<tr><td colspan="2">하루 함량 정보 없음</td></tr>'
    comp, amt = (p["amounts"][0] if p["amounts"] else ("주요 성분", "?"))
    ask = (f"이 상품의 건강기능식품 품목제조신고번호가 {no} 인가요? 포장 뒷면 제품명이 「{p['name']}」이고, "
           f"{comp} 표시량이 {amt} 인지 확인 부탁드립니다.")
    return f"""<article class="card" id="card">
<p class="kind">뒷면 확인 카드</p>
<h1>{E(p['name'])}</h1>
<p class="maker">제조업소 {E(', '.join(p['makers']))} (판매 브랜드와 다를 수 있습니다)</p>
<h2>뒷면에서 볼 문구</h2>
<p class="keys">{''.join(f'<span class="key">{E(k)}</span>' for k in p['func_keys']) or '분류된 기능성 없음'}</p>
<p class="func">{E(p['func_text'])}</p>
<h2>뒷면에서 볼 숫자</h2>
<table class="amt">{amts}<tr><th>섭취 방법</th><td>{E(p['intake'])}</td></tr></table>
<h2>판매자에게 물을 문장</h2>
<textarea id="ask" rows="6" readonly>{E(ask)}</textarea>
<p class="act"><button type="button" data-copy="ask">문장 복사</button> <button type="button" id="png">카드 그림 저장</button></p>
<p class="no">신고번호 <b>{E(no)}</b>{(' · 같은 제품명 신고 ' + E(', '.join(p['reports'][1:]))) if len(p['reports']) > 1 else ''}</p>
<p class="muted">{src_line(ctx, no)} 신고 {E(ymd(p['reported']))} · 최종 수정 {E(ymd(p['updated']))}</p>
<details><summary>섭취 시 주의사항</summary><p>{E(p['caution'] or '없음')}</p></details>
</article>"""


def pan_shell(ctx):
    body = """<div id="shell"><p class="muted">불러오는 중…</p></div>"""
    write(ctx, "/p/", "신고 제품 보기", body)


def question_page(ctx, q, matches, ids, models):
    qq = q["question"]
    blocks = []
    for r in q["responses"]:
        if r.get("status") != "ok":
            continue
        li = []
        for e in sorted(r.get("entities") or [], key=lambda e: e.get("rank") or 99):
            k = matches[e["name"]]["kind"]
            nm = E(e["name"]) if k == "제외" else '<a href="%s">%s</a>' % (u(ctx, "/n/%s/" % ids[e["name"]]), E(e["name"]))
            li.append(f'<li>{nm} <span class="tag">{E("회사·기관" if k == "제외" else k)}</span> <a class="gr" href="{gr_entity(e["slug"])}">GenRank</a></li>')
        blocks.append(f'<section class="model"><h3>{E(models.get(r["model_id"], r["model_id"]))}</h3><ol>{"".join(li)}</ol></section>')
    body = f"""<p class="kind">GenRank 질문 · {E(ctx.week)} 주</p>
<h1>「{E(qq['text'])}」</h1>
<p><a href="{gr_question(qq['slug'])}">GenRank 에서 이 질문 보기</a></p>
{''.join(blocks)}"""
    write(ctx, f"/q/{qq['slug']}/", qq["text"], body, f"「{qq['text']}」에 AI 들이 답한 영양제 이름과 식약처 신고 제품 ({ctx.week} 주)")


ORDER = ["제품 이름", "라인 이름", "같은 라인", "가릴 수 없음", "수입 후보", "의약품 후보", "못 찾음"]


def category_page(ctx, key, cat, questions, matches, ids, in_week):
    c = cat["category"]
    cname = c.get("name_ko") or key
    li = "".join('<li><a href="%s">「%s」</a> (<a href="%s">GenRank</a>)</li>' % (
        u(ctx, "/q/%s/" % s_), E(questions[s_]["question"]["text"]), gr_question(s_)) for s_ in cat["questions"] if s_ in questions)
    groups = {k: [] for k in ORDER}
    for n in in_week:
        k = matches[n]["kind"]
        if k in groups:
            groups[k].append(n)
    def is_split(n):
        mt = matches[n]
        return mt["kind"] == "제품 이름" and mt.get("split") and len(mt["pans"]) > 1
    summary = "".join(f"<tr><th>{E(k)}</th><td>{len(groups[k])}</td></tr>" for k in ORDER)
    secs = []
    for k in ORDER:
        if not groups[k]:
            continue
        names = sorted(groups[k], key=lambda n: (not is_split(n), n))
        items = "".join('<li><a href="%s">%s</a>%s</li>' % (
            u(ctx, "/n/%s/" % ids[n]), E(n), " <b>신고 제품마다 기능성 갈림</b>" if is_split(n) else "") for n in names)
        secs.append(f'<details{" open" if k == "제품 이름" else ""}><summary>{E(k)} {len(names)}개</summary><ul class="names">{items}</ul></details>')
    n_split = sum(1 for n in groups["제품 이름"] if is_split(n))
    body = f"""<p class="kind">GenRank 카테고리 · {E(ctx.week)} 주</p>
<h1>{E(cname)}</h1>
<p><a href="{genrank_fetch.SITE}/c/{key}">GenRank 에서 이 카테고리 보기</a></p>
<h2>질문 {len(cat['questions'])}개</h2><ul>{li}</ul>
<h2>이번 주 답에 나온 이름 <small>{E(ctx.week)} 주 · 회사·기관 이름 뺌</small></h2>
<p>제품 이름 {len(groups['제품 이름'])}개 중 <b>{n_split}개</b>는 신고 제품마다 기능성이 갈립니다.</p>
<table class="amt">{summary}</table>
{''.join(secs)}"""
    write(ctx, f"/c/{key}/", cname, body, f"{cname} — 이번 주 AI 답에 나온 영양제 이름과 식약처 신고 제품")


def about_page(ctx, s4, sw):
    def kinds(s):
        order = ["제품 이름", "라인 이름", "같은 라인", "가릴 수 없음", "의약품 후보", "수입 후보", "못 찾음", "제외"]
        return "".join(f"<tr><th>{E('제외(회사·기관 등)' if k == '제외' else k)}</th><td>{s['kinds'].get(k, 0)}</td></tr>" for k in order)
    w = ctx.window
    body = f"""<h1>만든 방법</h1>
<p>GenRank 가 매주 AI 에게 묻는 「비타민 및 영양제」 질문 7개의 답에서 AI 가 부른 이름을 모아, 식품의약품안전처에 신고된 건강기능식품 제품명과 맞춥니다.</p>
<h2>이름 맞추기</h2>
<ol>
<li>회사·인증기관·판매처·정부 이름은 「제외」로 뺍니다(직접 추린 제외 목록 + 낱말 규칙).</li>
<li>앞에 붙은 회사 이름과 꾸밈말을 떼고, 남은 낱말을 이어 신고 제품명의 앞부분과 맞춥니다. 가장 길게 맞는 길이를 씁니다. 신고 제품명 자체가 회사 이름으로 시작하면(「고려은단 멀티비타민 올인원」) 회사 이름째로 먼저 맞춥니다.</li>
<li>남은 낱말이 끝까지 맞고 그 이름 그대로(용량·맛 표기만 더 붙은 것 포함) 신고된 제품이 있으면 「제품 이름」입니다. 남은 낱말이 하나뿐이면 「라인 이름」입니다. 그런 신고 없이 「스텝1」 같은 다른 제품 표기만 있거나 앞부분만 맞으면 「같은 라인」입니다.</li>
<li>회사 이름을 떼었을 때 일반명만 남으면 「가릴 수 없음」입니다. 신고 제품명으로는 회사를 가릴 수 없습니다.</li>
<li>수입 브랜드가 든 이름이 끝까지 맞지 않으면 「수입 후보」로 둡니다. 이 목록은 국내 제조 신고라 수입 제품이 없습니다.</li>
<li>신고 목록에 없고 약국 일반의약품으로 알려진 이름이면 「의약품 후보」입니다. 알려진 이름 목록으로 짐작한 것이고, 의약품 허가 목록과는 아직 대조하지 않았습니다.</li>
<li>위 어디에도 들지 않으면 「못 찾음」입니다.</li>
</ol>
<p>신고 제품을 셀 때는 섭취 방법이 「원료로 사용」인 신고와 수출용을 빼고, 제품명이 같으면 제조업소가 달라도 한 신고 제품으로 묶습니다. 기능성은 문구 글자가 아니라 기능성 분류(기억력·혈행·건조한 눈 …)로 비교합니다.</p>
<h2>AI 가 붙인 함량</h2>
<table class="amt steps">
<tr><th>1. 문단 찾기</th><td>그 주 AI 답 원문에서 이름(회사 이름을 뗀 앞부분이나 끝의 일반명을 뗀 형태 포함)이 처음 나온 문단을 찾습니다.</td></tr>
<tr><th>2. 함량 연결</th><td>문장마다 함량 수치를 찾아(mg·µg·IU, 유산균은 억 CFU·억 마리) 같은 문장에서 그 수치 앞에 가장 가까이 나온 이름에 붙입니다(띄어쓰기는 가리지 않습니다). 이름이 없는 문장은 그 문단이 다루는 제품의 것으로 보되, 다른 제품이 주어인 문장(「○○ 제품은 …」)은 붙이지 않습니다. 회사 이름만 나와도 그 제품으로 보지만, 그 자리의 글이 이 이름의 신고 제품이 아닌 다른 신고 제품명(예: 「고려은단 식물성 오메가3」)과 똑같이 시작하면 그 제품 몫으로 둡니다.</td></tr>
<tr><th>3. 신고 제품에 붙이기</th><td>「제품 이름」일 때만 붙입니다(「같은 라인」의 신고 제품은 서로 다른 제품이라서). 이름 바로 뒤에 신고 제품명의 꼬리말(「이지」·「기억력+」)을 댔으면 그 신고 제품으로 봅니다. 꼬리말이 없으면 첫 함량이 단위까지 맞고 하루 캡슐 수(말했을 때)도 맞는 신고 제품이 하나일 때만 그 신고 제품에 붙입니다. 비타민 D 는 1 µg 을 40 IU 로 바꿔 봅니다. 유산균 수는 신고가 1g당 수라 하루 수와 견줄 수 없어 수치로는 붙이지 않습니다. 다른 신고 제품명으로 말한 수치가 그 제품과 안 맞고 이 이름의 신고 제품 하나와 맞으면 그 신고 제품에 붙이고, 이름이 어긋났다고 함께 적습니다.</td></tr>
</table>
<p>못 붙인 답은 까닭과 함께 그대로 보입니다: 「함량 말 없음」 · 「함량은 말했지만 신고 제품을 못 가림」 · 「유산균 수를 말했지만 신고는 1g당 수라 신고 제품을 못 가림」 · 「함량은 말했지만 같은 제품인지 몰라 신고 제품에 붙이지 않음」(같은 라인) · 「다른 신고 제품의 함량으로 봄」 · 「답에 이 이름 표기 그대로는 없음」.</p>
<h2>최근 네 주(네 주 창) 집계 ({E(w['from_week'])}~{E(w['to_week'])})</h2>
<table class="amt"><tr><th>모은 이름</th><td>{s4['all']}</td></tr>{kinds(s4)}
<tr><th>신고 제품마다 기능성이 갈리는 제품 이름(제품 이름 {s4['kinds'].get('제품 이름', 0)}개 중)</th><td>{s4['K']}</td></tr></table>
<p>이번 주({E(ctx.week)}) 답에 실제로 나온 이름은 {sw['all']}개, 그중 제품 이름 {sw['prod']}개, 신고 제품마다 기능성이 갈리는 것 {sw['K']}개입니다.</p>
<h2>한계</h2>
<ul>
<li>글자 대조라 다른 회사의 같은 낱말 제품에 맞을 수 있습니다. 카드의 제조업소도 함께 보세요.</li>
<li>「의약품 후보」는 아직 의약품 허가 목록과 대조하지 않은 추정입니다.</li>
<li>이 공공데이터는 국내 제조 신고라 수입 제품(해외 직구 포함)은 찾지 못합니다.</li>
</ul>
<h2>출처</h2>
<p>AI 답과 이름: <a href="{genrank_fetch.SITE}/c/products-health-vitamins">GenRank.com</a> API v2(측정 주 {E(ctx.week)}, 방법론 {E(ctx.method)}). 신고 정보: 식품안전나라 공공데이터 「건강기능식품 품목제조신고」(기준일 {E(ctx.c003_asof)}). 빌드 {E(ctx.built)}.</p>"""
    write(ctx, "/about/", "만든 방법", body)


def not_found(ctx):
    body = f"""<h1>이 주소의 페이지가 없습니다</h1>
<p>최근 네 주 동안 AI 가 부른 이름만 이름 페이지로 만듭니다. 오래된 이름은 사라졌을 수 있습니다.</p>
<p><a href="{u(ctx, '/search/')}">이름 찾기</a>에서 다시 찾아 보세요.</p>"""
    write(ctx, "/404/", "페이지 없음", body)
    os.replace(os.path.join(ctx.out, "404", "index.html"), os.path.join(ctx.out, "404.html"))
    os.rmdir(os.path.join(ctx.out, "404"))
    ctx.urls.remove("/404/")


def search_page(ctx):
    body = f"""<h1>이름 찾기</h1>
<form class="find" action="{u(ctx, '/search/')}" method="get">
<label for="q">제품 이름</label>
<input id="q" name="q" type="search" placeholder="쇼핑몰 상품명을 그대로 붙여 넣어도 됩니다" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="search">
<button type="submit">제품 찾기</button></form>
<div id="results" aria-live="polite"></div>
<form class="paste" id="paste">
<label for="ans">AI 답을 통째로 붙여 넣기</label>
<textarea id="ans" rows="4" placeholder="ChatGPT·Gemini·Claude 에게 받은 영양제 추천 답을 그대로 붙여 넣으세요. 답 속 제품 이름마다 식약처 신고 제품이 몇 개인지, 답이 말한 함량이 그중 어느 제품의 것인지 한 번에 가려냅니다."></textarea>
<button type="submit">답 속 제품 가려내기</button>
<p class="muted">붙여 넣은 글은 이 브라우저 안에서만 읽고 어디로도 보내지 않습니다.</p>
</form>
<div id="pasteout" aria-live="polite"></div>
<section class="label watch" id="watch" hidden>
<h2>지켜보는 이름 <small>이 기기에만 저장</small></h2>
<div id="watchlist"></div>
<p class="muted">찾아본 결과에서 「이 이름 지켜보기」를 누르면 여기 남습니다. 올 때마다 식약처 신고 제품이 새로 붙었는지, 이번 주 AI 답이 그중 어느 제품을 말했는지를 지난번과 견줘 보입니다.</p>
</section>
<noscript><p class="empty">이름 찾기는 브라우저 안에서 신고 제품명 자료를 받아 돕니다. 자바스크립트를 켜면 쓸 수 있습니다. 첫 화면의 예와 이름 페이지는 자바스크립트 없이도 보입니다.</p></noscript>"""
    write(ctx, "/search/", "이름 찾기", body)


def assets(ctx):
    d = os.path.join(ctx.out, "assets")
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(ASSETS):
        shutil.copy(os.path.join(ASSETS, f), os.path.join(d, f))
    og_image(os.path.join(ctx.out, "og.png"))
    app_icons(ctx)
    with open(os.path.join(ctx.out, "robots.txt"), "w") as f:
        f.write("User-agent: *\nAllow: /\n" + (f"Sitemap: {ctx.site_url}{ctx.base}/sitemap.xml\n" if ctx.site_url else ""))
    open(os.path.join(ctx.out, ".nojekyll"), "w").close()


def sitemap(ctx):
    if not ctx.site_url:
        return
    urls = "".join(f"<url><loc>{E(ctx.site_url + ctx.base + p)}</loc></url>" for p in ctx.urls)
    with open(os.path.join(ctx.out, "sitemap.xml"), "w") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')


FONTS = ["/System/Library/Fonts/AppleSDGothicNeo.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
         "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc"]


def name_og(fp, name, lines):
    """이름 페이지 미리보기 — 이름과 판별 주성분·갈리는 기능성 몇 줄."""
    from PIL import Image, ImageDraw, ImageFont
    font = next((f for f in FONTS if os.path.exists(f)), None)
    if not font:
        return False
    img = Image.new("RGB", (1200, 630), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, 1160, 590], outline="black", width=8)
    big = ImageFont.truetype(font, 52)
    mid = ImageFont.truetype(font, 36)
    small = ImageFont.truetype(font, 28)
    t = name if len(name) <= 22 else name[:21] + "…"
    d.text((80, 80), t, font=big, fill="black")
    d.rectangle([80, 170, 1120, 182], fill="black")
    y = 215
    for ln in lines[:5]:
        d.text((80, y), ln if len(ln) <= 30 else ln[:29] + "…", font=mid, fill="black")
        y += 62
    d.text((80, 540), SITE_NAME + " · 식약처 신고 제품 대조", font=small, fill="black")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    img.save(fp, optimize=True)
    return True


def app_icons(ctx):
    """휴대폰 홈 화면에 올릴 때 쓰는 아이콘과 웹 앱 정보 — 흑백 라벨의 첫 글자 「같」."""
    from PIL import Image, ImageDraw, ImageFont
    font = next((f for f in FONTS if os.path.exists(f)), None)
    for name, px in (("icon-192.png", 192), ("icon-512.png", 512), ("apple-touch-icon.png", 180)):
        img = Image.new("RGB", (px, px), "#111111")
        d = ImageDraw.Draw(img)
        d.rectangle([px * 0.08, px * 0.08, px * 0.92, px * 0.92], outline="white", width=max(2, px // 40))
        if font:
            f = ImageFont.truetype(font, int(px * 0.5))
            w = d.textlength("같", font=f)
            d.text(((px - w) / 2, px * 0.18), "같", font=f, fill="white")
        img.save(os.path.join(ctx.out, name), optimize=True)
    man = {"name": SITE_NAME, "short_name": "같은 이름", "lang": "ko", "start_url": u(ctx, "/"), "scope": u(ctx, "/"),
           "display": "standalone", "background_color": "#ffffff", "theme_color": "#111111",
           "icons": [{"src": u(ctx, "/icon-192.png"), "sizes": "192x192", "type": "image/png"},
                     {"src": u(ctx, "/icon-512.png"), "sizes": "512x512", "type": "image/png"}]}
    with open(os.path.join(ctx.out, "manifest.webmanifest"), "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False)


def og_image(fp):
    from PIL import Image, ImageDraw, ImageFont
    font = next((f for f in FONTS if os.path.exists(f)), None)
    if not font:
        raise SystemExit("한글 글꼴이 없다 — og.png 를 못 만든다(우분투는 fonts-noto-cjk)")
    img = Image.new("RGB", (1200, 630), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, 1160, 590], outline="black", width=8)
    big = ImageFont.truetype(font, 76)
    mid = ImageFont.truetype(font, 40)
    d.text((90, 90), SITE_NAME, font=big, fill="black")
    d.rectangle([90, 200, 1110, 216], fill="black")
    d.text((90, 260), "장바구니 그 이름,", font=mid, fill="black")
    d.text((90, 320), "내가 찾는 제품 맞나요?", font=mid, fill="black")
    d.rectangle([90, 420, 1110, 424], fill="black")
    d.text((90, 460), "AI 가 말한 함량 ↔ 식약처 신고 제품", font=mid, fill="black")
    img.save(fp, optimize=True)
