CREATE TABLE IF NOT EXISTS users (
 id CHAR(36) PRIMARY KEY,
 email VARCHAR(254) NOT NULL UNIQUE,
 password_hash VARCHAR(255) NOT NULL,
 full_name VARCHAR(255),
 role ENUM('admin','member') NOT NULL DEFAULT 'member',
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash CHAR(64) PRIMARY KEY,
 user_id CHAR(36) NOT NULL,
 expires_at DATETIME NOT NULL,
 FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
 INDEX (expires_at)
);
-- Heterogeneous analytics retain their original fields and numeric/JSON types.
-- Collection and deterministic key keep CSV/JSON imports idempotent.
CREATE TABLE IF NOT EXISTS records (
 owner_user_id CHAR(36) NOT NULL,
 collection VARCHAR(64) NOT NULL,
 record_key CHAR(64) NOT NULL,
 document JSON NOT NULL,
 PRIMARY KEY(owner_user_id, collection, record_key),
 FOREIGN KEY (owner_user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS login_attempts (
 identity_hash CHAR(64) PRIMARY KEY,
 attempts INT NOT NULL DEFAULT 0,
 window_start DATETIME NOT NULL
);
