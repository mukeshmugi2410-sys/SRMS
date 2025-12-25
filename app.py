import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'
DB_NAME = 'database.db'

# Database Connection
def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

# Database Initialization
def init_db():
    if not os.path.exists(DB_NAME):
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Create Tables
        cur.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT CHECK (role IN ('teacher', 'student')) NOT NULL
            );

            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                roll_number TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS marks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER REFERENCES students(id) ON DELETE CASCADE,
                subject_id INTEGER REFERENCES subjects(id) ON DELETE CASCADE,
                score INTEGER CHECK (score >= 0 AND score <= 100),
                CONSTRAINT unique_student_subject UNIQUE (student_id, subject_id)
            );
        ''')

        # Insert Sample Data
        pwd_teacher = generate_password_hash('password123')
        pwd_student = generate_password_hash('password123')
        
        cur.execute("INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)", ('teacher1', pwd_teacher, 'teacher'))
        cur.execute("INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)", ('student1', pwd_student, 'student'))
        cur.execute("INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)", ('student2', pwd_student, 'student'))
        
        # Get user IDs
        cur.execute("SELECT id FROM users WHERE username='teacher1'")
        teacher_id = cur.fetchone()[0]
        cur.execute("SELECT id FROM users WHERE username='student1'")
        student1_id = cur.fetchone()[0]
        cur.execute("SELECT id FROM users WHERE username='student2'")
        student2_id = cur.fetchone()[0]

        cur.execute("INSERT OR IGNORE INTO students (user_id, roll_number, full_name) VALUES (?, ?, ?)", (student1_id, 'S001', 'Alice Smith'))
        cur.execute("INSERT OR IGNORE INTO students (user_id, roll_number, full_name) VALUES (?, ?, ?)", (student2_id, 'S002', 'Bob Jones'))
        
        subjects = [
            ('MATH101', 'Mathematics'),
            ('PHYS101', 'Physics'),
            ('CHEM101', 'Chemistry'),
            ('ENG101', 'English'),
            ('CS101', 'Computer Science')
        ]
        cur.executemany("INSERT OR IGNORE INTO subjects (code, name) VALUES (?, ?)", subjects)
        
        # Insert Marks for Alice
        cur.execute("SELECT id FROM students WHERE roll_number='S001'")
        alice_id = cur.fetchone()[0]
        
        # Get Subject IDs
        cur.execute("SELECT id FROM subjects ORDER BY id")
        sub_ids = [row[0] for row in cur.fetchall()]
        
        marks = [
            (alice_id, sub_ids[0], 85),
            (alice_id, sub_ids[1], 78),
            (alice_id, sub_ids[2], 90),
            (alice_id, sub_ids[3], 88),
            (alice_id, sub_ids[4], 92)
        ]
        cur.executemany("INSERT OR IGNORE INTO marks (student_id, subject_id, score) VALUES (?, ?, ?)", marks)

        conn.commit()
        conn.close()
        print("Database initialized successfully.")

# Routes
@app.route('/')
def home():
    if 'user_id' in session:
        if session['role'] == 'teacher':
            return redirect(url_for('teacher_dashboard'))
        else:
            return redirect(url_for('student_dashboard'))
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        
        conn = get_db_connection()
        try:
            hashed_pw = generate_password_hash(password)
            cur = conn.cursor()
            cur.execute('INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)', 
                       (username, hashed_pw, role))
            user_id = cur.lastrowid
            
            if role == 'student':
                full_name = request.form['full_name']
                roll_number = request.form['roll_number']
                cur.execute('INSERT INTO students (user_id, roll_number, full_name) VALUES (?, ?, ?)',
                           (user_id, roll_number, full_name))
            
            conn.commit()
            flash('Registration successful! Please login.')
            return redirect(url_for('login'))
            
        except sqlite3.IntegrityError as e:
            conn.rollback()
            if "users.username" in str(e):
                flash('Username already exists.')
            elif "students.roll_number" in str(e):
                flash('Roll number already exists.')
            else:
                flash(f'Registration failed: {e}')
        finally:
            conn.close()
            
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        login_id = request.form['login_id']
        password = request.form['password']
        
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Try finding by Username
        cur.execute('SELECT * FROM users WHERE username = ?', (login_id,))
        user = cur.fetchone()
        
        # If not found, try finding by Roll Number (Student)
        if not user:
            cur.execute('''
                SELECT u.* FROM users u
                JOIN students s ON u.id = s.user_id
                WHERE s.roll_number = ?
            ''', (login_id,))
            user = cur.fetchone()

        cur.close()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['role'] = user['role']
            return redirect(url_for('home'))
        else:
            flash('Invalid credentials')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/teacher/dashboard')
def teacher_dashboard():
    if 'user_id' not in session or session['role'] != 'teacher':
        return redirect(url_for('login'))
        
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('SELECT * FROM students')
    students = cur.fetchall()
    cur.close()
    conn.close()
    
    return render_template('teacher_dashboard.html', students=students)

@app.route('/teacher/marks/<int:student_id>', methods=['GET', 'POST'])
def add_marks(student_id):
    if 'user_id' not in session or session['role'] != 'teacher':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        for key, value in request.form.items():
            if key.startswith('subject_'):
                subject_id = int(key.split('_')[1])
                score = int(value)
                
                cur.execute('''
                    INSERT INTO marks (student_id, subject_id, score)
                    VALUES (?, ?, ?)
                    ON CONFLICT (student_id, subject_id) 
                    DO UPDATE SET score = EXCLUDED.score
                ''', (student_id, subject_id, score))
        
        conn.commit()
        flash('Marks updated successfully')
        cur.close()
        conn.close()
        return redirect(url_for('teacher_dashboard'))

    cur.execute('SELECT * FROM students WHERE id = ?', (student_id,))
    student = cur.fetchone()
    cur.execute('SELECT * FROM subjects ORDER BY id')
    subjects = cur.fetchall()
    cur.execute('SELECT subject_id, score FROM marks WHERE student_id = ?', (student_id,))
    existing_marks = {row['subject_id']: row['score'] for row in cur.fetchall()}
    cur.close()
    conn.close()
    
    return render_template('add_marks.html', student=student, subjects=subjects, existing_marks=existing_marks)

@app.route('/teacher/edit_student/<int:student_id>', methods=['GET', 'POST'])
def edit_student(student_id):
    if 'user_id' not in session or session['role'] != 'teacher':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        full_name = request.form['full_name']
        roll_number = request.form['roll_number']
        
        try:
            cur.execute('UPDATE students SET full_name = ?, roll_number = ? WHERE id = ?',
                       (full_name, roll_number, student_id))
            conn.commit()
            flash('Student details updated successfully')
            return redirect(url_for('teacher_dashboard'))
        except sqlite3.IntegrityError:
            conn.rollback()
            flash('Roll number already exists.')
        finally:
            cur.close()
            conn.close()
    
    # GET request
    cur.execute('SELECT * FROM students WHERE id = ?', (student_id,))
    student = cur.fetchone()
    cur.close()
    conn.close()
    
    
    if not student:
        flash('Student not found')
        return redirect(url_for('teacher_dashboard'))
        
    return render_template('edit_student.html', student=student)

@app.route('/teacher/delete_student/<int:student_id>')
def delete_student(student_id):
    if 'user_id' not in session or session['role'] != 'teacher':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor()
    
    # Get user_id of the student to delete the user record (which cascades)
    cur.execute('SELECT user_id FROM students WHERE id = ?', (student_id,))
    result = cur.fetchone()
    
    if result:
        user_id = result['user_id']
        # Delete from users table; ON DELETE CASCADE should handle students and marks tables if configured.
        # However, to be safe and explicit (since SQLite FK support depends on pragma):
        # We will delete manually or ensure Pragma is on. By default Python sqlite3 doesn't enforce FK unless PRAGMA foreign_keys = ON;
        # So let's delete explicitly to be safe.
        try:
            cur.execute('DELETE FROM marks WHERE student_id = ?', (student_id,))
            cur.execute('DELETE FROM students WHERE id = ?', (student_id,))
            cur.execute('DELETE FROM users WHERE id = ?', (user_id,))
            conn.commit()
            flash('Student deleted successfully')
        except Exception as e:
            conn.rollback()
            flash(f'Error deleting student: {e}')
    else:
        flash('Student not found')

    cur.close()
    conn.close()
    return redirect(url_for('teacher_dashboard'))

@app.route('/student/dashboard')
def student_dashboard():
    if 'user_id' not in session or session['role'] != 'student':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('SELECT * FROM students WHERE user_id = ?', (session['user_id'],))
    student = cur.fetchone()
    
    if student:
        cur.execute('''
            SELECT s.name as subject, m.score 
            FROM marks m
            JOIN subjects s ON m.subject_id = s.id
            WHERE m.student_id = ?
        ''', (student['id'],))
        results = cur.fetchall()
        
        total_score = sum(r['score'] for r in results)
        count = len(results)
        average = round(total_score / count, 2) if count > 0 else 0
        has_failed = any(r['score'] < 35 for r in results)
        status = 'FAIL' if has_failed else 'PASS'
    else:
        results = []
        total_score = 0
        average = 0
        status = 'N/A'

    cur.close()
    conn.close()
    
    return render_template('student_dashboard.html', student=student, results=results, total=total_score, average=average, status=status)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
