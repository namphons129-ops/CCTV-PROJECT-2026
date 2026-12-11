"""Daily calendar table: weekday/weekend + Thai public holidays (via the `holidays` package).

Output: external_data/clean/calendar_daily.csv   key: date
Covers START_DATE-1 .. END_DATE+1 so the day-before / day-after flags are correct at the edges.
"""
import pandas as pd

import common
import config


def main():
    import holidays                                   # pip install holidays

    start, end = common.get_date_range()
    days = pd.date_range(pd.Timestamp(start) - pd.Timedelta(days=1), pd.Timestamp(end) + pd.Timedelta(days=1))
    th = holidays.Thailand(years=sorted(set(days.year)))
    for d, name in config.EXTRA_HOLIDAYS.items():
        th[pd.Timestamp(d).date()] = name

    df = pd.DataFrame({"date": days})
    df["day_of_week"] = df["date"].dt.dayofweek                # 0 = Monday
    df["day_name"] = df["date"].dt.day_name()
    df["is_weekend"] = df["day_of_week"] >= 5
    df["holiday_name"] = df["date"].map(lambda d: th.get(d.date()))
    df["is_holiday"] = df["holiday_name"].notna()
    df["is_workday"] = ~(df["is_weekend"] | df["is_holiday"])
    df["is_day_before_holiday"] = df["is_holiday"].shift(-1, fill_value=False)
    df["is_day_after_holiday"] = df["is_holiday"].shift(1, fill_value=False)
    df = df[(df["date"] >= start) & (df["date"] <= end)]
    common.save_csv(df, "calendar_daily.csv")


if __name__ == "__main__":
    main()
