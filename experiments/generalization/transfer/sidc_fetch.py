"""Download only fixed historic Ursigrams from the public archive search form."""
import calendar
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import time


def months():
    first = date(2001, 6, 1)
    while first <= date(2026, 9, 1):
        month = (first.month + 2) // 3 * 3
        last = date(first.year, month, calendar.monthrange(first.year, month)[1])
        yield first, last
        first = date.fromordinal(last.toordinal() + 1)


def download(root):
    import requests
    from bs4 import BeautifulSoup

    url = 'https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/'
    root.mkdir(exist_ok=True, parents=True)
    with requests.Session() as channel:
        init = channel.get(url, timeout=(12, 30))
        init.raise_for_status()
        page = BeautifulSoup(init.content, 'html.parser')
        token = page.select_one('input[name="csrfmiddlewaretoken"]')['value']
        product = next(o['value'] for o in page.select('option') if o.text.strip() == 'meu')
        for first, last in months():
            path = root / (str(first) + '.txt')
            side = path.with_suffix('.json')
            if path.exists():
                assert hashlib.sha256(path.read_bytes()).hexdigest() == json.loads(side.read_bytes())['sha256']
                continue
            form = dict(product_type=product, date_begin=str(first), date_end=str(last))
            for attempt in range(3):
                try:
                    time.sleep(1 + 6*attempt)
                    response = channel.post(url, headers={'Referer': url},
                                            data=dict(form, csrfmiddlewaretoken=token),
                                            timeout=(12, 70))
                    if response.status_code in (403, 429):
                        raise RuntimeError('Stop on server restriction')
                    response.raise_for_status()
                    break
                except requests.RequestException:
                    if attempt == 2:
                        raise
            data = response.content
            issued = re.findall(rb'(?m)^:Issued: (.+)$', data)
            if response.url != url or not data.lstrip().startswith(b':Issued:') or len(data) > 3000000:
                raise ValueError(str(first))
            info = dict(url=url, query=form, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                        bulletins=len(issued), retrieved=datetime.now(timezone.utc).isoformat())
            with side.open('x', encoding='utf8') as f:
                json.dump(info, f, indent=2)
            with path.open('xb') as f:
                f.write(data)
            print(first, last, len(data), len(issued), flush=True)


if __name__ == '__main__':
    download(Path(sys.argv[1]))
