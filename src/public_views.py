"""Build the finite, server-hosted page set from the existing public templates.

The static GitHub Pages site remains independent. Page paths and content selection
are fixed at build time; neither URL parameters nor user content become HTML.
"""
import re
from html import escape

from src.public_guard import PAGE_PATHS

LEAGUES = {"en": "Premier League", "es": "La Liga", "de": "Bundesliga",
           "it": "Serie A", "fr": "Ligue 1"}
NAV = {"/": "Overview", "/predict": "Match predictor", "/leagues": "Domestic leagues",
       "/champions-league": "Champions League", "/teams": "Team intelligence", "/fixtures": "Live center",
       "/tactics": "Tactics & scores", "/tournaments": "Tournament simulator",
       "/models": "Model lab", "/monitoring": "Monitoring"}
SECTIONS = ("archive-stats", "predict", "model-lab", "performance", "score-lab", "tournament-lab",
            "monitor-lab", "leagues", "fixtures", "season", "standings", "results", "compare", "champions")
TEAM = '''<section id="team-intelligence" class="panel" aria-labelledby="team-title">
<div class="panel-heading"><div><h2 id="team-title">Compare archived clubs</h2><p class="muted">Competition-specific Elo, recent form and historical meetings. Not current rankings.</p></div></div>
<div class="lab-controls"><div class="field"><label for="team-competition">Competition</label><select id="team-competition"></select></div><div class="field"><label for="team-home">Club A</label><select id="team-home"></select></div><div class="field"><label for="team-away">Club B</label><select id="team-away"></select></div></div>
<button type="button" class="lab-run" id="team-run">Compare clubs &amp; load ratings</button><p id="team-status" class="fineprint lab-status" role="status">Select clubs to inspect their archived records.</p>
<div id="team-output" hidden><div id="team-profiles" class="team-comparison"></div><h3 class="comparison-subtitle">Head-to-head</h3><p id="team-meetings" class="muted"></p><div id="team-h2h" class="h2h-grid"></div><h3 class="comparison-subtitle">Competition Elo rankings</h3><div class="table-scroll lab-tall" tabindex="0" aria-label="Archived Elo ratings"><table><thead><tr><th>Rank</th><th>Club</th><th>Elo</th><th>Matches</th><th>Last seen</th></tr></thead><tbody id="team-ratings"></tbody></table></div><p class="fineprint" id="team-scope"></p></div>
</section>'''


def link(path, title, description):
    return (f'<a class="workspace-card" href="{path}"><strong>{escape(title)}</strong>'
            f'<span>{escape(description)}</span><span class="workspace-arrow" aria-hidden="true">&#8599;</span></a>')


def league_directory(data):
    cards = []
    for code, label in LEAGUES.items():
        history = data["domestic_history"][code]
        model = data["domestic_predictions"][code]
        cards.append(link(f"/leagues/{code}", label,
                          f'{len(history["seasons"])} archived seasons · {model["matches"]:,} matches'))
    return '<div class="workspace-grid">'+''.join(cards)+'</div>'


def overview(data):
    total = data["match_count"] + sum(m["matches"] for m in data["domestic_predictions"].values())
    metrics = (("Competitions", "6"), ("Archived matches", f"{total:,}"),
               ("Models per competition", "3"), ("Outcome modes", "2"))
    stats = ''.join(f'<div class="metric"><span>{k}</span><strong>{v}</strong></div>' for k,v in metrics)
    return (f'<section class="archive-stats" aria-label="Public archive totals">{stats}</section>'
            '<section class="overview-start panel"><div><h2>Explore a matchup</h2><p class="muted">Predict across six competitions with three server-side models, including conditional winner-only results.</p></div><a class="workspace-primary" href="/predict">Open match predictor &#8599;</a></section>'
            '<section class="panel"><div class="panel-heading"><h2>Competitions</h2></div>'+league_directory(data)+
            '<div class="workspace-grid ucl-overview">'+link("/champions-league", "Champions League", f'{len(data["seasons"])} archived seasons · {data["match_count"]:,} matches')+'</div></section>'
            '<section class="panel"><div class="panel-heading"><h2>Analysis tools</h2></div><div class="workspace-grid">'+
            ''.join(link(path, NAV[path], desc) for path,desc in (
                ("/teams","Club profiles, ratings and head-to-head"),("/tactics","Goal-rate scenarios and scorelines"),
                ("/tournaments","UCL knockout and league-stage simulations"),("/fixtures","Authorized upcoming schedule when enabled"),
                ("/models","Chronological model comparisons"),("/monitoring","Historical performance and feature shift")))+'</div></section>')


