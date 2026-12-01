import re
from pathlib import Path
from datetime import timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Baby & Home Dashboard", page_icon="🍼", layout="wide")

DATA_FILE = Path(__file__).parent / "data" / "Baby_and_Temperature_Combined.xlsx"
if not DATA_FILE.exists():
    st.error(f"Can't find the Excel file: {DATA_FILE}. Put it in the project's data folder.")
    st.stop()

@st.cache_data(show_spinner="Loading baby and environment data…")
def load_data(file_path):
    baby = pd.read_excel(file_path, sheet_name="Baby - All")
    baby["Start"] = pd.to_datetime(baby["Start"], errors="coerce")
    baby["End"] = pd.to_datetime(baby["End"], errors="coerce")
    baby["Date"] = baby["Start"].dt.date
    env = pd.read_excel(file_path, sheet_name="Temperature Raw")
    env["Timestamp"] = pd.to_datetime(env["Timestamp"], errors="coerce")
    env["Date"] = env["Timestamp"].dt.date
    return baby, env


baby, env = load_data(DATA_FILE)


def duration_minutes(value):
    if pd.isna(value):
        return None
    if hasattr(value, "hour") and hasattr(value, "minute"):
        return value.hour * 60 + value.minute + value.second / 60
    try:
        return pd.to_timedelta(str(value)).total_seconds() / 60
    except Exception:
        return None


def volume_ml(value):
    if pd.isna(value):
        return None
    match = re.search(r"(\d+(?:\.\d+)?)\s*ml", str(value), re.I)
    return float(match.group(1)) if match else None


baby["Duration_Min"] = baby["Duration"].map(duration_minutes)
baby["Volume_ml"] = baby["End Condition"].map(volume_ml)
min_day = baby["Date"].dropna().min()
max_day = baby["Date"].dropna().max()

# Keep dataset values intact for filtering, but show British English labels in the UI.
type_label = {"Diaper": "Nappy"}
def display_type(value):
    return type_label.get(value, value)


def display_records(frame):
    shown = frame.copy()
    if "Type" in shown.columns:
        shown["Type"] = shown["Type"].map(display_type)
    return shown


st.title("🍼 Baby & Home Dashboard")
st.caption("Explore feeding, sleep, nappy changes, care activities, and room conditions over time.")
with st.sidebar:
    st.header("Filters")
    selected = st.date_input(
        "Date range",
        value=(max(min_day, max_day - timedelta(days=6)), max_day),
        min_value=min_day,
        max_value=max_day,
        key="date_range",
    )
    # Streamlit's range picker can return 0, 1, or 2 dates while the user is selecting.
    if isinstance(selected, (tuple, list)):
        if len(selected) >= 2 and selected[0] is not None and selected[1] is not None:
            start_date, end_date = selected[0], selected[1]
        elif len(selected) == 1 and selected[0] is not None:
            start_date = end_date = selected[0]
        else:
            start_date, end_date = min_day, max_day
    elif selected is not None:
        start_date = end_date = selected
    else:
        start_date, end_date = min_day, max_day
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    categories = sorted(baby["Type"].dropna().unique())
    display_categories = [display_type(c) for c in categories]
    chosen_display = st.multiselect("Baby activity types", display_categories, default=display_categories)
    chosen_types = [c for c in categories if display_type(c) in chosen_display]
    st.divider()
    st.caption(f"Baby activity records: {len(baby):,}\n\nEnvironmental samples: {len(env):,}")

filtered = baby[(baby["Date"] >= start_date) & (baby["Date"] <= end_date) & baby["Type"].isin(chosen_types)].copy()
env_filtered = env[(env["Date"] >= start_date) & (env["Date"] <= end_date)].copy()
feeds = filtered[filtered["Type"] == "Feed"]
sleeps = filtered[filtered["Type"] == "Sleep"]
nappies = filtered[filtered["Type"] == "Diaper"]

feed_total = feeds["Volume_ml"].sum(min_count=1)
sleep_total = sleeps["Duration_Min"].sum(min_count=1)
cols = st.columns(4)
cols[0].metric("Feeds logged", f"{len(feeds):,}")
cols[1].metric("Recorded milk volume", f"{feed_total:,.0f} ml" if pd.notna(feed_total) else "—")
cols[2].metric("Sleep logged", f"{sleep_total/60:.1f} hrs" if pd.notna(sleep_total) else "—")
cols[3].metric("Nappy changes", f"{len(nappies):,}")

