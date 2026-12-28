-- Optional. Run once as an administrator for npm test and browser tests.
-- Keep this schema reserved for synthetic test data.
CREATE DATABASE IF NOT EXISTS sentineltest
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES
  ON sentineltest.* TO 'sentinel_app'@'localhost';
