"""Build the Phun documentation site into docs/, for GitHub Pages.

The site is static: HTML, one stylesheet and one small script. Its drawings
are the README artwork from .github/readme (the feature banners' moving
drawings and the banner's diagram), cut out of the built SVGs and given a
Daybreak twin, so nothing is redrawn here and no fonts are needed. The command
reference is read from the README's tables.

    python3 .github/site/build.py

GitHub Pages serves docs/ from main, so the output is checked in. The README
artwork workflow runs this after redrawing, and whenever .github/site changes. Page text lives in pages.py.
"""
import colorsys
import hashlib
import html
import math
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
README_ART = os.path.join(REPO, ".github", "readme")
OUT = os.path.join(REPO, "docs")

sys.path.insert(0, README_ART)
from icons import ICONS  # noqa: E402

import pages  # noqa: E402
from pathlib import Path  # noqa: E402

SITE_URL = "https://cloudcake.github.io/phun/"

# The card a shared link shows (og.png, 1200x630, drawn from og-banner.html), described for screen readers.
OG_ALT = (
    "Phun, your pocket-sized dev playground, now with Laravel Rust support: every app at its own .test "
    "address over trusted HTTPS, with vulnerability scans, architecture handbooks, live request graphs "
    "and AI agents built in."
)
GITHUB = "https://github.com/cloudcake/phun"
RELEASES = GITHUB + "/releases/latest"
DISCUSSIONS = GITHUB + "/discussions"



# ── Daybreak twins of the artwork ────────────────────────────────────────
def _hsl(hexcol):
    h = hexcol.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    return hh * 360, ss * 100, ll * 100


def _hex(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360, l / 100, s / 100)
    return "#{:02x}{:02x}{:02x}".format(round(r * 255), round(g * 255), round(b * 255))


# The README palette (art.py) and its Daybreak counterpart, after the app's
# light tokens: cards turn white on a pale ground, text turns dark, and the
# accents deepen to keep their contrast.
LIGHT = {
    "#0f1117": _hex(220, 20, 97),    # BG
    "#0c0e13": _hex(220, 16, 95),    # TILE
    "#171a21": "#ffffff",            # CARD
    "#13151b": _hex(220, 16, 95),    # INSET
    "#262a33": _hex(223, 14, 87),    # BORDER
    "#363a45": _hex(223, 12, 76),    # LINE
    "#5a6172": _hex(220, 9, 56),     # ART
    "#f3f4f6": _hex(223, 17, 8),     # FG
    "#cdd0d6": _hex(223, 12, 24),    # SOFT
    "#8c919b": _hex(220, 9, 42),     # MUTED
    "#383e4c": _hex(220, 12, 76),    # DIM
    "#2d3139": _hex(220, 14, 89),    # FAINT
    "#d63d3d": "#d63d3d",            # RED
    "#401c1c": _hex(0, 70, 94),      # REDSOFT
    "#35b664": _hex(142, 71, 34),    # GREEN
    "#dda23c": _hex(38, 92, 40),     # AMBER
    "#d8b564": _hex(38, 70, 36),     # GOLD
    "#74a5dc": _hex(217, 75, 44),    # BLUE
    "#a88cd9": _hex(262, 55, 50),    # VIOLET
}


def _light_colour(hexcol):
    key = hexcol.lower()
    if len(key) == 4:
        key = "#" + "".join(c * 2 for c in key[1:])
    if key in LIGHT:
        return LIGHT[key]
    h, s, l = _hsl(key)
    if s < 30 or l > 92:
        return _hex(h, min(s, 16), max(6, min(97, 100 - l * 0.92)))
    return _hex(h, s, max(30, l - 14))


def daybreak(svg):
    """The same drawing for the light theme, every colour mapped. White mask
    stops stay white, since a mask reads them as alpha."""
    return re.sub(r'(fill|stroke|stop-color)="(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})"',
                  lambda m: f'{m.group(1)}="{m.group(2) if m.group(2).lower() in ("#fff", "#ffffff") and m.group(1) == "stop-color" else _light_colour(m.group(2))}"',
                  svg)


