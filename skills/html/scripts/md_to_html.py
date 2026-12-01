#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 각주 원고(report.fn.md) → 단일 HTML(report.html) 조판기.

html 스킬이 호출한다. 본문·표·탭·출처 패널·스타일·동작은 이 스크립트가 기계적으로 만들고,
모델은 요약 카드 문구와 탭으로 나눌 절만 작은 JSON으로 넘긴다. 내용을 더하거나 고치지 않는다.
외부 CDN·글꼴·이미지를 불러오지 않는 한 파일을 만든다.

사용법
    python md_to_html.py <report.fn.md> -o <report.html> [--sources <sources 폴더>]
        [--citations <citations.md>] [--cards <report.cards.json>]
        [--org "상단 소속 줄"] [--verdict "Pass"] [--draft ["띠 문구"]] [--force]

    입력은 cite_footnotes.py(--mode footnote)가 만든 각주 원고다. 출처 대장이 없는 예전 보고서는
    report.md를 그대로 넘긴다(근거 코드를 위첨자로 보여 준다).

    출처 대장(--citations, 없으면 <sources 폴더>/citations.md)이 있으면 본문의 각주 번호 대신
    대장의 "짧은 이름"을 칩으로 보여 준다. 대장을 찾지 못하면 각주 번호를 위첨자로 보여 준다.

화면 (v0.8.0, 읽기 중심)
    4열 이상 표는 행마다 카드로, 2~3열 표는 칸 안 줄바꿈으로 보여 가로 스크롤이 없다(700px 이하는 모든 표가 카드).
    `(작성자 제안)` 같은 주석과 `확인 불가` 같은 말은 꼬리표로, `- [ ]`는 체크 상자로, 영문 인용 상자에는 복사 단추를 붙인다.
    상단 소속 줄·판정·초안 띠 문구는 옵션으로만 받는다(기관 이름을 스크립트에 적어 두지 않는다).

카드 파일 (모델이 쓴다, 없어도 된다)
    {"cards": [{"label": "문제 정의", "text": "…", "section": "①"}],
     "tabs": ["사례별 요약"]}
    section: 카드가 가리킬 절 제목의 일부. tabs: 하위 절을 탭으로 나눌 절 제목의 일부.
    제목에 "사례별"이나 "개정 후 전문"이 든 절은 적지 않아도 탭으로 나눈다.

