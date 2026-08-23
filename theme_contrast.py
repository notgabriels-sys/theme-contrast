#!/usr/bin/env python3
"""
theme-contrast — check a colour theme against WCAG contrast floors.

No dependencies. Python 3.8+.

    python3 theme_contrast.py mytheme.css
    python3 theme_contrast.py themes/*.json --min-body 7 --min-syntax 4.5
    python3 theme_contrast.py palette.json --format json
    python3 theme_contrast.py themes/ --quiet && echo "all themes pass"

Reads:
  .css   — custom properties in any :root / .theme-dark block
  .json  — VS Code colour themes, or {"name": {"colors": {...}}} palette maps
  .toml  — key = "#rrggbb" pairs
  .theme — btop-style  theme[key]="#rrggbb"
  .sh    — shell files containing hex colours in KEY=... form

Exit code is 0 when everything passes, 1 when anything fails — so it works in CI.
"""
import sys, os, re, json, glob, argparse

# ---------- colour maths (WCAG 2.1) ----------

def parse_hex(s):
    s = s.strip().lstrip('#')
    if len(s) == 3:
        s = ''.join(c * 2 for c in s)
    if len(s) == 8:          # #rrggbbaa — ignore alpha for contrast
        s = s[:6]
    if len(s) != 6 or not re.fullmatch(r'[0-9a-fA-F]{6}', s):
        return None
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))

def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def luminance(rgb):
    r, g, b = (_lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)

# ---------- extracting colours from files ----------

HEX = r'#(?:[0-9a-fA-F]{3,8})\b'

def from_css(text):
    out = {}
    for name, val in re.findall(r'(--[\w-]+)\s*:\s*([^;]+);', text):
        m = re.search(HEX, val)
        if m and parse_hex(m.group(0)):
            out[name] = parse_hex(m.group(0))
    return out

def from_json(text):
    try:
        data = json.loads(text)
    except Exception:
        return {}
    out = {}
    def walk(obj, prefix=''):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, f'{prefix}{k}.' if prefix else f'{k}.')
        elif isinstance(obj, str):
            rgb = parse_hex(obj)
            if rgb:
                out[prefix.rstrip('.')] = rgb
    walk(data)
    return out

def from_kv(text):
    """toml / btop / shell — anything shaped like key ... #hex"""
    out = {}
    for line in text.splitlines():
        if line.strip().startswith('#') and '=' not in line:
            continue                              # a comment, not a colour
        m = re.search(r'([\w\[\]\-\.]+)\s*=\s*"?\'?(' + HEX + ')', line)
        if m and parse_hex(m.group(2)):
            out[m.group(1).strip('[]"\'')] = parse_hex(m.group(2))
    return out

def extract(path):
    text = open(path, encoding='utf-8', errors='replace').read()
    ext = os.path.splitext(path)[1].lower()
    if ext == '.css':   return from_css(text)
    if ext == '.json':  return from_json(text)
    if ext in ('.toml', '.theme', '.sh', '.conf', '.ini'): return from_kv(text)
    # unknown extension: try everything, keep whichever found most
    best = {}
    for fn in (from_css, from_json, from_kv):
        got = fn(text)
        if len(got) > len(best):
            best = got
    return best

# ---------- deciding what to compare against what ----------

# A colour only needs text contrast if it is actually used as text or as a mark.
# Surfaces, fills and hover states are compared against nothing — checking them
# against the background is meaningless and produces false failures.
SKIP_HINTS = ('background', 'bg', 'surface', 'canvas', 'page', 'fill', 'overlay',
              'shadow', 'gradient', 'hover', 'active', 'selected', 'selection',
              'highlight-bg', 'meter', 'track', 'titlebar', 'scrollbar', 'grid',
              'code-background', 'tag-background', 'row-alt', 'stripe', 'backdrop',
              # decorative separators: WCAG does not require contrast for these
              'divider', 'hr-', 'hr_', 'rule', 'guide', 'separator', 'hair',
              # elevated / recessed surfaces are still surfaces
              'raised', 'elevated', 'card', 'panel', 'sunken', 'well', 'sheet',
              'tint', 'veil', 'mask', 'popover', 'tooltip-bg', 'menu-bg', 'input-bg')

# WCAG 1.4.11: non-text UI parts that must be identifiable need 3:1.
UI_HINTS   = ('border', 'outline', 'ring', 'icon', 'indicator', 'checkbox',
              'caret', 'cursor', 'handle', 'thumb')

DIM_HINTS  = ('comment', 'muted', 'mute', 'faint', 'inactive', 'disabled', 'dim',
              'subtle', 'placeholder')

# Accents, links, status and syntax colours are AA text: 4.5:1, not 7:1.
ACCENT_HINTS = ('accent', 'link', 'error', 'warning', 'success', 'danger', 'info',
                'tag', 'heading', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
                'keyword', 'string', 'function', 'property', 'operator', 'value',
                'constant', 'number', 'class', 'variable', 'attribute', 'red',
                'green', 'yellow', 'blue', 'magenta', 'cyan', 'orange', 'purple')

