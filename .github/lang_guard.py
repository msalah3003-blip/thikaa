#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Language guard.

Every page on these sites carries a language button and the alternate tags that
tell a search engine which pages are the same article in another language.

This script only ever adds those two things to a page that is missing them. It
never touches the article text, the title, the description or an image. It is
idempotent: a page that already has the button and the tags is left alone.
"""
import fnmatch
import os
import re
import subprocess
import sys

STYLE = ('padding:10px 16px;font:14px/1.6 system-ui,sans-serif;text-align:center;'
         'background:#eef3f5;color:#1a1a1a;border-bottom:1px solid #dbe4e8')
NOT_YET_AR = '<span style="color:#5a6b70">النسخة الإنجليزية لسه مش موجودة</span>'
NOT_YET_EN = '<span style="color:#5a6b70">النسخة العربية لسه مش موجودة</span>'
SKIP_NAMES = ('404.html',)
SKIP_DIRS = ('.git', '.github', 'node_modules', '.jekyll-cache')

SKIP_FILE = '.github/lang-guard-skip.txt'
GENERATED_MARK = '<meta name="ow-generated"'


def site_base():
    repo = os.environ.get('GITHUB_REPOSITORY', '')
    name = repo.split('/')[-1]
    if not name:
        try:
            url = subprocess.check_output(['git', 'remote', 'get-url', 'origin'],
                                          stderr=subprocess.DEVNULL).decode('utf-8').strip()
        except Exception:
            url = ''
        name = url.rstrip('/').split('/')[-1]
        if name.endswith('.git'):
            name = name[:-4]
        if not name:
            sys.exit('lang_guard: cannot tell which repository this is. Set '
                     'GITHUB_REPOSITORY, or run inside a clone that has an origin remote.')
    if name.endswith('.github.io'):
        return 'https://msalah3003-blip.github.io/'
    return 'https://msalah3003-blip.github.io/%s/' % name


def skip_list(root):
    """Paths the guard must leave alone, one glob per line in SKIP_FILE."""
    out = []
    try:
        with open(os.path.join(root, SKIP_FILE), 'r', encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith('#'):
                    out.append(line)
    except OSError:
        pass
    return out


def is_generated(text):
    """A page whose generator marked it as built from data, not written."""
    return GENERATED_MARK in text.lower()


def html_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            if not fn.endswith('.html'):
                continue
            if fn in SKIP_NAMES or fn.startswith('_'):
                continue
            yield os.path.relpath(os.path.join(dirpath, fn), root).replace(os.sep, '/')


def twin_of(path, present):
    """The page that is the same content in the other language.

    The twin can sit in several places: en/<path>, <dir>/en/<rest>, and also
    <dir>/<rest>/en/index.html, which is how portfolio/services and portfolio/en/services
    both exist in the hub. Try removing an en/ar segment first, then inserting one
    at every position, nearest position last so the most local match wins.
    """
    parts = path.split('/')
    dirs = parts[:-1]
    cands = []
    if 'en' in dirs:
        i = dirs.index('en')
        cands.append('/'.join(parts[:i] + parts[i + 1:]))
    if 'ar' in dirs:
        i = dirs.index('ar')
        cands.append('/'.join(parts[:i] + parts[i + 1:]))
    if not cands:
        for lang in ('en', 'ar'):
            for i in range(len(parts), -1, -1):
                cands.append('/'.join(parts[:i] + [lang] + parts[i:]))
    for c in cands:
        if c in present:
            return c
    return None


def is_redirect(root, path):
    """A redirect stub is not a twin: it sends the reader somewhere else."""
    try:
        with open(os.path.join(root, path), 'r', encoding='utf-8', errors='replace') as fh:
            t = fh.read()
    except OSError:
        return False
    return bool(re.search(r'<meta[^>]+http-equiv=["\']refresh', t, re.I))


def bar(lang, twin, base):
    if lang == 'en':
        if twin:
            left = '<a href="%s%s?lang=ar" hreflang="ar" lang="ar">العربية</a> · ' % (base, twin)
            right = ''
        else:
            left, right = '', ' · ' + NOT_YET_EN
        return ('<nav class="ow-lang" aria-label="Language" dir="ltr" style="%s">%s'
                '<span class="ow-lang-on" aria-current="true" style="font-weight:700">English</span>%s</nav>'
                % (STYLE, left, right))
    if twin:
        right = '<a href="%s%s?lang=en" hreflang="en" lang="en">English</a>' % (base, twin)
    else:
        right = NOT_YET_AR
    return ('<nav class="ow-lang" aria-label="Language" dir="rtl" style="%s">'
            '<span class="ow-lang-on" aria-current="true" style="font-weight:700">العربية</span> · %s</nav>'
            % (STYLE, right))


def alternates(path, lang, twin, base):
    self_url = base + path
    out = []
    if twin:
        other = 'en' if lang != 'en' else 'ar'
        out.append('<link rel="alternate" hreflang="%s" href="%s">' % (lang, self_url))
        out.append('<link rel="alternate" hreflang="%s" href="%s%s">' % (other, base, twin))
    else:
        out.append('<link rel="alternate" hreflang="%s" href="%s">' % (lang, self_url))
    out.append('<link rel="alternate" hreflang="x-default" href="%s">' % self_url)
    return '\n'.join(out)


def head_anchor(text):
    for pattern in (r'<link rel="canonical" href="[^"]*">[ \t]*\n',
                    r'<link rel="canonical" href="[^"]*">',
                    r'</title>[ \t]*\n',
                    r'</title>',
                    r'<meta charset="[^"]*">[ \t]*\n'):
        m = re.search(pattern, text, re.I)
        if m:
            return m
    return None


def patch(text, path, twin, base):
    lang_m = re.search(r'<html[^>]*\blang="([a-zA-Z-]{2,5})"', text)
    if lang_m:
        lang = lang_m.group(1).lower()
        lang = 'en' if lang.startswith('en') else ('ar' if lang.startswith('ar') else lang)
    else:
        segs = path.split('/')[:-1]
        lang = 'en' if 'en' in segs else 'ar'
    if lang not in ('ar', 'en'):
        return text, []
    if re.search(r'<meta[^>]+http-equiv=["\']refresh', text, re.I):
        return text, []
    if re.search(r'<meta[^>]+name=["\']robots["\'][^>]*noindex', text, re.I):
        return text, []
    if is_generated(text):
        return text, []
    changed = []
    if 'class="ow-lang"' not in text:
        m = re.search(r'<body[^>]*>', text, re.I)
        if not m:
            return text, changed
        text = text[:m.end()] + '\n' + bar(lang, twin, base) + text[m.end():]
        changed.append('button')
    if 'rel="alternate" hreflang=' not in text:
        m = head_anchor(text)
        if not m:
            return text, changed
        text = text[:m.end()] + alternates(path, lang, twin, base) + '\n' + text[m.end():]
        changed.append('tags')
    return text, changed


def main():
    root = os.getcwd()
    base = site_base()
    skip = skip_list(root)
    all_pages = set(html_files(root))
    generated = sorted(p for p in all_pages
                       if any(fnmatch.fnmatch(p, pat) for pat in skip))
    if generated:
        print('skipped generated pages (%d): %s' % (len(generated), ', '.join(generated)))
    present = all_pages - set(generated)
    touched = []
    for path in sorted(present):
        full = os.path.join(root, path)
        with open(full, 'r', encoding='utf-8', errors='replace') as fh:
            text = fh.read()
        if '<html' not in text.lower():
            continue
        twin = twin_of(path, present)
        new, changed = patch(text, path, twin, base)
        if not changed:
            continue
        with open(full, 'w', encoding='utf-8') as fh:
            fh.write(new)
        touched.append('%s (%s)' % (path, '+'.join(changed)))
    for line in touched:
        print('patched', line)
    print('pages patched:', len(touched))
    return 0


if __name__ == '__main__':
    sys.exit(main())
