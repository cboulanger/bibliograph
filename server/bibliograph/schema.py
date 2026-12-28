"""Tables of the core in `app.db`. Never change a migration that is released, add another one."""

from bibliograph.database import Migration, sql

CORE = "core"

APP_MIGRATIONS: tuple[Migration, ...] = (
    sql(
        CORE,
        1,
        """
        CREATE TABLE users (
            id TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            name TEXT NOT NULL,
            email TEXT NOT NULL DEFAULT '',
            password_hash TEXT,  -- NULL: the user logs in through a login provider
            provider TEXT,       -- ID of the plugin that vouches for the user
            is_admin INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
            last_used REAL NOT NULL
        );
        CREATE INDEX sessions_user ON sessions (user_id);
        CREATE TABLE groups (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            provider TEXT  -- ID of the plugin that keeps the members up to date, NULL if they are entered by hand
        );
        CREATE TABLE group_members (
            group_id TEXT NOT NULL REFERENCES groups ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
            PRIMARY KEY (group_id, user_id)
        );
        CREATE TABLE projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE libraries (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE project_members (
            project_id TEXT NOT NULL REFERENCES projects ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
            role INTEGER NOT NULL,
            PRIMARY KEY (project_id, user_id)
        );
        CREATE TABLE project_libraries (
            project_id TEXT NOT NULL REFERENCES projects ON DELETE CASCADE,
            library_id TEXT NOT NULL REFERENCES libraries ON DELETE CASCADE,
            read_only INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (project_id, library_id)
        );
        CREATE TABLE settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE secrets (
            service TEXT NOT NULL,
            owner TEXT NOT NULL,  -- ID of a user, or empty for the whole installation
            token TEXT NOT NULL,
            PRIMARY KEY (service, owner)
        );
        CREATE TABLE plugins (
            id TEXT PRIMARY KEY,
            enabled INTEGER NOT NULL
        );
        """,
    ),
    sql(CORE, 2, "ALTER TABLE libraries ADD COLUMN kind TEXT NOT NULL DEFAULT 'local'"),
    sql(
        CORE,
        3,
        """
        CREATE TABLE library_settings (
            library_id TEXT NOT NULL REFERENCES libraries ON DELETE CASCADE,
            plugin TEXT NOT NULL,
            name TEXT NOT NULL,
            value TEXT NOT NULL,
            PRIMARY KEY (library_id, plugin, name)
        ) WITHOUT ROWID;
        """,
    ),
    sql(CORE, 4, "ALTER TABLE libraries ADD COLUMN admin_only INTEGER NOT NULL DEFAULT 0"),
)
