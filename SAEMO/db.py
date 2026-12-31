import mysql.connector
from flask import jsonify
def get_connection_NUMT():
    conn = mysql.connector.connect(
        host="jazex007.mysql.pythonanywhere-services.com",
        user="jazex007",
        password="aawv3v34v00700744134##",
        database="jazex007$NUMT"
    )
    return conn
def insert_schedule(name, f, RA, declination, timewhen, timehowlong, weektime, obsid, methodology, creator):
    conn = get_connection_NUMT()
    cursor = conn.cursor()

    sql = """
        INSERT INTO schedule
        (name, bandcenter, RA, declination, timewhen,
         timehowlong, weektime, obsid, methodology, creator)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """


    values = (name, f, RA, declination, timewhen, timehowlong, weektime, obsid, methodology, creator)

    cursor.execute(sql, values)
    conn.commit()

    cursor.close()
    conn.close()


def get_current_schedule_json():
    conn = get_connection_NUMT()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM schedule ORDER BY weektime DESC")
    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    return jsonify(rows)

def get_schedule():
    conn = get_connection_NUMT()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT * FROM schedule
        UNION
        SELECT * FROM schedule_current
        ORDER BY weektime ASC
    """)

    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    return rows

def get_athing(table, object_id, thing):
    conn = get_connection_NUMT()
    cursor = conn.cursor()

    query = f"SELECT {thing} FROM {table} WHERE id=%s"
    cursor.execute(query, (object_id,))

    result = cursor.fetchone()

    cursor.close()
    conn.close()

    if result:
        return result[0]
    return f"Teleso {object_id} sa na úložisku nenachádza"
