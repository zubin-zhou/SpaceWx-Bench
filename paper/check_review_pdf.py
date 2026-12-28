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

TITLE = "SpaceWx-Bench: A Multimodal Benchmark for Space Weather Forecasting and Warning under Operational Constraints"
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
        need(len(pages) == 21, "expected 21 pages in this edition")
        need(toc.get('References') == 9, "references should start on page 9")
        need(toc.get('6 Discussion and Conclusion') == 8 and [toc.get(k) for k in ('3 Evaluation Methods','4 Forecast Comparisons','5 Warnings and Shared Outages')] == [3,4,5] and toc.get("Acknowledgments") == 8, "main text")
        need([x[1] for x in doc.get_toc() if x[0]==1 and re.match(r'^\d+ ',x[1])] == ['1 Introduction','2 The SpaceWx-Bench Protocol','3 Evaluation Methods','4 Forecast Comparisons','5 Warnings and Shared Outages','6 Discussion and Conclusion'], "six sections")
        need([2, '6.4 Conclusion', 8] in doc.get_toc(),'conclusion')
        need(toc.get('A Forecast Calendars and Data Access') == 11, "appendix start")
        need([s[0] for s in toc if re.match('^[A-J] ',s)] == list('ABCDEFG'), "appendix sequence")
        need('Corresponding author' in pages[0], "correspondence marker")
        need('Use of Generative AI' in main and 'Codex' in main, "disclosure")
        need('??' not in whole and '\ufffd' not in whole, "unresolved or invalid text")
        need(not any(ch in whole for ch in ('\u2014','\u2015')), "prose dash")
        captions = {}
        for name, count in [('Figure',6),('Table',26)]:
            found = [(int(k),i+1) for i,txt in enumerate([t.replace('Table 2A:', 'Table 2:') for t in pages])
                     for k in re.findall(r'(?m)^' + name + r' (\d+):',txt)]
            captions[name] = found
            if name == 'Table':
                need([(k,i+1) for i,t in enumerate(pages) for k in re.findall(r'(?m)^Table (2[AB]):',t)] == [('2A',3),('2B',3)],'protocol and benchmark panels')
            need([k for k,n in found] == list(range(1,count+1)), name+" sequence")
            if name == 'Figure':
                need(all((n<=8)==(k<=5) for k,n in found), "figure outside main text")
            else:
                need(all((k<=9)==(n<=8) for k,n in found), "table section")
        references = re.findall(r'(?m)^\[(\d+)\]', '\n'.join(pages[8:10]) if len(pages)>8 else '')
        need(list(map(int,references)) == list(range(1,56)), "bibliography")
        extra = [(k,i+1) for i,t in enumerate(pages) for k in re.findall(r'(?m)^Table (S[123]):',t)]
        need(not extra, "supplementary tables")
        compact=normalized(whole).replace('−','-').replace(' ','')
        for term in ('104 storms','1,080','897','33 of 662','27 of 542','63 to 264','5.8%','120 model entries'):
            need(term in main, "missing body anchor "+term)
        for term in ('2,287','2,279','4.369873','22.430920','101.140010','268,266,536','0.580','0.297'):
            need(term in compact,"missing quantitative anchor "+term)
        need([2, '6.3 Limitations and Future Work', 8] in doc.get_toc(), 'limitations')
        lines = [(n, normalized(l)) for n,txt in enumerate(pages,1) for l in txt.splitlines()]
        cmd_pages = []
        for idx,cmd in enumerate(COMMANDS):
            matches = [n for n,l in lines if l==cmd]
            need(len(matches)==1 and matches[0]==21, "missing or misplaced command "+cmd)
            cmd_pages.extend(matches)
        need(sum(normalized(line)=='python run.py --out results' for line in pages[20].splitlines()) == 1, 'standalone replay command')
        need(cmd_pages==sorted(cmd_pages), "command order")
        need(toc.get('G Reproduction Guide')==21,'reproduction guide')
        need(toc.get('F Solar Images at the Forecast Deadline')==18,'solar appendix')
        need(captions['Table'][23:]==[(24,19),(25,20),(26,21)], 'image evaluation tables')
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
                if link['kind'] in (fitz.LINK_GOTO,fitz.LINK_NAMED):
                    need(0<=link.get('page',-1)<len(doc), f"page {n} broken internal link")
        need(fonts and all(k and doc.extract_font(k)[3] for k in fonts),"unembedded font")
        for needle,section in [('SpaceWx-Bench-Frozen.zip','app'), ('SpaceWx-Bench-Images.zip','app'),
                               ('SpaceWx-Bench-ML.zip','app'), ('SpaceWx-Bench-Start.zip','app'),
                               ('SpaceWx-Bench-Start.zip','main'),('SpaceWx-Wind-PSP.zip','app'),
                               ('/snapshot.py','app'), ('/docs/ACCESS.md','app')]:
            need(any((n<=8 if section=='main' else n>=11) and u.endswith(needle)
                     for n,u in links), 'link '+needle+' in '+section)
        need({n for n,u in links if u.endswith('/blob/717c1f1979f293c4c5f6098743a232cee3f1e42f/docs/REPLAY-MAP.md')}=={1,21}, 'community release')
        need(all('/717c1f1979f293c4c5f6098743a232cee3f1e42f/' in u for n,u in links if 'raw.githubusercontent.com/zubin-zhou/' in u and u.endswith('.zip')), 'paper reproduction pin')
        kit_links=[(n,u) for n,u in links if u.endswith('/kits/SpaceWx-Bench-Physics.zip')]
        need(len(kit_links)==1 and kit_links[0][0]==21 and re.fullmatch(r'https://raw\.githubusercontent\.com/zubin-zhou/SpaceWx-Bench/(?!0{40})[a-f0-9]{40}/kits/SpaceWx-Bench-Physics\.zip',kit_links[0][1]),'pinned physics supplement')
        need('python run.py --out results' in normalized(pages[20]),'physics replay command')
        for page, suffix in ((7, '/paper/table8a/README.md'), (8, '/AEDst_version_def_v4.pdf'),
                             (21, '/kits/SpaceWx-Bench-Checks.zip'), (21, '/kits/SpaceWx-Quickstart.zip'), (21, '/docs/PHYSICS.md'), (11, '/PROVIDERS.md'), (21, '/docs/AIA.md'),
                             (11, '/docs/DATA_CARD.md'), (16, '/kits/SpaceWx-R1-Wind.zip')):
            need(any(n == page and u.endswith(suffix) for n,u in links), 'source link '+suffix)
        need(any('717c1f1979f293c4c5f6098743a232cee3f1e42f/kits/SpaceWx-R1-Wind.zip' in u for n,u in links), 'wind pin')
        for num, n in captions['Figure']:
            txt = normalized(pages[n-1])
            labels={1:['104'], 2:['SUVI','28 Oct','No warning'],
                    3:['87 entries','120 entries','1.06'],
                    4:['Observed minus Direct27','SUVI ConvNeXt-T','HMI flux only','−0.580','−0.216','+0.013','893 issues','981 issues'],
                    5:['231','1,080','Ridge','LSTM'],
                    6:['Radio-flux error','Flare days warned','SUVI','22']}
            for label in labels.get(num,[]):
                need(label in txt,f'figure {num} text: {label}')
        for value in ('0.154', '0.497'):
            need(value in normalized(pages[3]), 'Section 4 text: '+value)
        font_count=len(fonts)
    if log:
        text=log.read_text(encoding='utf8',errors='replace')
        need('main.pdf (21 pages' in text,'incomplete compilation')
        for pattern in [r"Overfull \\[hv]box",r"Missing character:",r"undefined (?:references|citations)",
                        r'(?:Citation|Reference) .+ undefined',r'^! ',r'Label\(s\) may have changed']:
            need(not re.search(pattern,text,re.M|re.I),'compile log '+pattern)
    return dict(pdf_sha256=hashlib.sha256(data).hexdigest(),pages=len(pages),
                references_page=toc.get('References'),appendix_page=toc.get('A Forecast Calendars and Data Access'),
                figures=len(captions['Figure']),tables=len(captions['Table'])+1+len(extra),supplement=extra,table_panels={'2A':3,'2B':3},references=len(references),
                embedded_font_check_count=font_count,command_pages=cmd_pages,
                physics_links=kit_links,checked_log=bool(log),issues=issues,result="inspect" if issues else "pass")


if __name__ == '__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pdf',type=Path)
    ap.add_argument('--log',type=Path)
    args=ap.parse_args()
    report=inspect(args.pdf,args.log)
    print(json.dumps(report,indent=2))
    raise SystemExit(bool(report['issues']))