# The README palette's blue-black neutrals and their Nightfall counterparts,
# after the app's dark tokens (225 7% 6.5% and the grays above it), so the
# drawings sit on the site's own gray. Text and accents stay as drawn.
DARK = {
    "#0f1117": _hex(225, 7, 6.5),    # BG
    "#0c0e13": _hex(225, 7, 5.5),    # TILE
    "#171a21": _hex(225, 7, 10.5),   # CARD
    "#13151b": _hex(225, 7, 8.5),    # INSET
    "#262a33": _hex(225, 6, 17),     # BORDER
    "#363a45": _hex(225, 6, 25),     # LINE
    "#5a6172": _hex(225, 5, 40),     # ART
    "#383e4c": _hex(225, 6, 25),     # DIM
    "#2d3139": _hex(225, 6, 20),     # FAINT
}


def nightfall(svg):
    return re.sub(r'(fill|stroke|stop-color)="(#[0-9a-fA-F]{6})"',
                  lambda m: f'{m.group(1)}="{DARK.get(m.group(2).lower(), m.group(2))}"', svg)


def bare(svg):
    """The drawing without its card: no ground, no dots, no red glow and no
    frame, so it sits on the page's own art panel in either theme."""
    svg = re.sub(r'<rect width="\d+" height="\d+" fill="#[0-9a-f]{6}"/>\s*', "", svg, count=1)
    svg = re.sub(r'<rect width="\d+" height="\d+" fill="url\(#dots\)" mask="url\(#dotmask\)"/>\s*', "", svg)
    svg = re.sub(r'<circle [^>]*fill="url\(#glow\)"/>\s*', "", svg)
    svg = re.sub(r'<rect x="\.5" y="\.5" [^>]*fill="none" stroke="#[0-9a-f]{6}"/>\s*', "", svg)
    return svg


def crop(svg, x, y, w, h):
    svg = re.sub(r'(<svg[^>]*?) width="\d+" height="\d+" viewBox="[^"]*"',
                 lambda m: f'{m.group(1)} width="{w:g}" height="{h:g}" viewBox="{x:g} {y:g} {w:g} {h:g}"', svg, count=1)
    return svg.replace('<g clip-path="url(#card)">', "<g>", 1)


def read(rel):
    with open(os.path.join(README_ART, rel), encoding="utf-8") as fh:
        return fh.read()


def title_desc(svg):
    t = re.search(r"<title[^>]*>(.*?)</title>", svg, re.S)
    d = re.search(r"<desc[^>]*>(.*?)</desc>", svg, re.S)
    return html.unescape(t.group(1).strip()), html.unescape(d.group(1).strip())


ART_DONE = {}


def write_art(name, svg):
    for theme, body in (("dark", nightfall(svg)), ("light", daybreak(svg))):
        path = os.path.join(OUT, "art", theme, name + ".svg")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)


def drawing(stem):
    """A feature banner's moving drawing (its right-hand side), with the
    banner's title and description. Geometry follows banners.py."""
    if stem not in ART_DONE:
        svg = read(f"banners/{stem}.svg")
        h = int(re.search(r'<svg[^>]* height="(\d+)"', svg).group(1))
        scale = (204 - 32) / 204
        art_w = 600 * scale
        art_x = 1280 - 32 - art_w
        art_h = 204 * scale
        art_y = (h - art_h) / 2
        write_art(stem, crop(bare(svg), round(art_x - 6), round(art_y - 4), round(art_w + 12), round(art_h + 8)))
        ART_DONE[stem] = title_desc(svg)
    return ART_DONE[stem]


def hero_art():
    write_art("hero", crop(bare(read("banner.svg")), 812, 40, 424, 316))


