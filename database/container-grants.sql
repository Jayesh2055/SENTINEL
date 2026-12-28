-- For the isolated quickstart container, after the seven tables exist.
REVOKE ALL PRIVILEGES ON sentinel.* FROM 'sentinel_app'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON sentinel.* TO 'sentinel_app'@'%';
