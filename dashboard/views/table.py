import streamlit as st

import data

DEFAULT = ["timestamp", "camera_id", "cam_label", "district_en", "hour", "day_name",
           "n_vehicles", "car", "motorcycle", "bus", "truck", "om_temp_c", "om_precip_mm", "path"]


def render(f, ctx):
    cols = st.multiselect("Columns", list(f.columns), default=[c for c in DEFAULT if c in f.columns],
                          key="table_cols")
    if not cols:
        st.info("Pick at least one column.")
        return
    st.dataframe(f[cols].head(2000), width="stretch", hide_index=True)
    st.caption(f"Showing the first 2,000 of {len(f):,} filtered images.")

    c1, c2 = st.columns(2)
    if c1.checkbox("Prepare filtered images CSV", key="dl_images"):
        c1.download_button("Download images CSV", f[cols].to_csv(index=False), "cctv_filtered_images.csv",
                           "text/csv", key="dl_images_btn")
    if c2.checkbox("Prepare per-camera summary CSV", key="dl_cams"):
        cams = data.camera_table(f, ctx.classes)
        c2.download_button("Download camera summary CSV", cams.to_csv(index=False), "cctv_camera_summary.csv",
                           "text/csv", key="dl_cams_btn")
