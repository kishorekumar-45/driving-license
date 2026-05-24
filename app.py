import os
# --- SUPPRESS TENSORFLOW LOGGING ---
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3' 

import cv2
import numpy as np
import psycopg2
import base64
import easyocr
from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
from psycopg2.extras import RealDictCursor
from deepface import DeepFace 
from scipy.spatial import distance as dst

app = Flask(__name__)
app.secret_key = "admin123" 
UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Initialize OCR Reader (Pre-loading models for speed)
reader = easyocr.Reader(['en'], gpu=False) 

# --- UTILITY FUNCTIONS ---

def sanitize_ocr_number(text):
    """
    Manually corrects common OCR character confusions (e.g., O -> 0, S -> 5).
    """
    corrections = {
        'O': '0',  
        'S': '5',  
        'I': '1',  
        'Z': '2',  
        'B': '8'   
    }
    for char, replacement in corrections.items():
        text = text.replace(char, replacement)
    return text

# --- DATABASE LOGIC ---

def get_db_connection():
    return psycopg2.connect(
        host="localhost",
        database="licence_db", 
        user="postgres",
        password="sql123"  
    )

def init_db():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS licences (
            id SERIAL, 
            licence_no VARCHAR(50) PRIMARY KEY,
            name VARCHAR(100),
            dob DATE,
            relation VARCHAR(100),
            blood_group VARCHAR(5),
            address TEXT,
            issue_date DATE,
            mobile VARCHAR(15),
            person_img TEXT,
            licence_img TEXT,
            aadhar_no VARCHAR(20),
            aadhar_img TEXT
        );
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS admin_login (
            id SERIAL PRIMARY KEY,
            username VARCHAR(50) UNIQUE,
            password VARCHAR(255)
        );
    ''')
    conn.commit()
    cur.close()
    conn.close()

init_db()

# --- BACKEND ROUTES ---

@app.route('/', methods=['GET', 'POST'])
def login():
    """Secure Login Route - Authenticates against admin_login table."""
    if request.method == 'POST':
        user_input = request.form['username']
        pass_input = request.form['password']

        try:
            conn = get_db_connection()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            
            # Check database for matching user and password
            cur.execute("SELECT * FROM admin_login WHERE username = %s AND password = %s", (user_input, pass_input))
            admin = cur.fetchone()
            
            cur.close()
            conn.close()

            if admin:
                flash("Authentication Successful!", "success")
                return redirect(url_for('dashboard'))
            else:
                flash("Invalid Credentials. Access Denied.", "danger")
                return redirect(url_for('login'))

        except Exception as e:
            flash(f"Database Error: {str(e)}", "danger")
            return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

@app.route('/add', methods=['GET', 'POST'])
def add_licence():
    if request.method == 'POST':
        try:
            data = request.form
            p_img = request.files['person_img']
            l_img = request.files['licence_img']
            a_img = request.files['aadhar_img']
            
            if not os.path.exists(app.config['UPLOAD_FOLDER']):
                os.makedirs(app.config['UPLOAD_FOLDER'])
                
            p_path = os.path.join(app.config['UPLOAD_FOLDER'], p_img.filename)
            l_path = os.path.join(app.config['UPLOAD_FOLDER'], l_img.filename)
            a_path = os.path.join(app.config['UPLOAD_FOLDER'], a_img.filename)
            
            p_img.save(p_path)
            l_img.save(l_path)
            a_img.save(a_path)

            conn = get_db_connection()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO licences (licence_no, name, dob, relation, blood_group, 
                address, issue_date, mobile, person_img, licence_img, aadhar_no, aadhar_img)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (data['l_no'], data['name'], data['dob'], data['rel'], data['bg'], 
                  data['addr'], data['idate'], data['mob'], p_img.filename, l_img.filename, 
                  data['a_no'], a_img.filename))
            conn.commit()
            cur.close()
            conn.close()

            flash(f"Success! Record for {data['name']} added.", "success")
            return redirect(url_for('view_all'))
        except Exception as e:
            flash(f"Error: {str(e)}", "danger")
            return redirect(url_for('add_licence'))
    return render_template('add_licence.html')

@app.route('/view')
def view_all():
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor) 
        cur.execute("SELECT * FROM licences ORDER BY id ASC")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return render_template('view_licence.html', data=rows) 
    except Exception as e:
        return f"<h1>Database Error</h1><p>{str(e)}</p>"

@app.route('/detect')
def detect_page():
    return render_template('detect.html')

# --- API METHODS ---

@app.route('/api/search_id', methods=['POST'])
def search_id():
    l_no = request.json.get('l_no')
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM licences WHERE licence_no = %s", (l_no,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row: return jsonify(row)
        return jsonify({"error": "No match found"})
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route('/api/search_by_face', methods=['POST'])
def search_by_face():
    data = request.json
    img_data = data.get('image').split(",")[1]
    live_img_path = os.path.join(app.config['UPLOAD_FOLDER'], "temp_search.jpg")
    with open(live_img_path, "wb") as fh:
        fh.write(base64.b64decode(img_data))
    try:
        live_objs = DeepFace.represent(img_path=live_img_path, model_name='Facenet', detector_backend='opencv', enforce_detection=False)
        live_vec = live_objs[0]["embedding"]
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM licences")
        all_users = cur.fetchall()
        cur.close()
        conn.close()
        for user in all_users:
            stored_path = os.path.join(os.getcwd(), 'static', 'uploads', user['person_img'])
            stored_objs = DeepFace.represent(img_path=stored_path, model_name='Facenet', detector_backend='opencv', enforce_detection=False)
            stored_vec = stored_objs[0]["embedding"]
            score = dst.cosine(live_vec, stored_vec)
            if score < 0.40: 
                return jsonify({"match": True, "user_data": user})
    except Exception as e:
        print(f"Face Match Error: {e}")
    return jsonify({"match": False})

@app.route('/api/search_by_ocr', methods=['POST'])
def search_by_ocr():
    data = request.json
    img_data = data.get('image').split(",")[1]
    ocr_img_path = os.path.join(app.config['UPLOAD_FOLDER'], "temp_ocr.jpg")
    with open(ocr_img_path, "wb") as fh:
        fh.write(base64.b64decode(img_data))
    try:
        img = cv2.imread(ocr_img_path)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        processed_img = cv2.fastNlMeansDenoising(gray, None, 30, 7, 21) 
        results = reader.readtext(processed_img, detail=0)
        raw_text = "".join(results).upper().replace(" ", "")
        corrected_text = sanitize_ocr_number(raw_text)
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM licences")
        all_users = cur.fetchall()
        cur.close()
        conn.close()
        for user in all_users:
            db_no = user['licence_no'].upper().replace(" ", "")
            if db_no in raw_text or db_no in corrected_text:
                return jsonify({"match": True, "user_data": user, "extracted": corrected_text})
        return jsonify({"match": False, "extracted": corrected_text if corrected_text else "NO TEXT DETECTED"})
    except Exception as e:
        return jsonify({"match": False, "extracted": "ERROR DURING SCAN"})

@app.route('/api/search_aadhar', methods=['POST'])
def search_aadhar():
    a_no = request.json.get('a_no')
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM licences WHERE aadhar_no = %s", (a_no,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row: return jsonify({"match": True, "user_data": row})
        return jsonify({"match": False, "error": "No Aadhaar match found"})
    except Exception as e:
        return jsonify({"match": False, "error": str(e)})

@app.route('/api/search_mobile', methods=['POST'])
def search_mobile():
    mob = request.json.get('mobile')
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM licences WHERE mobile = %s", (mob,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row: return jsonify({"match": True, "user_data": row})
        return jsonify({"match": False, "error": "No Mobile match found"})
    except Exception as e:
        return jsonify({"match": False, "error": str(e)})

@app.route('/edit/<l_no>', methods=['GET', 'POST'])
def edit_licence(l_no):
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    if request.method == 'POST':
        data = request.form
        files = request.files
        try:
            cur.execute("SELECT person_img, licence_img, aadhar_img FROM licences WHERE licence_no=%s", (l_no,))
            current_record = cur.fetchone()
            def process_file(file_key, old_filename):
                file = files.get(file_key)
                if file and file.filename != '':
                    path = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
                    file.save(path)
                    return file.filename
                return old_filename
            p_img = process_file('person_img', current_record['person_img'])
            l_img = process_file('licence_img', current_record['licence_img'])
            a_img = process_file('aadhar_img', current_record['aadhar_img'])
            cur.execute("""
                UPDATE licences SET name=%s, dob=%s, relation=%s, blood_group=%s, address=%s, 
                issue_date=%s, mobile=%s, aadhar_no=%s, person_img=%s, licence_img=%s, aadhar_img=%s
                WHERE licence_no=%s
            """, (data['name'], data['dob'], data['rel'], data['bg'], data['addr'], 
                data['idate'], data['mob'], data['a_no'], p_img, l_img, a_img, l_no))
            conn.commit()
            flash(f"Record {l_no} updated successfully!", "success")
            return redirect(url_for('view_all'))
        except Exception as e:
            flash(f"Update failed: {str(e)}", "danger")
    cur.execute("SELECT * FROM licences WHERE licence_no = %s", (l_no,))
    person = cur.fetchone()
    cur.close()
    conn.close()
    return render_template('edit_licence.html', person=person)

@app.route('/delete/<l_no>')
def delete_licence(l_no):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM licences WHERE licence_no = %s", (l_no,))
    conn.commit()
    cur.close()
    conn.close()
    return redirect(url_for('view_all'))

if __name__ == '__main__':
    app.run(debug=True)