def downloads():
    """The README's download cards for the latest release, kept in step with
    it: the release workflow rewrites the README's download block and redraws
    the cards, then rebuilds this site. Each card gets a Daybreak twin."""
    with open(os.path.join(REPO, "README.md"), encoding="utf-8") as fh:
        readme = fh.read()
    block = re.search(r"<!-- latest-release:start -->(.*?)<!-- latest-release:end -->", readme, re.S)
    if not block:
        return f'<p><a href="{RELEASES}">Download the latest release from GitHub.</a></p>'
    latest = re.search(r"\*\*\[(.*?)\]\((.*?)\)\*\*", block.group(1))
    out = []
    if latest:
        out.append(f'<p class="latest">Latest release: <a href="{esc(latest.group(2))}"><strong>{esc(latest.group(1))}</strong></a></p>')
    cards = re.findall(r'<a href="([^"]+)"><img src="\.github/readme/download/([a-z0-9-]+)\.svg(?:\?v=([^"]*))?" alt="([^"]*)"', block.group(1))
    for url, stem, ver, alt in cards:
        write_art(f"download/{stem}", bare(read(f"download/{stem}.svg")).replace('<g clip-path="url(#card)">', "<g>", 1))
        q = f"?v={esc(ver)}" if ver else ""
        out.append(
            f'<a class="download-card" href="{esc(url)}">'
            f'<img class="art-dark" src="art/dark/download/{stem}.svg{q}" alt="{esc(html.unescape(alt))}" width="1280" height="204" decoding="async">'
            f'<img class="art-light" src="art/light/download/{stem}.svg{q}" alt="" aria-hidden="true" width="1280" height="204" decoding="async"></a>'
        )
    return "".join(out)


# ── Markup helpers ───────────────────────────────────────────────────────
def esc(s):
    return html.escape(s, quote=True)


def icon(stem, cls=""):
    paths = "".join(f'<path d="{d}"/>' for d in ICONS[stem])
    c = f' class="{cls}"' if cls else ""
    return f'<svg viewBox="0 0 24 24" aria-hidden="true"{c}>{paths}</svg>'


LOGO_SVG = (Path(__file__).parent / "logo.svg").read_text()
"""The app icon's master, copied from the Phun repo's `apps/phun-gui/src/assets/logo.svg`."""

LOGO_RED = "#e5484d"
LOGO_DISC = "#131417"

HALO_SPACING = 9
HALO_RADIUS = 1.2
HALO_OPACITY = 0.5
HALO_FADE = (0.3, 0.7, 0.97)


def halo_strength(t):
    full, half, gone = HALO_FADE
    if t <= full:
        return 1.0
    if t <= half:
        return 1 + (0.55 - 1) * ((t - full) / (half - full))
    if t <= gone:
        return 0.55 * (1 - (t - half) / (gone - half))
    return 0.0


