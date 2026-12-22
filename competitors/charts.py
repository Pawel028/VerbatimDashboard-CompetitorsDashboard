"""Chart builders. The resort is always teal and its competitors always gold."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from . import analytics, config
from .analytics import SENTIMENTS

OCEAN, GOLD = "#00809A", "#B8860B"
OCEAN_LIGHT = "#7FC4D1"        # the resort again, on part of its reviews
INK, INK_SOFT, MUTED, GRID, SAND = "#17323A", "#4B6168", "#8A9A9E", "#E8E2D6", "#F7F3EC"
POS, NEU, NEG = "#0F7C8C", "#B9B4AA", "#C8553D"
SENTIMENT_COLORS = {"Positive": POS, "Neutral": NEU, "Negative": NEG}
VERDICT_COLORS = {"More complaints": NEG, "No clear difference": NEU, "Fewer complaints": POS}

pio.templates["competitors"] = go.layout.Template(layout=dict(
    font=dict(family="Inter, Segoe UI, sans-serif", size=13, color=INK_SOFT),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=10, r=20, t=34, b=44), bargap=.3,
    xaxis=dict(title_font_size=12, gridcolor=GRID, linecolor=GRID, ticks="", zeroline=False, automargin=True),
    yaxis=dict(title_font_size=12, showgrid=False, zeroline=False, automargin=True, ticks="", ticksuffix="  "),
    legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, title=None),
    hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=dict(color=INK, size=12))))
pio.templates.default = "competitors"
CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
          "toImageButtonOptions": {"format": "png", "scale": 2}}


def empty(msg="Not enough reviews for these filters") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=MUTED, size=14))
    return fig.update_layout(height=240, xaxis_visible=False, yaxis_visible=False)


def _dot(color, size=12, **kw):
    return dict(color=color, size=size, line=dict(color="white", width=2), **kw)


def short(name: str, n: int = 30) -> str:
    return name if len(name) <= n else name[:n - 1].rstrip() + "…"


# ------------------------------------------------------------------ resort vs competitors
def dumbbell(d: pd.DataFrame, key: str, resort: str, noun: str) -> go.Figure:
    """Per row: the resort on all its reviews (own), and resort and competitors on the sites they share, joined by a line."""
    if d.empty:
        return empty()
    d = d.iloc[::-1]
    both = d[d.comp.notna()]
    fig = go.Figure()                    # a bar, a big and a small dot: all stay visible on the same spot
    for r in both.itertuples():
        fig.add_shape(type="line", x0=r.resort, x1=r.comp, y0=getattr(r, key), y1=getattr(r, key),
                      line=dict(color=GRID, width=4), layer="below")
    if len(both):
        fig.add_scatter(x=both.comp, y=both[key], mode="markers", name="Competitors, shared sites", marker=_dot(GOLD, 16), cliponaxis=False,
                        hovertemplate=f"<b>%{{y}}</b><br>Competitors, shared sites: %{{x:.1%}} {noun}<extra></extra>")
        fig.add_scatter(x=both.resort, y=both[key], mode="markers", name=f"{short(resort, 24)}, shared sites", marker=_dot(OCEAN_LIGHT, 10), cliponaxis=False,
                        customdata=both.resort_n,
                        hovertemplate=f"<b>%{{y}}</b><br>{resort}, shared sites: %{{x:.1%}} {noun}<br>%{{customdata:.0f}} reviews<extra></extra>")
    fig.add_scatter(x=d.own, y=d[key], mode="markers", name=f"{short(resort, 24)}, all reviews", marker=dict(symbol="line-ns", size=13, line=dict(color=OCEAN, width=5)), cliponaxis=False, customdata=d.own_n,
                    hovertemplate=f"<b>%{{y}}</b><br>{resort}, all reviews: %{{x:.1%}} {noun}<br>%{{customdata}} reviews<extra></extra>")
    top = max(d[["own", "resort", "comp"]].max().max(), .01)
    return fig.update_layout(height=130 + 31 * len(d), legend_traceorder="reversed",
                             yaxis=dict(categoryorder="array", categoryarray=d[key].tolist()),
                             xaxis=dict(tickformat=".1~%", range=[-.03 * top, 1.05 * top], title="Share of reviews"))


def gap(d: pd.DataFrame, key: str) -> go.Figure:
    """Difference in complaint share, resort minus competitors, with its 95% interval."""
    if d.empty:
        return empty()
    d = d.sort_values("gap")
    fig = go.Figure()
    for verdict, color in VERDICT_COLORS.items():
        s = d[d.verdict == verdict]
        fig.add_scatter(
            x=s.gap * 100, y=s[key], mode="markers", name=verdict, marker=_dot(color, 13),
            error_x=dict(type="data", symmetric=False, array=(s.hi - s.gap) * 100, arrayminus=(s.gap - s.lo) * 100,
                         color=color, thickness=2, width=0),
            customdata=list(zip(s.resort, s.comp, s.resort_n)),
            hovertemplate="<b>%{y}</b><br>Resort %{customdata[0]:.1%} (%{customdata[2]} reviews)<br>Competitors %{customdata[1]:.1%}"
                          "<br>Gap %{x:+.1f} points<extra></extra>")
    fig.add_vline(x=0, line=dict(color=MUTED, width=1.5))
    return fig.update_layout(
        height=90 + 31 * len(d), yaxis=dict(categoryorder="array", categoryarray=d[key].tolist()),
        xaxis=dict(title="Percentage points against competitors (right of zero = more complaints)", tickformat="+.0f"))


def fix_first(d: pd.DataFrame) -> go.Figure:
    if d.empty:
        return empty("No complaints in these reviews")
    d = d.iloc[::-1]
    fig = go.Figure(go.Bar(
        x=d.priority, y=d.index, orientation="h", marker=dict(color=NEG, cornerradius=4), text=[f"{n} reviews" for n in d.n],
        textposition="outside", cliponaxis=False, textfont=dict(color=INK_SOFT), customdata=list(zip(d.n, d.rating)),
        hovertemplate="<b>%{y}</b><br>%{customdata[0]} reviews complain<br>They rate the stay %{customdata[1]:.2f} ★<extra></extra>"))
    return fig.update_layout(height=80 + 31 * len(d), margin=dict(t=10, r=80), xaxis_title="Priority = complaints × rating drop")


def complaints_by_site(d: pd.DataFrame, resort: str) -> go.Figure:
    """d: source, side ('resort'/'comp'), n, share."""
    if d.empty:
        return empty()
    order = d[d.side == "resort"].sort_values("n", ascending=False).source.tolist()
    fig = go.Figure()
    for side, name, color in (("resort", resort, OCEAN), ("comp", "Competitors", GOLD)):
        s = d[d.side == side].set_index("source").reindex(order).dropna()
        fig.add_bar(x=s.index, y=s.share, name=name, marker=dict(color=color, cornerradius=4), customdata=s.n,
                    text=[f"{v:.0%}" for v in s.share], textposition="outside", cliponaxis=False, textfont=dict(color=INK_SOFT),
                    hovertemplate=f"<b>%{{x}}</b><br>{name}: %{{y:.1%}} of %{{customdata:,}} reviews complain<extra></extra>")
    return fig.update_layout(height=480, bargroupgap=.06, xaxis=dict(showgrid=False),
                             yaxis=dict(tickformat=".0%", showgrid=True, gridcolor=GRID, rangemode="tozero"))


def heatmap(share: pd.DataFrame, n: pd.Series, resort: str) -> go.Figure:
    """Hotels x themes, share of reviews that complain. The resort is the first row."""
    if share.empty:
        return empty()
    share = share.iloc[::-1]
    rows = [f"<b>{short(h)}</b>" if h == resort else short(h) for h in share.index]
    fig = go.Figure(go.Heatmap(
        z=share.to_numpy(), x=share.columns, y=rows, zmin=0, zmax=.2, xgap=2, ygap=2,
        colorscale=[[0, "#FBF7F0"], [.5, "#E7A896"], [1, "#A83E28"]],
        customdata=[[(h, int(n[h]))] * share.shape[1] for h in share.index],
        colorbar=dict(tickformat=".0%", thickness=10, outlinewidth=0, title=dict(text="Complain", side="right"),
                      tickvals=[0, .05, .1, .15, .2], ticktext=["0%", "5%", "10%", "15%", "20%+"]),
        hovertemplate="<b>%{customdata[0]}</b><br>%{x}: %{z:.1%} of %{customdata[1]} reviews complain<extra></extra>"))
    return fig.update_layout(height=130 + 24 * len(share), margin=dict(t=10, b=10),
                             xaxis=dict(side="top", tickangle=-35, showgrid=False))


# ------------------------------------------------------------------ overview
def stacked(shares: pd.DataFrame, labels: dict[str, str]) -> go.Figure:
    """Sentiment split, one bar per column of shares that has a label."""
    if shares.empty:
        return empty()
    fig = go.Figure()
    for s in SENTIMENTS:
        fig.add_bar(y=list(labels.values()), x=[shares.loc[s, k] for k in labels], name=s, orientation="h",
                    marker=dict(color=SENTIMENT_COLORS[s], line=dict(color="white", width=2)),
                    text=[f"{shares.loc[s, k]:.0%}" if shares.loc[s, k] >= .05 else "" for k in labels], textposition="inside",
                    insidetextanchor="middle", textangle=0, textfont=dict(color=INK if s == "Neutral" else "white"),
                    hovertemplate=f"<b>%{{y}}</b><br>{s}: %{{x:.1%}}<extra></extra>")
    return fig.update_layout(barmode="stack", height=340, bargap=.45, xaxis=dict(tickformat=".0%", range=[0, 1], showgrid=False),
                             yaxis=dict(autorange="reversed", tickvals=list(labels.values()), ticktext=[v.replace(", ", "<br>", 1) for v in labels.values()]))


def stars(shares: pd.DataFrame, labels: dict[str, str]) -> go.Figure:
    """Share of reviews per star, one bar per column of shares that has a label."""
    if shares.empty:
        return empty()
    x = [f"{s} ★" for s in shares.index]
    fig = go.Figure()
    colors = {"all": OCEAN, "resort": OCEAN_LIGHT, "comp": GOLD}
    for k, name in labels.items():
        color = colors[k]
        fig.add_bar(x=x, y=shares[k], name=name, marker=dict(color=color, cornerradius=4), text=[f"{v:.0%}" for v in shares[k]],
                    textposition="outside", cliponaxis=False, textfont=dict(color=INK_SOFT),
                    hovertemplate=f"<b>%{{x}}</b><br>{name}: %{{y:.1%}}<extra></extra>")
    return fig.update_layout(height=340, bargroupgap=.06, xaxis=dict(showgrid=False),
                             yaxis=dict(tickformat=".0%", showgrid=True, gridcolor=GRID))


def price_map(hotels: pd.DataFrame, resort_id: int) -> go.Figure:
    """Price against rating, with the category borders."""
    d = hotels[hotels.avg_room_price.notna()]
    if d.empty:
        return empty("None of these hotels has a room price")
    fig = go.Figure()
    for lo in [b[1] for b in config.PRICE_BANDS[1:]]:
        fig.add_vline(x=lo, line=dict(color=GRID, width=1.5), layer="below")
    for lo in [b[1] for b in config.RATING_BANDS[1:]]:
        fig.add_hline(y=lo, line=dict(color=GRID, width=1.5), layer="below")
    top = max(d.avg_room_price.max() * 1.08, 14_000)
    for name, lo, hi in config.PRICE_BANDS:
        fig.add_annotation(x=(lo + min(hi, top)) / 2, y=1.0, yref="paper", yanchor="bottom", text=name, showarrow=False,
                           font=dict(size=11, color=MUTED))
    y0 = min(4.0, d.adjusted_rating.min() - .05)
    for name, lo, hi in config.RATING_BANDS:
        fig.add_annotation(x=1.0, xref="paper", xanchor="left", y=(max(lo, y0) + min(hi, 5)) / 2, text=name, showarrow=False,
                           font=dict(size=11, color=MUTED))
    for mask, name, color, size in ((d.hotel_id != resort_id, "Competitors", GOLD, 11), (d.hotel_id == resort_id, "Your resort", OCEAN, 17)):
        s = d[mask]
        fig.add_scatter(x=s.avg_room_price, y=s.adjusted_rating, mode="markers", name=name, marker=_dot(color, size),
                        customdata=list(zip(s.hotel, s.avg_rating, s.n_reviews, s.category)),
                        hovertemplate="<b>%{customdata[0]}</b><br>₹%{x:,.0f} a night<br>Adjusted rating %{y:.2f} ★"
                                      "<br>Plain average %{customdata[1]:.2f} ★ from %{customdata[2]:,} reviews<br>%{customdata[3]}<extra></extra>")
    # name the resort and the outer hotels; the rest are named on hover
    named = set(d.nlargest(3, "avg_room_price").hotel_id) | set(d.nsmallest(2, "adjusted_rating").hotel_id) | {resort_id}
    for r in d[d.hotel_id.isin(named)].itertuples():
        right = r.avg_room_price < top * .6
        fig.add_annotation(x=r.avg_room_price, y=r.adjusted_rating, text=short(r.hotel, 24), showarrow=False,
                           xanchor="left" if right else "right", xshift=12 if right else -12,
                           font=dict(size=11, color=INK if r.hotel_id == resort_id else INK_SOFT))
    return fig.update_layout(height=440, margin=dict(r=90, t=54), legend=dict(y=1.06), xaxis=dict(
        title="Average room price per night", tickprefix="₹", tickformat=",.0f", range=[0, top], showgrid=False),
        yaxis=dict(title="Adjusted rating ★", range=[y0, 5.03]))


# ------------------------------------------------------------------ drivers
def rating_impact(m: pd.DataFrame, overall: float, order: list[str], min_n: int = 5) -> go.Figure:
    """Average rating of the reviews that praise and that criticise each theme."""
    d = m.groupby(["theme", "tone"]).final_rating.agg(["mean", "size"]).unstack("tone")
    fig, seen = go.Figure(), []
    lines = []
    for tone, name, color in (("Negative", "When criticised", NEG), ("Positive", "When praised", POS)):
        if ("mean", tone) not in d:
            continue
        s = d.xs(tone, axis=1, level="tone").reindex(order[::-1]).dropna()
        s = s[s["size"] >= min_n]
        seen += s.index.tolist()
        lines.append(s["mean"])
        fig.add_scatter(x=s["mean"], y=s.index, mode="markers", name=name, marker=_dot(color), customdata=s["size"],
                        hovertemplate=f"<b>%{{y}}</b><br>{name}: %{{x:.2f}} ★<br>%{{customdata:,.0f}} reviews<extra></extra>")
    if not seen:
        return empty()
    if len(lines) == 2:
        for t in lines[0].index.intersection(lines[1].index):
            fig.add_shape(type="line", x0=lines[0][t], x1=lines[1][t], y0=t, y1=t, line=dict(color=GRID, width=4), layer="below")
    fig.add_vline(x=overall, line=dict(color=MUTED, dash="dot", width=1))
    fig.add_annotation(x=overall, y=0, yref="paper", yanchor="bottom", xanchor="right", xshift=-4, text=f"Average {overall:.2f}",
                       showarrow=False, font=dict(size=11, color=MUTED))
    return fig.update_layout(height=90 + 31 * len(order), xaxis=dict(range=[1, 5.1], title="Average rating ★"),
                             yaxis=dict(categoryorder="array", categoryarray=order[::-1], range=[-.6, len(order) - .4]))


def subratings(d: pd.DataFrame, resort: str) -> go.Figure:
    if d.empty:
        return empty("No sub-ratings for these filters")
    fig = go.Figure()
    d = d.iloc[::-1]
    for r in d.itertuples():
        if r.comp == r.comp:
            fig.add_shape(type="line", x0=r.resort, x1=r.comp, y0=r.Index, y1=r.Index, line=dict(color=GRID, width=4), layer="below")
    for k, name, color in (("comp", "Competitors", GOLD), ("resort", resort, OCEAN)):
        if d[k].isna().all():
            continue
        fig.add_scatter(x=d[k], y=d.index, mode="markers", name=name, marker=_dot(color), customdata=d[f"{k}_n"],
                        hovertemplate=f"<b>%{{y}}</b><br>{name}: %{{x:.2f}} ★<br>%{{customdata:,}} ratings<extra></extra>")
    lo = min(4.0, d[["resort", "comp"]].min().min() - .1)
    return fig.update_layout(height=290, xaxis=dict(range=[lo, 5.03], title="Average sub-rating ★", tickformat=".1f"))
