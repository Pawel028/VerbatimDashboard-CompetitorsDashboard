"""Competitor Insights: one resort against its competitors, from public reviews.

    python app.py          then open http://127.0.0.1:8060
"""
from __future__ import annotations

import os

import pandas as pd
from dash import Dash, Input, Output, State, dash_table, dcc, html
from flask import session

from competitors import analytics as an
from competitors import charts as ch
from competitors import auth, config, nlp, schema, upload
from competitors.data import SUBS

BUNDLE = schema.load_current()
T = BUNDLE["tables"]
HOTELS, REVIEWS, MENTIONS, ISSUES = T["hotels"], T["reviews"], T["mentions"], T["issues"]
NAME = HOTELS.set_index("hotel_id")["hotel"].to_dict()
SITES = REVIEWS.source.value_counts().index.tolist()
THEMES = list(nlp.THEMES)
_default = HOTELS.loc[HOTELS.hotel == config.DEFAULT_RESORT, "hotel_id"]
DEFAULT_ID = int(_default.iloc[0] if len(_default) else HOTELS.sort_values("n_reviews").hotel_id.iloc[-1])

app = Dash(__name__, title="Competitor Insights", suppress_callback_exceptions=True, update_title=None)
server = app.server
auth.init_auth(server)
upload.init_upload(server)
app.index_string = """<!DOCTYPE html>
<html lang="en"><head>{%metas%}<title>{%title%}</title>
<link rel="icon" href="/assets/favicon.svg">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
{%css%}</head><body>{%app_entry%}<footer>{%config%}{%scripts%}{%renderer%}</footer></body></html>"""

NAV = [("/", "Overview"), ("/pain", "Pain points vs competitors"), ("/drivers", "Experience drivers"),
       ("/hotels", "Hotels & categories")]


# ------------------------------------------------------------------ selection
def competitor_pool(resort: int, prices, ratings) -> pd.DataFrame:
    """Every hotel except the chosen resort, inside the chosen categories (empty = all)."""
    h = HOTELS[HOTELS.hotel_id != resort]
    if prices:
        h = h[h.price_category.isin(prices)]
    if ratings:
        h = h[h.rating_category.isin(ratings)]
    return h


class Scope:
    """The data behind one set of filters: a = the resort, b = its competitors."""

    def __init__(self, resort, prices, ratings, chosen, sites):
        self.id = int(resort or DEFAULT_ID)
        self.name = NAME[self.id]
        pool = competitor_pool(self.id, prices, ratings)
        self.comp = pool[pool.hotel_id.isin(chosen)] if chosen else pool
        self.comp_ids = self.comp.hotel_id.tolist()
        self.sites = sites or SITES
        r = REVIEWS[REVIEWS.source.isin(self.sites) & REVIEWS.hotel_id.isin([self.id, *self.comp_ids])]
        self.a, self.b = r[r.hotel_id == self.id], r[r.hotel_id != self.id]
        self.read = r[r.analysed]
        self.mentions = MENTIONS[MENTIONS.review_id.isin(self.read.review_id)]
        self.issues = ISSUES[ISSUES.review_id.isin(self.read.review_id)]
        self.complaints = self.mentions[self.mentions.tone == "Negative"]
        self.weights = an.site_weights(self.a[self.a.analysed], self.b[self.b.analysed])

    def compare(self, hits, key, names):
        return an.compare(self.read, hits, key, self.id, self.comp_ids, names)

    def with_own(self, hits, key, names):
        """compare(), plus the share over all the resort's written reviews ("own"), which does not depend on the competitors."""
        mine = self.read[self.read.hotel_id == self.id].review_id
        h = hits.loc[hits.review_id.isin(mine), [key, "review_id"]].drop_duplicates()
        n = h[key].value_counts().reindex(names, fill_value=0)
        own = pd.DataFrame({key: names, "own": n.to_numpy() / max(len(mine), 1), "own_n": n.to_numpy()})
        return own.merge(self.compare(hits, key, names), on=key, how="left")

    def dots(self) -> str:
        """How to read the charts with a fixed bar for the resort."""
        text = "Dark bar: all the resort's written reviews, the same whichever competitors you choose. "
        if self.weights.empty:
            return text + "These competitors share no review site with it, so they are not shown."
        return text + f"To compare fairly, use the light and gold dots: both sides on {self.basis()}."

    def basis(self) -> str:
        """The review sites behind the like-for-like numbers, as words: 'TripAdvisor and Booking.com'."""
        return " and ".join(self.weights.index) or "no shared review site"

    def note(self) -> str:
        """Which review sites the like-for-like comparison rests on."""
        if self.weights.empty:
            return "No review site has at least 5 written reviews for both sides, so a fair comparison is not possible with these filters."
        left = sorted(set(self.a.source) - set(self.weights.index))
        text = "Comparisons use only the review sites both sides have, so the resort's compared numbers change with the competitors. Now: " + ", ".join(f"{s} ({w:.0%})" for s, w in self.weights.items())
        if left:
            text += f". {', '.join(left)} left out of the comparison: not enough written reviews on both sides"
        return text + "."


