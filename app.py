import os
import sqlite3
import psycopg2
import requests
from flask import Flask, render_template, request, redirect, session
from datetime import datetime
from psycopg2.extras import RealDictCursor

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'default_secret_123')

# FUNGSI KONEKSI: Otomatis pilih PostgreSQL (Online) atau SQLite (Lokal)
def get_db_connection():
    db_url = os.environ.get('DATABASE_URL')
    if db_url:
        # Koneksi ke PostgreSQL di Render
        return psycopg2.connect(db_url, sslmode='require')
    else:
        # Koneksi ke SQLite jika sedang di laptop sendiri
        conn = sqlite3.connect('portofolio.db')
        conn.row_factory = sqlite3.Row # Agar hasilnya mirip dictionary
        return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    # Gunakan SERIAL untuk PostgreSQL (Auto Increment)
    create_table_query = '''
        CREATE TABLE IF NOT EXISTS tabungan (
            id SERIAL PRIMARY KEY,
            instrumen TEXT, 
            jumlah_koin REAL, 
            modal_usd REAL, 
            harga_beli REAL, 
            tanggal TEXT
        )
    '''
    cursor.execute(create_table_query)
    conn.commit()
    cursor.close()
    conn.close()

LANGS = {
    'id': {
        'title': 'Portfolio Tracker', 'add': 'Tambah Aset', 'coin': 'Koin', 'amt': 'Modal', 'prc': 'Harga Beli',
        'val': 'Nilai Portofolio', 'inv': 'Modal Investasi', 'alloc': 'Alokasi Aset', 'hist': 'Riwayat',
        'set': 'Pengaturan', 'lang': 'Bahasa', 'curr': 'Mata Uang', 'theme': 'Tema', 'save': 'Simpan Perubahan'
    },
    'en': {
        'title': 'Portfolio Tracker', 'add': 'Add Asset', 'coin': 'Coin', 'amt': 'Amount', 'prc': 'Buy Price',
        'val': 'Current Value', 'inv': 'Total Invested', 'alloc': 'Allocation', 'hist': 'History',
        'set': 'Settings', 'lang': 'Language', 'curr': 'Currency', 'theme': 'Theme', 'save': 'Save Changes'
    }
}

def get_live_rate():
    try:
        res = requests.get("https://open.er-api.com", timeout=5)
        return float(res.json()['rates']['IDR'])
    except:
        return 16850.0

@app.route('/', methods=['GET', 'POST'])
def index():
    lang = session.get('lang', 'id')
    curr = session.get('curr', 'USD')
    theme = session.get('theme', 'dark')
    rate_val = get_live_rate()

    conn = get_db_connection()
    cursor = conn.cursor()

    if request.method == 'POST':
        coin = request.form.get('coin').upper()
        input_val = float(request.form.get('val', 0))
        input_price = float(request.form.get('price', 0))
        u_amt = request.form.get('u_amt')
        u_prc = request.form.get('u_prc')
        
        final_usd = input_val / rate_val if u_amt == 'IDR' else input_val
        final_price = input_price / rate_val if u_prc == 'IDR' else input_price
        qty = final_usd / final_price if final_price > 0 else 0
        date = datetime.now().strftime("%Y-%m-%d %H:%M")
        
        # PostgreSQL menggunakan %s sebagai placeholder (Bukan ?)
        query = 'INSERT INTO tabungan (instrumen, jumlah_koin, modal_usd, harga_beli, tanggal) VALUES (%s, %s, %s, %s, %s)'
        cursor.execute(query, (coin, qty, final_usd, final_price, date))
        conn.commit()
        return redirect('/')

    cursor.execute('SELECT id, instrumen, jumlah_koin, modal_usd, harga_beli, tanggal FROM tabungan ORDER BY tanggal ASC')
    data = cursor.fetchall()
    
    aset_dict = {}; total_inv = 0; total_cur = 0; last_p = {}

    for r in data:
        # Indeks PostgreSQL: 1=instrumen, 2=qty, 3=modal, 4=price
        coin = r[1]; qty = r[2]; modal = r[3]; price = r[4]
        last_p[coin] = price
        total_inv += modal

    for r in data:
        coin = r[1]; qty = r[2]; modal = r[3]
        if coin not in aset_dict:
            aset_dict[coin] = {"qty": 0, "cost": 0, "last": last_p[coin]}
        aset_dict[coin]["qty"] += qty
        aset_dict[coin]["cost"] += modal

    for c in aset_dict:
        info = aset_dict[c]
        val = info["qty"] * info["last"]
        total_cur += val
        info["cur_val"] = val
        info["avg"] = info["cost"] / info["qty"]
        info["pnl"] = ((info["last"] - info["avg"]) / info["avg"] * 100) if info["avg"] > 0 else 0

    display_rate = rate_val if curr == 'IDR' else 1.0
    for c in aset_dict:
        aset_dict[c]["ratio"] = (aset_dict[c]["cur_val"] / total_cur * 100) if total_cur > 0 else 0
    pnl_total = ((total_cur - total_inv) / total_inv * 100) if total_inv > 0 else 0
    
    cursor.close()
    conn.close()
    
    return render_template('index.html', text=LANGS[lang], aset=aset_dict, hist=data[::-1], 
                           total_inv=total_inv*display_rate, total_cur=total_cur*display_rate, pnl=pnl_total, 
                           rate=display_rate, curr_sym='Rp' if curr=='IDR' else '$', theme=theme, 
                           lang_code=lang, curr_code=curr)

@app.route('/settings', methods=['POST'])
def update_settings():
    session['lang'] = request.form.get('lang')
    session['curr'] = request.form.get('curr')
    session['theme'] = request.form.get('theme')
    return redirect('/')

@app.route('/delete/<int:id>')
def delete(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    # PostgreSQL menggunakan %s
    cursor.execute('DELETE FROM tabungan WHERE id = %s', (id,))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect('/')

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
