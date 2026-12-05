import streamlit as st

import config as cfg


def show(fig, height: int | None = None, key: str | None = None):
    """Render a plotly figure with consistent layout."""
    fig.update_layout(margin=dict(l=10, r=10, t=40, b=10), legend_title_text="", font_family=cfg.FONT)
    if height:
        fig.update_layout(height=height)
    st.plotly_chart(fig, width="stretch", key=key)


def shade_night(fig, f, ctx):
    """Grey band over the hours that are mostly night, where counts are undercounted.
    Skipped when the Daylight filter is already set to Day."""
    if getattr(ctx, "light", "All") == "Day" or f.empty:
        return
    lo, hi = int(f["hour"].min()), int(f["hour"].max())
    for a, b in getattr(ctx, "night_spans", []):
        x0, x1 = max(a - 0.5, lo), min(b + 0.5, hi)
        if x0 >= x1:
            continue
        fig.add_vrect(x0=x0, x1=x1, fillcolor=cfg.COLORS["reference"], opacity=0.15, line_width=0,
                      layer="below", annotation_text=cfg.NIGHT_SHADE_LABEL, annotation_position="top left",
                      annotation_font_size=11, annotation_font_color=cfg.COLORS["reference"])


DOW = {"day_name": cfg.DOW_ORDER}
VEH_LABEL = {"n_vehicles": "Avg vehicles / image", "hour": "Hour of day"}
