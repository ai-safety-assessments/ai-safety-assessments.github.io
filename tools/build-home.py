#!/usr/bin/env python3
"""Build the home page (index.html) and the RSS feed (feed.xml).

The home page leads with the latest issue (headline and key judgments), lists
earlier issues by headline, and carries a sidebar with the track record,
judgments coming due, a note on the method and the feed link. Everything is
read from the issue markdown and register/register.json at build time, so the
page changes with every publish. Called from tools/build-site.py.
"""
import datetime as dt, html, json, pathlib, re
from email.utils import format_datetime

e = html.escape
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def nice(iso, year=True):
    x = dt.date.fromisoformat(iso)
    return f"{x.day} {MONTHS[x.month - 1]}" + (f" {x.year}" if year else "")


def strip_md(s):
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"(?<!\w)\*(.+?)\*(?!\w)", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\s*\[E-[\d,\sE-]+\]", "", s)
    return s.strip()


def parse_issue(doc):
    """Issue number, headline and key judgments from a weekly report's markdown."""
    t = doc.read_text(encoding="utf-8")
    n = re.search(r"^#\s+.*?Issue (\d+)", t, re.M)
    h = re.search(r"^\*\*Headline:\*\*\s*(.+)$", t, re.M)
    kjs = []
    for m in re.finditer(r"^\*\*KJ-(\d+) — (.+?)\*\*", t, re.M):
        seg = t[m.end():m.end() + 6000]
        nxt = re.search(r"^\*\*KJ-\d+ — ", seg, re.M)
        if nxt:
            seg = seg[:nxt.start()]
        j = re.search(r"^Judgment — it is \*\*(.+?)\*\* that (.+?)$", seg, re.M)
        band = claim = by = None
        if j:
            band = j.group(1).strip().lower()
            body = j.group(2)
            cut = re.search(r",? within \*\*", body)
            claim = strip_md(body[:cut.start()] if cut else body.split(". ")[0])
            b = re.search(r"\(by (\d{1,2} \w{3,9} \d{4})\)", body)
            by = b.group(1) if b else None
        kjs.append({"n": int(m.group(1)), "title": strip_md(m.group(2)),
                    "band": band, "claim": claim, "by": by})
    return {"issue": int(n.group(1)) if n else None, "date": doc.stem[:10],
            "headline": strip_md(h.group(1)) if h else "", "kjs": kjs,
            "href": f"reports/{doc.stem}.html"}


def mini_chart(steps, as_of, width=300, height=74):
    """A small, static version of the track-record chart: range, expected, observed."""
    if not steps:
        return ""
    t = lambda s: dt.date.fromisoformat(s).toordinal()
    a = t(as_of)
    x0, x1 = t(steps[0]["date"]) - 14, a + 122
    vis = [s for s in steps if t(s["date"]) <= x1]
    ymax = max(2, max(max(s["hi"], s["obs"] or 0) for s in vis))
    X = lambda d: round((d - x0) / (x1 - x0) * width, 1)
    Y = lambda v: round(height - 4 - v / ymax * (height - 10), 1)

    def step(key, end):
        pts = [(x0, 0)] + [(t(s["date"]), s[key]) for s in vis if s[key] is not None]
        d = f"M{X(pts[0][0])},{Y(0)}"
        for xx, v in pts[1:]:
            d += f"H{X(xx)}V{Y(v)}"
        return d + f"H{X(end)}"
    hi, lo = step("hi", x1), [(x0, 0)] + [(t(s["date"]), s["lo"]) for s in vis]
    back = ""
    for i in range(len(lo) - 1, -1, -1):
        nx = X(x1) if i == len(lo) - 1 else X(lo[i + 1][0])
        back += f"L{nx},{Y(lo[i][1])}L{X(lo[i][0])},{Y(lo[i][1])}"
    past = [s for s in vis if s["past"]]
    end_v = past[-1]["obs"] if past else 0
    return (f'<svg class="spark" viewBox="0 0 {width} {height}" preserveAspectRatio="none" '
            f'role="img" aria-label="Judgments that went as expected, against the range the '
            f'bands allow">'
            f'<path class="s-rng" d="{hi}{back}Z"/>'
            f'<path class="s-exp" d="{step("exp", x1)}"/>'
            f'<path class="s-obs" d="{step("obs", a)}"/>'
            f'<circle class="s-dot" cx="{X(a)}" cy="{Y(end_v)}" r="4"/></svg>')


