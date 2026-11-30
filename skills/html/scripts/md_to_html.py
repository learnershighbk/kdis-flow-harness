#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""KDIS Flow Harness — 각주 원고(report.fn.md) → 단일 HTML(report.html) 조판기.

html 스킬이 호출한다. 본문·표·탭·출처 패널·스타일·동작은 이 스크립트가 기계적으로 만들고,
모델은 요약 카드 문구와 탭으로 나눌 절만 작은 JSON으로 넘긴다. 내용을 더하거나 고치지 않는다.
외부 CDN·글꼴·이미지를 불러오지 않는 한 파일을 만든다.

사용법
    python md_to_html.py <report.fn.md> -o <report.html> [--sources <sources 폴더>]
        [--cards <report.cards.json>] [--verdict "Pass"] [--draft] [--force]

    입력은 cite_footnotes.py(--mode footnote)가 만든 각주 원고다. 출처 대장이 없는 예전 보고서는
    report.md를 그대로 넘긴다(근거 코드를 위첨자로 보여 준다).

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
BADGES = {
    "가능": "ok", "조건부": "warn", "어려움": "bad",
    "학부": "ug", "대학원": "grad", "공통": "both",
}
SECTION_MARKS = (("①", r"현황|문제"), ("②", r"사례"), ("③", r"제약|환경|여건"), ("④", r"실행 ?방안|추진 ?방안|제언"))