st.divider()
tabs = st.tabs(["Overview", "Feeding", "Sleep", "Nappies & care", "Environment", "All records"])
with tabs[0]:
    left, right = st.columns(2)
    with left:
        st.subheader("Activity by day")
        daily = filtered.groupby(["Date", "Type"]).size().reset_index(name="Records")
        daily["Type"] = daily["Type"].map(display_type)
        if not daily.empty:
            fig = px.bar(daily, x="Date", y="Records", color="Type", barmode="stack", labels={"Date":"Day", "Records":"Logged events"})
            fig.update_layout(height=360, legend_title_text="Activity", margin=dict(l=10,r=10,t=30,b=10))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No baby activity records for this date range and category selection.")
    with right:
        st.subheader("Activity mix")
        type_counts = filtered["Type"].map(display_type).value_counts().rename_axis("Type").reset_index(name="Records")
        if not type_counts.empty:
            fig = px.pie(type_counts, names="Type", values="Records", hole=.45)
            fig.update_layout(height=360, margin=dict(l=10,r=10,t=30,b=10))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No records to chart.")
    st.subheader("Recent activity")
    recent = filtered.sort_values("Start", ascending=False).head(12)
    st.dataframe(display_records(recent)[["Start", "Type", "Start Condition", "Start Location", "End Condition", "Duration", "Notes"]], use_container_width=True, hide_index=True)

with tabs[1]:
    st.subheader("Feeding patterns")
    if feeds.empty:
        st.info("No feeding entries in the selected range.")
    else:
        a,b,c = st.columns(3)
        a.metric("Feed entries", len(feeds))
        b.metric("Parsed volume", f"{feed_total:,.0f} ml" if pd.notna(feed_total) else "Not recorded")
        c.metric("Average parsed volume", f"{feeds['Volume_ml'].mean():.0f} ml" if feeds["Volume_ml"].notna().any() else "Not recorded")
        vol = feeds.dropna(subset=["Volume_ml"]).copy()
        if not vol.empty:
            vol_day = vol.groupby("Date", as_index=False)["Volume_ml"].sum()
            st.plotly_chart(px.bar(vol_day, x="Date", y="Volume_ml", labels={"Volume_ml":"Recorded volume (ml)"}), use_container_width=True)
            st.plotly_chart(px.scatter(vol, x="Start", y="Volume_ml", color="Start Condition", hover_data=["Start Location"], labels={"Volume_ml":"Volume (ml)"}), use_container_width=True)
        st.dataframe(feeds.sort_values("Start", ascending=False)[["Start","Start Condition","Start Location","End Condition","Notes"]], use_container_width=True, hide_index=True)

with tabs[2]:
    st.subheader("Sleep")
    if sleeps.empty:
        st.info("No sleep entries in the selected range.")
    else:
        a,b,c = st.columns(3)
        a.metric("Sleep sessions", len(sleeps))
        b.metric("Total recorded", f"{sleep_total/60:.1f} hours" if pd.notna(sleep_total) else "—")
        c.metric("Average session", f"{sleeps['Duration_Min'].mean():.0f} min" if sleeps["Duration_Min"].notna().any() else "—")
        daily_sleep = sleeps.groupby("Date", as_index=False)["Duration_Min"].sum().dropna()
        if not daily_sleep.empty:
            daily_sleep["Hours"] = daily_sleep["Duration_Min"] / 60
            st.plotly_chart(px.bar(daily_sleep, x="Date", y="Hours", labels={"Hours":"Sleep (hours)"}), use_container_width=True)
        st.plotly_chart(px.histogram(sleeps.dropna(subset=["Duration_Min"]), x="Duration_Min", nbins=20, labels={"Duration_Min":"Session length (minutes)"}), use_container_width=True)
        st.dataframe(sleeps.sort_values("Start", ascending=False)[["Start","End","Duration","Notes"]], use_container_width=True, hide_index=True)

with tabs[3]:
    st.subheader("Nappies and other care")
    if nappies.empty:
        st.info("No nappy entries in the selected range.")
    else:
        outcome = nappies["End Condition"].fillna("Unspecified").value_counts().rename_axis("Recorded detail").reset_index(name="Count")
        st.plotly_chart(px.bar(outcome, x="Recorded detail", y="Count", color="Recorded detail"), use_container_width=True)
        st.dataframe(nappies.sort_values("Start", ascending=False)[["Start","End Condition","Notes"]], use_container_width=True, hide_index=True)
    other_types = filtered[~filtered["Type"].isin(["Feed","Sleep","Diaper"])].copy()
    if not other_types.empty:
        st.markdown("#### Other logged care and activities")
        st.dataframe(display_records(other_types.sort_values("Start", ascending=False))[["Start","Type","Start Condition","Start Location","End Condition","Notes"]], use_container_width=True, hide_index=True)

