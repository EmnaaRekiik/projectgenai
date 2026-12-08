"""Check actual running application privileges without creating objects."""

from sqlalchemy import text

from app.db.session import get_engine


def main():
    with get_engine().connect() as conn:
        row = (
            conn.execute(
                text("""SELECT current_user AS username, rolsuper, rolcreatedb, rolcreaterole,
            has_schema_privilege(current_user,'public','CREATE') AS schema_create,
            (has_table_privilege(current_user,'programs','SELECT') AND has_table_privilege(current_user,'programs','INSERT') AND has_table_privilege(current_user,'programs','UPDATE') AND has_table_privilege(current_user,'programs','DELETE')) AS can_use_catalogue,
            has_table_privilege(current_user,'alembic_version','UPDATE') AS can_edit_revision
            FROM pg_roles WHERE rolname=current_user""")
            )
            .mappings()
            .one()
        )
        assert row["username"] == "sc_app" and not any(
            row[k]
            for k in (
                "rolsuper",
                "rolcreatedb",
                "rolcreaterole",
                "schema_create",
                "can_edit_revision",
            )
        ), dict(row)
        assert row["can_use_catalogue"]
        for table in (
            "visitor_sessions",
            "staff_sessions",
            "candidate_sessions",
            "candidate_email_tokens",
            "rate_limit_buckets",
        ):
            assert conn.scalar(
                text("SELECT has_table_privilege('sc_retention', :table, 'DELETE')"),
                {"table": table},
            )
        assert not conn.scalar(
            text("SELECT has_table_privilege('sc_retention','programs','SELECT')")
        )
        assert not conn.scalar(
            text("SELECT has_schema_privilege('sc_retention','public','CREATE')")
        )
        assert (
            conn.scalar(text("SELECT version_num FROM alembic_version")) == "0012_s1_stabilization"
        )
    print("PASS: restricted API role, cleanup grants, migration head.")


if __name__ == "__main__":
    main()
