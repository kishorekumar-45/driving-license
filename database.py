import psycopg2
from psycopg2.extras import RealDictCursor

# Ensure the name is exactly get_db_connection
def get_db_connection():
    return psycopg2.connect(
        host="localhost",
        database="licence_db",
        user="postgres",
        password="sql123" 
    )

# Ensure the name is exactly init_db
def init_db():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS licences (
            licence_no VARCHAR(50) PRIMARY KEY,
            name VARCHAR(100),
            dob DATE,
            relation VARCHAR(100),
            blood_group VARCHAR(5),
            address TEXT,
            issue_date DATE,
            mobile VARCHAR(15),
            person_img TEXT,
            licence_img TEXT
        );
    ''')
    conn.commit()
    cur.close()
    conn.close()