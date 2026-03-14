import os
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pymysql
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

CLASS_TO_LEVEL = {0: "Low", 1: "Medium", 2: "High"}
LEVEL_TO_CLASS = {v: k for k, v in CLASS_TO_LEVEL.items()}
EXPANDED_FEATURE_COLUMNS = [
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
]

# Load trained model
MODEL_PATH = Path(__file__).resolve().parent.parent / "backend" / "friction_model_expanded_copy.pkl"
model = joblib.load(MODEL_PATH)
DEFAULT_EXPANDED_DATASET_PATH = (
    Path(__file__).resolve().parent.parent / "dataset" / "sessions_copy_v2.csv"
)

app = FastAPI()


def get_db_connection():
    host = os.getenv("MYSQL_HOST", "127.0.0.1")
    user = os.getenv("MYSQL_USER", "root")
    password = os.getenv("MYSQL_PASSWORD", "")
    db_name = os.getenv("MYSQL_DB", "friction_db_clone")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    try:
        return pymysql.connect(
            host=host,
            user=user,
            password=password,
            db=db_name,
            port=port,
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                f"MySQL connection failed for user '{user}' on {host}:{port} "
                f"database '{db_name}'. Root cause: {exc}"
            ),
        )


def level_to_db_enum(level):
    return level.lower()


def level_from_db(level):
    if not level:
        return "Low"
    return str(level).capitalize()


def class_from_level(level):
    return LEVEL_TO_CLASS.get(level_from_db(level), 0)


def pick_positive(*values, default):
    for value in values:
        if value is None:
            continue
        try:
            n = int(value)
        except (TypeError, ValueError):
            continue
        if n > 0:
            return n
    return default


def clean_text(value, fallback):
    if value is None:
        return fallback
    text = str(value).strip()
    return text if text else fallback


def normalize_user_type(value):
    return "returning" if str(value).lower() == "returning" else "new"


def parse_event_types(value):
    if value is None:
        return []
    raw = str(value).strip().lower()
    if not raw:
        return []
    allowed = {"click", "retry", "back_click"}
    parts = [p.strip() for p in raw.replace("|", ",").replace("/", ",").split(",")]
    parsed = [p for p in parts if p in allowed]
    return parsed


def ensure_user_row(cursor, data):
    user_id = pick_positive(data.user_id, default=1)
    signup_date = data.signup_date or date.today()
    user_type = normalize_user_type(data.user_type or "new")
    country = clean_text(data.country, "Unknown")
    device_preference = clean_text(data.device_preference, "web")

    cursor.execute(
        """
        INSERT INTO users (user_id, signup_date, user_type, country, device_preference)
        SELECT %s, %s, %s, %s, %s
        WHERE NOT EXISTS (SELECT 1 FROM users WHERE user_id = %s)
        """,
        (user_id, signup_date, user_type, country, device_preference, user_id),
    )
    return user_id


def ensure_screen_row(cursor, screen_id, screen_name, screen_type, module_name):
    if not screen_id:
        return
    label = clean_text(screen_name, f"Screen {screen_id}")
    s_type = clean_text(screen_type, "general")
    module = clean_text(module_name, "analytics")
    cursor.execute(
        """
        INSERT INTO screens (screen_id, screen_name, screen_type, module_name)
        SELECT %s, %s, %s, %s
        WHERE NOT EXISTS (SELECT 1 FROM screens WHERE screen_id = %s)
        """,
        (screen_id, label, s_type, module, screen_id),
    )


