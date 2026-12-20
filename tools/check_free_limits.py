#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يفتح صفحة السعر الرسمية لكل أداة ويقارنها بالكلام المنشور في صفحتها.

الفكرة: تاريخ «آخر تحقق» في صفحة الأداة بلا قيمة لو مفيش حاجة بتراجعه.
السكربت ده مش بيكتب محتوى ومش بيخمّن أرقام: بيقول بس إن الاقتباس اللي في
الصفحة لسه موجود في المصدر ولا لأ، أو إن المصدر مش راضي يفتح. القرار بعده
لبني آدم أو لوكيل بيقرا التقرير.

المخرجات: data/free-limits-check.json
"""
import json, os, re, sys, urllib.request, datetime

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, 'tools', 'free_limits_sources.json')
OUT = os.path.join(HERE, 'data', 'free-limits-check.json')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/122.0 Safari/537.36')

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en,ar'})
    with urllib.request.urlopen(req, timeout=25) as r:
        raw = r.read(3_000_000)
        try:
            return raw.decode('utf-8', 'replace')
        except Exception:
            return raw.decode('latin-1', 'replace')

def norm(t):
    t = re.sub(r'<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', t).strip().lower()

def main():
    sources = json.load(open(SRC, encoding='utf-8'))
    out = {'checked_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'tools': {}}
    problems = []
    for page, info in sorted(sources.items()):
        url = info.get('source')
        entry = {'source': url, 'status': 'unreachable', 'missing': [], 'found': []}
        if not url:
            entry['status'] = 'no_source'
        else:
            try:
                text = norm(fetch(url))
            except Exception as e:
                entry['status'] = 'unreachable'
                entry['error'] = type(e).__name__
                text = None
            if text is not None:
                quotes = [q for q in (info.get('quotes') or []) if q.strip()]
                missing = [q for q in quotes if norm(q) not in text]
                entry['found'] = [q for q in quotes if q not in missing]
                entry['missing'] = missing
                entry['status'] = 'quote_missing' if missing else ('no_quotes' if not quotes else 'ok')
        out['tools'][page] = entry
        if entry['status'] in ('quote_missing', 'unreachable'):
            problems.append((page, entry['status']))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('checked %d tool pages at %s' % (len(sources), out['checked_at']))
    for page, status in problems:
        print('  %-24s %s' % (page, status))
    if not problems:
        print('  كل الاقتباسات لسه موجودة في مصادرها')
    return 0

if __name__ == '__main__':
    sys.exit(main())