# ------------------------------------------------------------------ pieces
def card(title, body, sub=None):
    return html.Div([html.Div([html.H3(title), html.P(sub, className="card-sub") if sub else None], className="card-head"), body],
                    className="card")


def graph(fig):
    return dcc.Graph(figure=fig, config=ch.CONFIG)


def kpi(label, value, note, tone=""):
    return html.Div([html.Div(label, className="kpi-label"), html.Div(value, className=f"kpi-value {tone}"),
                     html.Div(note, className="kpi-note")], className="kpi")


def insight(kicker, title, body):
    return html.Div([html.Div(kicker, className="insight-kicker"), html.Div(title, className="insight-title"),
                     html.Div(body, className="insight-body")], className="insight")


def header(title, lead, s: Scope):
    detail = f"{s.name}: {len(s.a):,} reviews · {len(s.comp_ids)} competitor{'' if len(s.comp_ids) == 1 else 's'}: {len(s.b):,} reviews"
    return html.Div([html.H1(title), html.P(lead, className="lead"),
                     html.Div([html.Span("Data used", className="scope-tag"), html.Span(detail),
                               html.Span(s.note(), className="scope-detail")], className="scope-badge")], className="page-header")


def fmt(x, spec):
    return "–" if x is None or x != x else format(x, spec)


def rupees(x):
    return "–" if x is None or x != x else f"₹{x:,.0f}"


def table(tid, rows, columns, **kw):
    return dash_table.DataTable(
        id=tid, data=rows, columns=columns, sort_action="native", style_as_list_view=True,
        style_cell={"textAlign": "left", "whiteSpace": "normal", "height": "auto", "fontFamily": "Inter, sans-serif", "fontSize": 13,
                    "padding": "9px 8px", "color": ch.INK, "border": "none", "borderBottom": f"1px solid {ch.GRID}"},
        style_header={"fontWeight": 600, "backgroundColor": ch.SAND, "color": ch.INK_SOFT}, **kw)


def versus(own, comp, spec, unit, resort: pd.DataFrame, rival: pd.DataFrame):
    """Note under a headline number: both sides on the review sites they share, which depend on the competitors chosen."""
    sites = an.site_weights(resort, rival).index
    if own != own or not len(sites):
        return "No review site in common with these competitors, so no fair comparison"
    return [f"On {' and '.join(sites)}: {fmt(own, spec)}{unit}, competitors ", html.B(f"{fmt(comp, spec)}{unit}")]


def split(resort: pd.DataFrame, rival: pd.DataFrame, col: str, buckets: list) -> pd.DataFrame:
    """Shares for the charts: "all" = every review of the resort (fixed), then both sides on the sites they share."""
    out = pd.DataFrame({"all": resort[col].value_counts(normalize=True).reindex(buckets, fill_value=0.0)})
    both = an.like_for_like_shares(resort, rival, col, buckets)
    return out if both.empty else out.join(both)


