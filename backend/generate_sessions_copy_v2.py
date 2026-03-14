from pathlib import Path

import numpy as np
import pandas as pd


def bounded_randint(rng, low, high_inclusive, size):
    return rng.integers(low, high_inclusive + 1, size=size)


def clamp_series(values, min_values, max_values):
    return np.minimum(np.maximum(values, min_values), max_values)


def main():
    rng = np.random.default_rng(123)
    project_root = Path(__file__).resolve().parent.parent
    src = project_root / "dataset" / "sessions.csv"
    out = project_root / "dataset" / "sessions_copy_v2.csv"

    base = pd.read_csv(src)
    n = len(base)

    df = pd.DataFrame()
    df["session_id"] = base["session_id"]

    # Core friction inputs (approved ranges)
    df["total_clicks"] = bounded_randint(rng, 5, 80, n)
    df["back_clicks"] = clamp_series(
        bounded_randint(rng, 0, 25, n), 0, df["total_clicks"]
    )
    retry_cap = np.maximum(df["total_clicks"] - df["back_clicks"], 0)
    df["retry_count"] = clamp_series(
        bounded_randint(rng, 0, 20, n), 0, retry_cap
    )
    df["dwell_time"] = bounded_randint(rng, 20, 1800, n)
    df["page_switch_count"] = clamp_series(
        bounded_randint(rng, 1, 30, n), 1, df["total_clicks"]
    )

    # Expanded ecommerce signals
    df["product_view_count"] = bounded_randint(rng, 1, 120, n)
    df["add_to_cart_count"] = clamp_series(
        bounded_randint(rng, 0, 20, n), 0, df["product_view_count"]
    )
    df["remove_from_cart_count"] = clamp_series(
        bounded_randint(rng, 0, 20, n), 0, df["add_to_cart_count"]
    )
    df["checkout_start_count"] = clamp_series(
        bounded_randint(rng, 0, 20, n), 0, df["add_to_cart_count"]
    )
    df["checkout_abandon_count"] = clamp_series(
        bounded_randint(rng, 0, 20, n), 0, df["checkout_start_count"]
    )
    df["payment_failure_count"] = clamp_series(
        bounded_randint(rng, 0, 10, n), 0, df["checkout_start_count"]
    )
    df["coupon_apply_attempts"] = bounded_randint(rng, 0, 8, n)
    df["search_query_count"] = bounded_randint(rng, 0, 25, n)
    df["support_click_count"] = bounded_randint(rng, 0, 10, n)

    # Derived ratios
    df["avg_time_per_page_sec"] = (
        df["dwell_time"] / np.maximum(df["page_switch_count"], 1)
    ).round(2)
    df["backtrack_rate"] = (
        df["back_clicks"] / np.maximum(df["total_clicks"], 1)
    ).round(4)
    df["retry_rate"] = (
        df["retry_count"] / np.maximum(df["total_clicks"], 1)
    ).round(4)
    df["cart_conversion_rate"] = (
        df["add_to_cart_count"] / np.maximum(df["product_view_count"], 1)
    ).round(4)
    df["checkout_completion_rate"] = (
        (df["checkout_start_count"] - df["checkout_abandon_count"])
        / np.maximum(df["checkout_start_count"], 1)
    ).round(4)

    # Collective friction score (0..100)
    payment_failure_rate = (
        df["payment_failure_count"] / np.maximum(df["checkout_start_count"], 1)
    )
    checkout_abandon_rate = (
        df["checkout_abandon_count"] / np.maximum(df["checkout_start_count"], 1)
    )
    avg_time_norm = np.minimum(df["avg_time_per_page_sec"] / 120.0, 1.0)
    switch_norm = np.minimum(df["page_switch_count"] / 20.0, 1.0)
    coupon_norm = np.minimum(df["coupon_apply_attempts"] / 5.0, 1.0)
    support_norm = np.minimum(df["support_click_count"] / 5.0, 1.0)

    score = 100.0 * (
        0.20 * df["retry_rate"]
        + 0.15 * df["backtrack_rate"]
        + 0.20 * payment_failure_rate
        + 0.15 * checkout_abandon_rate
        + 0.10 * avg_time_norm
        + 0.10 * switch_norm
        + 0.05 * coupon_norm
        + 0.05 * support_norm
    )
    df["friction_score"] = score.round(2)
    df["friction_level"] = np.select(
        [df["friction_score"] >= 65, df["friction_score"] >= 35],
        ["High", "Medium"],
        default="Low",
    )
    df["friction_class"] = df["friction_level"].map({"Low": 0, "Medium": 1, "High": 2})

    ordered_columns = [
        "session_id",
        "total_clicks",
        "back_clicks",
        "retry_count",
        "dwell_time",
        "page_switch_count",
        "product_view_count",
        "add_to_cart_count",
        "remove_from_cart_count",
        "checkout_start_count",
        "checkout_abandon_count",
        "payment_failure_count",
        "coupon_apply_attempts",
        "search_query_count",
        "support_click_count",
        "avg_time_per_page_sec",
        "backtrack_rate",
        "retry_rate",
        "cart_conversion_rate",
        "checkout_completion_rate",
        "friction_score",
        "friction_level",
        "friction_class",
    ]
    df = df[ordered_columns]
    df.to_csv(out, index=False)

    print(f"Generated: {out}")
    print(f"Rows: {len(df)}")
    print("Class distribution:")
    print(df["friction_level"].value_counts().sort_index())
    print(df.head(5).to_string(index=False))


if __name__ == "__main__":
    main()
