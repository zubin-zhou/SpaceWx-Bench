"""Layout checks for the SpaceWx-Bench review PDF. Requires PyMuPDF.

Run python check_review_pdf.py path/to/SpaceWx-Bench.pdf --log path/to/main.log
The log is optional. Layout checks do not validate experimental claims,
author details, license decisions or eligibility for submission.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import fitz

TITLE = "SpaceWx-Bench: Evaluating Space Weather Forecasts and Warnings under Operational Constraints"
COMMANDS = [
    "python -m pip install -r requirements.txt",
    "python train.py",
    "python wxbench.py doctor",
    "python wxbench.py paper --resample",
    "python analysis/roster/compare.py",
    "python wxbench.py coverage --solve",
    "python wxbench.py trial --omni --out ../demo",
    "python -m pip install -r requirements-scalar.txt",
    "python snapshot.py --cache ../c",
    "python wxbench.py run --tasks D1 --cache ../c --out ../d1",
    "python snapshot.py --cache ../c --fetch --proxy",
    "python wxbench.py run --tasks D1 D2 D3 --cache ../c --out ../a",
    "python wxbench.py trial --source ../c/proxy --out ../r1",
]


def normalized(s):
    return ' '.join(unicodedata.normalize('NFKC', s).split())


def inspect(path, log=None):
    issues = []

    def need(ok, reason):
        if not ok:
            issues.append(reason)

    data = path.read_bytes()
    with fitz.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass or not len(doc):
            raise ValueError("Expected a readable review PDF")
        pages = [p.get_text() for p in doc]
        whole = "\n".join(pages)
        main = normalized(" ".join(pages[:8]))
        toc = {s: n for level, s, n in doc.get_toc() if level == 1}
        need(normalized(doc.metadata.get('title') or '') == TITLE, "title")
        need(len(pages) == 18, "expected 18 pages in this edition")
        need(toc.get('References') == 9, "references should start on page 9")
        need(toc.get('6 Discussion and Conclusion') == 8 and [toc.get(k) for k in ('3 Evaluation Methods','4 Forecast Comparisons','5 Warnings and Shared Outages')] == [3,4,5] and toc.get("Acknowledgments") == 8, "main text")
        need([x[1] for x in doc.get_toc() if x[0]==1 and re.match(r'^\d+ ',x[1])] == ['1 Introduction','2 The SpaceWx-Bench Protocol','3 Evaluation Methods','4 Forecast Comparisons','5 Warnings and Shared Outages','6 Discussion and Conclusion'], "six sections")
        need([2, '6.5 Conclusion', 8] in doc.get_toc(),'conclusion')
        need(toc.get('A Forecast Calendars and Data Access') == 10, "appendix start")
        need([s[0] for s in toc if re.match('^[A-G] ',s)] == list('ABCDEFG'), "appendix sequence")
        need('Corresponding author' in pages[0], "correspondence marker")
        need('Use of Generative AI' in main and 'Codex' in main, "disclosure")
        need('??' not in whole and '\ufffd' not in whole, "unresolved or invalid text")
        need(not any(ch in whole for ch in ('\u2014','\u2015')), "prose dash")
        captions = {}
        for name, count in [('Figure',5),('Table',23)]:
            found = [(int(k),i+1) for i,txt in enumerate([t.replace('Table 2A:', 'Table 2:') for t in pages])
                     for k in re.findall(r'(?m)^' + name + r' (\d+):',txt)]
            captions[name] = found
            if name == 'Table':
                need([(k,i+1) for i,t in enumerate(pages) for k in re.findall(r'(?m)^Table (2[AB]):',t)] == [('2A',2),('2B',3)],'protocol and benchmark panels')
            need([k for k,n in found] == list(range(1,count+1)), name+" sequence")
            if name == 'Figure':
                need(all(n<=8 for k,n in found), "figure outside main text")
            else:
                need(all((k<=9)==(n<=8) for k,n in found), "table section")
        references = re.findall(r'(?m)^\[(\d+)\]', pages[8] if len(pages)>8 else '')
        need(list(map(int,references)) == list(range(1,55)), "bibliography")
        for term in ('1,062','419','304','97 ms','67,028','24,089','23,489','9,648','13 storms','264 of 585','24 of 70',
                     '104 storms','20.75','127','2,287','1,080','897','24 to 31','535 times',
                     '0.044440','0.044385','0.044700','0.044675','33 of 662','27 of 542','439 draws','GFZ verification','9,018'):
            need(term in main, "missing body anchor "+term)
        for term in ('4.369873','22.430920','101.140010','94,797,086','45,189,129',
                     '3.72%','0.000148','287,840','0.000442','0.001139','0.044416','0.045003','1,359','894'):
            need(term in normalized(whole), "missing anchor "+term)
        lines = [(n, normalized(l)) for n,txt in enumerate(pages,1) for l in txt.splitlines()]
        cmd_pages = []
        for idx,cmd in enumerate(COMMANDS):
            matches = [n for n,l in lines if l==cmd]
            need(len(matches)==1 and (matches[0]==toc.get('F Reproduction Guide',99) if idx<2 else matches[0]>=toc.get('F Reproduction Guide',99)),
                 "missing, split or misplaced command "+cmd)
            cmd_pages.extend(matches)
        need(cmd_pages==[17]*13, 'all 13 commands in Appendix F')
        need(cmd_pages==sorted(cmd_pages), "command order")
        need(all(k in normalized(pages[16]) for k in ('expanded','fixed','120 entries','87 entries','Table 23','Table 3')), 'correct roster instructions')
        fonts=set()
        links=[]
        for n,p in enumerate(doc,1):
            need(abs(p.rect.width-612)<1 and abs(p.rect.height-792)<1, f"page {n} size")
            need(len([x for x in pages[n-1].splitlines() if len(x)>10])>=10, f"page {n} sparse")
            for x0,y0,x1,y1,txt,*_ in p.get_text("blocks"):
                need(x0>=-.2 and y0>=-.2 and x1<=p.rect.width+.2 and y1<=p.rect.height+.2,
                     f"page {n} outside media box")
                if len(txt.strip())>6:
                    need(x0>=45 and x1<=567, f"page {n} text across outer margin")
            need(not p.get_images(), f"page {n} contains raster content")
            fonts.update(f[0] for f in p.get_fonts(full=True))
            for link in p.get_links():
                if 'uri' in link:
                    links.append((n,link['uri']))
                if 'page' in link and link['kind']==fitz.LINK_GOTO:
                    need(0<=link['page']<len(doc), f"page {n} broken internal link")
        need(fonts and all(k and doc.extract_font(k)[3] for k in fonts),"unembedded font")
        for needle,section in [('SpaceWx-Bench-ML.zip','main'), ('SpaceWx-Bench-Start.zip','main'),
                               ('SpaceWx-Bench-Start.zip','app'),('SpaceWx-Wind-PSP.zip','app'),
                               ('/snapshot.py','app'), ('/docs/ACCESS.md','app')]:
            need(any((n<=8 if section=='main' else n>=10) and u.endswith(needle)
                     for n,u in links), 'link '+needle+' in '+section)
        for num,pg in captions['Figure']:
            txt=normalized(pages[pg-1])
            labels={1:['29 storms','30 storms','35 repeats','26 repeats'],
                    2:['Schedule forecasts','Replay decisions','Remove shared files','28 Oct','First hit'],
                    3:['Gap / threshold','87 entries','120 entries','1.06','0.22'],
                    4:['13 input contrasts','5 pass Holm correction','Larger gain for LightGBM above zero, ridge below','9.129','2.083','Flux outlook','History length','Kp updates'],
                    5:['Patch Transformer','Temporal CNN','1,077','History']}
            for label in labels.get(num,[]):
                need(label in txt,f'figure {num} text: {label}')
        font_count=len(fonts)
    if log:
        text=log.read_text(encoding='utf8',errors='replace')
        need('Output written on main.pdf (18 pages' in text,'incomplete compilation')
        for pattern in [r"Overfull \\[hv]box",r"Missing character:",r"undefined (?:references|citations)",
                        r'(?:Citation|Reference) .+ undefined',r'^! ',r'Label\(s\) may have changed']:
            need(not re.search(pattern,text,re.M|re.I),'compile log '+pattern)
    return dict(pdf_sha256=hashlib.sha256(data).hexdigest(),pages=len(pages),
                references_page=toc.get('References'),appendix_page=toc.get('A Forecast Calendars and Data Access'),
                figures=len(captions['Figure']),tables=len(captions['Table']),table_panels={"2A":2,"2B":3},references=len(references),
                embedded_font_check_count=font_count,command_pages=cmd_pages,
                checked_log=bool(log),issues=issues,result="inspect" if issues else "pass")


if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pdf',type=Path)
    ap.add_argument('--log',type=Path)
    args=ap.parse_args()
    report=inspect(args.pdf,args.log)
    print(json.dumps(report,indent=2))
    raise SystemExit(bool(report['issues']))