CSS = """
:root{--ink:#1c2430;--sub:#4a5565;--line:#d5dae2;--bg:#f6f7f9;--card:#fff;--brand:#12406b;--mark:#fff3bf}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font-family:"Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;color:var(--ink);background:var(--bg);line-height:1.7;font-size:16px}
a{color:var(--brand)}
.banner{background:#8a1c1c;color:#fff;text-align:center;padding:.5rem;font-weight:700}
header.top{background:var(--brand);color:#fff;padding:2rem 1.5rem}
header.top h1{margin:0 0 .5rem;font-size:1.7rem;line-height:1.35}
header.top ul{margin:.5rem 0 0;padding:0;list-style:none;font-size:.9rem;opacity:.95}
.verdict{display:inline-block;border:1px solid #fff;border-radius:999px;padding:.05rem .7rem;font-size:.85rem;font-weight:700}
.layout{display:grid;grid-template-columns:15rem minmax(0,1fr);gap:1.5rem;max-width:78rem;margin:0 auto;padding:1.5rem}
nav.toc{position:sticky;top:1rem;align-self:start;background:var(--card);border:1px solid var(--line);border-radius:.6rem;padding:.8rem 1rem;font-size:.92rem}
nav.toc summary{font-weight:700;cursor:pointer}nav.toc ol{margin:.5rem 0 0;padding-left:1.1rem}nav.toc li{margin:.25rem 0}
main{min-width:0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(13rem,1fr));gap:.8rem;margin-bottom:1.5rem}
.cards a{display:block;background:var(--card);border:1px solid var(--line);border-left:.35rem solid var(--brand);border-radius:.6rem;padding:.8rem 1rem;text-decoration:none;color:var(--ink)}
.cards b{display:block;font-size:.85rem;color:var(--sub);margin-bottom:.2rem}
section.top{background:var(--card);border:1px solid var(--line);border-radius:.6rem;padding:1.2rem 1.5rem;margin-bottom:1.2rem}
h2{font-size:1.35rem;margin:.2rem 0 .8rem;padding-bottom:.4rem;border-bottom:2px solid var(--brand)}
h3{font-size:1.12rem;margin:1.4rem 0 .5rem}h4{font-size:1rem;margin:1.1rem 0 .4rem}h5,h6{font-size:.95rem;margin:1rem 0 .3rem}
p{margin:.5rem 0}ul,ol{margin:.4rem 0;padding-left:1.4rem}
blockquote{margin:.6rem 0;padding:.4rem 1rem;border-left:.25rem solid var(--line);color:var(--sub);background:var(--bg)}
pre{background:#eef0f3;padding:.8rem;overflow:auto;border-radius:.4rem;font-size:.88rem}code{background:#eef0f3;padding:0 .25rem;border-radius:.2rem;font-size:.92em}
.scroll{overflow-x:auto;margin:.7rem 0}
table{border-collapse:collapse;width:100%;font-size:.92rem;background:var(--card)}
th,td{border:1px solid var(--line);padding:.45rem .6rem;text-align:left;vertical-align:top}
th{background:#e7ecf2}
th:first-child,td:first-child{position:sticky;left:0;background:#f1f4f8;font-weight:600}
.tsrc{font-size:.85rem;color:var(--sub);margin-top:-.3rem}
sup.fn{font-size:.72em;line-height:0}sup.fn a{text-decoration:none;font-weight:700;padding:0 .1rem}
.badge{display:inline-block;border-radius:999px;padding:0 .6rem;font-size:.82rem;font-weight:700;border:1px solid}
.b-ok{color:#14532d;background:#dcfce7}.b-warn{color:#713f12;background:#fef3c7}.b-bad{color:#7f1d1d;background:#fee2e2}
.b-ug{color:#3b0764;background:#f3e8ff}.b-grad{color:#0c4a6e;background:#e0f2fe}.b-both{color:#1f2937;background:#e5e7eb}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:1rem}
.grid2>section{border:1px solid var(--line);border-radius:.6rem;padding:.2rem 1rem 1rem;background:var(--bg)}
.tablist{display:flex;gap:.3rem;overflow-x:auto;border-bottom:2px solid var(--line);margin:.8rem 0 0}
.tablist button{font:inherit;border:1px solid var(--line);border-bottom:0;background:var(--bg);padding:.4rem .9rem;border-radius:.5rem .5rem 0 0;cursor:pointer;white-space:nowrap}
.tablist button[aria-selected=true]{background:var(--brand);color:#fff;font-weight:700}
.js .tabs>section[hidden]{display:none}
.amend strong{background:var(--mark)}
.draftnote{border:2px solid #8a1c1c;background:#fff5f5;border-radius:.5rem;padding:.6rem 1rem;font-weight:700}
.sel{font-weight:700}
details.src{border:1px solid var(--line);border-radius:.5rem;padding:.5rem .9rem;margin:.4rem 0;background:var(--card)}
details.src summary{cursor:pointer}details.src small,.codes{color:var(--sub);font-size:.8rem}
.internal{font-size:.8rem;color:var(--sub);border:1px solid var(--line);border-radius:.3rem;padding:0 .3rem;margin-right:.3rem}
:target{outline:3px solid #f59e0b;outline-offset:3px}
@media (max-width:768px){.layout{grid-template-columns:1fr;padding:1rem}nav.toc{position:static}.grid2{grid-template-columns:1fr}}
@media print{nav.toc,.tablist{display:none}.layout{display:block}.tabs>section[hidden]{display:block!important}
body{background:#fff}section.top{border:0;padding:0}}
"""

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
if(window.matchMedia('(max-width:768px)').matches){var t=document.querySelector('nav.toc details');if(t)t.open=false}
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
    def __init__(self, notes, tab_keys, has_ledger):
        self.notes = notes              # 각주 번호 → 문구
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
                s = FN_REF_RE.sub(self._fn_ref, s)
                if self.amend:
                    s = CHOICE_RE.sub(lambda m: '<a class="sel" href="#sel-{0}">[선택 {0}]</a>'.format(m.group(1)), s)
            out.append(s)
        return "".join(out)

    def _fn_ref(self, m):
        label = m.group(1)
        if label not in self.notes:
            if label not in self.undefined:
                self.undefined.append(label)
            return m.group(0)
        self.refs.append(label)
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
                out.append("<pre>{}</pre>".format(esc("\n".join(lines[i + 1:j]))))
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
                out.append("<blockquote>{}</blockquote>".format("<br>".join(self.inline(q) for q in quote)))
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
                out.append("<p{}>{}</p>".format(cls, "<br>".join(self.inline(p) for p in para)))
                i = max(j, i + 1)
        return "\n".join(out)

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
        out = ['<div class="scroll"><table><thead><tr>']
        out += ["<th>{}</th>".format(self.inline(c)) for c in head]
        out.append("</tr></thead><tbody>")
        for row in body:
            cells = (row + [""] * len(head))[:max(len(head), len(row))]
            first = re.sub(r"\s+", " ", cells[0]) if cells else ""
            m = re.fullmatch(r"선택\s*(\d+)", first)
            out.append('<tr id="sel-{}">'.format(m.group(1)) if m and self.amend else "<tr>")
            for c in cells:
                key = c.strip().strip("*")
                if key in BADGES:
                    out.append('<td><span class="badge b-{}">{}</span></td>'.format(BADGES[key], esc(key)))
                else:
                    out.append("<td>{}</td>".format(self.inline(c)))
            out.append("</tr>")
        out.append("</tbody></table></div>")
        return "".join(out)

    def source_line(self, line):
        """표 아래 `※ 자료: 이름 [코드], …` — 이름을 출처 항목 링크로."""
        label, _, rest = line.partition(":")
        parts = []
        for part in rest.split(", "):
            m = re.fullmatch(r"\s*(.*?)\s*\[(" + CODE + r")\]\s*", part)
            if m:
                parts.append('<a href="#src-{1}" data-codes="{1}">{0}</a>'.format(esc(PATH_RE.sub("", m.group(1))), m.group(2)))
            else:
                parts.append(self.inline(part.strip(), plain=True))
        return esc(label) + ": " + ", ".join(parts)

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
        out = '<section id="{}" class="{}" data-title="{}"><{}>{}</{}>{}</section>'.format(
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
    if notes:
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
    ap.add_argument("--cards", help="요약 카드·탭 지정 JSON")
    ap.add_argument("--verdict", default="", help='검토 판정 표시 (예: "Pass")')
    ap.add_argument("--draft", action="store_true", help="검토 미통과 초안 띠를 붙인다")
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
        r = Renderer(notes, [str(t) for t in spec.get("tabs", [])], bool(notes))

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
        '<div class="banner">검토 미통과 초안</div>' if args.draft else "",
        '<header class="top"><h1>{}</h1>{}{}</header>'.format(
            r.inline(title, plain=True),
            '<span class="verdict">검토 판정: {}</span>'.format(esc(args.verdict)) if args.verdict else "", meta),
        '<div class="layout"><nav class="toc" aria-label="목차"><details open><summary>목차</summary><ol>{}</ol></details></nav><main>'.format(toc),
        '<div class="cards">{}</div>'.format("".join(cards)) if cards else "",
        sections,
        '<section id="sources" class="top"><h2>출처</h2>{}</section>'.format(panel),
        "</main></div><script>{}</script></body></html>\n".format(JS),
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
    if missing_secs:
        print("[경고] 제목을 찾지 못한 절: {}".format(", ".join(missing_secs)))
    if missing_refs:
        print("[경고] 본문에 쓰이지 않은 각주: {}".format(", ".join(missing_refs[:10])))


if __name__ == "__main__":
    main()