def render_pages(blob, data):
    """Split at known top-level section boundaries, failing closed on template drift."""
    html = blob.decode("utf-8")
    before, content = html.split('<div id="dashboard" hidden>', 1)
    content, footer = re.split(r'\n    </div>\s*\n    <footer>', content, maxsplit=1)
    ids = "|".join(k for k in SECTIONS if k not in ("archive-stats", "standings"))
    starts = list(re.finditer(r'<section\b(?=[^>]*(?:\bid="(?:'+ids+r')"|class="archive-stats"|aria-labelledby="standing-title"))[^>]*>', content))
    sections = {}
    for i, match in enumerate(starts):
        tag = match.group()
        ident = re.search(r'\bid="([^"]+)"', tag)
        key = ident.group(1) if ident else "archive-stats" if 'class="archive-stats"' in tag else "standings" if 'aria-labelledby="standing-title"' in tag else ""
        if key in sections:
            raise ValueError("Duplicate public view section")
        sections[key] = content[match.start():starts[i+1].start() if i+1<len(starts) else len(content)].strip()
    if tuple(sections) != SECTIONS:
        raise ValueError("Unexpected public view sections")

    descriptions = {"/": "European football research, predictions and historical intelligence.",
                    "/predict": "Select a competition, clubs and model to explore archived outcome probabilities.",
                    "/leagues": "Explore completed domestic seasons, standings and club form.",
                    "/champions-league": "Explore archived UEFA Champions League seasons and results.",
                    "/teams": "Compare club strength and archived records across all six competitions.",
                    "/fixtures": "Upcoming fixtures where the authorized provider feed is enabled.",
                    "/tactics": "Explore hypothetical goal rates across six competitions.",
                    "/tournaments": "Simulate Champions League knockout brackets or historic league-stage schedules.",
                    "/models": "Compare retrospective model performance and validation evidence.",
                    "/monitoring": "Inspect historical feature shift and held-out model performance."}
    contents = {"/": overview(data), "/predict": sections["predict"], "/leagues": league_directory(data),
                "/champions-league": "\n".join(sections[k] for k in ("archive-stats","season","standings","results","compare","champions")),
                "/teams": TEAM, "/fixtures": sections["fixtures"], "/tactics": sections["score-lab"],
                "/tournaments": sections["tournament-lab"], "/models": sections["model-lab"]+sections["performance"],
                "/monitoring": sections["monitor-lab"]}
    for code in LEAGUES:
        contents[f"/leagues/{code}"] = sections["leagues"]
    pages = {}
    for path, name in PAGE_PATHS.items():
        league = path.split("/")[-1] if path.startswith("/leagues/") else None
        active = "/leagues" if league else path
        title = LEAGUES[league] if league else NAV[active]
        workspace = "league" if league else {"/":"overview","/champions-league":"ucl"}.get(path,path.strip("/"))
        nav = ''.join(f'<a href="{href}"'+(' class="active" aria-current="page"' if href==active else '')+
                      (' id="fixtures-nav"' if href=="/fixtures" else '')+f'>{escape(label)}</a>' for href,label in NAV.items())
        context = before.replace('data-inference="server"', f'data-inference="server" data-workspace="{workspace}"'+(f' data-league="{league}"' if league else ''),1)
        context = re.sub(r'<title>.*?</title>', f'<title>Footbot | {escape(title)}</title>', context, count=1)
        context = context.replace('class="brand" href="#main"','class="brand" href="/"')
        context = re.sub(r'<nav aria-label="Main navigation">.*?</nav>', f'<nav aria-label="Main navigation">{nav}</nav>', context, count=1, flags=re.S)
        control = '<div class="field season-control"><label for="season-select">UCL archive season</label><select id="season-select" disabled></select></div>' if workspace=="ucl" else ''
        description = "Archived standings, home/away form and recent season results." if league else descriptions[active]
        hero = f'<div class="hero-heading"><div><h1>{escape(title)}</h1><p class="subtitle">{escape(description)}</p></div>{control}</div>'
        context = re.sub(r'<div class="hero-heading">.*?</div>\s*<noscript>', hero+'\n    <noscript>',context,count=1,flags=re.S)
        context = re.sub(r'(src|href)="([a-z-]+\.(?:js|css))"',r'\1="/\2"',context)
        if workspace not in ("tactics","tournaments","monitoring"):
            context = re.sub(r'\s*<script src="/scenario-labs.js" defer></script>', '', context)
        body = contents[path].replace('href="#predict"','href="/predict"')
        if league:
            body = '<p class="workspace-back"><a href="/leagues">&#8592; All domestic leagues</a></p>'+body
        if workspace == "fixtures":
            body = body.replace('id="fixtures" class="panel" aria-labelledby="fixtures-title" hidden','id="fixtures" class="panel" aria-labelledby="fixtures-title"')
        pages[name] = (context+'<div id="dashboard" hidden>\n'+body+'\n    </div>\n    <footer>'+footer).encode("utf-8")
    return pages