# ------------------------------------------------------------------ pages
def page_overview(s: Scope):
    ra, rb = an.like_for_like_mean(s.a, s.b, "final_rating")
    flag = s.read.assign(complains=s.read.review_id.isin(s.complaints.review_id).astype(float))
    fa, fb = flag[flag.hotel_id == s.id], flag[flag.hotel_id != s.id]
    ca, cb = an.like_for_like_mean(fa, fb, "complains")
    oa, ob = an.like_for_like_mean(s.a, s.b, "owner_replied")
    me = HOTELS[HOTELS.hotel_id == s.id].iloc[0]
    ranked = pd.concat([HOTELS[HOTELS.hotel_id == s.id], s.comp])
    ranked = ranked[ranked.rating_category != config.FEW_REVIEWS]
    rank = int((ranked.adjusted_rating > me.adjusted_rating).sum()) + 1
    themes = s.compare(s.complaints, "theme", THEMES)
    praise = s.compare(s.mentions[s.mentions.tone == "Positive"], "theme", THEMES)

    cards = []
    worse, better = themes[themes.verdict == "More complaints"], themes[themes.verdict == "Fewer complaints"]
    if len(worse):
        w = worse.sort_values("gap").iloc[-1]
        cards.append(insight("Behind competitors", w.theme, f"On {s.basis()}, {w.resort:.1%} of the resort's reviews complain about it, against {w.comp:.1%} for competitors."))
    elif len(themes) and themes.resort_n.sum():
        w = themes.sort_values("gap").iloc[-1]
        cards.append(insight("Closest to a weak spot", w.theme,
                             f"On {s.basis()}, {w.resort:.1%} of reviews complain, against {w.comp:.1%} for competitors. The difference is too small to be sure."))
    own = an.fix_first(s.a, s.mentions[s.mentions.hotel_id == s.id])
    if len(own):
        cards.append(insight("Fix first at the resort", own.index[0],
                             f"{int(own.n.iloc[0])} reviews complain and rate the stay {own.rating.iloc[0]:.1f} ★ on average. All the resort's review sites are counted."))
    if len(better):
        b = better.sort_values("gap").iloc[0]
        cards.append(insight("Ahead of competitors", b.theme, f"On {s.basis()}, only {b.resort:.1%} of reviews complain, against {b.comp:.1%} for competitors."))
    elif (praise.verdict == "More complaints").any():      # verdicts are about frequency; here the hits are praise
        b = praise.sort_values("gap").iloc[-1]
        cards.append(insight("Praised more than competitors", b.theme, f"On {s.basis()}, {b.resort:.0%} of reviews praise it, against {b.comp:.0%} for competitors."))

    med = s.comp.avg_room_price.median()
    shares = split(s.a, s.b, "sentiment", an.SENTIMENTS)
    stars = split(s.a, s.b, "stars", [5, 4, 3, 2, 1])
    shared = an.site_weights(s.a, s.b).index
    on = f"on {' and '.join(shared)}"
    labels = {"all": f"{ch.short(s.name, 24)}, all reviews", "resort": f"{ch.short(s.name, 24)}, {on}", "comp": f"Competitors, {on}"}
    labels = {k: v for k, v in labels.items() if k in shares}
    how = (f"The first {ch.short(s.name, 24)} bar counts all its reviews and does not change with the competitors. " +
           (f"To compare fairly, use the bars {on}, where both sides have enough reviews." if len(shared) else "These competitors share no review site with it, so there is no fair comparison."))
    return html.Div([
        header("Overview", f"Where {s.name} stands against its competitors, from 2026 guest reviews.", s),
        html.Div([
            # the big numbers count all the resort's reviews, so they do not move when the competitors change
            kpi("Average rating", f"{fmt(s.a.final_rating.mean(), '.2f')} ★", versus(ra, rb, ".2f", " ★", s.a, s.b)),
            kpi("Reviews with a complaint", fmt(fa.complains.mean(), ".1%"), versus(ca, cb, ".1%", "", fa, fb)),
            kpi("Owner replies", fmt(s.a.owner_replied.mean(), ".0%"), versus(oa, ob, ".0%", "", s.a, s.b)),
            kpi("Room price per night", rupees(me.avg_room_price), ["Competitor median ", html.B(rupees(med))]),
            kpi("Rating rank", f"{rank} of {len(ranked)}" if me.rating_category != config.FEW_REVIEWS else "–", "by adjusted rating"),
            kpi("Category", me.price_category, me.rating_category),
        ], className="kpi-row"),
        html.Div(cards, className="insight-row"),
        card("Price and rating", graph(ch.price_map(pd.concat([HOTELS[HOTELS.hotel_id == s.id], s.comp]), s.id)),
             "Each dot is a hotel; the lines are the category borders. Hotels without a listed price are not shown. "
             "Ratings are adjusted so that hotels reviewed on different sites can be compared."),
        html.Div([
            card("Sentiment", graph(ch.stacked(shares, labels)),
                 "4 stars and more is positive, 2 and less negative. " + how),
            card("Star ratings", graph(ch.stars(stars, labels)), "Share of reviews per star. " + how),
        ], className="grid-2"),
    ])


