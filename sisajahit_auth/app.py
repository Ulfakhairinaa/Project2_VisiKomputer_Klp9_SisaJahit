import os, uuid, io
import psycopg
from psycopg.rows import dict_row
from psycopg.errors import UniqueViolation
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from PIL import Image, ImageStat
from supabase import create_client

DATABASE_URL = os.environ.get('DATABASE_URL')
SUPABASE_URL = os.environ.get('SUPABASE_URL')
SUPABASE_SERVICE_KEY = os.environ.get('SUPABASE_SERVICE_KEY')
BUCKET_NAME = 'fabric-uploads'

ALLOWED = {'png', 'jpg', 'jpeg', 'webp'}
MAX_BYTES = 8 * 1024 * 1024

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')
app.config['MAX_CONTENT_LENGTH'] = MAX_BYTES


def storage_client():
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        raise RuntimeError("Konfigurasi Supabase belum lengkap.")
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)



def db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL belum diatur.")
    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row,
        sslmode="require"
    )


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id BIGSERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS analyses (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES users(id)
                    ON DELETE CASCADE,
                image_filename TEXT NOT NULL,
                color_name TEXT NOT NULL,
                color_hex TEXT NOT NULL,
                image_width INTEGER NOT NULL,
                image_height INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS users_email_lower_idx
            ON users (LOWER(email))
        """)



def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('Silakan login terlebih dahulu.', 'info')
            return redirect(url_for('login', next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED


def color_label(rgb):
    r, g, b = rgb
    if max(rgb) - min(rgb) < 22:
        if sum(rgb) / 3 < 75: return 'Hitam'
        if sum(rgb) / 3 > 205: return 'Putih'
        return 'Abu-abu'
    if r >= g and r >= b:
        return 'Merah' if r - g > 45 and r - b > 45 else ('Oranye' if g > b else 'Merah muda')
    if g >= r and g >= b:
        return 'Hijau' if g - b > 20 else 'Kuning kehijauan'
    return 'Biru' if b - r > 20 else 'Ungu'


def suggestions(color_name):
    options = [
        ('Scrunchie', 'Cocok untuk potongan kain kecil dan memanjang.'),
        ('Gantungan kunci kain', 'Bisa dibuat dari beberapa potongan kain kecil.'),
        ('Dompet mini', 'Pertimbangkan jika kain cukup lebar dan masih layak.'),
    ]
    if color_name in ('Merah', 'Merah muda', 'Ungu'):
        options.insert(0, ('Aksesori rambut', 'Warna dapat menjadi aksen menarik.'))
    return options[:3]


@app.context_processor
def inject_user():
    return {'current_user': get_current_user()}


def get_current_user():
    uid = session.get('user_id')
    if not uid:
        return None

    with db() as conn:
        return conn.execute(
            'SELECT id, name, email FROM users WHERE id=%s',
            (uid,)
        ).fetchone()

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')

        if not name or not email or not password:
            flash('Semua kolom wajib diisi.', 'error')
        elif len(password) < 8:
            flash('Password minimal 8 karakter.', 'error')
        elif password != confirm:
            flash('Konfirmasi password belum sama.', 'error')
        else:
            try:
                with db() as conn:
                    cur = conn.execute(
                        '''INSERT INTO users(name,email,password_hash)
                           VALUES(%s,%s,%s) RETURNING id''',
                        (name, email, generate_password_hash(password))
                    )
                    uid = cur.fetchone()['id']

                session.clear()
                session['user_id'] = uid
                flash('Akun berhasil dibuat. Selamat datang di SisaJahit!', 'success')
                return redirect(url_for('dashboard'))

            except UniqueViolation:
                flash('Email tersebut sudah terdaftar. Silakan login.', 'error')

    return render_template('auth.html', mode='register')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        with db() as conn:
            user = conn.execute(
                'SELECT * FROM users WHERE LOWER(email)=LOWER(%s)',
                (email,)
            ).fetchone()

        if user and check_password_hash(user['password_hash'], password):
            session.clear()
            session['user_id'] = user['id']
            flash('Berhasil login.', 'success')

            next_url = request.args.get('next', '')
            return redirect(
                next_url if next_url.startswith('/') and not next_url.startswith('//')
                else url_for('dashboard')
            )

        flash('Email atau password tidak sesuai.', 'error')

    return render_template('auth.html', mode='login')


@app.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear()
    flash('Kamu sudah logout.', 'info')
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    with db() as conn:
        recent = conn.execute(
            '''SELECT * FROM analyses
               WHERE user_id=%s ORDER BY id DESC LIMIT 3''',
            (session['user_id'],)
        ).fetchall()

    return render_template('dashboard.html', recent=recent)


@app.route('/analisis', methods=['GET', 'POST'])
@login_required
def analysis():
    result = None

    if request.method == 'POST':
        file = request.files.get('fabric_image')

        if not file or not file.filename:
            flash('Pilih atau ambil foto kain terlebih dahulu.', 'error')

        elif not allowed_file(file.filename):
            flash('Format foto harus JPG, PNG, atau WEBP.', 'error')

        else:
            ext = file.filename.rsplit('.', 1)[1].lower()
            stored = f"{uuid.uuid4().hex}.{ext}"
            uploaded = False

            try:
                image_data = file.read()

                if not image_data:
                    raise ValueError("File foto kosong.")

                if len(image_data) > MAX_BYTES:
                    raise ValueError("Ukuran foto melebihi batas.")

                with Image.open(io.BytesIO(image_data)) as img:
                    img = img.convert('RGB')
                    width, height = img.size
                    small = img.resize((100, 100))
                    rgb = tuple(
                        round(v) for v in ImageStat.Stat(small).mean
                    )

                label = color_label(rgb)
                hex_color = '#%02X%02X%02X' % rgb

                client = storage_client()
                client.storage.from_(BUCKET_NAME).upload(
                    path=stored,
                    file=image_data,
                    file_options={
                        "content-type": file.mimetype or "image/jpeg",
                        "upsert": "false"
                    }
                )
                uploaded = True

                with db() as conn:
                    cur = conn.execute(
                        '''INSERT INTO analyses
                           (user_id, image_filename, color_name, color_hex,
                            image_width, image_height)
                           VALUES(%s,%s,%s,%s,%s,%s)
                           RETURNING id''',
                        (
                            session['user_id'], stored, label,
                            hex_color, width, height
                        )
                    )
                    analysis_id = cur.fetchone()['id']

                result = {
                    'id': analysis_id,
                    'image': stored,
                    'color': label,
                    'hex': hex_color,
                    'width': width,
                    'height': height,
                    'suggestions': suggestions(label)
                }

            except Exception as e:
                if uploaded:
                    try:
                        storage_client().storage.from_(BUCKET_NAME).remove([stored])
                    except Exception:
                        pass

                print("Analisis gagal:", str(e))
                flash('Foto tidak dapat diproses atau analisis gagal. Coba lagi.', 'error')

    return render_template('analysis.html', result=result)
@app.route('/riwayat')
@login_required
def history():
    with db() as conn:
        rows = conn.execute(
            '''SELECT * FROM analyses
               WHERE user_id=%s ORDER BY id DESC''',
            (session['user_id'],)
        ).fetchall()

    return render_template('history.html', rows=rows)


@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    with db() as conn:
        owned = conn.execute(
            '''SELECT 1 FROM analyses
               WHERE user_id=%s AND image_filename=%s''',
            (session['user_id'], filename)
        ).fetchone()

    if not owned:
        abort(404)

    try:
        response = storage_client().storage.from_(BUCKET_NAME).create_signed_url(
            filename, 3600
        )

        signed_url = response.get('signedURL') or response.get('signedUrl')

        if not signed_url:
            abort(404)

        return redirect(signed_url)

    except Exception:
        abort(404)

@app.errorhandler(413)
def too_large(_):
    flash('Ukuran foto maksimal 8 MB.', 'error')
    return redirect(url_for('analysis'))


if __name__ == '__main__':
    app.run(debug=True)
