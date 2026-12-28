-- Run once as a local administrator after sentinel.sql (MySQL 8.0.18+).
-- Use a new account. Stop on any error. Save the generated password in .env.
CREATE USER 'sentinel_app'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
GRANT SELECT, INSERT, UPDATE, DELETE ON sentinel.* TO 'sentinel_app'@'localhost';