def display_halo():
    """The dot halo as the app draws its logo: the icon's fade on a grid sized to be seen at page sizes."""
    reach = int(100 // HALO_SPACING)
    dots = []
    for gy in range(-reach, reach + 1):
        for gx in range(-reach, reach + 1):
            x, y = gx * HALO_SPACING, gy * HALO_SPACING
            opacity = HALO_OPACITY * halo_strength(math.hypot(x, y) / 100)
            if opacity > 0.004:
                dots.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{HALO_RADIUS}" fill-opacity="{opacity:.3f}"/>')
    return '<g fill="currentColor">' + "".join(dots) + "</g>"


def logo_mark():
    """The icon's P from the master, red turned into `currentColor` and its dark fills into the theme's disc colour."""
    body = LOGO_SVG[LOGO_SVG.index(">") + 1 : LOGO_SVG.rindex("</svg>")].strip()
    mark = body[body.index("</g>") + 4 :].strip()
    return mark.replace(LOGO_RED, "currentColor").replace(f'fill="{LOGO_DISC}"', 'style="fill: var(--logo-disc)"')


def mark_svg():
    """The logo for the top bar and footer: the theme's disc and the P, no halo at this size."""
    return f'<svg class="phun-logo" viewBox="-100 -100 200 200" aria-hidden="true"><circle r="99.4" class="logo-disc"/>{logo_mark()}</svg>'


def app_icon():
    """The app icon for the home page, on the theme's disc with the dot halo; the disc settles, then the P fades in (CSS)."""
    return (
        '<svg class="icon phun-logo" viewBox="-100 -100 200 200" aria-hidden="true">'
        f'<g class="tile"><circle r="99.4" class="logo-disc"/>{display_halo()}</g>'
        f'<g class="mark">{logo_mark()}</g></svg>'
    )


def art_img(name, alt, cls=""):
    c = f" {cls}" if cls else ""
    return (
        f'<img class="art-dark{c}" src="{{root}}art/dark/{name}.svg" alt="{esc(alt)}" loading="lazy" decoding="async">'
        f'<img class="art-light{c}" src="{{root}}art/light/{name}.svg" alt="" aria-hidden="true" loading="lazy" decoding="async">'
    )


def figure(stem, caption=None):
    title, desc = drawing(stem)
    cap = f"<figcaption>{caption}</figcaption>" if caption else ""
    return f'<figure><div class="art-panel">{art_img(stem, title + ". " + desc)}</div>{cap}</figure>'


SUN = '<svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
MOON = '<svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>'
MENU = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>'
GITHUB_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 0 0-1.3-3.2 4.2 4.2 0 0 0-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 0 0-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 0 0-.1 3.2A4.6 4.6 0 0 0 4 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/></svg>'
DOWNLOAD_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2M7 11l5 5 5-5M12 4v12"/></svg>'
BOOK_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 19a9 9 0 0 1 9 0 9 9 0 0 1 9 0M3 6a9 9 0 0 1 9 0 9 9 0 0 1 9 0M3 6v13M12 6v13M21 6v13"/></svg>'
ROUTE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM18 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM12 19h4.5a3.5 3.5 0 0 0 0-7h-8a3.5 3.5 0 0 1 0-7H12"/></svg>'

THEME_BOOT = (
    "<script>(function(){try{var t=localStorage.getItem('phun-docs-theme');}catch(e){}"
    "if(t!=='light'&&t!=='dark'){t=window.matchMedia&&matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';}"
    "var r=document.documentElement;r.setAttribute('data-theme',t);r.classList.add('js');})();</script>"
)


def shell(title, description, body, root, current="", docs_menu=False):
    menu = (
        f'<button class="iconbtn menu-toggle" type="button" aria-label="Contents" aria-expanded="false" '
        f'aria-controls="sidebar" data-tip="Contents">{MENU}</button>' if docs_menu else ""
    )
    docs_current = ' aria-current="page"' if current == "docs" else ""
    tutorial_current = ' aria-current="page"' if current == "tutorial" else ""
    full_title = "Phun" if title == "Phun" else f"{title} · Phun"
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="theme-color" content="#f6f7f9" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f1012" media="(prefers-color-scheme: dark)">
<meta property="og:site_name" content="Phun">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:image" content="{SITE_URL}og.png?v={asset_version('og.png')}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(OG_ALT)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(full_title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{SITE_URL}og.png?v={asset_version('og.png')}">
<meta name="twitter:image:alt" content="{esc(OG_ALT)}">
<link rel="icon" href="{root}favicon.svg?v={asset_version('favicon')}" type="image/svg+xml">
<link rel="stylesheet" href="{root}assets/site.css?v={asset_version('site.css')}">
{THEME_BOOT}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="topbar"><div class="topbar-inner">
{menu}<a class="brand" href="{root}index.html" aria-label="Phun home">{mark_svg()}<span>Phun</span></a>
<a class="navlink" href="{root}install.html"{docs_current}>Docs</a>
<a class="navlink" href="{root}tutorial.html"{tutorial_current}>Tutorial</a>
<a class="navlink wide" href="{root}install.html#download">Download</a>
<a class="iconbtn" href="{GITHUB}" aria-label="Phun on GitHub" data-tip="Phun on GitHub">{GITHUB_ICON}</a>
<button class="iconbtn theme-toggle" type="button" aria-label="Switch theme" data-tip="Switch theme">{SUN}{MOON}</button>
</div></header>
{body}
<footer class="footer"><div class="footer-inner">
<a class="brand" href="{root}index.html">{mark_svg()}<span>Phun</span></a>
<a href="{root}install.html">Documentation</a>
<a href="{root}tutorial.html">Tutorial</a>
<a href="{RELEASES}">Releases</a>
<a href="{DISCUSSIONS}">Discussions</a>
<a href="{GITHUB}">GitHub</a>
</div></footer>
<script src="{root}assets/site.js?v={asset_version('site.js')}" defer></script>
</body>
</html>
'''.replace("{root}", root)


# ── Pages ────────────────────────────────────────────────────────────────
def home():
    hero_art()
    pills = "".join(f'<span class="pill">{p}</span>' for p in ("Every application on .test", "Trusted HTTPS", "Databases, cache and mail", "A code editor built in", "Live collaboration", "WebSockets, queues and Xdebug"))
    features = []
    for stem, slug in pages.HOME_FEATURES:
        title, desc = drawing(stem)
        page = pages.page(slug)
        features.append(
            f'<article class="feature reveal"><div class="text"><span class="tile-icon">{icon(stem)}</span><div>'
            f'<h3>{esc(title)}</h3><p>{esc(desc)}</p><a class="more" href="{slug}.html">{esc(page["title"])} →</a></div></div>'
            f'<div class="art-panel">{art_img(stem, title)}</div></article>'
        )
    topics = []
    for group, slugs in pages.NAV:
        for slug in slugs:
            p = pages.page(slug)
            topics.append(
                f'<a class="topic reveal" href="{slug}.html"><span class="tile-icon">{icon(p["icon"])}</span>'
                f'<span class="topic-text"><b>{esc(p["title"])}{' <span class="badge">Next release</span>' if p.get("next") else ""}</b>'
                f'<span class="topic-sum">{esc(p["summary"])}</span></span></a>'
            )
    body = f'''<main id="main">
<section class="hero ground"><div class="hero-inner">
<div>
<div class="lockup"><div class="app-icon">{app_icon()}<canvas aria-hidden="true"></canvas></div>
<h1 class="settle d1">Phun</h1></div>
<p class="tagline settle d2">Your pocket-sized dev playground.</p>
<p class="platforms settle d3">For macOS, Linux and Windows.</p>
<div class="pills settle d4">{pills}</div>
<div class="actions settle d5"><a class="btn primary" href="install.html#download">{DOWNLOAD_ICON}Download</a>
<a class="btn" href="install.html">{BOOK_ICON}Read the docs</a>
<a class="btn" href="tutorial.html">{ROUTE_ICON}Take the tutorial</a></div>
</div>
<div class="hero-art">{art_img("hero", "A browser on blog.test over HTTPS, joined to PHP, MySQL and caught mail.")}</div>
</div></section>

<section class="section"><div class="wrap">
<p class="eyebrow">What Phun is</p>
<h2>Your apps, on your own machine</h2>
<p class="lede">{pages.INTRO}</p>
{"".join(features)}
</div></section>

<section class="section"><div class="wrap">
<p class="eyebrow">Documentation</p>
<h2>Everything, step by step</h2>
<p class="lede">From the first download to the <code>phun</code> command. Each page follows what the app does today.</p>
<div class="topics">{"".join(topics)}</div>
</div></section>
</main>'''
    return shell("Phun", "Phun runs your PHP, Node.js and C# apps on your own machine, each at its own .test address over trusted HTTPS, with databases, cache and mail beside them. For macOS, Linux and Windows.", body, "", "home")


def sidebar(current):
    out = [
        f'<a class="sidebar-cta" href="tutorial.html">{ROUTE_ICON}<span><b>Take the tutorial</b>'
        f'<small>Build an app with Phun, start to finish</small></span></a>'
    ]
    for group, slugs in pages.NAV:
        out.append(f'<p class="group">{esc(group)}</p>')
        for slug in slugs:
            p = pages.page(slug)
            cur = ' aria-current="page"' if slug == current else ""
            out.append(f'<a href="{slug}.html"{cur}>{icon(p["icon"])}{esc(p["title"])}</a>')
    return f'<nav class="sidebar" id="sidebar" aria-label="Documentation">{"".join(out)}</nav><div class="scrim"></div>'


def doc(slug):
    p = pages.page(slug)
    order = [s for _, slugs in pages.NAV for s in slugs]
    i = order.index(slug)
    prev_link = next_link = ""
    if i > 0:
        q = pages.page(order[i - 1])
        prev_link = f'<a class="prev" href="{order[i - 1]}.html"><small>Previous</small><b>{esc(q["title"])}</b></a>'
    if i < len(order) - 1:
        q = pages.page(order[i + 1])
        next_link = f'<a class="next" href="{order[i + 1]}.html"><small>Next</small><b>{esc(q["title"])}</b></a>'
    content = render_content(p["body"]())
    badge = '<span class="badge">Next release</span>' if p.get("next") else ""
    body = f'''<div class="docs">
{sidebar(slug)}
<main class="doc" id="main">
<div class="doc-head"><span class="tile-icon">{icon(p["icon"])}</span><h1>{esc(p["title"])}{badge}</h1></div>
<p class="lede">{p["lede"]}</p>
{content}
<nav class="pager" aria-label="More pages">{prev_link}{next_link}</nav>
</main>
</div>'''
    return shell(p["title"], p["summary"], body, "", "docs", docs_menu=True)


def render_content(content):
    """Fill a page body's placeholders: the download cards and the drawings."""
    content = content.replace("{{downloads}}", downloads())
    return re.sub(r"\{\{figure:([a-z-]+)(?:\|(.*?))?\}\}", lambda m: figure(m.group(1), m.group(2)), content)


def tutorial_page():
    """The tutorial: one page of its own, outside the docs' navigation, its parts one after another."""
    t = pages.TUTORIAL
    contents = []
    parts = []
    for n, (title, summary, body) in enumerate(t["parts"], 1):
        contents.append(f'<li><a href="#part-{n}"><small>Part {n}</small><b>{esc(title)}</b><span>{esc(summary)}</span></a></li>')
        parts.append(
            f'<section class="part" id="part-{n}" aria-labelledby="part-{n}-title">'
            f'<div class="part-head"><p class="eyebrow">Part {n}</p><h2 class="part-title" id="part-{n}-title">{esc(title)}</h2></div>'
            f'{render_content(body())}</section>'
        )
    body = f'''<main class="doc tutorial" id="main">
<p class="eyebrow">Tutorial</p>
<h1>{esc(t["title"])}</h1>
<p class="lede">{t["lede"]}</p>
<p>{t["intro"]}</p>
<nav aria-label="Parts"><ol class="parts">{"".join(contents)}</ol></nav>
{"".join(parts)}
<nav class="pager" aria-label="More pages"><a class="next" href="install.html"><small>Next</small><b>The documentation</b></a></nav>
</main>'''
    return shell("Tutorial", t["summary"], body, "", "tutorial")


def asset_version(name):
    """A short content hash, so a browser never pairs a new page with a cached stylesheet or script."""
    data = favicon().encode() if name == "favicon" else Path(HERE, name).read_bytes()
    return hashlib.sha256(data).hexdigest()[:10]


def favicon():
    """The tab icon: the dark icon with a heavier line and no halo, so the P reads at 16 to 32px."""
    mark = logo_mark().replace('style="fill: var(--logo-disc)"', f'fill="{LOGO_DISC}"').replace("currentColor", LOGO_RED)
    mark = re.sub(r'stroke-width="[\d.]+"', 'stroke-width="5"', mark, count=1).replace('fill-opacity="0.16"', 'fill-opacity="0.26"')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-100 -100 200 200"><circle r="100" fill="{LOGO_DISC}"/>{mark}</svg>\n'


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "assets"))
    for name in ("site.css", "site.js"):
        shutil.copy(os.path.join(HERE, name), os.path.join(OUT, "assets", name))
    # The share card, at the site's root where crawlers fetch it.
    shutil.copy(os.path.join(HERE, "og.png"), os.path.join(OUT, "og.png"))
    files = {"index.html": home(), "tutorial.html": tutorial_page(), "favicon.svg": favicon(), ".nojekyll": ""}
    for _, slugs in pages.NAV:
        for slug in slugs:
            files[f"{slug}.html"] = doc(slug)
    files["404.html"] = shell("Not found", "That page is not part of the Phun documentation.", (
        '<main id="main" class="section ground"><div class="wrap"><p class="eyebrow">404</p>'
        '<h2>That page is not here</h2><p class="lede">It may have moved. '
        '<a href="/phun/install.html">Start from the documentation</a> or <a href="/phun/">go home</a>.</p></div></main>'
    ), "/phun/")
    for name, text in files.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    print(f"docs/: {len(files)} pages and files, {len(ART_DONE) + 1} drawings in two themes")


if __name__ == "__main__":
    main()
