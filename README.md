# theme-contrast

Check a colour theme against WCAG contrast floors. One Python file, no dependencies,
exits non-zero on failure so it drops straight into CI.

```bash
python3 theme_contrast.py mytheme.css
python3 theme_contrast.py themes/            # a whole directory
python3 theme_contrast.py themes/ --quiet && echo "all pass"
```

```
pass  themes/Deep Field/theme.css  (38 checked, 26 surfaces skipped, vs --background-primary)

1 file(s), 38 colours checked, 0 below floor.
```

## Why

Most theme "contrast checks" compare every colour to the background, including the
backgrounds — which is meaningless, and buries the two or three colours that genuinely fail
under a wall of false positives.

This tool decides what each colour is **for** before it checks it:

| Role | Floor | Basis |
|---|---|---|
| Body text (`--text-normal`, `foreground`, `ink`) | 7.0:1 | WCAG AAA |
| Accents, links, status, syntax | 4.5:1 | WCAG AA |
| Comments, muted, faint, placeholder | 3.5:1 | readable-but-secondary |
| Borders, icons, checkboxes, carets | 3.0:1 | WCAG 1.4.11 non-text |
| Backgrounds, surfaces, hovers, dividers | *skipped* | nothing to compare against |

Every floor is adjustable: `--min-body`, `--min-syntax`, `--min-dim`, `--min-ui`.

## Formats it reads

| Extension | What it looks for |
|---|---|
| `.css` | `--custom-property: #hex` in any block |
| `.json` | VS Code colour themes, or nested `{"name":{"colors":{…}}}` maps |
| `.toml` | `key = "#hex"` |
| `.theme` | btop-style `theme[key]="#hex"` |
| `.sh` | shell files with `KEY=…#hex` |

Unknown extensions are parsed every way and the richest result wins.

## In CI

```yaml
- run: python3 theme_contrast.py themes/ --quiet
```

Exit code is `0` when everything passes and `1` when anything fails.

## JSON output

```bash
python3 theme_contrast.py themes/ --format json
```

Returns per-file results with every ratio, so you can chart drift over time or fail a build on
a specific colour.

## Accuracy

Contrast is WCAG 2.1 relative luminance. Verified against the reference values:
black on white `21.00`, `#777` on white `4.48`, `#00f` on white `8.59`.

## Where it came from

Long version, with the numbers and the fix:
**[Every one of my 50 themes failed a contrast check](https://notgabriels-sys.github.io/dark-templates-demo/writing/contrast-floors.html)**


Built to check a set of 50 Obsidian themes, and it immediately found four colours below floor
in **every one of them** — faint text, comments and checkbox borders that looked fine by eye.
All fifty were rebuilt with the failing colours lifted until they passed.

Companion tool: [htmlshot](https://github.com/notgabriels-sys/htmlshot) — render HTML to
exact-size PNGs and PDFs with headless Chrome, same zero-dependency approach.

The themes it was built for: [50 dark Claude Code themes](https://github.com/notgabriels-sys/claude-code-50-dark-themes)
(free, MIT) · [live demos of the rest](https://notgabriels-sys.github.io/dark-templates-demo/)

## Licence

MIT.

---

## Gabriel Tools + Code

Part of Gabriel García Alonso's public tool/product ecosystem. Browse the master catalog for related audio tools, repositories, Hologram People soundware, and services:

[Gabriel Tools + Code](https://gabriel-tools-and-code.notgabriels960914.chatgpt.site/)