def ensure_feature_store_table(cursor):
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS session_feature_store (
            id BIGINT NOT NULL AUTO_INCREMENT,
            source_session_id BIGINT NOT NULL,
            total_clicks INT NOT NULL,
            back_clicks INT NOT NULL,
            retry_count INT NOT NULL,
            dwell_time INT NOT NULL,
            page_switch_count INT NOT NULL,
            product_view_count INT NOT NULL,
            add_to_cart_count INT NOT NULL,
            remove_from_cart_count INT NOT NULL,
            checkout_start_count INT NOT NULL,
            checkout_abandon_count INT NOT NULL,
            payment_failure_count INT NOT NULL,
            coupon_apply_attempts INT NOT NULL,
            search_query_count INT NOT NULL,
            support_click_count INT NOT NULL,
            avg_time_per_page_sec DECIMAL(10,2) NOT NULL,
            backtrack_rate DECIMAL(10,4) NOT NULL,
            retry_rate DECIMAL(10,4) NOT NULL,
            cart_conversion_rate DECIMAL(10,4) NOT NULL,
            checkout_completion_rate DECIMAL(10,4) NOT NULL,
            friction_score DECIMAL(10,2) NOT NULL,
            friction_level ENUM('low', 'medium', 'high') NOT NULL,
            friction_class TINYINT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id),
            KEY idx_feature_store_source_session (source_session_id),
            KEY idx_feature_store_level (friction_level),
            KEY idx_feature_store_score (friction_score)
        )
        """
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SessionData(BaseModel):
    # Core + expanded model input fields
    total_clicks: int
    back_clicks: int
    retry_count: int
    dwell_time: int
    page_switch_count: int
    product_view_count: int
    add_to_cart_count: int
    remove_from_cart_count: int
    checkout_start_count: int
    checkout_abandon_count: int
    payment_failure_count: int
    coupon_apply_attempts: int
    search_query_count: int
    support_click_count: int
    avg_time_per_page_sec: float
    backtrack_rate: float
    retry_rate: float
    cart_conversion_rate: float
    checkout_completion_rate: float

    # Users table
    user_id: int | None = None
    signup_date: date | None = None
    user_type: str | None = None
    country: str | None = None
    device_preference: str | None = None

    # Sessions table
    start_time: datetime | None = None
    end_time: datetime | None = None
    session_duration: int | None = None
    entry_screen_id: int | None = None
    exit_screen_id: int | None = None
    device_type: str | None = None
    browser: str | None = None

    # Events/Screens table
    screen_id: int | None = None
    previous_screen_id: int | None = None
    screen_name: str | None = None
    screen_type: str | None = None
    module_name: str | None = None
    previous_screen_name: str | None = None
    previous_screen_type: str | None = None
    previous_module_name: str | None = None
    event_type: str | None = None
    event_time: datetime | None = None
    action_duration: int | None = None
    error_flag: int | None = None


class ImportExpandedDatasetRequest(BaseModel):
    csv_path: str | None = None
    truncate_before_load: bool = False
    limit_rows: int | None = None


@app.get("/")
def home():
    return {"message": "Friction Detection API is running"}


@app.post("/predict")
def predict_friction(data: SessionData):
    input_data = pd.DataFrame(
        [[
            data.total_clicks,
            data.back_clicks,
            data.retry_count,
            data.dwell_time,
            data.page_switch_count,
            data.product_view_count,
            data.add_to_cart_count,
            data.remove_from_cart_count,
            data.checkout_start_count,
            data.checkout_abandon_count,
            data.payment_failure_count,
            data.coupon_apply_attempts,
            data.search_query_count,
            data.support_click_count,
            data.avg_time_per_page_sec,
            data.backtrack_rate,
            data.retry_rate,
            data.cart_conversion_rate,
            data.checkout_completion_rate,
        ]],
        columns=EXPANDED_FEATURE_COLUMNS,
    )

    prediction = int(model.predict(input_data)[0])
    class_probabilities = model.predict_proba(input_data)[0]

    level = CLASS_TO_LEVEL.get(prediction, "Low")
    pred_idx = list(model.classes_).index(prediction)
    predicted_class_probability = float(class_probabilities[pred_idx])

    # Keep a monotonic 0..1 risk score for charts/storage:
    # expected class index normalized by max class index.
    classes = np.array(model.classes_, dtype=float)
    max_class = max(float(classes.max()), 1.0)
    probability = float(np.dot(class_probabilities, classes) / max_class)
    friction_score_100 = round(probability * 100.0, 2)

    start_time = data.start_time or datetime.now()
    session_duration = max(
        data.session_duration if data.session_duration is not None else data.dwell_time, 0
    )
    end_time = data.end_time or (start_time + timedelta(seconds=session_duration))

    entry_screen_id = pick_positive(data.entry_screen_id, data.screen_id, default=1)
    exit_screen_id = pick_positive(data.exit_screen_id, data.previous_screen_id, default=2)

    device_type = clean_text(data.device_type, "web")
    browser = clean_text(data.browser, "unknown")
    manual_event_types = parse_event_types(data.event_type)
    manual_error_flag = None if data.error_flag is None else (1 if int(data.error_flag) else 0)

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            user_id = ensure_user_row(cursor, data)

            ensure_screen_row(
                cursor,
                entry_screen_id,
                data.screen_name or "Entry Screen",
                data.screen_type or "main",
                data.module_name or "analytics",
            )
            ensure_screen_row(
                cursor,
                exit_screen_id,
                data.previous_screen_name or "Exit Screen",
                data.previous_screen_type or "secondary",
                data.previous_module_name or data.module_name or "analytics",
            )

            cursor.execute(
                """
                INSERT INTO sessions (
                    user_id, start_time, end_time, session_duration,
                    entry_screen_id, exit_screen_id, device_type, browser
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    start_time,
                    end_time,
                    session_duration,
                    entry_screen_id,
                    exit_screen_id,
                    device_type,
                    browser,
                ),
            )
            session_id = cursor.lastrowid

            total_clicks = max(data.total_clicks, 0)
            back_clicks = min(max(data.back_clicks, 0), total_clicks)
            retry_count = min(max(data.retry_count, 0), max(total_clicks - back_clicks, 0))
            switch_count = min(max(data.page_switch_count, 0), total_clicks)

            default_action_duration = (
                int(session_duration / total_clicks) if total_clicks > 0 else 0
            )
            action_duration = (
                max(data.action_duration, 0)
                if data.action_duration is not None
                else default_action_duration
            )
            base_event_time = data.event_time or start_time

            custom_screen_id = pick_positive(data.screen_id, default=entry_screen_id)
            custom_previous_screen_id = (
                pick_positive(data.previous_screen_id, default=0)
                if data.previous_screen_id is not None
                else None
            )
            if custom_previous_screen_id == 0:
                custom_previous_screen_id = None

            if custom_screen_id not in {entry_screen_id, exit_screen_id}:
                ensure_screen_row(
                    cursor,
                    custom_screen_id,
                    data.screen_name or "Custom Screen",
                    data.screen_type or "general",
                    data.module_name or "analytics",
                )
            if (
                custom_previous_screen_id is not None
                and custom_previous_screen_id not in {entry_screen_id, exit_screen_id}
            ):
                ensure_screen_row(
                    cursor,
                    custom_previous_screen_id,
                    data.previous_screen_name or "Previous Screen",
                    data.previous_screen_type or "general",
                    data.previous_module_name or "analytics",
                )

            for i in range(total_clicks):
                # Prefer realistic click/back/retry mix; support optional custom patterns like "click/retry".
                if len(manual_event_types) > 1:
                    event_type = manual_event_types[i % len(manual_event_types)]
                elif i < back_clicks:
                    event_type = "back_click"
                elif i < back_clicks + retry_count:
                    event_type = "retry"
                else:
                    event_type = "click"

                if data.screen_id is not None and custom_previous_screen_id is not None:
                    if i < switch_count:
                        if i % 2 == 0:
                            screen_id = custom_screen_id
                            previous_screen_id = custom_previous_screen_id
                        else:
                            screen_id = custom_previous_screen_id
                            previous_screen_id = custom_screen_id
                    else:
                        screen_id = custom_screen_id
                        previous_screen_id = custom_previous_screen_id
                elif data.screen_id is not None:
                    if i < switch_count:
                        screen_id = custom_screen_id if i % 2 == 0 else entry_screen_id
                        previous_screen_id = entry_screen_id if screen_id == custom_screen_id else custom_screen_id
                    else:
                        screen_id = custom_screen_id
                        previous_screen_id = None
                elif i < switch_count:
                    screen_id = exit_screen_id if i % 2 == 0 else entry_screen_id
                    previous_screen_id = entry_screen_id if screen_id == exit_screen_id else exit_screen_id
                else:
                    screen_id = entry_screen_id
                    previous_screen_id = None

                event_time = base_event_time + timedelta(seconds=i)
                error_flag = (
                    manual_error_flag
                    if manual_error_flag is not None
                    else (1 if event_type == "retry" else 0)
                )

                cursor.execute(
                    """
                    INSERT INTO events (
                        session_id, user_id, screen_id, previous_screen_id,
                        event_type, event_time, action_duration, error_flag
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        session_id,
                        user_id,
                        screen_id,
                        previous_screen_id,
                        event_type,
                        event_time,
                        action_duration,
                        error_flag,
                    ),
                )

            cursor.execute(
                """
                INSERT INTO session_friction (session_id, friction_score, friction_level)
                VALUES (%s, %s, %s)
                """,
                (session_id, probability, level_to_db_enum(level)),
            )

            # Persist expanded features for each manual /predict call so dashboard can
            # render the same columns present in sessions_copy_v2.csv.
            ensure_feature_store_table(cursor)
            cursor.execute(
                """
                INSERT INTO session_feature_store (
                    source_session_id,
                    total_clicks,
                    back_clicks,
                    retry_count,
                    dwell_time,
                    page_switch_count,
                    product_view_count,
                    add_to_cart_count,
                    remove_from_cart_count,
                    checkout_start_count,
                    checkout_abandon_count,
                    payment_failure_count,
                    coupon_apply_attempts,
                    search_query_count,
                    support_click_count,
                    avg_time_per_page_sec,
                    backtrack_rate,
                    retry_rate,
                    cart_conversion_rate,
                    checkout_completion_rate,
                    friction_score,
                    friction_level,
                    friction_class
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    session_id,
                    data.total_clicks,
                    data.back_clicks,
                    data.retry_count,
                    data.dwell_time,
                    data.page_switch_count,
                    data.product_view_count,
                    data.add_to_cart_count,
                    data.remove_from_cart_count,
                    data.checkout_start_count,
                    data.checkout_abandon_count,
                    data.payment_failure_count,
                    data.coupon_apply_attempts,
                    data.search_query_count,
                    data.support_click_count,
                    data.avg_time_per_page_sec,
                    data.backtrack_rate,
                    data.retry_rate,
                    data.cart_conversion_rate,
                    data.checkout_completion_rate,
                    friction_score_100,
                    level_to_db_enum(level),
                    prediction,
                ),
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {
        "session_id": session_id,
        "friction_prediction": prediction,
        "friction_probability": probability,
        "friction_score": friction_score_100,
        "predicted_class_probability": predicted_class_probability,
        "friction_level": level,
        "feature_count_used": len(EXPANDED_FEATURE_COLUMNS),
        "user_id": user_id,
        "entry_screen_id": entry_screen_id,
        "exit_screen_id": exit_screen_id,
    }


@app.get("/sessions")
def get_sessions():
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            ensure_feature_store_table(cursor)
            cursor.execute(
                """
                SELECT
                    s.session_id AS id,
                    s.user_id,
                    s.entry_screen_id,
                    s.exit_screen_id,
                    s.device_type,
                    s.browser,
                    COUNT(e.event_id) AS total_clicks,
                    SUM(CASE WHEN e.event_type = 'back_click' THEN 1 ELSE 0 END) AS back_clicks,
                    SUM(CASE WHEN e.event_type = 'retry' THEN 1 ELSE 0 END) AS retry_count,
                    COALESCE(s.session_duration, 0) AS dwell_time,
                    SUM(
                        CASE
                            WHEN e.previous_screen_id IS NOT NULL
                                 AND e.previous_screen_id <> e.screen_id
                            THEN 1
                            ELSE 0
                        END
                    ) AS page_switch_count,
                    COALESCE(sf.friction_score, 0) AS friction_probability,
                    COALESCE(sf.friction_level, 'low') AS friction_level,
                    fs.product_view_count,
                    fs.add_to_cart_count,
                    fs.remove_from_cart_count,
                    fs.checkout_start_count,
                    fs.checkout_abandon_count,
                    fs.payment_failure_count,
                    fs.coupon_apply_attempts,
                    fs.search_query_count,
                    fs.support_click_count,
                    fs.avg_time_per_page_sec,
                    fs.backtrack_rate,
                    fs.retry_rate,
                    fs.cart_conversion_rate,
                    fs.checkout_completion_rate,
                    fs.friction_score,
                    s.start_time AS timestamp
                FROM sessions s
                LEFT JOIN events e ON e.session_id = s.session_id
                LEFT JOIN session_friction sf ON sf.session_id = s.session_id
                LEFT JOIN (
                    SELECT a.*
                    FROM session_feature_store a
                    INNER JOIN (
                        SELECT source_session_id, MAX(id) AS max_id
                        FROM session_feature_store
                        GROUP BY source_session_id
                    ) b ON a.id = b.max_id
                ) fs ON fs.source_session_id = s.session_id
                GROUP BY
                    s.session_id, s.user_id, s.entry_screen_id, s.exit_screen_id,
                    s.device_type, s.browser, s.session_duration,
                    sf.friction_score, sf.friction_level, s.start_time,
                    fs.product_view_count, fs.add_to_cart_count, fs.remove_from_cart_count,
                    fs.checkout_start_count, fs.checkout_abandon_count,
                    fs.payment_failure_count, fs.coupon_apply_attempts,
                    fs.search_query_count, fs.support_click_count,
                    fs.avg_time_per_page_sec, fs.backtrack_rate, fs.retry_rate,
                    fs.cart_conversion_rate, fs.checkout_completion_rate, fs.friction_score
                ORDER BY s.session_id DESC
                """
            )
            rows = cursor.fetchall()

        sessions = []
        for row in rows:
            sessions.append(
                {
                    "id": row["id"],
                    "user_id": row["user_id"],
                    "entry_screen_id": row["entry_screen_id"],
                    "exit_screen_id": row["exit_screen_id"],
                    "device_type": row["device_type"],
                    "browser": row["browser"],
                    "total_clicks": int(row["total_clicks"] or 0),
                    "back_clicks": int(row["back_clicks"] or 0),
                    "retry_count": int(row["retry_count"] or 0),
                    "dwell_time": int(row["dwell_time"] or 0),
                    "page_switch_count": int(row["page_switch_count"] or 0),
                    "friction_probability": float(row["friction_probability"] or 0),
                    "friction_level": level_from_db(row["friction_level"]),
                    "friction_prediction": class_from_level(row["friction_level"]),
                    "product_view_count": int(row["product_view_count"] or 0),
                    "add_to_cart_count": int(row["add_to_cart_count"] or 0),
                    "remove_from_cart_count": int(row["remove_from_cart_count"] or 0),
                    "checkout_start_count": int(row["checkout_start_count"] or 0),
                    "checkout_abandon_count": int(row["checkout_abandon_count"] or 0),
                    "payment_failure_count": int(row["payment_failure_count"] or 0),
                    "coupon_apply_attempts": int(row["coupon_apply_attempts"] or 0),
                    "search_query_count": int(row["search_query_count"] or 0),
                    "support_click_count": int(row["support_click_count"] or 0),
                    "avg_time_per_page_sec": float(row["avg_time_per_page_sec"] or 0),
                    "backtrack_rate": float(row["backtrack_rate"] or 0),
                    "retry_rate": float(row["retry_rate"] or 0),
                    "cart_conversion_rate": float(row["cart_conversion_rate"] or 0),
                    "checkout_completion_rate": float(row["checkout_completion_rate"] or 0),
                    "friction_score": float(row["friction_score"] or 0),
                    "timestamp": str(row["timestamp"]),
                }
            )
        return sessions
    finally:
        conn.close()


@app.get("/analytics-summary")
def analytics_summary():
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) AS c FROM sessions")
            total_sessions = int(cursor.fetchone()["c"])

            cursor.execute(
                """
                SELECT friction_level, COUNT(*) AS c
                FROM session_friction
                GROUP BY friction_level
                """
            )
            level_counts = cursor.fetchall()

            level_dict = {"low": 0, "medium": 0, "high": 0}
            for row in level_counts:
                lvl = str(row["friction_level"]).lower()
                level_dict[lvl] = int(row["c"])

            cursor.execute("SELECT AVG(friction_score) AS avg_score FROM session_friction")
            avg_probability = cursor.fetchone()["avg_score"]

        return {
            "total_sessions": total_sessions,
            "low_friction": level_dict["low"],
            "medium_friction": level_dict["medium"],
            "high_friction": level_dict["high"],
            "average_friction_score": round(float(avg_probability), 3) if avg_probability else 0,
        }
    finally:
        conn.close()


