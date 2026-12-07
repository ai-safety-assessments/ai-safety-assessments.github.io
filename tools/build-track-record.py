#!/usr/bin/env python3
"""Build the track-record page (track-record/index.html) from register/register.json.

register/register.json is the public projection of the judgment register, written
by the private repository's tools/build-register-page.py and copied here by
publish.sh. This script does the arithmetic (cohorts, expected counts, ranges)
and renders the page; the charts are drawn in the browser from the same numbers,
and every chart has a table with the same values for readers without scripts.

Called from tools/build-site.py; can also be run alone:
  python3 tools/build-track-record.py register/register.json _site
"""
import datetime as dt, html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = ROOT / "tools" / "track-record.js"
TARGET = 25          # resolutions per band before a band can be tested (methodology §6.3)
MIN_SHOW = 5         # fewest scored judgments in a band before its rate is drawn
DUE_WEEKS = 6        # how far ahead the "coming due" list looks

STATUS_LABEL = {"open": "Open", "true": "Held", "false": "Did not hold",
                "voided": "Voided", "respecified": "Reworded", "expired-unresolved": "Expired unresolved"}
STATUS_TIP = {
    "open": "Deadline not yet reached and no resolving event found.",
    "true": "The claim was judged to have held. Whether that counts in the judgment's favour depends on its band.",
    "false": "The claim was judged not to have held. For a judgment rated unlikely, that is the expected outcome.",
    "voided": "Withdrawn because the claim was badly specified or its resolving event predated "
              "publication. Not scored.",
    "respecified": "Replaced by a reworded claim, which appears as its own row. Not scored.",
    "expired-unresolved": "The deadline passed without a judgment either way. Not scored.",
    "review": "A resolution has been proposed or disputed and is awaiting a decision.",
}
SCORABLE = {"open", "true", "false"}
e = html.escape


def d(s):
    return dt.date.fromisoformat(s)


def long_date(s):
    x = d(s)
    return f"{x.day} {x.strftime('%B %Y')}"


def short_date(s):
    x = d(s)
    return f"{x.day} {x.strftime('%b')}"


def poisson_binomial(ps):
    dist = [1.0]
    for p in ps:
        nxt = [0.0] * (len(dist) + 1)
        for k, v in enumerate(dist):
            nxt[k] += v * (1 - p)
            nxt[k + 1] += v * p
        dist = nxt
    return dist


def central90(ps):
    dist, acc, lo, hi = poisson_binomial(ps), 0.0, None, None
    for k, v in enumerate(dist):
        acc += v
        if lo is None and acc >= 0.05 - 1e-12:
            lo = k
        if hi is None and acc >= 0.95 - 1e-12:
            hi = k
    return lo or 0, hi if hi is not None else len(ps)


def clopper_pearson(k, n, a=0.10):
    """Exact two-sided 90% interval, by bisection on the binomial tail."""
    from math import comb
    def cdf(x, p):
        return sum(comb(n, i) * p**i * (1 - p)**(n - i) for i in range(0, x + 1))
    def solve(f, lo=0.0, hi=1.0):
        for _ in range(60):
            mid = (lo + hi) / 2
            if f(mid):
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2
    lo = 0.0 if k == 0 else solve(lambda p: 1 - cdf(k - 1, p) >= a / 2)
    hi = 1.0 if k == n else solve(lambda p: cdf(k, p) <= a / 2)
    return lo, hi


def fmt(x):
    return f"{x:.1f}".rstrip("0").rstrip(".") if abs(x - round(x)) > 0.05 else str(round(x))


def band_chip(band, bands):
    b = bands[band]
    lo, hi = round(b["low"] * 100), round(b["high"] * 100)
    rng = f"above 0 to about {hi}%" if lo == 0 else (f"about {lo}% to under 100%" if hi == 100
                                                     else f"about {lo}% to {hi}%")
    tip = f"PHIA yardstick: {band}, {rng}."
    return (f'<span class="band tip" tabindex="0" data-tip="{e(tip)}" title="{e(tip)}">'
            f'{e(band)}</span>')


