from django.db import connection, transaction
from django.utils.timezone import now
from psycopg import sql


def month(offset=0):
    d = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    y, m = divmod(d.month - 1 + offset, 12)
    return d.replace(year=d.year + y, month=m + 1)


@transaction.atomic
def rotate():
    with connection.cursor() as c:
        c.execute("SELECT pg_advisory_xact_lock(641207)")
        for i in range(-2, 3):
            start, end = month(i), month(i + 1)
            c.execute(
                sql.SQL(
                    "CREATE TABLE IF NOT EXISTS {} PARTITION OF samples FOR VALUES FROM ({}) TO ({})"
                ).format(
                    sql.Identifier(start.strftime("samples_%Y%m")),
                    sql.Literal(start),
                    sql.Literal(end),
                )
            )
        c.execute(
            "SELECT inhrelid::regclass::text FROM pg_inherits WHERE inhparent='samples'::regclass"
        )
        for (name,) in c.fetchall():
            if (
                name.startswith("samples_")
                and name[8:].isdigit()
                and name < month(-2).strftime("samples_%Y%m")
            ):
                c.execute(sql.SQL("DROP TABLE {}").format(sql.Identifier(name)))