@app.post("/dataset/import-expanded")
def import_expanded_dataset(req: ImportExpandedDatasetRequest):
    dataset_path = Path(req.csv_path).expanduser() if req.csv_path else DEFAULT_EXPANDED_DATASET_PATH
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail=f"CSV not found: {dataset_path}")

    required_columns = [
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

    rows_to_insert = []
    with dataset_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in required_columns if c not in (reader.fieldnames or [])]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required columns in CSV: {', '.join(missing)}",
            )

        for idx, row in enumerate(reader):
            if req.limit_rows is not None and idx >= req.limit_rows:
                break
            rows_to_insert.append(
                (
                    int(row["session_id"]),
                    int(row["total_clicks"]),
                    int(row["back_clicks"]),
                    int(row["retry_count"]),
                    int(row["dwell_time"]),
                    int(row["page_switch_count"]),
                    int(row["product_view_count"]),
                    int(row["add_to_cart_count"]),
                    int(row["remove_from_cart_count"]),
                    int(row["checkout_start_count"]),
                    int(row["checkout_abandon_count"]),
                    int(row["payment_failure_count"]),
                    int(row["coupon_apply_attempts"]),
                    int(row["search_query_count"]),
                    int(row["support_click_count"]),
                    float(row["avg_time_per_page_sec"]),
                    float(row["backtrack_rate"]),
                    float(row["retry_rate"]),
                    float(row["cart_conversion_rate"]),
                    float(row["checkout_completion_rate"]),
                    float(row["friction_score"]),
                    level_to_db_enum(row["friction_level"]),
                    int(row["friction_class"]),
                )
            )

    if not rows_to_insert:
        return {
            "status": "ok",
            "imported_rows": 0,
            "csv_path": str(dataset_path),
        }

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            ensure_feature_store_table(cursor)
            if req.truncate_before_load:
                cursor.execute("TRUNCATE TABLE session_feature_store")

            cursor.executemany(
                """
                INSERT INTO session_feature_store (
                    source_session_id,
                    total_clicks,
                    back_clicks,
                    retry_count,
                    dwell_time,
                    page_switch_count,
                    product_view_count,
                    add_to_cart_count,
                    remove_from_cart_count,
                    checkout_start_count,
                    checkout_abandon_count,
                    payment_failure_count,
                    coupon_apply_attempts,
                    search_query_count,
                    support_click_count,
                    avg_time_per_page_sec,
                    backtrack_rate,
                    retry_rate,
                    cart_conversion_rate,
                    checkout_completion_rate,
                    friction_score,
                    friction_level,
                    friction_class
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                rows_to_insert,
            )
        conn.commit()
        return {
            "status": "ok",
            "imported_rows": len(rows_to_insert),
            "csv_path": str(dataset_path),
            "truncated_before_load": req.truncate_before_load,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@app.get("/dataset/expanded-sessions")
def get_expanded_sessions(limit: int = 100, offset: int = 0):
    limit = max(1, min(limit, 1000))
    offset = max(0, offset)

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            ensure_feature_store_table(cursor)
            cursor.execute(
                """
                SELECT
                    id,
                    source_session_id AS session_id,
                    total_clicks,
                    back_clicks,
                    retry_count,
                    dwell_time,
                    page_switch_count,
                    product_view_count,
                    add_to_cart_count,
                    remove_from_cart_count,
                    checkout_start_count,
                    checkout_abandon_count,
                    payment_failure_count,
                    coupon_apply_attempts,
                    search_query_count,
                    support_click_count,
                    avg_time_per_page_sec,
                    backtrack_rate,
                    retry_rate,
                    cart_conversion_rate,
                    checkout_completion_rate,
                    friction_score,
                    friction_level,
                    friction_class,
                    created_at
                FROM session_feature_store
                ORDER BY id DESC
                LIMIT %s OFFSET %s
                """,
                (limit, offset),
            )
            rows = cursor.fetchall()
            for row in rows:
                row["friction_level"] = level_from_db(row["friction_level"])
                row["created_at"] = str(row["created_at"])
            return rows
    finally:
        conn.close()


@app.get("/dataset/expanded-summary")
def expanded_dataset_summary():
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            ensure_feature_store_table(cursor)
            cursor.execute("SELECT COUNT(*) AS c FROM session_feature_store")
            total_rows = int(cursor.fetchone()["c"])

            cursor.execute(
                """
                SELECT friction_level, COUNT(*) AS c
                FROM session_feature_store
                GROUP BY friction_level
                """
            )
            level_counts = cursor.fetchall()
            level_dict = {"low": 0, "medium": 0, "high": 0}
            for row in level_counts:
                level_dict[str(row["friction_level"]).lower()] = int(row["c"])

            cursor.execute("SELECT AVG(friction_score) AS avg_score FROM session_feature_store")
            avg_score = cursor.fetchone()["avg_score"]

        return {
            "total_rows": total_rows,
            "low_friction": level_dict["low"],
            "medium_friction": level_dict["medium"],
            "high_friction": level_dict["high"],
            "average_friction_score": round(float(avg_score), 3) if avg_score else 0.0,
        }
    finally:
        conn.close()