def build(reports, register_path, out_dir, page, site, compute, extra=""):
    issues = [parse_issue(d) for d in sorted(reports, reverse=True)]
    issues = [i for i in issues if i["issue"] is not None]
    reg = json.loads(pathlib.Path(register_path).read_text(encoding="utf-8")) \
        if register_path and pathlib.Path(register_path).is_file() else None
    out = []
    A = out.append
    A('<header class="home-top"><h1>AI Safety Assessments</h1>'
      '<p>A weekly, evidence-graded briefing on AI safety, with dated probability judgments '
      'scored in public.</p></header><div class="home-grid"><div class="home-main">')
    if issues:
        lead = issues[0]
        A(f'<div class="kicker">Issue {lead["issue"]:02d} · {nice(lead["date"])} · this week</div>'
          f'<h2 class="lead-h"><a href="{lead["href"]}">{e(lead["headline"] or "Issue " + str(lead["issue"]))}</a></h2>')
        if lead["kjs"]:
            A('<ol class="home-kjs">')
            for k in lead["kjs"]:
                j = ""
                if k["band"]:
                    j = (f'<span class="j"><span class="band">{e(k["band"])}</span>'
                         + (f' <b>by {e(k["by"])}</b>' if k["by"] else "")
                         + f' · <span class="jc">{e(k["claim"] or "")}</span></span>')
                A(f'<li><a class="n" href="{lead["href"]}#kj">KJ-{k["n"]}</a>'
                  f'<div><p>{e(k["title"])}</p>{j}</div></li>')
            A("</ol>")
        A(f'<a class="btn" href="{lead["href"]}">Read the full issue</a>')
        A('<h2 class="earlier" id="issues">Earlier issues</h2><ol class="home-arch">')
        for i in issues[1:]:
            A(f'<li><a href="{i["href"]}"><span class="meta">Issue {i["issue"]:02d} · '
              f'{nice(i["date"])}</span><span class="ah">'
              f'{e(i["headline"] or "An early issue, published before issues carried a headline")}</span></a></li>')
        A("</ol>")
    if extra:
        A(extra)
    A('</div><aside class="home-side">')
    if reg:
        C = compute(reg)
        sc, obs, exp, lo, hi = C["scored"], C["obs_now"], C["exp_now"], C["lo_now"], C["hi_now"]
        verdict = ("Nothing scored yet" if not sc else
                   "In line with the bands" if lo <= obs <= hi else
                   "Fewer went as expected than the bands allow" if obs < lo else
                   "More went as expected than the bands allow")
        J = reg["judgments"]
        n_open = sum(j["status"] == "open" for j in J)
        future = sorted((j for j in J if (j["status"] == "open" or
                         (j["status"] in ("true", "false") and j.get("early")))
                         and j["deadline"] > reg["as_of"]), key=lambda j: j["deadline"])
        exp_s = f"{exp:.1f}".rstrip("0").rstrip(".")
        A('<div class="card"><h3>Track record</h3>'
          f'<p class="big">{verdict}</p>'
          + (f'<p class="small">{obs} of {sc} scored judgments went as expected · about '
             f'{exp_s} should have</p>' if sc else "")
          + mini_chart(C["steps"], reg["as_of"])
          + f'<p class="small">{len(J)} published · {n_open} open'
          + (f' · next scored {nice(future[0]["deadline"], False)}' if future else "")
          + '</p><a href="track-record/">Full track record</a></div>')
        if future:
            A('<div class="card"><h3>Coming due</h3><ul class="home-due">')
            for j in future[:3]:
                early = ("" if j["status"] == "open" else
                         " · held early" if j["status"] == "true" else " · did not hold early")
                A(f'<li><span class="dd">{nice(j["deadline"], False)}</span>'
                  f'<span class="band">{e(j["band"])}</span>'
                  f'<span class="early">{early}</span><br>'
                  f'<span class="dc">{e(j["claim"])}</span></li>')
            A('</ul><a href="track-record/#due">Everything coming due</a></div>')
    A('<div class="card"><h3>How it works</h3><p class="t">Sources are rated for reliability, '
      "claims for corroboration, and judgments use a fixed probability scale with a "
      'deadline.</p><a href="about/">How to read this</a></div>')
    nxt = ""
    if issues:
        d = dt.date.fromisoformat(issues[0]["date"]) + dt.timedelta(days=7)
        nxt = f" The next is due on {d.day} {d.strftime('%B')}."
    A('<div class="card"><h3>New issue every Monday</h3><p class="t">Follow with any feed '
      f'reader, or check the track record each week as judgments come due.{nxt}</p>'
      '<a href="feed.xml">RSS feed</a></div>')
    A("</aside></div>")
    A('<div class="foot"><span>AI Safety Assessments</span><span>Text CC BY 4.0 · code MIT</span>'
      '<span><a href="about/">Visits counted without cookies</a></span>'
      f'<span>Built {dt.date.today().isoformat()}</span></div>')
    head = '<link rel="stylesheet" href="assets/home.css">'
    (pathlib.Path(out_dir) / "index.html").write_text(
        page("Home", head + "\n".join(out), "", site,
             "A weekly, evidence-graded briefing on AI safety, with dated probability "
             "judgments scored in public."), encoding="utf-8")
    write_feed(issues, out_dir, site)
    return issues


def write_feed(issues, out_dir, site):
    items = []
    for i in issues[:30]:
        when = dt.datetime.combine(dt.date.fromisoformat(i["date"]), dt.time(6, 0),
                                   tzinfo=dt.timezone.utc)
        url = site + i["href"]
        title = f'Issue {i["issue"]:02d}' + (f': {i["headline"]}' if i["headline"] else "")
        desc = f'<p>{e(i["headline"])}</p>' if i["headline"] else ""
        if i["kjs"]:
            desc += "<p>Key judgments:</p><ul>" + "".join(
                f'<li>{e(k["title"])}'
                + (f' Judgment: {e(k["band"])}, {e(k["claim"] or "")}'
                   + (f', by {e(k["by"])}' if k["by"] else "") + "." if k["band"] else "")
                + "</li>" for k in i["kjs"]) + "</ul>"
        items.append(
            f"<item><title>{e(title)}</title><link>{url}</link>"
            f'<guid isPermaLink="true">{url}</guid>'
            f"<pubDate>{format_datetime(when)}</pubDate>"
            f"<description>{e(desc)}</description></item>")
    now = format_datetime(dt.datetime.now(dt.timezone.utc))
    feed = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            "<title>AI Safety Assessments</title>"
            f"<link>{site}</link>"
            f'<atom:link href="{site}feed.xml" rel="self" type="application/rss+xml"/>'
            "<description>A weekly, evidence-graded briefing on AI safety, with dated "
            "probability judgments scored in public.</description>"
            f"<language>en-gb</language><lastBuildDate>{now}</lastBuildDate>"
            + "".join(items) + "</channel></rss>\n")
    (pathlib.Path(out_dir) / "feed.xml").write_text(feed, encoding="utf-8")