def status_chip(j):
    key = "review" if j["status"] == "open" and j["under_review"] else j["status"]
    label = "Under review" if key == "review" else STATUS_LABEL[key]
    if j["status"] in ("true", "false") and j.get("early"):
        label += ", early"
    tip = STATUS_TIP[key]
    return (f'<span class="st st-{key} tip" tabindex="0" data-tip="{e(tip)}" '
            f'title="{e(tip)}">{e(label)}</span>')


def compute(data):
    as_of = d(data["as_of"])
    bands = {b["band"]: b for b in data["bands"]}
    J = data["judgments"]
    for j in J:
        j["mid"] = bands[j["band"]]["mid"]
        # The way the judgment leans: towards the claim holding if its band is above
        # 50%, towards it not holding if below. q is the chance of going that way.
        j["q"] = max(j["mid"], 1 - j["mid"])
        j["hit"] = (j["status"] == "true") == (j["mid"] > 0.5)
        j["due"] = d(j["deadline"]) <= as_of
        j["scored"] = j["due"] and j["status"] in ("true", "false")
        j["awaiting"] = j["due"] and j["status"] == "open"
    scorable = [j for j in J if j["status"] in SCORABLE]

    # Cohort path: one step per deadline date, cumulative over everything due by then.
    steps, by_date = [], {}
    for j in scorable:
        by_date.setdefault(j["deadline"], []).append(j)
    ps, obs, scored_n = [], 0, 0
    for date in sorted(by_date):
        group = by_date[date]
        past = d(date) <= as_of
        if past:
            done = [j for j in group if j["scored"]]
            ps += [j["q"] for j in done]
            obs += sum(j["hit"] for j in done)
            scored_n += len(done)
        else:
            ps += [j["q"] for j in group]
        lo, hi = central90(ps)
        steps.append({"date": date, "due": len(group), "n": len(ps), "exp": round(sum(ps), 3),
                      "lo": lo, "hi": hi, "past": past,
                      "obs": obs if past else None})

    scored = [j for j in J if j["scored"]]
    exp_now = sum(j["q"] for j in scored)
    lo_now, hi_now = central90([j["q"] for j in scored]) if scored else (0, 0)

    # Per-band progress towards a testable number of scored judgments.
    progress = []
    for b in data["bands"]:
        rows = [j for j in scorable if j["band"] == b["band"]]
        if not rows:
            continue
        dates = sorted(j["deadline"] for j in rows)
        progress.append({"band": b["band"], "total": len(rows),
                         "scored": sum(j["scored"] for j in rows),
                         "dates": dates})

    # Week-by-week flow, one bin per issue week.
    issues = data["issues"]
    weeks = []
    for i, iss in enumerate(issues):
        start = d(iss["date"])
        end = d(issues[i + 1]["date"]) if i + 1 < len(issues) else start + dt.timedelta(days=7)
        res = [j for j in J if j["resolved"] and start <= d(j["resolved"]) < end]
        weeks.append({
            "issue": iss["issue"], "date": iss["date"],
            "added": sum(1 for j in J if j["issue"] == iss["issue"] and j["source"] == "issue"),
            "true": sum(j["status"] == "true" for j in res),
            "false": sum(j["status"] == "false" for j in res),
            "void": sum(j["status"] in ("voided", "respecified") for j in res),
        })
    return {"as_of": data["as_of"], "steps": steps, "progress": progress, "weeks": weeks,
            "target": TARGET, "first": issues[0]["date"],
            "scored": len(scored), "obs_now": sum(j["hit"] for j in scored),
            "waiting": sum(j["status"] in ("true", "false") and not j["due"] for j in J),
            "exp_now": round(exp_now, 3), "lo_now": lo_now, "hi_now": hi_now}