# Only these are held to the AAA body floor.
BODY_HINTS = ('text-normal', 'foreground', 'main_fg', 'ink', 'body', 'text')

BG_PREFERRED = ('--bg', '--background-primary', '--chart-bg', 'editor.background',
                'colors.bg', 'main_bg', 'bg', 'background', 'base00')

def pick_background(colors):
    lowered = {k.lower(): k for k in colors}
    for hint in BG_PREFERRED:
        for lk, orig in lowered.items():
            if lk == hint or lk.endswith('.' + hint):
                return orig, colors[orig]
    # fall back to the darkest colour present
    if not colors:
        return None, None
    k = min(colors, key=lambda k: luminance(colors[k]))
    return k, colors[k]

def classify(name):
    """skip | dim | accent | ui | body — order matters, most specific first."""
    n = name.lower()
    if any(h in n for h in SKIP_HINTS):   return 'skip'
    if any(h in n for h in DIM_HINTS):    return 'dim'
    if any(h in n for h in ACCENT_HINTS): return 'accent'
    if any(h in n for h in UI_HINTS):     return 'ui'
    if any(h in n for h in BODY_HINTS):   return 'body'
    return 'accent'

def check(path, floors):
    colors = extract(path)
    bg_name, bg = pick_background(colors)
    if bg is None:
        return {'file': path, 'error': 'no colours found'}
    rows = []
    for name, rgb in sorted(colors.items()):
        if name == bg_name or rgb == bg:
            continue
        kind = classify(name)
        if kind == 'skip':
            continue
        need = floors[kind]
        ratio = contrast(rgb, bg)
        rows.append({'name': name, 'kind': kind, 'ratio': round(ratio, 2),
                     'need': need, 'pass': ratio >= need})
    return {'file': path, 'background': bg_name, 'checked': len(rows),
            'skipped': len(colors) - 1 - len(rows),
            'failures': [r for r in rows if not r['pass']], 'rows': rows}

# ---------- output ----------

def human(res, verbose):
    if 'error' in res:
        return f"  {res['file']}: {res['error']}"
    fails = res['failures']
    head = f"{'FAIL' if fails else 'pass'}  {res['file']}  " \
           f"({res['checked']} checked, {res.get('skipped',0)} surfaces skipped, vs {res['background']})"
    lines = [head]
    show = fails if not verbose else res['rows']
    for r in show:
        mark = '✗' if not r['pass'] else '·'
        lines.append(f"    {mark} {r['name']:<38} {r['ratio']:>6.2f}:1   needs {r['need']}  [{r['kind']}]")
    return '\n'.join(lines)

def main(argv=None):
    ap = argparse.ArgumentParser(
        prog='theme-contrast',
        description='Check theme colours against WCAG contrast floors.')
    ap.add_argument('paths', nargs='+', help='files, globs, or directories')
    ap.add_argument('--min-body', type=float, default=7.0,
                    help='floor for body/foreground text (default 7.0, WCAG AAA)')
    ap.add_argument('--min-syntax', type=float, default=4.5,
                    help='floor for accents and syntax colours (default 4.5, WCAG AA)')
    ap.add_argument('--min-dim', type=float, default=3.5,
                    help='floor for comments and muted text (default 3.5)')
    ap.add_argument('--min-ui', type=float, default=3.0,
                    help='floor for borders, icons and other non-text UI (default 3.0, WCAG 1.4.11)')
    ap.add_argument('--format', choices=['text', 'json'], default='text')
    ap.add_argument('-v', '--verbose', action='store_true', help='show passing colours too')
    ap.add_argument('-q', '--quiet', action='store_true', help='print nothing, just set exit code')
    a = ap.parse_args(argv)

    floors = {'body': a.min_body, 'accent': a.min_syntax,
              'dim': a.min_dim, 'ui': a.min_ui}

    files = []
    for p in a.paths:
        if os.path.isdir(p):
            for ext in ('css', 'json', 'toml', 'theme', 'sh'):
                files += sorted(glob.glob(os.path.join(p, '**', f'*.{ext}'), recursive=True))
        else:
            files += sorted(glob.glob(p)) or [p]
    files = [f for f in files if os.path.isfile(f)]
    if not files:
        print('no files matched', file=sys.stderr)
        return 2

    results = [check(f, floors) for f in files]
    bad = sum(1 for r in results if r.get('failures') or 'error' in r)

    if a.format == 'json':
        if not a.quiet:
            print(json.dumps(results, indent=2))
    elif not a.quiet:
        for r in results:
            print(human(r, a.verbose))
        total = sum(r.get('checked', 0) for r in results)
        nfail = sum(len(r.get('failures', [])) for r in results)
        print(f"\n{len(files)} file(s), {total} colours checked, {nfail} below floor.")
        if nfail:
            print("Floors: body %.1f · accent %.1f · dim %.1f · ui %.1f  (override with --min-*)"
                  % (a.min_body, a.min_syntax, a.min_dim, a.min_ui))
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main())