def page_pain(s: Scope):
    themes = s.compare(s.complaints, "theme", THEMES)
    issues = s.with_own(s.issues, "issue", list(nlp.ISSUES)).sort_values("own", ascending=False, kind="stable")
    issues = issues[issues.own > 0].head(14)

    sites = []
    for side, d in (("resort", s.read[s.read.hotel_id == s.id]), ("comp", s.read[s.read.hotel_id != s.id])):
        g = d.assign(c=d.review_id.isin(s.complaints.review_id)).groupby("source").c.agg(["size", "mean"])
        sites += [{"source": k, "side": side, "n": int(v["size"]), "share": v["mean"]} for k, v in g[g["size"] >= 5].iterrows()]
    sites = pd.DataFrame(sites, columns=["source", "side", "n", "share"])
    sites = sites[sites.source.isin(sites[sites.side == "resort"].source)]

    n = s.read.groupby("hotel").size()
    big = [h for h in n[n >= 30].sort_values(ascending=False).index if h != s.name]
    rows = ([s.name] if s.name in n.index else []) + big
    hm = (s.complaints.assign(hotel=s.complaints.hotel_id.map(NAME)).groupby(["hotel", "theme"]).review_id.nunique()
          .unstack(fill_value=0).reindex(index=rows, columns=THEMES, fill_value=0))
    hm = hm.div(n.reindex(rows), axis=0)

    return html.Div([
        header("Pain points vs competitors", f"What guests of {s.name} complain about, and whether competitors' guests complain more or less.", s),
        html.Div([
            card("Better or worse than competitors", graph(ch.gap(themes, "theme")),
                 f"Difference in the share of reviews with a complaint, both sides on {s.basis()}, so it changes with the competitors. "
                 "The line is the 95% range: if it crosses zero, the difference may be chance."),
            card("Fix first at the resort", graph(ch.fix_first(an.fix_first(s.a, s.mentions[s.mentions.hotel_id == s.id]))),
                 "The resort's own complaints on every review site, ranked by how many and how much lower those guests rate."),
        ], className="grid-2"),
        html.Div([
            card("Specific issues", graph(ch.dumbbell(issues, "issue", s.name, "of reviews")),
                 "Share of written reviews that raise each issue, most frequent at the resort first. " + s.dots()),
            card("Reviews with a complaint, by review site", graph(ch.complaints_by_site(sites, s.name)),
                 "Guests are more critical on some sites. Sites with fewer than 5 written reviews are left out."),
        ], className="grid-2"),
        card("Complaints by hotel", graph(ch.heatmap(hm, n, s.name)),
             "Share of written reviews that complain about each theme, for hotels with 30 or more. "
             "Not adjusted for review site, so read single hotels with care."),
        card("What guests said", html.Div([
            html.Div([
                dcc.Dropdown(id="q-side", options=[{"label": s.name, "value": "a"}, {"label": "Competitors", "value": "b"}], value="a",
                             clearable=False, className="dd"),
                dcc.Dropdown(id="q-theme", options=THEMES, placeholder="All themes", className="dd"),
                dcc.Dropdown(id="q-issue", options=list(nlp.ISSUES), placeholder="All issues", className="dd"),
            ], className="toolbar"),
            html.Div(id="q-table")]), "The part of each review that was read as a complaint, newest first."),
    ])