def build(json_path, out_dir, page, site, issue_href):
    data = json.loads(pathlib.Path(json_path).read_text(encoding="utf-8"))
    bands = {b["band"]: b for b in data["bands"]}
    C = compute(data)
    J = data["judgments"]
    as_of = data["as_of"]
    latest = data["latest_issue"]
    prev = data["issues"][-2]["date"] if len(data["issues"]) > 1 else data["issues"][0]["date"]

    n_pub = len(J)
    n_open = sum(j["status"] == "open" for j in J)
    n_review = sum(j["status"] == "open" and j["under_review"] for j in J)
    n_true = sum(j["status"] == "true" for j in J)
    n_false = sum(j["status"] == "false" for j in J)
    n_early = sum(j["status"] in ("true", "false") and j["early"] for j in J)
    n_void = sum(j["status"] in ("voided", "respecified") for j in J)
    added_now = [j for j in J if j["issue"] == latest and j["source"] == "issue"]
    resolved_now = [j for j in J if j["resolved"] and d(prev) < d(j["resolved"]) <= d(as_of)
                    and j["status"] in ("true", "false")]
    upcoming = sorted((j for j in J if j["status"] == "open" or
                       (j["status"] in ("true", "false") and j["early"])),
                      key=lambda j: j["deadline"])
    upcoming_future = [j for j in upcoming if d(j["deadline"]) > d(as_of)]
    nxt = upcoming_future[0]["deadline"] if upcoming_future else None
    nxt_n = sum(j["deadline"] == nxt for j in upcoming_future) if nxt else 0

    out = []
    A = out.append

    # Masthead.
    A('<header class="mast"><div class="over"><span>AI Safety Assessments</span>'
      f'<span>Track record</span><span>Record as of Issue {latest:02d} · {long_date(as_of)}</span></div>'
      "<h1>Track record</h1>"
      '<p class="sub">Every judgment published in an issue, with its probability band and '
      "deadline, and how the outcomes compare with what the bands said. Updated with each "
      "issue. A judgment is scored when its deadline passes.</p></header>")
    A('<nav class="toc" aria-label="On this page"><a href="#now">This week</a>'
      '<a href="#bands">Outcomes against the bands</a><a href="#due">Coming due</a>'
      '<a href="#progress">When the record can say more</a><a href="#weekly">Week by week</a>'
      '<a href="#all">Every judgment</a><a href="#method">How this is worked out</a></nav>')

    # This week.
    A('<h2 id="now">This week</h2><div class="tiles">')
    def tile(label, value, sub=""):
        A(f'<div class="tile"><div class="tl">{label}</div><div class="tv">{value}</div>'
          + (f'<div class="ts">{sub}</div>' if sub else "") + "</div>")
    tile("Judgments published", n_pub, f"{len(added_now)} new in Issue {latest:02d}")
    tile("Open", n_open, f"{n_review} with a resolution under review" if n_review else "")
    tile("Resolved", n_true + n_false, f"{n_true} held, {n_false} did not")
    tile("Scored", C["scored"],
         "deadline passed and resolved"
         + (f"; {C['waiting']} resolved early and join on their deadlines" if C["waiting"] else ""))
    tile("Next deadline", short_date(nxt) if nxt else "None",
         (f'<span class="countdown" data-date="{nxt}"></span>{nxt_n} judgment'
          + ("s" if nxt_n != 1 else "") + " due") if nxt else "")
    A("</div>")
    changes = []
    if added_now:
        changes.append(f"Issue {latest:02d} published {len(added_now)} new judgment"
                       + ("s" if len(added_now) != 1 else "") + ".")
    for j in resolved_now:
        changes.append(f"Resolved: <q>{e(j['claim'])}</q> {status_chip(j)} "
                       f"against a band of {band_chip(j['band'], bands)}, so it "
                       + ("went as expected" if j["hit"] else "went against its lean")
                       + f" (Issue {j['issue']:02d}).")
    if changes:
        A('<ul class="changes">' + "".join(f"<li>{c}</li>" for c in changes) + "</ul>")
    A(f'<p class="note">Voided or reworded judgments, {n_void} so far, stay in the list below '
      "but are not scored.</p>")

    # Hero chart: observed against band-implied expectation.
    lo, hi, exp, obs, sc = C["lo_now"], C["hi_now"], C["exp_now"], C["obs_now"], C["scored"]
    A('<h2 id="bands">Outcomes against the bands</h2>')
    verdict = ("nothing scored yet" if not sc else
               "in line with the bands" if lo <= obs <= hi else
               "fewer went as expected than the bands allow" if obs < lo else
               "more went as expected than the bands allow")
    vcls = "v-none" if not sc else ("v-in" if lo <= obs <= hi else "v-out")
    A(f'<p class="verdict {vcls}"><span class="vlabel">So far</span> <b>{verdict}</b>'
      + (f'<span class="vnums">{obs} of {sc} went as expected · about {fmt(exp)} should have · '
         f'range {lo} to {hi}</span>' if sc else "") + "</p>")
    A('<p class="note">Every judgment leans one way. One rated <i>likely</i> expects its claim to '
      "hold; one rated <i>unlikely</i> or <i>highly unlikely</i> expects it not to. A judgment "
      "<b>goes as expected</b> when the outcome matches its lean. Not every one should: a "
      "<i>highly unlikely</i> judgment (about 10% to 20%) should go as expected about 85% of the "
      "time, a <i>realistic possibility</i> (about 40% to 50%) only a little over half the time.</p>")
    A('<div class="ctl" role="group" aria-label="Time range">'
      '<button type="button" data-range="near" aria-pressed="true">Next four months</button>'
      '<button type="button" data-range="all" aria-pressed="false">All deadlines</button></div>')
    A('<figure class="chart" id="c-cohort" data-chart="cohort" aria-label="Cumulative judgments '
      'that went as expected, against the range the bands allow">'
      '<div class="ctitle">Judgments that went as expected, counted as each deadline passes</div>'
      '<div class="plot"></div>'
      '<figcaption class="legend-row"><span class="li"><span class="key k-obs"></span>Went as expected</span>'
      '<span class="li"><span class="key k-exp"></span>How many should, given the bands</span>'
      '<span class="li"><span class="key k-rng"></span>Range the bands allow (90%)</span></figcaption></figure>')
    A('<p class="note">How to read it: the blue line counts judgments that went as expected. The '
      "grey band is where that count should be, nine times in ten, if the bands are right. Below "
      "the band means the judgments are too confident; above it means they are not confident "
      "enough. The faded part is judgments already scheduled to be scored.</p>")
    if sc:
        scored_j = [j for j in J if j["scored"]]
        wt = [j for j in J if j["status"] in ("true", "false") and d(j["deadline"]) > d(as_of)]
        wt_hit = sum(j["hit"] for j in wt)
        A(f'<p>Of the <b>{sc}</b> judgment{"s" if sc != 1 else ""} whose deadline'
          f'{" has" if sc == 1 else "s have"} passed, <b>{obs}</b> went as expected. '
          f"If the bands are right, about <b>{fmt(exp)}</b> should have, and anything from {lo} "
          f"to {hi} would be unremarkable. That is too few to say anything about calibration yet."
          + (f" Another {len(wt)} resolved before their deadlines ({wt_hit} as expected, "
             f"{len(wt) - wt_hit} not) and are counted on those dates." if wt else "")
          + (f" The next scoring date is {long_date(nxt)}." if nxt else "") + "</p>")
        A('<ul class="scored">' + "".join(
            f'<li><q>{e(j["claim"])}</q> {band_chip(j["band"], bands)} {status_chip(j)} '
            f'<span class="lean">{"went as expected" if j["hit"] else "went against its lean"}</span></li>'
            for j in sorted(scored_j, key=lambda j: j["deadline"])) + "</ul>")
    else:
        A('<p>No judgment has reached its deadline yet, so nothing is scored.</p>')
    rows = "".join(
        f'<tr><td class="mono" data-l="Deadline">{s["date"]}</td>'
        f'<td class="num" data-l="Due that day">{s["due"]}</td>'
        f'<td class="num" data-l="Scored by then">{s["n"]}</td>'
        f'<td class="num" data-l="Should go as expected">{s["exp"]:.2f}</td>'
        f'<td class="num" data-l="Range (90%)">{s["lo"]} to {s["hi"]}</td>'
        f'<td class="num" data-l="Went as expected">{"" if s["obs"] is None else s["obs"]}</td></tr>'
        for s in C["steps"])
    A('<details class="tv"><summary>Show as a table</summary><div class="tablewrap"><table>'
      "<thead><tr><th>Deadline</th><th>Due that day</th><th>Scored by then</th>"
      "<th>Should go as expected</th><th>Range (90%)</th><th>Went as expected</th></tr></thead>"
      f"<tbody>{rows}</tbody></table></div></details>")

    # Per-band summary with the rate drawn once it means something.
    A('<h3>By band</h3><p>Each band is a range of probabilities. Once enough of a band\'s '
      "judgments are scored, the share that held should sit inside that range. A band's "
      f"share is drawn here once {MIN_SHOW} of its judgments are scored, with the range of "
      "shares that count would be consistent with.</p><div class=\"bandrows\">")
    for b in data["bands"]:
        rows_b = [j for j in J if j["band"] == b["band"]]
        if not rows_b:
            continue
        sc_b = [j for j in rows_b if j["scored"]]
        k = sum(j["status"] == "true" for j in sc_b)
        mark = ""
        if len(sc_b) >= MIN_SHOW:
            clo, chi = clopper_pearson(k, len(sc_b))
            mark = (f'<span class="ci" style="left:{clo*100:.1f}%;width:{(chi-clo)*100:.1f}%"></span>'
                    f'<span class="dot" style="left:{k/len(sc_b)*100:.1f}%"></span>')
        state = (f"{k} of {len(sc_b)} scored held" if len(sc_b) >= MIN_SHOW
                 else f"{len(sc_b)} scored of {len(rows_b)} published")
        A(f'<div class="bandrow"><div class="bn">{band_chip(b["band"], bands)}</div>'
          f'<div class="track" role="img" aria-label="{e(b["band"])}: band {round(b["low"]*100)} '
          f'to {round(b["high"]*100)} percent; {e(state)}"><span class="rng" style="left:{b["low"]*100:.1f}%;'
          f'width:{(b["high"]-b["low"])*100:.1f}%"></span>{mark}</div>'
          f'<div class="bs">{e(state)}</div></div>')
    A('<div class="bandrow axis"><div class="bn"></div><div class="track ticks">'
      + "".join(f'<span style="left:{t}%">{t}%</span>' for t in (0, 25, 50, 75, 100))
      + '</div><div class="bs"></div></div></div>')

    # Coming due.
    horizon = d(as_of) + dt.timedelta(weeks=DUE_WEEKS)
    soon = [j for j in upcoming_future if d(j["deadline"]) <= horizon]
    A(f'<h2 id="due">Coming due</h2><p>Judgments whose deadlines fall in the next '
      f"{DUE_WEEKS} weeks. A judgment that has already resolved early is listed with its "
      "outcome; it joins the scored record on its deadline, like the rest.</p>")
    if soon:
        A('<ol class="due">')
        for j in soon:
            href = issue_href(j)
            A(f'<li><div class="dd"><span class="ddate">{short_date(j["deadline"])}</span>'
              f'<span class="countdown" data-date="{j["deadline"]}"></span></div>'
              f'<div class="dc"><p>{e(j["claim"])}</p><div class="meta">{band_chip(j["band"], bands)} '
              f'{status_chip(j)} <a href="{href}">Issue {j["issue"]:02d}</a></div></div></li>')
        A("</ol>")
    else:
        A("<p>No deadlines in that period.</p>")

    # Progress towards testable numbers.
    total_sched = len([j for j in J if j["status"] in SCORABLE and not j["due"]])
    A('<h2 id="progress">When the record can say more</h2>'
      "<p>A band needs roughly 25 to 35 scored judgments before a large error in it would "
      "show up: claims holding about 20 points less often than the bottom of the band. Smaller "
      "errors need more, and so does showing that a band is about right. Each panel shows how "
      "many of a band's judgments are "
      "scored, and, faded, how many will be by each date from deadlines already set. Every new "
      f"issue adds to these lines. {total_sched} judgments are open or resolved early and "
      "waiting for their deadline.</p>"
      '<p class="note">Where the figure comes from: for each band, the number of scored '
      "judgments at which a standard test (an exact binomial test, one-sided, 10% chance of a "
      "false alarm) has an 80% chance of catching a band whose claims hold about 20 points "
      "less often than its bottom edge. That works out at about 25 for <i>unlikely</i>, and 25 "
      "to 30 for <i>realistic possibility</i> and 30 to 35 for <i>likely</i>, where the test's "
      "strength rises unevenly at small counts. The same figure is assumed for the other "
      "bands. Judgments that turn on related events count for less, so the real number is "
      "higher.</p>")
    A('<div class="multiples" id="c-progress" data-chart="progress"></div>')
    rows = "".join(
        f'<tr><td data-l="Band">{band_chip(p["band"], bands)}</td>'
        f'<td class="num" data-l="Scored">{p["scored"]}</td>'
        f'<td class="num" data-l="Scheduled">{p["total"]}</td>'
        f'<td class="mono" data-l="Last deadline">{p["dates"][-1]}</td></tr>' for p in C["progress"])
    A('<details class="tv"><summary>Show as a table</summary><div class="tablewrap"><table>'
      "<thead><tr><th>Band</th><th>Scored</th><th>Scheduled from set deadlines</th>"
      f"<th>Last deadline</th></tr></thead><tbody>{rows}</tbody></table></div></details>")

    # Week by week.
    A('<h2 id="weekly">Week by week</h2><p>Judgments published in each issue, and '
      "resolutions recorded in each week.</p>"
      '<div class="pair"><figure class="chart" data-chart="added" id="c-added" '
      'aria-label="Judgments published per issue"><figcaption class="ctitle">Published</figcaption>'
      '<div class="plot"></div></figure>'
      '<figure class="chart" data-chart="resolved" id="c-resolved" aria-label="Resolutions per week">'
      '<figcaption class="ctitle">Resolved</figcaption><div class="plot"></div>'
      '<div class="legend-row"><span class="li"><span class="key sw-true"></span>Held</span>'
      '<span class="li"><span class="key sw-false"></span>Did not hold</span><span class="li"><span class="key sw-void"></span>Voided or reworded</span>'
      "</div></figure></div>")
    rows = "".join(
        f'<tr><td class="mono" data-l="Week of">{w["date"]}</td><td data-l="Issue">{w["issue"]:02d}</td>'
        f'<td class="num" data-l="Published">{w["added"]}</td><td class="num" data-l="Held">{w["true"]}</td>'
        f'<td class="num" data-l="Did not hold">{w["false"]}</td><td class="num" data-l="Voided or reworded">{w["void"]}</td></tr>'
        for w in C["weeks"])
    A('<details class="tv"><summary>Show as a table</summary><div class="tablewrap"><table>'
      "<thead><tr><th>Week of</th><th>Issue</th><th>Published</th><th>Held</th>"
      f"<th>Did not hold</th><th>Voided or reworded</th></tr></thead><tbody>{rows}</tbody></table></div></details>")

    # Every judgment.
    A(f'<details class="sec" id="all-sec"><summary><h2 id="all">Every judgment'
      f'<span class="sec-count">{n_pub}</span></h2></summary><div class="sec-body">'
      f"<p>All {n_pub} judgments as published, newest first. "
      "Claim wording is frozen at publication.</p>")
    axes = sorted({j["axis"] for j in J})
    A('<div class="filters" role="group" aria-label="Filter the list">'
      '<label>Status <select data-f="status"><option value="">All</option>'
      '<option value="open">Open</option><option value="review">Under review</option>'
      '<option value="true">Held</option><option value="false">Did not hold</option>'
      '<option value="void">Voided or reworded</option></select></label>'
      '<label>Band <select data-f="band"><option value="">All</option>'
      + "".join(f'<option>{e(b["band"])}</option>' for b in data["bands"]
                if any(j["band"] == b["band"] for j in J))
      + '</select></label><label>Axis <select data-f="axis"><option value="">All</option>'
      + "".join(f"<option>{e(a)}</option>" for a in axes)
      + '</select></label><label class="grow">Search <input type="search" data-f="q" '
      'placeholder="Words in the claim"></label><span class="fcount" aria-live="polite"></span></div>')
    body_rows = []
    for j in sorted(J, key=lambda j: (j["registered"], j["deadline"]), reverse=True):
        key = ("review" if j["status"] == "open" and j["under_review"] else
               "void" if j["status"] in ("voided", "respecified") else j["status"])
        res = j["resolved"] or ""
        body_rows.append(
            f'<tr data-status="{key}" data-band="{e(j["band"])}" data-axis="{e(j["axis"])}">'
            f'<td class="mono" data-l="Issue"><a href="{issue_href(j)}">{j["issue"]:02d}</a></td>'
            f'<td data-l="Claim">{e(j["claim"])}</td>'
            f'<td data-l="Band">{band_chip(j["band"], bands)}</td>'
            f'<td data-l="Confidence">{e(j["confidence"])}</td>'
            f'<td data-l="Axis">{e(j["axis"])}</td>'
            f'<td class="mono" data-l="Deadline">{j["deadline"]}</td>'
            f'<td data-l="Status">{status_chip(j)}</td>'
            f'<td class="mono" data-l="Resolved">{res}</td></tr>')
    A('<div class="tablewrap reg"><table><thead><tr><th>Issue</th><th>Claim</th><th>Band</th>'
      "<th>Confidence</th><th>Axis</th><th>Deadline</th><th>Status</th><th>Resolved</th></tr>"
      f"</thead><tbody>{''.join(body_rows)}</tbody></table></div>"
      '<p class="note"><a href="../register/register.json">Download the list as JSON</a>.</p></div></details>')

    # Method.
    A('<h2 id="method">How this is worked out</h2>'
      "<p><b>Why a judgment waits for its deadline.</b> A judgment can resolve before its "
      "deadline in one direction only. <q>X will happen by June</q> can hold in March, "
      "but cannot fail until June. Counting early resolutions as they arrive would fill the "
      "early record with one kind of outcome. So a judgment is scored when its deadline "
      "passes, whenever it resolved, and the record compares like with like.</p>"
      "<p><b>Expected counts.</b> Each judgment is taken at the midpoint of its band. Its "
      "chance of going as expected is that midpoint if the band is above 50%, and one minus it "
      "if below: <i>likely</i> (about 55% to 75%) counts as 0.65, <i>unlikely</i> (about 25% to "
      "35%) as 0.70, <i>highly unlikely</i> as 0.85. The range is the central 90% of the number "
      "that would go as expected if each did so with that chance, independently. Some judgments "
      "turn on related events, so the true range is somewhat wider than shown. The per-band "
      "rows use the plain share of claims that held, which is the direct test of each band.</p>"
      "<p><b>What is left out.</b> Voided and reworded judgments are not scored. A resolution "
      "under review is not counted until it is decided. Judgments made in deep dives are not "
      "listed, because the deep dives are not published.</p>"
      f"<p><b>How much it can say.</b> With few scored judgments, a record that matches its "
      "bands and one that misses them look much the same. Read the counts, not any share "
      "worked out from them, until a band has 25 to 35 scored judgments, and even then only a "
      "large error would show. The quarterly "
      "calibration review sets out the full analysis.</p>"
      '<p><a href="../about/">How to read this</a> explains the bands and the confidence levels.</p>')

    A(f'<div class="foot"><span>AI Safety Assessments</span><span>Track record</span>'
      f"<span>Record as of Issue {latest:02d}, {as_of}</span></div>")

    payload = json.dumps(C, separators=(",", ":")).replace("</", "<\\/")
    A(f'<script type="application/json" id="tr-data">{payload}</script>')
    A(f"<script>{JS.read_text(encoding='utf-8')}</script>")

    target = pathlib.Path(out_dir) / "track-record" / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    head = '<link rel="stylesheet" href="../assets/track-record.css">'
    target.write_text(page("Track record", head + "\n".join(out), "../", f"{site}track-record/",
                           f"Every judgment published in AI Safety Assessments, and how outcomes "
                           f"compare with the probability bands. Record as of Issue {latest:02d}."),
                      encoding="utf-8")
    # The data file travels with the site.
    reg = pathlib.Path(out_dir) / "register"
    reg.mkdir(parents=True, exist_ok=True)
    (reg / "register.json").write_text(pathlib.Path(json_path).read_text(encoding="utf-8"),
                                       encoding="utf-8")
    return C


if __name__ == "__main__":
    import importlib.util
    spec = importlib.util.spec_from_file_location("bs", ROOT / "tools" / "build-site.py")
    bs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bs)
    build(sys.argv[1], sys.argv[2], bs.page, bs.SITE, bs.issue_href)
