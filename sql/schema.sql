CREATE DATABASE IF NOT EXISTS star_rail_db;
USE star_rail_db;

CREATE TABLE IF NOT EXISTS gacha_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    pull_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    session_id VARCHAR(36) NOT NULL, 
    pull_index INT NOT NULL,          
    pull_type VARCHAR(8) NOT NULL,   
    pity_value INT NOT NULL,
    is_gold TINYINT(1) NOT NULL,
    is_up TINYINT(1) NULL,           
    INDEX idx_session (session_id),
    INDEX idx_time (pull_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;