def page_drivers(s: Scope):
    ma, mb = s.mentions[s.mentions.hotel_id == s.id], s.mentions[s.mentions.hotel_id != s.id]
    talk = s.with_own(s.mentions, "theme", THEMES).sort_values("own", ascending=False, kind="stable")
    praise = s.with_own(s.mentions[s.mentions.tone == "Positive"], "theme", THEMES).sort_values("own", ascending=False, kind="stable")
    order = talk.theme.tolist()
    sub = {}
    for col, label in SUBS.items():
        x, y = s.a[col].mean(), an.like_for_like_mean(s.a, s.b, col)[1]      # one site only, so the resort's mean is already fair
        if x == x:
            sub[label.replace("Sleep Quality", "Sleep quality")] = dict(resort=x, comp=y, resort_n=int(s.a[col].notna().sum()), comp_n=int(s.b[col].notna().sum()))
    return html.Div([
        header("Experience drivers", "Which parts of the stay guests talk about, and how each one moves the rating.", s),
        html.Div([
            card("What guests talk about", graph(ch.dumbbell(talk, "theme", s.name, "of reviews mention it")),
                 "Share of written reviews that mention each theme. " + s.dots()),
            card("What guests praise", graph(ch.dumbbell(praise, "theme", s.name, "of reviews praise it")),
                 "Share of written reviews that praise each theme. " + s.dots()),
        ], className="grid-2"),
        html.Div([
            card(f"What moves the rating: {s.name}", graph(ch.rating_impact(ma, s.a[s.a.analysed].final_rating.mean(), order)),
                 "Average rating of reviews that praise or criticise a theme (5 or more reviews). A wide gap means it matters a lot."),
            card("What moves the rating: competitors", graph(ch.rating_impact(mb, s.b[s.b.analysed].final_rating.mean(), order)),
                 "The same for the competitors chosen above."),
        ], className="grid-2"),
        card("Sub-ratings", graph(ch.subratings(pd.DataFrame(sub).T, s.name)),
             "Scores guests gave for single parts of the stay. Only TripAdvisor collects these, so the resort's scores do not change with the competitors."),
    ])


