// 브라우저 쪽: 목적 칩 · 복사 · 카드 그림 저장 · 이름 찾기(C003 색인). 외부 라이브러리 없음.
(function () {
  "use strict";
  var BASE = document.body.getAttribute("data-base") || "";
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }

  // 목적 칩: 고른 열쇠말이 있는 신고 제품은 굵게, 없는 신고 제품은 흐리게
  function wirePurpose(root) {
    $$(".purpose", root).forEach(function (bar) {
      var box = bar.parentNode.querySelector(".pans");
      $$("button.chip", bar).forEach(function (b) {
        b.setAttribute("aria-pressed", "false");
        b.addEventListener("click", function () {
          var on = b.getAttribute("aria-pressed") !== "true";
          $$("button.chip", bar).forEach(function (x) { x.setAttribute("aria-pressed", "false"); });
          b.setAttribute("aria-pressed", on ? "true" : "false");
          var k = b.getAttribute("data-key");
          $$(".pan", box).forEach(function (p) {
            var has = (" " + p.getAttribute("data-keys") + " ").indexOf(" " + k + " ") >= 0;
            p.classList.toggle("match", on && has);
            p.classList.toggle("dim", on && !has);
            $$(".key", p).forEach(function (s) { s.classList.toggle("on", on && s.textContent === k); });
          });
        });
      });
    });
  }

  // 맞혀 보기 — 짐작을 누르면 맞았는지 알리고 답·순위를 연다
  function wireQuiz(root) {
    $$(".quiz", root).forEach(function (q) {
      var ans = q.getAttribute("data-answer");
      $$(".guess", q).forEach(function (b) {
        b.addEventListener("click", function () {
          $$(".guess", q).forEach(function (x) { x.disabled = true; if (x.getAttribute("data-n") === ans) x.classList.add("right"); });
          if (b.getAttribute("data-n") !== ans) b.classList.add("wrong");
          var r = q.querySelector(".reveal"); r.hidden = false;
          r.querySelector(".ans").insertAdjacentHTML("afterbegin", b.getAttribute("data-n") === ans ? "맞혔습니다. " : "아닙니다. ");
        });
      });
    });
  }
  // 공유 — 휴대폰은 시스템 공유 창, 없으면 문장과 주소를 복사
  function wireShare(root) {
    $$(".share", root).forEach(function (b) {
      b.addEventListener("click", function () {
        var url = b.getAttribute("data-share-url") || location.href, text = b.getAttribute("data-share-text");
        if (url.charAt(0) === "/") url = location.origin + url;
        if (navigator.share) { navigator.share({ title: document.title, text: text, url: url }).catch(function () {}); return; }
        var s = text + " " + url, done = function () { b.textContent = "문장과 주소를 복사했습니다"; };
        if (navigator.clipboard) navigator.clipboard.writeText(s).then(done, function () { prompt("복사해 쓰세요", s); });
        else prompt("복사해 쓰세요", s);
      });
    });
  }
  function wireCopy(root) {
    $$("[data-copy]", root).forEach(function (b) {
      b.addEventListener("click", function () {
        var t = document.getElementById(b.getAttribute("data-copy"));
        var done = function () { b.textContent = "복사했습니다"; };
        if (navigator.clipboard) { navigator.clipboard.writeText(t.value).then(done, function () { t.select(); document.execCommand("copy"); done(); }); }
        else { t.select(); document.execCommand("copy"); done(); }
      });
    });
  }

  // 카드 그림 저장 — 캔버스에 라벨을 직접 그린다
  function wrap(ctx, text, x, y, w, lh) {
    var line = "", lines = 0;
    for (var i = 0; i < text.length; i++) {
      var t = line + text[i];
      if (ctx.measureText(t).width > w && line) { ctx.fillText(line, x, y); y += lh; line = text[i]; lines++; }
      else line = t;
    }
    if (line) { ctx.fillText(line, x, y); y += lh; }
    return y;
  }
  function wirePng(root, data) {
    var b = $("#png", root);
    if (!b || !data) return;
    b.addEventListener("click", function () {
      var W = 720, c = document.createElement("canvas"), x = c.getContext("2d");
      c.width = W; c.height = 900;
      var F = '"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif';
      x.fillStyle = "#fff"; x.fillRect(0, 0, W, 900); x.fillStyle = "#111";
      x.lineWidth = 6; x.strokeRect(12, 12, W - 24, 876);
      x.font = "800 22px " + F; x.fillText("뒷면 확인 카드", 36, 56);
      x.font = "800 30px " + F; var y = wrap(x, data.name, 36, 100, W - 72, 38);
      x.fillRect(36, y - 10, W - 72, 10); y += 30;
      x.font = "800 22px " + F; x.fillText("볼 문구", 36, y); y += 34;
      x.font = "400 22px " + F; y = wrap(x, (data.keys || []).join(" · ") || "분류된 기능성 없음", 36, y, W - 72, 30) + 10;
      x.fillRect(36, y - 14, W - 72, 3);
      x.font = "800 22px " + F; x.fillText("볼 숫자", 36, y + 16); y += 50;
      x.font = "400 22px " + F;
      (data.amounts || []).slice(0, 5).forEach(function (a) { y = wrap(x, a[0] + " : " + a[1], 36, y, W - 72, 30); });
      y = wrap(x, "섭취: " + (data.intake || ""), 36, y + 6, W - 72, 30) + 10;
      x.fillRect(36, y - 14, W - 72, 3);
      x.font = "800 22px " + F; x.fillText("신고번호 " + data.no, 36, y + 16);
      x.font = "400 16px " + F; x.fillStyle = "#555";
      x.fillText("식품안전나라 건강기능식품 품목제조신고 · 같은 이름, 다른 제품", 36, 860);
      var out = document.createElement("canvas");
      out.width = W; out.height = 900; out.getContext("2d").drawImage(c, 0, 0);
      var a = document.createElement("a");
      a.download = "뒷면확인_" + data.no + ".png"; a.href = out.toDataURL("image/png"); a.click();
    });
  }

  // ---- 이름 찾기 ----
  var RULES = null, NAMES = null, SHARDS = {};
  function getJSON(p) { return fetch(BASE + p).then(function (r) { if (!r.ok) throw new Error(p + " " + r.status); return r.json(); }); }
  function load() {
    if (NAMES) return Promise.resolve();
    return Promise.all([getJSON("/data/rules.json"), getJSON("/data/names.json")]).then(function (a) { RULES = a[0]; NAMES = a[1]; RULES.gre = new RegExp(RULES.generic_re); RULES.gset = {}; RULES.generic.forEach(function (g) { RULES.gset[g] = 1; }); RULES.fset = {}; RULES.filler.forEach(function (g) { RULES.fset[g] = 1; }); });
  }
  function norm(s) {
    s = s.normalize("NFC").toLowerCase().replace(/rtg/g, "알티지").replace(/오메가-3/g, "오메가3").replace(/omega-3/g, "오메가3");
    return s.replace(/[\s\-·\/,()\[\]+&.'’]/g, "");
  }
  // 쇼핑몰 제목 꼬리(용량·수량·묶음·광고 괄호)를 뗀다
  var SHOP = /^(\d+(\.\d+)?(캡슐|정|포|개|박스|병|통|일분|개월분?|주분|ml|g|mg|caps?|ea)|[x×*]|[x×*]\d+(캡슐|정|포|개|박스|병|통)?|\d+\+\d+|\d+개입|본품|정품|최신|당일발송|무료배송)$/i;
  function stripShop(s) {
    s = s.normalize("NFC").replace(/(\d),(\d{3})/g, "$1$2").replace(/(\d|캡슐|정|포|개|병|통|ml|mg|g)\s*([x×*])\s*(\d)/gi, "$1 $2$3").replace(/\[[^\]]*\]/g, " ").replace(/\([^)]*\)/g, " ").replace(/【[^】]*】/g, " ");
    return s.split(/[\s,]+/).filter(function (t) { return t && !SHOP.test(t); }).join(" ");
  }
  function tokens(s) {
    var n = stripShop(s);
    for (var i = 0; i < RULES.prefix.length; i++) { var p = RULES.prefix[i]; if (n.indexOf(p) === 0) { n = n.slice(p.length); break; } }
    return n.replace(/-/g, " ").split(/\s+/).filter(function (t) { return t && !RULES.fset[norm(t)]; });
  }
  function generic(t) { var k = norm(t); return !!RULES.gset[k] || RULES.gre.test(k); }
  function head(h) {
    var K = NAMES.k, lo = 0, hi = K.length;
    while (lo < hi) { var mid = (lo + hi) >> 1; if (K[mid] < h) lo = mid + 1; else hi = mid; }
    var out = {};
    for (var j = lo; j < K.length && K[j].indexOf(h) === 0; j++) out[NAMES.g[j]] = 1;
    return Object.keys(out).map(Number);
  }
  // 신고 제품명이 회사 이름으로 시작하는 경우(「고려은단 멀티비타민 올인원」·「정관장 아이칼슘」): 회사 이름째로 먼저 맞춘다
  function tokensKeep(s) { return stripShop(s).replace(/-/g, " ").split(/\s+/).filter(function (t) { return t && !RULES.fset[norm(t)]; }); }
  function find(q) {
    var keep = tokensKeep(q), cut = norm(keep.join("")) !== norm(tokens(q).join(""));
    if (cut && keep.length >= 2) { var g = head(norm(keep.join(""))); if (g.length) return { gids: g, depth: keep.length, tk: keep }; }
    var r = find0(q);
    if (cut && !r.gids.length) for (var j = keep.length - 1; j >= 2; j--) { var h = head(norm(keep.slice(0, j).join(""))); if (h.length) return { gids: h, depth: j, tk: keep }; }
    return r;
  }
  function find0(q) {
    var tk = tokens(q);
    if (!tk.length) return { gids: [], depth: 0, tk: tk };
    var first = 0; while (first < tk.length && generic(tk[first])) first++;
    if (first === tk.length) return { gids: [], depth: 0, tk: tk, generic: true };
    for (var j = tk.length; j > first; j--) {
      var g = head(norm(tk.slice(0, j).join("")));
      if (g.length) return { gids: g, depth: j, tk: tk };
    }
    return { gids: [], depth: 0, tk: tk };
  }
  function shard(g) {
    var s = Math.floor(g / 256);
    if (!SHARDS[s]) SHARDS[s] = getJSON("/data/p/" + s + ".json");
    return SHARDS[s].then(function (d) { return d[g]; });
  }
  function keysHtml(keys) { return (keys || []).map(function (k) { return '<span class="key">' + esc(k) + "</span>"; }).join("") || '<span class="muted">분류된 기능성 없음</span>'; }
  function panHtml(p, g) {
    var a = (p.amounts && p.amounts[0]) ? esc(p.amounts[0][0]) + " <b>" + esc(p.amounts[0][1]) + "</b>" : '<span class="muted">하루 함량 정보 없음</span>';
    var link = NAMES.link[g] ? ' · <a href="' + BASE + "/n/" + NAMES.link[g] + '/">AI 가 부른 이름 페이지</a>' : "";
    return '<article class="pan" data-keys="' + esc((p.keys || []).join(" ")) + '"><h3>' + esc(p.name) + '</h3><p class="maker">제조업소 ' + esc(p.makers.join(", ")) +
      '</p><dl><dt>하루 함량</dt><dd>' + a + '</dd><dt>섭취 방법</dt><dd>' + esc(p.intake || "정보 없음") + '</dd><dt>기능성</dt><dd>' + keysHtml(p.keys) +
      '</dd></dl><details><summary>기능성 문구 원문</summary><p class="func">' + esc(p.func) + '</p></details><p class="no">신고번호 <a href="' + BASE + "/p/?n=" + encodeURIComponent(NAMES.n[g]) + '">' + esc(p.reports[0]) + "</a>" + link + "</p>" +
      '<p class="next"><a href="' + BASE + "/p/?n=" + encodeURIComponent(NAMES.n[g]) + '">판매자에게 물을 문장 복사</a> <a href="https://search.shopping.naver.com/search/all?query=' + encodeURIComponent(p.name) + '" rel="noopener">이 신고 제품명으로 쇼핑 검색</a></p></article>';
  }
  function purposeHtml(ps) {
    // 이름 페이지와 같은 기준: 신고 제품을 가르는 열쇠말만(모든 신고 제품에 같은 문구면 눌러도 달라지는 것이 없다)
    var has = function (p, k) { return (p.keys || []).indexOf(k) >= 0; };
    var have = RULES.purposes.filter(function (k) { return ps.some(function (p) { return has(p, k); }) && !ps.every(function (p) { return has(p, k); }); });
    if (ps.length < 2 || !have.length) return "";
    return '<div class="purpose"><span class="lab">무엇 때문에 사나요? <small>누르면 그 문구가 있는 제품만 또렷해집니다</small></span>' + have.map(function (k) { return '<button type="button" class="chip" data-key="' + esc(k) + '">' + esc(k) + "</button>"; }).join("") + "</div>";
  }
  // ── 화면 상태 넷: 받는 중 · 느린 응답 · 빈 결과 · 오류 ──────────────────────────
  // 이름 찾기와 뒷면 확인 카드가 같은 함수를 쓴다. 상태 문구는 #results(aria-live) 안에 바로 쓴다.
  var SLOW_MS = 6000;
  function showLoading(box) {
    box.innerHTML = '<p class="muted" role="status">신고 제품명 자료(약 700 KB)를 받는 중입니다. 처음 한 번만 받습니다.</p>';
    // 느린 응답: 6초가 지나도 자료가 안 오면 같은 자리에 알린다
    return setTimeout(function () { var m = box.querySelector(".muted"); if (m) m.textContent += " 연결이 느립니다. 조금 더 기다려 주세요."; }, SLOW_MS);
  }
  function showEmpty(box, r) {
    // 빈 결과: 왜 없을 수 있는지와 찾은 낱말을 함께 보인다
    box.innerHTML = '<div class="empty"><h2>신고 제품명에서 찾지 못했습니다</h2><p>' +
      (r.generic ? "회사 이름을 빼면 「멀티비타민」 같은 일반명만 남아 신고 제품을 가릴 수 없습니다. 제품 고유 이름을 넣어 주세요." :
        "약국에서 파는 일반의약품이거나, 해외 직구 제품이라 국내 건강기능식품 신고가 없을 수 있습니다. 포장의 「건강기능식품」 표시와 신고번호를 확인하세요.") +
      '</p><p class="muted">찾은 낱말: ' + esc(r.tk.join(" ")) + "</p></div>";
  }
  function showError(box, what, e) {
    // 오류: 자료를 못 받았을 때(네트워크·HTTP 오류) 원인과 다시 시도 안내
    box.innerHTML = '<p class="empty" role="alert">' + what + ' 자료를 받지 못했습니다(' + esc(e && e.message || "알 수 없는 오류") + "). 잠시 뒤 다시 시도하세요.</p>";
  }

  // ── 지켜보는 이름 — 다시 올 까닭 ──────────────────────────────────────────
  // 찾은 결과를 이 기기(localStorage)에만 남기고, 다음에 오면 지금 자료로 다시 찾아 지난번과 견준다:
  // 새로 신고된 제품 · 사라진 제품 · 이번 주 AI 답이 말한 제품. 서버로 보내는 것은 없다.
  var WKEY = "labelcheck.watch.v1";
  function wload() { try { return JSON.parse(localStorage.getItem(WKEY) || "[]"); } catch (e) { return []; } }
  function wsave(list) { try { localStorage.setItem(WKEY, JSON.stringify(list.slice(0, 10))); } catch (e) {} }
  function snap(q) {
    var r = find(q);
    var names = r.gids.map(function (g) { return NAMES.n[g]; });
    var said = r.gids.filter(function (g) { return (NAMES.said || {})[g]; }).map(function (g) { return NAMES.n[g]; });
    return { q: q, label: r.tk.slice(0, r.depth).join(" "), names: names, said: said, week: document.body.getAttribute("data-week") || "", at: new Date().toISOString().slice(0, 10) };
  }
  function watchBtn(box, q) {
    var on = wload().some(function (w) { return w.q === q; });
    var p = document.createElement("p"); p.className = "next";
    p.innerHTML = '<button type="button" class="share watchme">' + (on ? "지켜보는 중 · 그만 보기" : "이 이름 지켜보기") + "</button>";
    var b = p.firstChild;
    b.addEventListener("click", function () {
      var list = wload().filter(function (w) { return w.q !== q; });
      if (b.textContent.indexOf("그만") < 0) { list.unshift(snap(q)); b.textContent = "지켜보는 중 · 그만 보기"; }
      else { b.textContent = "이 이름 지켜보기"; }
      wsave(list); renderWatch();
    });
    var h = box.querySelector("h2"); if (h) h.parentNode.insertBefore(p, h.nextSibling);
  }
  function renderWatch() {
    var sec = $("#watch"), out = $("#watchlist"); if (!sec || !out) return;
    var list = wload();
    if (!list.length) { sec.hidden = true; return; }
    sec.hidden = false;
    out.innerHTML = '<p class="muted" role="status">지켜보는 이름 ' + list.length + "개를 지금 자료로 다시 찾는 중입니다.</p>";
    load().then(function () {
      var rows = list.map(function (w) {
        var now = snap(w.q), before = {}, after = {};
        w.names.forEach(function (n) { before[n] = 1; }); now.names.forEach(function (n) { after[n] = 1; });
        var added = now.names.filter(function (n) { return !before[n]; }), gone = w.names.filter(function (n) { return !after[n]; });
        var change = added.length || gone.length
          ? "<b>신고 제품 " + w.names.length + "개 → " + now.names.length + "개</b>" + (added.length ? " · 새로 신고: " + esc(added.slice(0, 3).join(", ")) + (added.length > 3 ? " 외" : "") : "") + (gone.length ? " · 빠짐: " + esc(gone.slice(0, 3).join(", ")) : "")
          : "신고 제품 " + now.names.length + "개 그대로";
        var ai = now.said.length ? "이번 주(" + esc(now.week) + ") AI 답이 말한 신고 제품: <b>" + esc(now.said.join(", ")) + "</b>" : "이번 주 AI 답은 이 이름 아래 신고 제품을 말하지 않았습니다";
        var aiNew = now.week !== w.week && now.said.join() !== w.said.join() ? " <b>(지난번과 다름)</b>" : "";
        return '<li><a href="' + BASE + "/search/?q=" + encodeURIComponent(w.q) + '">' + esc(w.label || w.q) + "</a> <span class=\"muted\">" + esc(w.at) + " 에 저장</span><br>" + change + "<br>" + ai + aiNew + "</li>";
      });
      out.innerHTML = '<ul class="watchl">' + rows.join("") + "</ul>";
    }).catch(function (e) { showError(out, "신고 제품명", e); });
  }

  function search(q, box) {
    var slow = showLoading(box);
    load().then(function () {
      clearTimeout(slow);
      var r = find(q);
      if (!r.gids.length) { showEmpty(box, r); return; }
      var full = r.depth === r.tk.length;
      var gids = r.gids.slice(0, 30);
      return Promise.all(gids.map(shard)).then(function (ps) {
        var order = gids.map(function (g, i) { return [g, ps[i]]; }).filter(function (x) { return x[1]; });
        order.sort(function (a, b) { return (a[1].mg || 0) - (b[1].mg || 0); });
        var plist = order.map(function (x) { return x[1]; });
        var allk = {}, split = [];
        plist.forEach(function (p) { (p.keys || []).forEach(function (k) { allk[k] = 1; }); });
        Object.keys(allk).forEach(function (k) { if (!plist.every(function (p) { return (p.keys || []).indexOf(k) >= 0; })) split.push(k); });
        var heard = order.filter(function (x) { return (NAMES.said || {})[x[0]]; });
        var band = heard.length ? '<div class="heard"><b>이번 주 AI 답이 이 중 ' + heard.length + '개 신고 제품을 말했습니다.</b><ul>' + heard.map(function (x) {
          return "<li>" + esc(x[1].name) + ": " + esc(NAMES.said[x[0]].join(", ")) + (NAMES.link[x[0]] ? ' <a href="' + BASE + "/n/" + NAMES.link[x[0]] + '/">답 보기</a>' : "") + "</li>";
        }).join("") + "</ul></div>" : "";
        box.innerHTML = '<p class="kind">' + (full ? "신고 제품명과 끝까지 맞음" : "앞부분만 맞음 · 같은 라인") + "</p><h2>" + esc(r.tk.slice(0, r.depth).join(" ")) + " · 신고 " + r.gids.length + "개" + (r.gids.length > 30 ? "(처음 30개만 표시)" : "") + "</h2>" +
          (full && plist.length > 1 && split.length ? "<p>신고 제품마다 갈리는 기능성: <b>" + esc(split.join(", ")) + "</b></p>" : "") +
          (full ? "" : '<p class="muted">붙여 넣은 이름 전체로는 신고 제품명이 없습니다. 아래는 앞부분이 같은 제품이라 같은 제품이라고 단정할 수 없습니다.</p>') +
          band + purposeHtml(plist) + '<div class="pans">' + order.map(function (x) { return panHtml(x[1], x[0]); }).join("") + "</div>" +
          '<h3>담기 전에 할 일</h3><ol class="steps3"><li><b>고르기</b> 사려는 까닭의 기능성 문구가 있는 신고 제품을 고릅니다.</li><li><b>묻기</b> 그 카드의 「판매자에게 물을 문장 복사」로 확인 문장을 판매자 문의 칸에 붙여 넣습니다.</li><li><b>대조하기</b> 상품 페이지 뒷면 사진의 신고번호·하루 함량이 카드와 같은지 봅니다.</li></ol>';
        wirePurpose(box); watchBtn(box, q);
      });
    }).catch(function (e) { clearTimeout(slow); showError(box, "신고 제품명", e); });
  }

  function shell() {
    var box = $("#shell"); if (!box) return;
    // 주소는 제품명(?n=)으로 — 목록 순번(?g=)은 새 신고가 들어오면 밀려 다른 제품을 가리킨다
    var sp = new URLSearchParams(location.search), nm = sp.get("n"), g = -1;
    if (!nm && sp.get("g") === null) { box.innerHTML = '<p class="empty">제품 이름이 없습니다.</p>'; return; }
    load().then(function () {
      g = nm ? NAMES.n.indexOf(nm.normalize("NFC")) : Number(sp.get("g"));
      return g >= 0 ? shard(g) : null;
    }).then(function (p) {
      if (!p) { box.innerHTML = '<p class="empty">신고 제품을 찾지 못했습니다.</p>'; return; }
      var amts = (p.amounts || []).map(function (a) { return "<tr><th>" + esc(a[0]) + "</th><td>" + esc(a[1]) + "</td></tr>"; }).join("") || '<tr><td colspan="2">하루 함량 정보 없음</td></tr>';
      var a0 = p.amounts && p.amounts[0] ? p.amounts[0] : ["주요 성분", "?"];
      var ask = "이 상품의 건강기능식품 품목제조신고번호가 " + p.reports[0] + " 인가요? 포장 뒷면 제품명이 「" + p.name + "」이고, " + a0[0] + " 표시량이 " + a0[1] + " 인지 확인 부탁드립니다.";
      box.innerHTML = '<article class="card"><p class="kind">뒷면 확인 카드</p><h1>' + esc(p.name) + '</h1><p class="maker">제조업소 ' + esc(p.makers.join(", ")) + ' (판매 브랜드와 다를 수 있습니다)' +
        '</p><h2>뒷면에서 볼 문구</h2><p class="keys">' + keysHtml(p.keys) + '</p><p class="func">' + esc(p.func) + '</p><h2>뒷면에서 볼 숫자</h2><table class="amt">' + amts +
        "<tr><th>섭취 방법</th><td>" + esc(p.intake) + '</td></tr></table><h2>판매자에게 물을 문장</h2><textarea id="ask" rows="6" readonly>' + esc(ask) +
        '</textarea><p class="act"><button type="button" data-copy="ask">문장 복사</button> <button type="button" id="png">카드 그림 저장</button></p><p class="no">신고번호 <b>' + esc(p.reports[0]) +
        '</b></p><p class="muted">신고번호로 식품안전나라(foodsafetykorea.go.kr) 건강기능식품 검색에서 원문을 다시 볼 수 있습니다.</p><details><summary>섭취 시 주의사항</summary><p>' + esc(p.caution || "없음") + "</p></details></article>";
      document.title = p.name + " · 같은 이름, 다른 제품";
      wireCopy(box); wirePng(box, { name: p.name, no: p.reports[0], keys: p.keys, amounts: p.amounts, intake: p.intake });
    }).catch(function (e) { showError(box, "신고 제품", e); });
  }

  // 자료가 낡았으면 알린다(주 1회 빌드가 실패해 지난 빌드가 남은 경우)
  function staleBanner() {
    var w = document.body.getAttribute("data-week"); if (!w) return;
    var days = Math.floor((Date.now() - new Date(w + "T00:00:00+09:00").getTime()) / 86400000);
    if (days < 14) return;
    var p = document.createElement("p"); p.className = "stale";
    p.textContent = "이 화면의 AI 답은 " + Math.floor(days / 7) + "주 전(" + w + " 주) 측정입니다. 최신 주 자료를 아직 받지 못했습니다.";
    var m = document.querySelector("main"); m.insertBefore(p, m.firstChild);
  }

  document.addEventListener("DOMContentLoaded", function () {
    staleBanner();
    wirePurpose(document); wireCopy(document); wireQuiz(document); wireShare(document);
    var cd = $("#card-data"); if (cd) wirePng(document, JSON.parse(cd.textContent));
    var res = $("#results");
    if (res) {
      var q = new URLSearchParams(location.search).get("q") || "";
      if (q) { $("#q").value = q; search(q, res); }
    }
    shell();
    renderWatch();
  });
})();
