"""Save and load the user's profile (name + onboarding answers).

There is only ever one profile: the table's CHECK (id = 1) makes the database
itself refuse a second row.
"""

from contextlib import closing

from .database import connect, default_db_path, now  # noqa: F401  (default_db_path re-exported)


def load_profile(db_path=None):
    """Return the saved profile as a dict, or None if nobody has onboarded yet."""
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
    return dict(row) if row else None


def save_profile(name, occupation, goals, db_path=None):
    """Create the profile, or overwrite it. `created_at` is kept on overwrite."""
    stamp = now()
    with closing(connect(db_path)) as conn, conn:   # inner `conn` = commit on success
        conn.execute(
            """
            INSERT INTO profile (id, name, occupation, goals, created_at, updated_at)
            VALUES (1, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                occupation = excluded.occupation,
                goals = excluded.goals,
                updated_at = excluded.updated_at
            """,
            (name, occupation, goals, stamp, stamp),
        )