def page_hotels(s: Scope):
    d = pd.concat([HOTELS[HOTELS.hotel_id == s.id], s.comp]).sort_values("adjusted_rating", ascending=False)
    rows = [{"hotel": r.hotel, "role": "Your resort" if r.hotel_id == s.id else "Competitor", "price": None if r.avg_room_price != r.avg_room_price else round(r.avg_room_price),
             "pc": r.price_category, "adj": round(r.adjusted_rating, 2), "avg": round(r.avg_rating, 2), "rc": r.rating_category, "n": r.n_reviews}
            for r in d.itertuples()]
    num = {"type": "numeric"}
    cols = [{"name": "Hotel", "id": "hotel"}, {"name": "Role", "id": "role"},
            {"name": "Price per night (₹)", "id": "price", **num, "format": {"specifier": ",.0f"}}, {"name": "Price category", "id": "pc"},
            {"name": "Adjusted rating", "id": "adj", **num, "format": {"specifier": ".2f"}},
            {"name": "Plain average", "id": "avg", **num, "format": {"specifier": ".2f"}},
            {"name": "Rating category", "id": "rc"}, {"name": "Reviews", "id": "n", **num, "format": {"specifier": ",.0f"}}]
    grid = pd.crosstab(d.price_category, d.rating_category).reindex(index=config.PRICE_CATEGORIES, columns=config.RATING_CATEGORIES, fill_value=0)
    lim = [f"{n}: " + (f"under ₹{hi:,.0f}" if not lo else f"₹{lo:,.0f} and more" if hi == float("inf") else f"₹{lo:,.0f} to ₹{hi:,.0f}")
           for n, lo, hi in config.PRICE_BANDS]
    lim2 = [f"{n}: " + (f"under {hi}" if not lo else f"{lo} and more" if hi > 5 else f"{lo} to {hi}") for n, lo, hi in config.RATING_BANDS]
    return html.Div([
        header("Hotels & categories", "How each hotel is sorted by average room price and average rating.", s),
        html.Div([
            card("Hotels per category", html.Table([
                html.Thead(html.Tr([html.Th("")] + [html.Th(c, className="num") for c in grid.columns])),
                html.Tbody([html.Tr([html.Td(i)] + [html.Td(int(v) or "–", className="num") for v in row]) for i, row in zip(grid.index, grid.to_numpy())]),
            ], className="simple-table"), "Your resort and the competitors chosen above."),
            card("How the categories work", html.Ul([
                html.Li("Price per night. " + "; ".join(lim) + "."),
                html.Li("Adjusted rating. " + "; ".join(lim2) + f". Hotels with fewer than {config.MIN_REVIEWS} reviews get no rating category."),
                html.Li("The adjusted rating puts every hotel on the same mix of review sites, because the same hotel usually scores lower on Booking.com than on TripAdvisor."),
                html.Li("Prices are the middle of up to 3 sample prices on Booking.com, so treat them as a guide."),
            ], className="verdict-list")),
        ], className="grid-2"),
        card("All hotels", table("hotel-table", rows, cols, style_cell_conditional=[{"if": {"column_id": c}, "textAlign": "right"} for c in ("price", "adj", "avg", "n")],
                                 style_data_conditional=[{"if": {"filter_query": '{role} = "Your resort"'}, "backgroundColor": "#E6F3F4", "fontWeight": 600}],
                                 export_format="csv"), "Click a column title to sort."),
    ])


PAGES = {"/": page_overview, "/pain": page_pain, "/drivers": page_drivers, "/hotels": page_hotels}


# ------------------------------------------------------------------ layout
def filter_box(label, control, cls=""):
    return html.Div([html.Label(label, className="filter-label"), control], className=f"filter {cls}")


app.layout = html.Div([
    dcc.Location(id="url"),
    html.Aside([
        html.Div([html.Img(src="/assets/favicon.svg", alt=""), html.Span("Competitor Insights")], className="brand"),
        html.Div("Guest reviews 2026", className="brand-sub"),
        html.Nav(id="nav", className="nav"),
        html.Div([html.Div(id="side-links", className="side-links"), html.Div(f"Data: {BUNDLE['source']}", className="side-meta"), html.Div(f"Built {BUNDLE['built']}", className="side-meta")], className="side-foot"),
    ], className="sidebar"),
    html.Main([
        html.Header([
            filter_box("Your resort", dcc.Dropdown(id="f-resort", options=[{"label": n, "value": i} for i, n in sorted(NAME.items(), key=lambda x: x[1])],
                                                   value=DEFAULT_ID, clearable=False, className="dd"), "wide filter-resort"),
            filter_box("Price category", dcc.Dropdown(id="f-price", options=config.PRICE_CATEGORIES, multi=True, placeholder="All prices", className="dd")),
            filter_box("Rating category", dcc.Dropdown(id="f-rating", options=config.RATING_CATEGORIES, multi=True, placeholder="All ratings", className="dd")),
            filter_box("Competitors", dcc.Dropdown(id="f-comp", multi=True, className="dd"), "wide"),
            filter_box("Review sites", dcc.Dropdown(id="f-sites", options=SITES, multi=True, placeholder="All sites", className="dd")),
        ], className="topbar"),
        dcc.Loading(html.Div(id="page"), type="dot", color=ch.OCEAN, delay_show=250),
        html.Footer("Themes and complaints are found by word rules in English and Hinglish reviews, so small numbers are a guide, not a measurement. "
                    "Reviews in other languages count in the ratings but not in the text analysis.", className="footnote"),
    ], className="main"),
], className="shell")

