import streamlit as st

import config as cfg


def show(fig, height: int | None = None, key: str | None = None):
    """Render a plotly figure with consistent layout."""
    fig.update_layout(margin=dict(l=10, r=10, t=40, b=10), legend_title_text="")
    if height:
        fig.update_layout(height=height)
    st.plotly_chart(fig, width="stretch", key=key)


DOW = {"day_name": cfg.DOW_ORDER}
VEH_LABEL = {"n_vehicles": "Avg vehicles / image", "hour": "Hour of day"}
