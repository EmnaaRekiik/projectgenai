"""Apply data grants after Alembic; run only as table-owning migration role."""

from sqlalchemy import text

from app.db.session import get_engine


def main():
    with get_engine().begin() as conn:
        if conn.scalar(text("SELECT current_user")) != "sc_migrator":
            raise RuntimeError("Run this command only as sc_migrator")
        conn.execute(
            text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sc_app")
        )
        conn.execute(text("REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM sc_app"))
        conn.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO sc_app"))
        conn.execute(text("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM sc_retention"))
        conn.execute(
            text(
                "GRANT SELECT, DELETE ON visitor_sessions, staff_sessions, candidate_sessions, candidate_email_tokens, rate_limit_buckets, agent_actions TO sc_retention"
            )
        )
    print("PASS: runtime and retention table privileges granted; migrations restricted.")


if __name__ == "__main__":
    main()
