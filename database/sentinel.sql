-- Run this whole file in MySQL Workbench on the local MySQL 8 server.
-- Existing tables and rows are left in place.
CREATE DATABASE IF NOT EXISTS sentinel
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
USE sentinel;

CREATE TABLE IF NOT EXISTS chats (
  id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
  title VARCHAR(100) NOT NULL,
  updated BIGINT NOT NULL COMMENT 'Unix time in milliseconds',
  pin TINYINT UNSIGNED NOT NULL DEFAULT 0,
  INDEX chat_order (pin, updated)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS messages (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  chat CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  body LONGTEXT NOT NULL COMMENT 'JSON for one user or assistant message',
  INDEX threads (chat, id),
  CONSTRAINT messages_chat FOREIGN KEY (chat) REFERENCES chats(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS files (
  id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
  chat CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  name VARCHAR(180) NOT NULL,
  photo LONGTEXT CHARACTER SET ascii NULL COMMENT 'Base64 image',
  meta VARCHAR(255) NOT NULL,
  upload_order BIGINT UNSIGNED NOT NULL AUTO_INCREMENT UNIQUE,
  INDEX uploads (chat, upload_order),
  CONSTRAINT files_chat FOREIGN KEY (chat) REFERENCES chats(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS chunks (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  file CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  loc VARCHAR(255) NOT NULL,
  body TEXT NOT NULL,
  vec BLOB NULL COMMENT 'Packed Float32 embedding',
  INDEX passages (file, id),
  CONSTRAINT chunks_file FOREIGN KEY (file) REFERENCES files(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- Accounts can be added to an existing installation without changing its chats.
CREATE TABLE IF NOT EXISTS users (
  id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
  display_name VARCHAR(80) NOT NULL,
  email VARCHAR(254) CHARACTER SET ascii COLLATE ascii_general_ci NOT NULL UNIQUE,
  password_hash VARCHAR(255) CHARACTER SET ascii NOT NULL,
  recovery_hash BINARY(32) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login_at TIMESTAMP NULL DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS sessions (
  token_hash BINARY(32) PRIMARY KEY,
  user_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at DATETIME NOT NULL,
  INDEX session_expiry (expires_at),
  CONSTRAINT sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS chat_owners (
  chat_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
  user_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  INDEX user_chats (user_id, chat_id),
  CONSTRAINT owned_chat FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE,
  CONSTRAINT chat_owner FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

SHOW TABLES;