with tabs[4]:
    st.subheader("Room temperature & humidity")
    if env_filtered.empty:
        st.info("No environmental samples for the selected range.")
    else:
        tmean = env_filtered["Temperature_Celsius"].mean()
        hmean = env_filtered["Relative_Humidity"].mean()
        a,b,c,d = st.columns(4)
        a.metric("Average temperature", f"{tmean:.1f} °C")
        b.metric("Temperature range", f"{env_filtered['Temperature_Celsius'].min():.1f}–{env_filtered['Temperature_Celsius'].max():.1f} °C")
        c.metric("Average humidity", f"{hmean:.1f}%" if pd.notna(hmean) else "—")
        d.metric("Samples", f"{len(env_filtered):,}")
        hourly = env_filtered.set_index("Timestamp").resample("1h").mean(numeric_only=True).reset_index()
        st.plotly_chart(px.line(hourly, x="Timestamp", y="Temperature_Celsius", labels={"Temperature_Celsius":"Temperature (°C)"}), use_container_width=True)
        st.plotly_chart(px.line(hourly, x="Timestamp", y="Relative_Humidity", labels={"Relative_Humidity":"Relative humidity (%)"}), use_container_width=True)
        daily_env = env_filtered.groupby("Date", as_index=False).agg(Temperature_Celsius=("Temperature_Celsius","mean"), Relative_Humidity=("Relative_Humidity","mean"))
        st.markdown("#### Daily averages")
        st.plotly_chart(px.line(daily_env, x="Date", y=["Temperature_Celsius","Relative_Humidity"], markers=True), use_container_width=True)

    st.markdown("#### First wake-up vs room temperature")
    # Approximate first wake-up as the earliest sleep-session end in the morning (04:00-12:00).
    wake = baby[baby["Type"].eq("Sleep") & baby["End"].notna()].copy()
    wake["Wake_Date"] = wake["End"].dt.date
    wake["Wake_Time"] = wake["End"].dt.time
    wake["Wake_Minutes"] = wake["End"].dt.hour * 60 + wake["End"].dt.minute
    wake = wake[(wake["Wake_Minutes"] >= 240) & (wake["Wake_Minutes"] < 720)]
    wake = wake[(wake["Wake_Date"] >= start_date) & (wake["Wake_Date"] <= end_date)]
    if not wake.empty and not env_filtered.empty:
        first_wake = wake.sort_values("End").groupby("Wake_Date", as_index=False).first()
        temp_lookup = env_filtered[["Timestamp", "Temperature_Celsius"]].dropna().sort_values("Timestamp")
        first_wake = first_wake.sort_values("End")
        matched = pd.merge_asof(first_wake, temp_lookup, left_on="End", right_on="Timestamp", direction="nearest", tolerance=pd.Timedelta("30min"))
        matched = matched.dropna(subset=["Temperature_Celsius"])
        if not matched.empty:
            matched["Wake-up time"] = matched["End"].dt.strftime("%H:%M")
            matched["Wake-up hour"] = matched["End"].dt.hour + matched["End"].dt.minute / 60
            fig = px.scatter(matched, x="Wake-up hour", y="Temperature_Celsius", color=matched["Wake_Date"].astype(str), hover_data=["Wake-up time", "Wake_Date"], labels={"Wake-up hour":"First wake-up time", "Temperature_Celsius":"Room temperature (°C)", "color":"Date"}, trendline=None)
            fig.update_xaxes(tickmode="array", tickvals=list(range(4, 13)), ticktext=[f"{h:02d}:00" for h in range(4,13)])
            st.plotly_chart(fig, use_container_width=True)
            st.caption("Each point is the first recorded sleep-session end between 04:00 and 12:00, matched to the nearest temperature reading within 30 minutes.")
            if len(matched) >= 2:
                corr = matched["Wake_Minutes"].corr(matched["Temperature_Celsius"])
                st.metric("Correlation between wake-up time and temperature", f"{corr:.2f}" if pd.notna(corr) else "Not available", help="Pearson correlation across the plotted days. This describes association only.")
        else:
            st.info("No wake-up times could be matched to nearby temperature readings in this date range.")
    else:
        st.info("No morning sleep-session end times or temperature samples in this date range.")

with tabs[5]:
    st.subheader("Filtered raw baby records")
    st.caption("Use the filters in the sidebar, then download this subset as CSV.")
    filtered_display = display_records(filtered.sort_values("Start", ascending=False))
    st.dataframe(filtered_display, use_container_width=True, hide_index=True)
    csv = filtered_display.to_csv(index=False).encode("utf-8")
    st.download_button("Download filtered baby records (CSV)", data=csv, file_name="baby_records_filtered.csv", mime="text/csv")
    st.subheader("Filtered environmental readings")
    st.dataframe(env_filtered, use_container_width=True, hide_index=True)
    env_csv = env_filtered.to_csv(index=False).encode("utf-8")
    st.download_button("Download environmental readings (CSV)", data=env_csv, file_name="environment_filtered.csv", mime="text/csv")

st.caption("Baby & home activity tracker")