종료 코드: 0 성공 / 1 규격 위반(내용이 없는 각주 번호, 카드 파일 형식 오류) / 2 입출력 오류
"""
import sys

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

import argparse
import html
import json
import re
from pathlib import Path

CODE = r"(?:S-\d+|ISS-\d+|ARC-\d+|profile|constraints|glossary)"
CODE_BRACKET_RE = re.compile(r"\[(?:INDEX:\s*)?(" + CODE + r"(?:\s*[,·]\s*" + CODE + r")*)\]")
CODE_RE = re.compile(CODE)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
FN_DEF_RE = re.compile(r"^\[\^([^\]\s]+)\]:\s*(.*)$")
FN_REF_RE = re.compile(r"\[\^([^\]\s]+)\]")
CHOICE_RE = re.compile(r"\[선택\s*(\d+)\]")
PATH_RE = re.compile(r"\s*\((?:context|archive|governance)/[^)]*\)")
AUTO_TABS = ("사례별", "개정 후 전문")
BACK_REF_RE = re.compile(r"^앞의 각주 (\d+) 참조")
INTERNAL_LABEL = "내부 자료"
TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
NOTE_TAG_RE = re.compile(r"\(작성자\s*(?:제안|판단|추가)(?:\s*[·,/]\s*(?:제안|판단|추가))*\)")
WARN_TAG_RE = re.compile(r"확인 불가|미대조|미산정|수용성 미확인")
TASK_RE = re.compile(r"^\[( |x|X)\]\s+(.*)$", re.S)
SUBHEAD_RE = re.compile(r"^\*\*[^*]+\*\*[:：]?$")
WIDE_COLUMNS = 4
DRAFT_LABEL = "검토 미통과 초안"
BADGES = {
    "가능": "ok", "조건부": "warn", "어려움": "bad",
    "학부": "ug", "대학원": "grad", "공통": "both",
}
SECTION_MARKS = (("①", r"현황|문제"), ("②", r"사례"), ("③", r"제약|환경|여건"), ("④", r"실행 ?방안|추진 ?방안|제언"))

CARD_CSS = """
S{display:block;border:0}
S thead{display:none}
S tbody{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,17rem),1fr));gap:.9rem}
S tr{display:block;border:1px solid var(--line);border-radius:.7rem;background:var(--soft);overflow:hidden}
S td{display:block;border:0;padding:.3rem .9rem}
S td:first-child{background:var(--head);color:var(--head-ink);font-weight:700;padding:.5rem .9rem;margin-bottom:.35rem}
S td:first-child strong{color:inherit;background:none}
S td:not(:first-child)::before{content:attr(data-label);display:block;font-size:.78rem;font-weight:700;color:var(--sub);line-height:1.5}
S td:last-child{padding-bottom:.75rem}
S td:empty{display:none}
"""

CSS = """
:root{--ink:#111827;--body:#374151;--sub:#6b7280;--line:#e1e5eb;--bg:#fff;--soft:#f5f6f8;--accent:#1d4f91;--accent-soft:#e8eff8;--head:#1f2937;--head-ink:#fff;--mark:#fff1a8;--warn:#b45309;--warn-bg:#fff4e5;--danger:#9b1c1c;--danger-bg:#fff5f5}
@media screen and (prefers-color-scheme:dark){:root{--ink:#f3f4f6;--body:#d1d5db;--sub:#9ca3af;--line:#374151;--bg:#14171c;--soft:#1d2129;--accent:#8ab4f8;--accent-soft:#1f2c40;--head:#2b3340;--head-ink:#f9fafb;--mark:#5c4b00;--warn:#fbbf24;--warn-bg:#3a2a08;--danger:#fca5a5;--danger-bg:#3b1414}}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font-family:"Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;color:var(--body);background:var(--bg);font-size:17px;line-height:1.85;word-break:keep-all;overflow-wrap:break-word}
a{color:var(--accent)}
[id]{scroll-margin-top:1rem}
.banner{background:var(--danger);color:var(--bg);text-align:center;padding:.5rem;font-weight:700}
header.top{border-bottom:1px solid var(--line);background:var(--soft)}
header.top .inner{max-width:76rem;margin:0 auto;padding:2.4rem 1.5rem 1.8rem}
header.top .org{margin:0 0 .4rem;font-size:.85rem;font-weight:700;color:var(--accent);letter-spacing:.04em}
header.top h1{margin:0 0 .8rem;font-size:2.2rem;line-height:1.3;font-weight:800;color:var(--ink)}
header.top ul{margin:.8rem 0 0;padding:0;list-style:none;font-size:.88rem;color:var(--sub);line-height:1.7}
.verdict{display:inline-block;border:1px solid var(--accent);color:var(--accent);border-radius:999px;padding:0 .8rem;font-size:.82rem;font-weight:700}
.layout{display:grid;grid-template-columns:15rem minmax(0,1fr);gap:2.5rem;max-width:76rem;margin:0 auto;padding:1.5rem 1.5rem 5rem}
nav.toc{position:sticky;top:1rem;align-self:start;max-height:calc(100vh - 2rem);overflow-y:auto;font-size:.9rem;line-height:1.5}
nav.toc summary{font-weight:700;color:var(--ink);cursor:pointer;padding:.3rem .6rem}
nav.toc ol{margin:.3rem 0 0;padding:0;list-style:none}
nav.toc a{display:block;padding:.35rem .6rem;border-left:3px solid var(--line);color:var(--sub);text-decoration:none}
nav.toc a:hover{color:var(--ink)}
nav.toc a.on{color:var(--accent);border-left-color:var(--accent);background:var(--accent-soft);font-weight:700}
main{min-width:0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(13rem,1fr));gap:.8rem;margin:.5rem 0 1rem}
.cards a{display:block;background:var(--soft);border:1px solid var(--line);border-top:3px solid var(--accent);border-radius:.6rem;padding:.8rem 1rem;text-decoration:none;color:var(--ink);font-size:.95rem;line-height:1.6}
.cards b{display:block;font-size:.8rem;color:var(--sub);margin-bottom:.2rem}
h2{font-size:30px;font-weight:800;color:var(--ink);line-height:1.35;margin:3.4rem 0 1.2rem;padding-top:1.1rem;border-top:3px solid var(--ink)}
h3{font-size:22px;font-weight:700;color:var(--ink);line-height:1.4;margin:2.6rem 0 .9rem;padding-left:.8rem;border-left:5px solid var(--accent)}
h4{font-size:18px;font-weight:700;color:var(--accent);line-height:1.5;margin:2rem 0 .5rem;display:flex;align-items:center;gap:.8rem}
h4::after{content:"";flex:1 1 1.5rem;height:1px;background:var(--line)}
h5,h6,p.subhead{font-size:17px;font-weight:700;color:var(--sub);margin:1.5rem 0 .3rem}
p.subhead strong{color:inherit;background:none}
p{margin:.7rem 0}ul,ol{margin:.6rem 0;padding-left:1.5rem}li{margin:.25rem 0}
strong{color:var(--ink);background:linear-gradient(transparent 62%,var(--mark) 62%)}
hr{border:0;border-top:1px solid var(--line);margin:2rem 0}
blockquote{margin:1rem 0;padding:.8rem 1.1rem;border-left:4px solid var(--accent);background:var(--soft);border-radius:0 .5rem .5rem 0;color:var(--ink)}
pre{background:var(--soft);padding:.9rem;white-space:pre-wrap;border-radius:.5rem;font-size:.88rem;line-height:1.6}
code{background:var(--soft);padding:0 .25rem;border-radius:.2rem;font-size:.92em}
.copy{float:right;margin:0 0 .4rem .8rem;font:inherit;font-size:.75rem;font-weight:700;line-height:1.6;color:var(--accent);background:var(--bg);border:1px solid var(--line);border-radius:.4rem;padding:.1rem .6rem;cursor:pointer}
table{border-collapse:collapse;width:100%;font-size:.94rem;line-height:1.65;margin:1rem 0}
th,td{border:1px solid var(--line);padding:.55rem .7rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}
thead th{background:var(--head);color:var(--head-ink);border-color:var(--head);font-weight:700}
thead th strong{color:inherit;background:none}
tbody td:first-child{font-weight:600;color:var(--ink)}
.tsrc{font-size:.84rem;color:var(--sub);margin-top:-.4rem}
sup.fn{font-size:.72em;line-height:0}sup.fn a{text-decoration:none;font-weight:700;padding:0 .1rem}
.chip{display:inline-block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:middle;font-size:12px;font-weight:600;line-height:1.55;padding:0 .5rem;margin:0 .12rem;border-radius:999px;border:1px solid transparent;background:var(--accent-soft);color:var(--accent);text-decoration:none}
.chip:hover,.chip:focus{border-color:var(--accent)}
.tag{display:inline-block;font-size:12.5px;font-weight:700;line-height:1.5;padding:0 .4rem;border-radius:.3rem;border:1px solid var(--line);vertical-align:.08em}
.tag.note{background:var(--soft);color:var(--sub)}
.tag.warn{background:var(--warn-bg);color:var(--warn);border-color:currentColor}
.badge{display:inline-block;border-radius:999px;padding:0 .6rem;font-size:.82rem;font-weight:700;border:1px solid}
.b-ok{color:#14532d;background:#dcfce7}.b-warn{color:#713f12;background:#fef3c7}.b-bad{color:#7f1d1d;background:#fee2e2}
.b-ug{color:#3b0764;background:#f3e8ff}.b-grad{color:#0c4a6e;background:#e0f2fe}.b-both{color:#1f2937;background:#e5e7eb}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:1.2rem}
.grid2>section{min-width:0;border:1px solid var(--line);border-radius:.7rem;padding:0 1.1rem 1rem}
.grid2>section>h3{margin-top:1.2rem}
.tablist{display:flex;flex-wrap:wrap;gap:.3rem;border-bottom:2px solid var(--line);margin:1rem 0 0}
.tablist button{font:inherit;font-size:.92rem;color:var(--body);border:1px solid var(--line);border-bottom:0;background:var(--soft);padding:.3rem .9rem;border-radius:.5rem .5rem 0 0;cursor:pointer}
.tablist button[aria-selected=true]{background:var(--head);color:var(--head-ink);border-color:var(--head);font-weight:700}
.js .tabs>section[hidden]{display:none}
.amend strong{background:var(--mark)}
.draftnote{border:2px solid var(--danger);background:var(--danger-bg);color:var(--ink);border-radius:.5rem;padding:.6rem 1rem;font-weight:700}
.sel{font-weight:700}
li.task{list-style:none;margin-left:-1.5rem}
li.task label{display:flex;gap:.6rem;align-items:flex-start;cursor:pointer}
li.task input{width:1.15rem;height:1.15rem;margin:.42rem 0 0;flex:none;accent-color:var(--accent)}
li.task input:checked+span{color:var(--sub);text-decoration:line-through}
details.src{border:1px solid var(--line);border-radius:.5rem;padding:.5rem .9rem;margin:.4rem 0;font-size:.94rem}
details.src summary{cursor:pointer;color:var(--ink)}details.src small,.codes{color:var(--sub);font-size:.8rem}
.internal{font-size:.8rem;color:var(--sub);border:1px solid var(--line);border-radius:.3rem;padding:0 .3rem;margin-right:.3rem}
:target{outline:3px solid #f59e0b;outline-offset:3px}
.totop{position:fixed;right:1.2rem;bottom:1.2rem;z-index:5;background:var(--head);color:var(--head-ink);text-decoration:none;font-size:.85rem;font-weight:700;border-radius:999px;padding:.4rem .9rem;box-shadow:0 2px 8px rgba(0,0,0,.25);transition:opacity .2s}
.js .totop{opacity:0;pointer-events:none}.js .totop.on{opacity:1;pointer-events:auto}
@media screen{__WIDE__}
@media screen and (max-width:900px){.layout{grid-template-columns:minmax(0,1fr);gap:.5rem;padding:1rem 1rem 4rem}nav.toc{position:static;max-height:none;border:1px solid var(--line);border-radius:.6rem;padding:.4rem}.grid2{grid-template-columns:minmax(0,1fr)}}
@media screen and (max-width:700px){h2{font-size:25px;margin-top:2.6rem}h3{font-size:20px}header.top h1{font-size:1.7rem}header.top .inner{padding:1.6rem 1rem 1.2rem}__ALL__}
@media print{nav.toc,.tablist,.copy,.totop{display:none!important}.layout{display:block;padding:0}.tabs>section[hidden]{display:block!important}
body{font-size:11pt;line-height:1.6}header.top{background:none}h2{font-size:17pt;break-after:avoid}h3{font-size:13pt;break-after:avoid}h4{font-size:11.5pt;break-after:avoid}
tr,blockquote,details{break-inside:avoid}thead th{background:#ddd;color:#000;border-color:#999}th,td{border-color:#999}.chip{border-color:#999;background:none;color:#000}a{color:#000}}
""".replace("__WIDE__", CARD_CSS.replace("S", "table.wide").replace("\n", "")).replace(
    "__ALL__", CARD_CSS.replace("S", "table").replace("\n", ""))

JS = """
document.documentElement.classList.add('js');
document.querySelectorAll('.tabs').forEach(function(box,g){
  var panels=[].filter.call(box.children,function(c){return c.tagName==='SECTION'});
  var list=document.createElement('div');list.className='tablist';list.setAttribute('role','tablist');
  function pick(i){panels.forEach(function(p,k){p.hidden=k!==i;list.children[k].setAttribute('aria-selected',k===i?'true':'false');list.children[k].tabIndex=k===i?0:-1})}
  panels.forEach(function(p,i){var b=document.createElement('button');b.type='button';b.setAttribute('role','tab');
    b.textContent=p.getAttribute('data-title');b.id='tab-'+g+'-'+i;p.setAttribute('role','tabpanel');p.setAttribute('aria-labelledby',b.id);
    b.addEventListener('click',function(){pick(i)});
    b.addEventListener('keydown',function(e){if(e.key==='ArrowRight'||e.key==='ArrowLeft'){var n=(i+(e.key==='ArrowRight'?1:panels.length-1))%panels.length;pick(n);list.children[n].focus()}});
    list.appendChild(b)});
  box.insertBefore(list,box.firstChild);pick(0)});
function openTarget(id){var el=document.getElementById(id);if(!el)return null;
  for(var p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;
    if(p.hidden&&p.parentElement&&p.parentElement.classList.contains('tabs')){var b=document.getElementById(p.getAttribute('aria-labelledby'));if(b)b.click()}}
  return el}
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href^="#"]');if(!a)return;
  (a.getAttribute('data-codes')||'').split(' ').forEach(function(c){if(c)openTarget('src-'+c)});
  openTarget(a.getAttribute('href').slice(1))});
window.addEventListener('beforeprint',function(){document.querySelectorAll('details').forEach(function(d){d.open=true})});
if(window.matchMedia('(max-width:900px)').matches){var t=document.querySelector('nav.toc details');if(t)t.open=false}
function copyText(text,done){
  function old(){var ta=document.createElement('textarea');ta.value=text;ta.style.position='fixed';ta.style.opacity='0';document.body.appendChild(ta);ta.select();
    try{document.execCommand('copy');done()}catch(e){}document.body.removeChild(ta)}
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(text).then(done,old)}else{old()}}
document.querySelectorAll('.copyable').forEach(function(box){
  var b=document.createElement('button');b.type='button';b.className='copy';b.textContent='복사';
  b.addEventListener('click',function(){var c=box.cloneNode(true);
    c.querySelectorAll('.copy,.chip,sup.fn').forEach(function(x){x.remove()});
    c.querySelectorAll('br').forEach(function(x){x.replaceWith('\\n')});
    copyText(c.textContent.replace(/[ \\t]+\\n/g,'\\n').trim(),function(){b.textContent='복사됨';setTimeout(function(){b.textContent='복사'},1500)})});
  box.insertBefore(b,box.firstChild)});
(function(){var key='kdis-check:'+location.pathname+':',store=null;
  try{store=window.localStorage;store.getItem(key)}catch(e){store=null}
  document.querySelectorAll('li.task input').forEach(function(box,i){
    if(store){var v=store.getItem(key+i);if(v!==null)box.checked=v==='1'}
    box.addEventListener('change',function(){if(store){try{store.setItem(key+i,box.checked?'1':'0')}catch(e){}}})})})();
(function(){var links=[].slice.call(document.querySelectorAll('nav.toc a')),top=document.querySelector('.totop'),busy=false;
  var secs=links.map(function(a){return document.getElementById(a.getAttribute('href').slice(1))});
  function mark(){busy=false;var cur=-1;
    secs.forEach(function(s,i){if(s&&s.getBoundingClientRect().top<=140)cur=i});
    links.forEach(function(a,i){a.classList.toggle('on',i===cur)});
    if(top)top.classList.toggle('on',window.pageYOffset>600)}
  window.addEventListener('scroll',function(){if(!busy){busy=true;(window.requestAnimationFrame||setTimeout)(mark)}},{passive:true});
  mark()})();
"""


class SpecError(Exception):
    """규격 위반 (종료 코드 1)."""


def esc(text):
    return html.escape(text, quote=True)


def plain_title(text):
    """제목에서 각주 표시·근거 코드·강조 기호를 뺀 글 (목차·탭 이름용)."""
    text = FN_REF_RE.sub("", CODE_BRACKET_RE.sub("", text))
    return re.sub(r"\s+", " ", re.sub(r"[*`]", "", text)).strip()


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in CELL_SPLIT_RE.split(s)]


class Renderer:
    def __init__(self, notes, tab_keys, has_ledger, ledger=None):
        self.notes = notes              # 각주 번호 → 문구
        self.ledger = ledger or {}      # 코드 → (짧은 이름, 각주 문구). 있으면 번호 대신 이름 칩
        self.wide_tables = 0
        self.tab_keys = tuple(tab_keys) + AUTO_TABS
        self.has_ledger = has_ledger
        self.refs = []                  # 본문에 나온 각주 번호
        self.undefined = []
        self.leftover = 0               # 본문에 글자로 남은 근거 코드 수
        self.sections = []              # (id, 제목) — 최상위 절
        self.counter = 0
        self.amend = False

    # --- 문장 안 표기 ---
    def inline(self, text, plain=False):
        parts = re.split(r"(`[^`]*`)", text)
        out = []
        for k, piece in enumerate(parts):
            if k % 2 == 1:
                out.append("<code>{}</code>".format(esc(piece[1:-1])))
                continue
            s = esc(piece)
            s = re.sub(r"&lt;br\s*/?&gt;", "<br>", s, flags=re.I)
            s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
            s = re.sub(r"(?<![\*\w])\*(?!\s)([^*]+?)\*(?!\w)", r"<em>\1</em>", s)
            s = re.sub(r"\[([^\]\[]+)\]\((https?://[^)\s]+)\)",
                       r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', s)
            if not plain:
                if self.has_ledger:
                    self.leftover += len(CODE_BRACKET_RE.findall(s))
                else:
                    s = CODE_BRACKET_RE.sub(self._code_ref, s)
                # 꼬리표는 태그 밖 글자에만, 칩을 넣기 전에 붙인다(칩의 title 속성이 깨지지 않게).
                s = "".join(piece if n % 2 else self._tags(piece) for n, piece in enumerate(TAG_SPLIT_RE.split(s)))
                s = FN_REF_RE.sub(self._fn_ref, s)
                if self.amend:
                    s = CHOICE_RE.sub(lambda m: '<a class="sel" href="#sel-{0}">[선택 {0}]</a>'.format(m.group(1)), s)
            out.append(s)
        return "".join(out)

    @staticmethod
    def _tags(text):
        text = NOTE_TAG_RE.sub(lambda m: '<span class="tag note">{}</span>'.format(m.group(0)), text)
        return WARN_TAG_RE.sub(lambda m: '<span class="tag warn">{}</span>'.format(m.group(0)), text)

    def _chips(self, label):
        """각주 하나 → 출처 이름 칩들. 대장에 없는 코드가 있으면 None(번호로 보여 준다)."""
        note = self.notes[label]
        back = BACK_REF_RE.match(note)
        if back and back.group(1) in self.notes:
            note = self.notes[back.group(1)]
        codes = list(dict.fromkeys(CODE_RE.findall(" ".join(CODE_BRACKET_RE.findall(note)))))
        if not codes and INTERNAL_LABEL not in note:
            return None
        if any(c not in self.ledger for c in codes):
            return None
        out = ['<a class="chip" href="#src-{0}" title="{1}" data-codes="{0}">{2}</a>'.format(
            c, esc(PATH_RE.sub("", self.ledger[c][1])), esc(self.ledger[c][0])) for c in codes]
        if any(part.strip() == INTERNAL_LABEL for part in CODE_BRACKET_RE.sub("", note).split(";")):
            out.append('<a class="chip" href="#sources">{}</a>'.format(INTERNAL_LABEL))
        return "".join(out)

    def _fn_ref(self, m):
        label = m.group(1)
        if label not in self.notes:
            if label not in self.undefined:
                self.undefined.append(label)
            return m.group(0)
        self.refs.append(label)
        if self.ledger:
            chips = self._chips(label)
            if chips:
                return '<span class="fn">{}</span>'.format(chips)
        note = PATH_RE.sub("", self.notes[label])
        codes = " ".join(dict.fromkeys(CODE_RE.findall(" ".join(CODE_BRACKET_RE.findall(note)))))
        return '<sup class="fn"><a href="#fn-{0}" title="{1}" data-codes="{2}">{0}</a></sup>'.format(
            esc(label), esc(note), esc(codes))

    def _code_ref(self, m):
        codes = CODE_RE.findall(m.group(1))
        return '<sup class="fn">' + ", ".join(
            '<a href="#src-{0}" data-codes="{0}">{0}</a>'.format(c) for c in codes) + "</sup>"

    # --- 블록 ---
    def blocks(self, lines):
        """제목이 없는 줄 묶음을 HTML로."""
        out, i, n = [], 0, len(lines)
        while i < n:
            raw = lines[i]
            line = raw.strip()
            if not line or line.startswith("<!--"):
                i += 1
            elif FENCE_RE.match(raw):
                j = i + 1
                while j < n and not FENCE_RE.match(lines[j]):
                    j += 1
                out.append("<pre{}>{}</pre>".format(self._copyable(lines[i + 1:j]), esc("\n".join(lines[i + 1:j]))))
                i = j + 1
            elif line.startswith("|") and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1]) and "|" in lines[i + 1]:
                j = i + 2
                while j < n and lines[j].strip().startswith("|"):
                    j += 1
                out.append(self.table([split_row(lines[i])] + [split_row(r) for r in lines[i + 2:j]]))
                i = j
            elif line.startswith(">"):
                j = i
                quote = []
                while j < n and lines[j].strip().startswith(">"):
                    quote.append(lines[j].strip()[1:].strip())
                    j += 1
                out.append("<blockquote{}>{}</blockquote>".format(
                    self._copyable(quote), "<br>".join(self.inline(q) for q in quote)))
                i = j
            elif re.match(r"^(-{3,}|\*{3,}|_{3,})$", line):
                out.append("<hr>")
                i += 1
            elif LIST_RE.match(raw):
                j = i
                while j < n and (LIST_RE.match(lines[j]) or (lines[j].startswith(("  ", "\t")) and lines[j].strip())):
                    j += 1
                out.append(self.list(lines[i:j]))
                i = j
            elif line.startswith("※ 자료:") or line.startswith("※ 주요 출처:"):
                out.append('<p class="tsrc">{}</p>'.format(self.source_line(line)))
                i += 1
            else:
                j = i
                para = []
                while j < n and lines[j].strip() and not self._starts_block(lines, j):
                    para.append(lines[j].strip())
                    j += 1
                cls = ' class="draftnote"' if self.amend and "작성자 초안" in para[0] else ""
                if not cls and not self.amend and len(para) == 1 and SUBHEAD_RE.match(para[0]):
                    cls = ' class="subhead"'
                out.append("<p{}>{}</p>".format(cls, "<br>".join(self.inline(p) for p in para)))
                i = max(j, i + 1)
        return "\n".join(out)

    @staticmethod
    def _copyable(lines):
        """영문 인용 상자(강의계획서 문구 등)에 복사 단추를 붙일지."""
        text = FN_REF_RE.sub("", CODE_BRACKET_RE.sub("", " ".join(lines)))
        latin = len(re.findall(r"[A-Za-z]", text))
        return ' class="copyable"' if latin >= 20 and latin > len(re.findall(r"[가-힣]", text)) else ""

    def _starts_block(self, lines, j):
        raw = lines[j]
        line = raw.strip()
        return bool(FENCE_RE.match(raw) or line.startswith(("|", ">", "※ 자료:", "<!--")) or LIST_RE.match(raw))

    def list(self, lines):
        items = []  # (들여쓰기, 순서 목록?, 글)
        for raw in lines:
            m = LIST_RE.match(raw)
            if m:
                items.append([len(m.group(1).expandtabs(4)), m.group(2)[0].isdigit(), m.group(3)])
            elif items:
                items[-1][2] += "<br>" + raw.strip()

        def build(k, indent):
            tag = "ol" if items[k][1] else "ul"
            out = ["<{}>".format(tag)]
            while k < len(items) and items[k][0] >= indent:
                if items[k][0] > indent:
                    inner, k = build(k, items[k][0])
                    out[-1] = out[-1][:-5] + inner + "</li>" if out[-1].endswith("</li>") else out[-1] + inner
                    continue
                text = items[k][2].replace("<br>", "\x00")
                task = TASK_RE.match(text)
                if task:
                    out.append('<li class="task"><label><input type="checkbox"{}><span>{}</span></label></li>'.format(
                        " checked" if task.group(1) != " " else "", self.inline(task.group(2)).replace("\x00", "<br>")))
                else:
                    out.append("<li>{}</li>".format(self.inline(text).replace("\x00", "<br>")))
                k += 1
            out.append("</{}>".format(tag))
            return "".join(out), k

        html_out, k = [], 0
        while k < len(items):
            piece, k = build(k, items[k][0])
            html_out.append(piece)
        return "\n".join(html_out)

    def table(self, rows):
        head, body = rows[0], rows[1:]
        wide = len(head) >= WIDE_COLUMNS
        self.wide_tables += wide
        labels = [esc(plain_title(c)) for c in head]
        out = ['<table class="wide"><thead><tr>' if wide else "<table><thead><tr>"]
        out += ["<th>{}</th>".format(self.inline(c)) for c in head]
        out.append("</tr></thead><tbody>")
        for row in body:
            cells = (row + [""] * len(head))[:max(len(head), len(row))]
            first = re.sub(r"\s+", " ", cells[0]) if cells else ""
            m = re.fullmatch(r"선택\s*(\d+)", first)
            out.append('<tr id="sel-{}">'.format(m.group(1)) if m and self.amend else "<tr>")
            for n, c in enumerate(cells):
                key = c.strip().strip("*")
                td = '<td data-label="{}">'.format(labels[n] if n < len(labels) else "")
                if key in BADGES:
                    out.append('{}<span class="badge b-{}">{}</span></td>'.format(td, BADGES[key], esc(key)))
                else:
                    out.append("{}{}</td>".format(td, self.inline(c)))
            out.append("</tr>")
        out.append("</tbody></table>")
        return "".join(out)

    def source_line(self, line):
        """표 아래 `※ 자료: 이름 [코드], …` — 이름을 출처 항목 링크로."""
        label, _, rest = line.partition(":")
        parts = []
        for part in rest.split(", "):
            m = re.fullmatch(r"\s*(.*?)\s*\[(" + CODE + r")\]\s*", part)
            if m:
                parts.append('<a href="#src-{1}" class="chip" data-codes="{1}">{0}</a>'.format(esc(PATH_RE.sub("", m.group(1))), m.group(2)))
            else:
                parts.append(self.inline(part.strip(), plain=True))
        return esc(label) + ": " + ", ".join(parts).replace("</a>, <a", "</a><a")

    # --- 절 ---
    def section(self, node, depth=0):
        level, title, lines, children = node
        self.counter += 1
        sid = "sec-{}".format(self.counter)
        was_amend = self.amend
        if depth == 0:
            self.sections.append((sid, title))
            self.amend = "⑤" in title or "개정(안)" in title
        tag = "h{}".format(min(level, 6))
        body = [self.blocks(lines)]
        kids = [self.section(c, depth + 1) for c in children]
        if len(children) >= 2 and any(k in title for k in self.tab_keys):
            body.append('<div class="tabs">{}</div>'.format("".join(kids)))
        elif depth == 0 and len(children) >= 2 and ("④" in title or re.search(r"실행 ?방안", title)):
            body.append('<div class="grid2">{}</div>'.format("".join(kids)))
        else:
            body += kids
        cls = ("top " if depth == 0 else "") + ("amend" if depth == 0 and self.amend else "")
        out = '<section id="{}" class="{}" data-title="{}"><{}><span>{}</span></{}>{}</section>'.format(
            sid, cls.strip(), esc(plain_title(title)), tag, self.inline(title), tag, "\n".join(body))
        if depth == 0:
            self.amend = was_amend
        return out


def build_tree(lines):
    """(제목 앞 줄들, [절 노드]) — 절 노드는 (수준, 제목, 줄들, 하위 절들)."""
    preface, roots, stack, in_fence = [], [], [], False
    for raw in lines:
        if FENCE_RE.match(raw):
            in_fence = not in_fence
        m = None if in_fence else HEADING_RE.match(raw)
        if m and len(m.group(1)) >= 2:
            node = (len(m.group(1)), m.group(2).strip(), [], [])
            while stack and stack[-1][0] >= node[0]:
                stack.pop()
            (stack[-1][3] if stack else roots).append(node)
            stack.append(node)
        elif stack:
            stack[-1][2].append(raw)
        else:
            preface.append(raw)
    return preface, roots


def read_ledger(path):
    """출처 대장(코드 | 짧은 이름 | 각주 문구 | 구분) → {코드: (짧은 이름, 각주 문구)}."""
    ledger = {}
    for raw in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if not raw.strip().startswith("|"):
            continue
        cells = split_row(raw)
        if len(cells) >= 3 and CODE_RE.fullmatch(cells[0]) and cells[1] and cells[2]:
            ledger[cells[0]] = (cells[1], cells[2])
    return ledger


def source_panel(renderer, ref_lines, notes, sources_dir):
    """참고 자료 목록 → 접이식 출처 패널."""
    out, group, count = [], "", 0
    for raw in ref_lines:
        line = raw.strip()
        if not line:
            continue
        m = re.fullmatch(r"\*\*(.+?)\*\*", line)
        if m:
            group = m.group(1)
            out.append("<h3>{}</h3>".format(esc(group)))
            continue
        entry = re.sub(r"^[-*]\s+", "", line)
        m = re.fullmatch(r"(.*?)\s*\[(" + CODE + r")\]", entry)
        if not m:
            out.append("<p>{}</p>".format(renderer.inline(entry, plain=True)))
            continue
        text, code = PATH_RE.sub("", m.group(1)), m.group(2)
        count += 1
        detail = ""
        if group.startswith("외부") and sources_dir:
            files = sorted(sources_dir.glob(code + "_*.md")) + sorted(sources_dir.glob(code + ".md"))
            if files:
                src = files[0].read_text(encoding="utf-8-sig", errors="replace").splitlines()
                src = [l for l in src if not HEADING_RE.match(l)]
                detail = Renderer({}, (), True).blocks(src)
        tag = "" if group.startswith("외부") else '<span class="internal">{}</span>'.format(
            "현행 규정" if group.startswith("현행") else "내부 문서")
        out.append('<details class="src" id="src-{0}"><summary>{1}{2} <small>{0}</small></summary>{3}</details>'.format(
            code, tag, renderer.inline(text, plain=True), detail))
    if notes and not renderer.ledger:
        items = "".join('<li id="fn-{0}" value="{0}">{1}</li>'.format(
            esc(k), renderer.inline(PATH_RE.sub("", v), plain=True)) if k.isdigit() else
            '<li id="fn-{0}">{1}</li>'.format(esc(k), renderer.inline(PATH_RE.sub("", v), plain=True))
            for k, v in notes.items())
        out.append('<details class="src" id="footnotes"><summary>각주 {}개 (본문 번호 순)</summary><ol>{}</ol></details>'.format(
            len(notes), items))
    return "\n".join(out), count


def legacy_panel(renderer, sources_dir):
    """출처 대장이 없는 보고서: sources/ 파일로 출처 패널을 만든다."""
    out = []
    for path in sorted(sources_dir.glob("S-*.md")) if sources_dir else []:
        code = re.match(r"S-\d+", path.name).group(0)
        src = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        title = next((HEADING_RE.match(l).group(2) for l in src if HEADING_RE.match(l)), code)
        body = Renderer({}, (), True).blocks([l for l in src if not HEADING_RE.match(l)])
        out.append('<details class="src" id="src-{0}"><summary>{1} <small>{0}</small></summary>{2}</details>'.format(
            code, renderer.inline(title, plain=True), body))
    return "\n".join(out), len(out)


def main():
    ap = argparse.ArgumentParser(description="각주 원고 → 단일 HTML")
    ap.add_argument("input", help="report.fn.md (출처 대장이 없으면 report.md)")
    ap.add_argument("-o", "--output", required=True, help="출력 .html 경로")
    ap.add_argument("--sources", help="sources 폴더 (출처 패널의 상세 내용)")
    ap.add_argument("--citations", help="출처 대장 (생략하면 <sources 폴더>/citations.md). 본문 칩의 출처 이름")
    ap.add_argument("--cards", help="요약 카드·탭 지정 JSON")
    ap.add_argument("--org", default="", help="제목 위 소속 줄 (기관·부서 이름. 생략하면 넣지 않는다)")
    ap.add_argument("--verdict", default="", help='검토 판정 표시 (예: "Pass")')
    ap.add_argument("--draft", nargs="?", const=DRAFT_LABEL, default="",
                    help='맨 위 띠를 붙인다. 문구를 생략하면 "{}"'.format(DRAFT_LABEL))
    ap.add_argument("--force", action="store_true", help="출력 파일이 있으면 덮어쓰기")
    args = ap.parse_args()

    dst = Path(args.output)
    if dst.exists() and not args.force:
        sys.stderr.write("출력 파일이 이미 있습니다: {} (덮어쓰려면 --force)\n".format(dst))
        sys.exit(2)
    try:
        lines = Path(args.input).read_text(encoding="utf-8-sig").splitlines()
        spec = json.loads(Path(args.cards).read_text(encoding="utf-8-sig")) if args.cards else {}
    except OSError as exc:
        sys.stderr.write("입력 파일을 읽지 못했습니다: {}\n".format(exc))
        sys.exit(2)
    except ValueError as exc:
        sys.stderr.write("[오류] 카드 파일이 JSON 형식이 아닙니다: {}\n".format(exc))
        sys.exit(1)
    sources_dir = Path(args.sources) if args.sources else None
    ledger_path = Path(args.citations) if args.citations else (sources_dir / "citations.md" if sources_dir else None)
    ledger = {}
    if ledger_path and ledger_path.is_file():
        ledger = read_ledger(ledger_path)
    elif args.citations:
        sys.stderr.write("출처 대장을 읽지 못했습니다: {}\n".format(ledger_path))
        sys.exit(2)

    try:
        if not isinstance(spec, dict) or not isinstance(spec.get("cards", []), list) or not isinstance(spec.get("tabs", []), list):
            raise SpecError('카드 파일은 {"cards": [...], "tabs": [...]} 형식이어야 합니다.')
        notes, body, in_fence = {}, [], False
        for raw in lines:
            if FENCE_RE.match(raw):
                in_fence = not in_fence
            m = None if in_fence else FN_DEF_RE.match(raw.strip())
            if m:
                notes[m.group(1)] = m.group(2).strip()
            else:
                body.append(raw)
        preface, roots = build_tree(body)
        refs_node = None
        if notes and roots and roots[-1][1].strip() == "참고 자료":
            refs_node = roots.pop()
        r = Renderer(notes, [str(t) for t in spec.get("tabs", [])], bool(notes), ledger if notes else None)

        title = next((HEADING_RE.match(l).group(2) for l in preface if HEADING_RE.match(l)), dst.stem)
        meta = r.blocks([l for l in preface if not HEADING_RE.match(l)])
        sections = "\n".join(r.section(node) for node in roots)
        if r.undefined:
            raise SpecError("내용이 없는 각주 번호: {}".format(", ".join("[^{}]".format(u) for u in r.undefined)))
        if refs_node:
            panel, source_count = source_panel(r, refs_node[2], notes, sources_dir)
        else:
            panel, source_count = legacy_panel(r, sources_dir)

        cards = []
        for card in spec.get("cards", []):
            if not isinstance(card, dict) or not card.get("text"):
                raise SpecError("카드마다 text가 있어야 합니다.")
            key = str(card.get("section", ""))
            target = next((sid for sid, t in r.sections if key and key in t), "")
            if key and not target:
                raise SpecError("카드가 가리키는 절을 찾지 못했습니다: '{}'".format(key))
            cards.append('<a href="#{}"><b>{}</b>{}</a>'.format(
                target or "top", esc(str(card.get("label", ""))), r.inline(str(card["text"]), plain=True)))
    except SpecError as exc:
        sys.stderr.write("[오류] {}\nHTML을 만들지 않았습니다.\n".format(exc))
        sys.exit(1)

    toc = "".join('<li><a href="#{}">{}</a></li>'.format(sid, esc(plain_title(t))) for sid, t in r.sections)
    toc += '<li><a href="#sources">출처</a></li>'
    page = "".join([
        '<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>{}</title><style>{}</style></head><body id=\"top\">".format(esc(plain_title(title)), CSS),
        '<div class="banner">{}</div>'.format(esc(args.draft)) if args.draft else "",
        '<header class="top"><div class="inner">{}<h1>{}</h1>{}{}</div></header>'.format(
            '<p class="org">{}</p>'.format(esc(args.org)) if args.org else "",
            r.inline(title, plain=True),
            '<span class="verdict">검토 판정: {}</span>'.format(esc(args.verdict)) if args.verdict else "", meta),
        '<div class="layout"><nav class="toc" aria-label="목차"><details open><summary>목차</summary><ol>{}</ol></details></nav><main>'.format(toc),
        '<div class="cards">{}</div>'.format("".join(cards)) if cards else "",
        sections,
        '<section id="sources" class="top"><h2>출처</h2>{}</section>'.format(panel),
        '</main></div><a class="totop" href="#top">↑ 맨 위로</a>',
        "<script>{}</script></body></html>\n".format(JS),
    ])
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(page, encoding="utf-8", newline="\n")
    except OSError as exc:
        sys.stderr.write("HTML 저장 실패: {}\n".format(exc))
        sys.exit(2)

    missing_refs = [k for k in notes if k not in r.refs]
    missing_secs = [mark for mark, words in SECTION_MARKS
                    if not any(mark in t or re.search(words, t) for _, t in r.sections)]
    print("저장: {}".format(dst))
    print("절 {}개 / 요약 카드 {}장 / 각주 번호 {}개 중 본문에 없는 것 {}개 / 출처 항목 {}개 / 본문에 남은 근거 코드 {}개 / 외부에서 불러오는 파일 0개".format(
        len(r.sections), len(cards), len(notes), len(missing_refs), source_count, r.leftover))
    print("출처 표시: {} / 카드형 표 {}개".format(
        "출처 이름 칩" if r.ledger else "번호(출처 대장 없음)", r.wide_tables))
    if missing_secs:
        print("[경고] 제목을 찾지 못한 절: {}".format(", ".join(missing_secs)))
    if missing_refs:
        print("[경고] 본문에 쓰이지 않은 각주: {}".format(", ".join(missing_refs[:10])))


if __name__ == "__main__":
    main()
