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
        need(len(pages) == 22, "expected 22 pages in this edition")
        need(toc.get('References') == 9, "references should start on page 9")
        need(toc.get('6 Discussion and Conclusion') == 8 and [toc.get(k) for k in ('3 Evaluation Methods','4 Forecast Comparisons','5 Warnings and Shared Outages')] == [3,4,5] and toc.get("Acknowledgments") == 8, "main text")
        need([x[1] for x in doc.get_toc() if x[0]==1 and re.match(r'^\d+ ',x[1])] == ['1 Introduction','2 The SpaceWx-Bench Protocol','3 Evaluation Methods','4 Forecast Comparisons','5 Warnings and Shared Outages','6 Discussion and Conclusion'], "six sections")
        need([2, '6.5 Conclusion', 8] in doc.get_toc(),'conclusion')
        need(toc.get('A Forecast Calendars and Data Access') == 10, "appendix start")
        need([s[0] for s in toc if re.match('^[A-J] ',s)] == list('ABCDEFGHIJ'), "appendix sequence")
        need('Corresponding author' in pages[0], "correspondence marker")
        need('Use of Generative AI' in main and 'Codex' in main, "disclosure")
        need('??' not in whole and '\ufffd' not in whole, "unresolved or invalid text")
        need(not any(ch in whole for ch in ('\u2014','\u2015')), "prose dash")
        captions = {}
        for name, count in [('Figure',7),('Table',28)]:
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
        references = re.findall(r'(?m)^\[(\d+)\]', pages[8] if len(pages)>8 else '')
        need(list(map(int,references)) == list(range(1,56)), "bibliography")
        extra = [(k,i+1) for i,t in enumerate(pages) for k in re.findall(r'(?m)^Table (S[123]):',t)]
        need(sorted(extra)==[("S1",20),("S2",11),("S3",19)], "supplementary tables")
        compact=normalized(whole).replace('−','-').replace(' ','')
        for term in ('419','304','67,028','24,089','23,489','9,648','263 of 585','24 of 70',
                    '104 storms','20.75','1,080','897','0.044433','0.044378','0.044695','0.044683',
                    '33 of 662','27 of 542','580 of 1,190','127','7,841'):
            need(term in main, "missing body anchor "+term)
        for term in ('2,287','2,279','0.043769','0.043923','[-1.325,1.077]','[-0.747,0.710]',
                     '+0.016[-1.325,1.077]','+0.117[-0.747,0.710]','+0.154[-0.183,0.565]',
                     '4.369873','22.430920','101.140010','94,797,086','45,189,129','3.72%',
                     '0.000148','287,840','0.044416','0.045003','[0.175,0.943]','0.045186'):
            need(term in compact,"missing quantitative anchor "+term)
        need('439preserve' not in compact and '535draws' not in compact, 'annual result without vintage')
        lines = [(n, normalized(l)) for n,txt in enumerate(pages,1) for l in txt.splitlines()]
        cmd_pages = []
        for idx,cmd in enumerate(COMMANDS):
            matches = [n for n,l in lines if l==cmd]
            need(len(matches)==1 and (matches[0]==toc.get('F Reproduction Guide',99) if idx<2 else matches[0]>=toc.get('F Reproduction Guide',99)),
                 "missing, split or misplaced command "+cmd)
            cmd_pages.extend(matches)
        need(cmd_pages==[16]*13, 'all 13 commands in Appendix F')
        need(cmd_pages==sorted(cmd_pages), "command order")
        need(toc.get('H Solar Images at the Forecast Deadline')==17,'solar appendix')
        need(captions['Table'][23:]==[(24,18),(25,19),(26,21),(27,22),(28,22)], 'image evaluation tables')
        for n,terms in {
            1:['Lower forecast error does not necessarily translate into earlier warnings.', 'Accuracy-focused benchmarks', 'To bridge this gap', '120 entries', '104 storms', '1,080', '897'],
            2:['D5','D6','SUVI','LASCO','R3'],
            3:['Image track','fallback','28-day','target'],
            4:['580 of 1,190','263 of 585','0/78','0.154','0.497'],
            5:['28 of 65','0.610 to 0.007','9.934','9.783','no days in common'],
            6:['1,080','897','104 storms','13','23','68'],
            7:['33 of 662','27 of 542','999','43','264','1,080'],
            8:['Brier','deadlines','starter','R1','R3'],
            11:['Annual','Frozen','2,287','2,279','0/78','56-day','17','14-day'],
            17:['87 to 120 entries','SUVI','GOES-18'],
            18:['Surya','10.793','0.035166','0.034465','11.038','10.421','28'],
            19:['0.235','0.144','1.000','0.034961','0.036113','0.001153','0.034795','10.167','10.062','7.004','10.055','12.884','1,004','981','968','946'],
            20:['0.045186','0.06369','0.10350','1,251','1,302','4,616','2,502','986','268,266,536','0.09017']
        }.items():
            for token in terms:
                need(token in normalized(pages[n-1].replace('warn-\nings','warnings')),f'page {n} anchor {token}')
        service=normalized(" ".join(pages[16:])).replace(' ', '').replace('−','-')
        for t in ('11.708','10.961','35.5','23.5','0.071','3,260','9,780','[-0.166,0.042]',
                  '[-0.367,0.006]','[-0.558,0.093]','10.432','10.458','10.421','0.450','0.003'):
            need(t in service,'solar result '+t)
        for endpoints in ('[-0.339,+0.041]','[+0.000110,+0.002411]','[-3,+3]','[-11,+12]',
                        '[-0.35236,+0.03050]','[-0.21898,-0.05861]','[-0.25503,-0.04238]',
                        '[+0.000508,+0.001512]','[-0.000127,+0.001754]','[-0.000061,+0.001746]',
                        '[-5,+8]','[-3,+1]','[-9,+1]','[-7,+8]','[-21,-7]'):
            need(endpoints in service, "missing image interval "+endpoints)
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
        for needle,section in [('SpaceWx-Bench-Frozen.zip','main'), ('SpaceWx-Bench-Images.zip','main'),
                               ('SpaceWx-Bench-ML.zip','main'), ('SpaceWx-Bench-Start.zip','main'),
                               ('SpaceWx-Bench-Start.zip','app'),('SpaceWx-Wind-PSP.zip','app'),
                               ('/snapshot.py','app'), ('/docs/ACCESS.md','main')]:
            need(any((n<=8 if section=='main' else n>=10) and u.endswith(needle)
                     for n,u in links), 'link '+needle+' in '+section)
        need(any(n==16 and u.endswith('/tree/5caf0ab2cb59b592a3cd5638f9dd05d48aafbc3b') for n,u in links), 'community release')
        need(all('/5caf0ab2cb59b592a3cd5638f9dd05d48aafbc3b/' in u for n,u in links if 'raw.githubusercontent.com/zubin-zhou/' in u and u.endswith('.zip') and not u.endswith('/kits/SpaceWx-Bench-Physics.zip')), 'paper reproduction pin')
        kit_links=[(n,u) for n,u in links if u.endswith('/kits/SpaceWx-Bench-Physics.zip')]
        need(len(kit_links)==1 and kit_links[0][0]==22 and re.fullmatch(r'https://raw\.githubusercontent\.com/zubin-zhou/SpaceWx-Bench/(?!0{40})[a-f0-9]{40}/kits/SpaceWx-Bench-Physics\.zip',kit_links[0][1]),'pinned physics supplement')
        need('python run.py --out results' in normalized(pages[21]),'physics replay command')
        need(any(n==8 and 'real-time-solar-wind-and-noaas-dscovr-satellite' in u for n,u in links),'L1 transit time')
        need(all(any(n==21 and p in u for n,u in links) for p in ('2011SW000748','808/1/29','s11207-014-0529-3','2201.03545')), 'solar references')
        need(any(n==22 and 'jsoc.stanford.edu' in u for n,u in links), 'source records')
        need(any('b99bb0e9e0ce697c9ed93e26d37a0cae77edb1db/kits/SpaceWx-R1-Wind.zip' in u for n,u in links), 'wind comparison pin')
        need(toc.get('I Active Regions and Radio Flux')==21 and toc.get('J Model Selection and Warning Sensitivity')==21,'physics appendices')
        checks={1:['5.8%', '44','981'],4:['44candidates','76of120'],5:['9.354','[-0.772,-0.396]','331','[-0.508,0.189]'],
                8:['268,266,536','-0.429','15to60minutes'],21:['16,728','13.13','0.938','9.947','[-0.418,-0.182]','[-0.936,-0.484]','[-0.623,-0.225]','[0.219,0.916]','[-0.037,0.748]','[0.064,0.539]','[0.120,0.601]'],
                22:['[-471,-63]','[-843,30]','[-17,4]','96endpoints','21issues','354','279','1,207','1,719','0.035295','0.034780','[-1,16]','[0,6]']}
        for n,terms in checks.items():
            page=normalized(pages[n-1]).replace('−','-').replace(' ','')
            for term in terms:need(term in page,f'physics anchor {n} {term}')
        need(any(n==8 and 'AEDst_version_def_v2.pdf' in u for n,u in links), 'Dst version guide')
        need('two-hour cutoff limits observation times' in normalized(whole), 'observation cutoff')
        for example in ('python run.py --out results', '--bounds --train', '--all-pairs'):
            need(example in normalized(pages[15]), 'image or roster invocation '+example)
        need(any(n==20 and 'soho.nascom.nasa.gov/data/REPROCESSING/' in u for n,u in links), 'C2 archive')
        for num,pg in captions['Figure']:
            txt=normalized(pages[pg-1])
            labels={1:['29 storms','30 storms','35 repeats','26 repeats','104 storms','23 warned by both','68 by neither','7 gained','6 lost','+1 storm'],
                    2:['Multimodal inputs','Fixed forecast calendar','Decision replays','Shared outages',
                       'Wind MFI','OMNI2','PSP','SolO','GFZ Kp','SUVI','Canadian F10.7',
                       'Proxy / OMNI','127 false alarms','no threshold','quiet days','SHARP','LASCO C2',
                       'DONKI','NYISO','NHC','28 Oct','first hit'],
                    3:['87 entries','120 entries','1.06','0.154','0.497'],
                    4:['Observed minus Direct27','SUVI ConvNeXt-T','HMI flux only','−0.580','−0.216','+0.013','893 issues','981 issues'],
                    7:['13 input additions','LightGBM','ridge'],
                    5:['231','1,080','Ridge','LSTM'],
                    6:['Radio-flux error','Flare days warned','SUVI','22']}
            for label in labels.get(num,[]):
                need(label in txt,f'figure {num} text: {label}')
        font_count=len(fonts)
    if log:
        text=log.read_text(encoding='utf8',errors='replace')
        need('main.pdf (22 pages' in text,'incomplete compilation')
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
