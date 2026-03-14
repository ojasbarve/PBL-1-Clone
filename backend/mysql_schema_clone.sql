-- Clone schema for expanded friction dataset storage
-- Usage:
--   mysql -u root -p < backend/mysql_schema_clone.sql

CREATE DATABASE IF NOT EXISTS friction_db_clone;
USE friction_db_clone;

CREATE TABLE IF NOT EXISTS users (
    user_id INT NOT NULL AUTO_INCREMENT,
    signup_date DATE NOT NULL,
    user_type ENUM('new', 'returning') NOT NULL,
    country VARCHAR(50) NULL,
    device_preference VARCHAR(20) NULL,
    PRIMARY KEY (user_id)
);

CREATE TABLE IF NOT EXISTS screens (
    screen_id INT NOT NULL AUTO_INCREMENT,
    screen_name VARCHAR(50) NOT NULL,
    screen_type VARCHAR(30) NULL,
    module_name VARCHAR(30) NULL,
    PRIMARY KEY (screen_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP NULL,
    session_duration INT NULL,
    entry_screen_id INT NULL,
    exit_screen_id INT NULL,
    device_type VARCHAR(20) NULL,
    browser VARCHAR(20) NULL,
    PRIMARY KEY (session_id),
    KEY idx_sessions_user_id (user_id),
    KEY idx_sessions_entry_screen_id (entry_screen_id),
    KEY idx_sessions_exit_screen_id (exit_screen_id),
    CONSTRAINT fk_sessions_user
        FOREIGN KEY (user_id) REFERENCES users(user_id),
    CONSTRAINT fk_sessions_entry_screen
        FOREIGN KEY (entry_screen_id) REFERENCES screens(screen_id),
    CONSTRAINT fk_sessions_exit_screen
        FOREIGN KEY (exit_screen_id) REFERENCES screens(screen_id)
);

CREATE TABLE IF NOT EXISTS events (
    event_id INT NOT NULL AUTO_INCREMENT,
    session_id INT NOT NULL,
    user_id INT NOT NULL,
    screen_id INT NOT NULL,
    previous_screen_id INT NULL,
    event_type VARCHAR(20) NULL,
    event_time TIMESTAMP NOT NULL,
    action_duration INT NULL,
    error_flag TINYINT(1) NULL DEFAULT 0,
    PRIMARY KEY (event_id),
    KEY idx_events_session_id (session_id),
    KEY idx_events_user_id (user_id),
    KEY idx_events_screen_id (screen_id),
    KEY idx_events_previous_screen_id (previous_screen_id),
    CONSTRAINT fk_events_session
        FOREIGN KEY (session_id) REFERENCES sessions(session_id),
    CONSTRAINT fk_events_user
        FOREIGN KEY (user_id) REFERENCES users(user_id),
    CONSTRAINT fk_events_screen
        FOREIGN KEY (screen_id) REFERENCES screens(screen_id),
    CONSTRAINT fk_events_previous_screen
        FOREIGN KEY (previous_screen_id) REFERENCES screens(screen_id)
);

CREATE TABLE IF NOT EXISTS session_friction (
    session_id INT NOT NULL,
    friction_score DECIMAL(5,2) NULL,
    friction_level ENUM('low', 'medium', 'high') NULL,
    PRIMARY KEY (session_id),
    CONSTRAINT fk_session_friction_session
        FOREIGN KEY (session_id) REFERENCES sessions(session_id)
);

-- Expanded dataset table for offline analysis and demo imports.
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
);
