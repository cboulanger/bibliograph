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
            password_hash TEXT,  -- NULL: the user logs in in another way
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
    # Names may repeat from now on, because users create libraries without knowing those of others. SQLite cannot drop
    # UNIQUE, and dropping the table empties those that refer to it, so their content waits in copies
    sql(
        CORE,
        5,
        """
        CREATE TABLE kept_project_libraries AS SELECT * FROM project_libraries;
        CREATE TABLE kept_library_settings AS SELECT * FROM library_settings;
        CREATE TABLE new_libraries (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'local',
            admin_only INTEGER NOT NULL DEFAULT 0,
            owner TEXT REFERENCES users ON DELETE SET NULL
        );
        INSERT INTO new_libraries (id, name, kind, admin_only) SELECT id, name, kind, admin_only FROM libraries;
        DROP TABLE libraries;
        ALTER TABLE new_libraries RENAME TO libraries;
        INSERT INTO project_libraries SELECT * FROM kept_project_libraries;
        INSERT INTO library_settings SELECT * FROM kept_library_settings;
        DROP TABLE kept_project_libraries;
        DROP TABLE kept_library_settings;
        CREATE INDEX libraries_owner ON libraries (owner);
        CREATE TABLE library_people (
            library_id TEXT NOT NULL REFERENCES libraries ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
            role INTEGER NOT NULL,
            PRIMARY KEY (library_id, user_id)
        );
        CREATE INDEX library_people_user ON library_people (user_id);
        """,
    ),
    # The IDs of deleted libraries stay here, because links and snapshots may still have them
    sql(
        CORE,
        6,
        """
        ALTER TABLE users ADD COLUMN may_create INTEGER NOT NULL DEFAULT 0;
        CREATE TABLE used_library_ids (id TEXT PRIMARY KEY) WITHOUT ROWID;
        INSERT INTO used_library_ids SELECT id FROM libraries;
        """,
    ),
    sql(
        CORE,
        7,
        """
        CREATE TABLE connected_accounts (
            provider TEXT NOT NULL,  -- ID of the plugin for the other site
            subject TEXT NOT NULL,   -- what identifies the account there, and never changes
            user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
            name TEXT NOT NULL,      -- the one there, only to show it
            since REAL NOT NULL,
            PRIMARY KEY (provider, subject),
            UNIQUE (user_id, provider)
        ) WITHOUT ROWID;
        """,
    ),
    sql(
        CORE,
        8,
        """
        -- The user has created the account, and no administrator has approved it yet. Then it is not active
        ALTER TABLE users ADD COLUMN is_waiting INTEGER NOT NULL DEFAULT 0;
        """,
    ),
)
