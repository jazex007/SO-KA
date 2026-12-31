


#!/usr/bin/env python3
"""
PythonAnywhere scheduled task
Runs every day at 00:00, but all work happens only on Sunday.
"""

from datetime import datetime, timedelta
import MySQLdb


DB_HOST = "jazex007.mysql.pythonanywhere-services.com"
DB_USER = "jazex007"
DB_PASSWORD = "aawv3v34v00700744134##"
DB_NAME = "jazex007$NUMT"



def main():
    now = datetime.now()


    if now.weekday() != 6:
        print(f"[{now}] Not Sunday – exiting without doing anything")
        return

    next_week = now + timedelta(days=7)

    conn = None
    try:
        conn = MySQLdb.connect(
            host=DB_HOST,
            user=DB_USER,
            passwd=DB_PASSWORD,
            db=DB_NAME,
            charset="utf8mb4",
        )
        cursor = conn.cursor()

        cursor.execute(
            "DELETE FROM schedule_current WHERE timewhen < %s",
            (now,),
        )
        deleted_current = cursor.rowcount
        print(f"[{now}] Deleted {deleted_current} past row(s) from schedule_current")

        cursor.execute(
            "DELETE FROM schedule WHERE timewhen < %s",
            (now,),
        )
        deleted_schedule = cursor.rowcount
        print(f"[{now}] Deleted {deleted_schedule} past row(s) from schedule")

        cursor.execute(
            """
            SELECT name, sendtourl, RA, declination, timewhen, timehowlong, weektime
            FROM schedule
            WHERE timewhen >= %s AND timewhen < %s
            """,
            (now, next_week),
        )
        rows = cursor.fetchall()

        insert_sql = """
            INSERT INTO schedule_current
                (name, sendtourl, RA, declination, timewhen, timehowlong, weektime)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        for row in rows:
            cursor.execute(insert_sql, row)

        print(f"[{now}] Copied {len(rows)} row(s) into schedule_current for the next week")

        conn.commit()
        print(f"[{now}] Sunday task finished successfully")

    except Exception as e:
        if conn:
            conn.rollback()
        print(f"[{now}] ERROR: {e}")
        raise
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    main()