FILTERS = [Input("f-resort", "value"), Input("f-price", "value"), Input("f-rating", "value"), Input("f-comp", "value"), Input("f-sites", "value")]


@app.callback(Output("nav", "children"), Input("url", "pathname"))
def nav(path):
    return [dcc.Link(label, href=href, className="nav-link active" if path == href else "nav-link") for href, label in NAV]


@app.callback(Output("side-links", "children"), Input("url", "pathname"))
def side_links(_):
    data = [html.A("Data", href="/admin/data")] if config.CAN_UPLOAD and session.get("user") in config.ADMINS else []
    return data + [html.A("Sign out", href="/logout")]


@app.callback(Output("f-comp", "options"), Output("f-comp", "value"), Output("f-comp", "placeholder"),
              Input("f-resort", "value"), Input("f-price", "value"), Input("f-rating", "value"), State("f-comp", "value"))
def competitor_options(resort, prices, ratings, chosen):
    pool = competitor_pool(int(resort), prices, ratings).sort_values("hotel")
    keep = [c for c in chosen or [] if c in set(pool.hotel_id)]
    return [{"label": r.hotel, "value": r.hotel_id} for r in pool.itertuples()], keep, f"All {len(pool)} in these categories"


@app.callback(Output("page", "children"), Input("url", "pathname"), *FILTERS)
def render(path, resort, prices, ratings, chosen, sites):
    s = Scope(resort, prices, ratings, chosen, sites)
    if not s.comp_ids:
        return html.Div([html.H1("No competitors in this selection"), html.P("No hotel is in both chosen categories. Clear one of them.", className="lead")], className="page-header")
    return PAGES.get(path or "/", page_overview)(s)


@app.callback(Output("q-table", "children"), Input("q-side", "value"), Input("q-theme", "value"), Input("q-issue", "value"), *FILTERS)
def quotes(side, theme, issue, resort, prices, ratings, chosen, sites):
    s = Scope(resort, prices, ratings, chosen, sites)
    d = s.issues[s.issues.issue == issue] if issue else s.complaints
    d = d[(d.hotel_id == s.id) if side == "a" else (d.hotel_id != s.id)]
    if theme:
        d = d[d.theme == theme]
    d = d.merge(REVIEWS[["review_id", "hotel", "date", "text"]], on="review_id").sort_values("date", ascending=False)
    if d.empty:
        return html.P("No complaints match this selection.", className="muted")
    d = d.groupby(["review_id", "hotel", "source", "final_rating", "date", "text"], sort=False).agg(
        theme=("theme", ", ".join), snippet=("snippet", lambda x: " … ".join(dict.fromkeys(x)))).reset_index()
    rows = [{"date": r.date.strftime("%b %Y"), "hotel": r.hotel, "source": r.source, "rating": round(r.final_rating, 1), "theme": r.theme, "text": r.snippet}
            for r in d.itertuples()]
    cols = [{"name": n, "id": i} for n, i in (("When", "date"), ("Hotel", "hotel"), ("Site", "source"), ("Rating", "rating"), ("Themes", "theme"), ("Complaint", "text"))]
    if side == "a":
        cols.pop(1)
    tips = [{"text": {"value": r.text[:1200], "type": "text"}} for r in d.itertuples()]
    return html.Div([html.P(f"{len(rows):,} reviews. Hold the pointer over a complaint to read the whole review.", className="muted"),
                     table("quote-rows", rows, cols, page_size=8, tooltip_data=tips, tooltip_duration=None,
                           style_cell_conditional=[{"if": {"column_id": "text"}, "width": "48%"}, {"if": {"column_id": "date"}, "width": "80px"}])])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8060")), debug=False)
