import json
import sqlite3
import base64
import argparse
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'servis.db'
ACTIVITIES = ['Devreye alma (müşteri kaydı)', 'Bakım hizmeti', 'Arıza tespiti', 'Garanti kontrolü', 'Onarım', 'Yedek parça tespiti ve seçimi', 'Enerji optimizasyonu', 'Uzaktan destek']
STATUSES = ['Yeni', 'Planlandı', 'Devam ediyor', 'Bekliyor', 'Tamamlandı']

@contextmanager
def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    try:
        with db:
            yield db
    finally:
        db.close()

def initialize():
    with connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, data TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS customers (id INTEGER PRIMARY KEY, name_key TEXT UNIQUE NOT NULL, name TEXT NOT NULL, contact TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS pumps (id INTEGER PRIMARY KEY, serial_key TEXT UNIQUE NOT NULL, serial TEXT NOT NULL, product TEXT NOT NULL, model TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS order_links (order_id INTEGER PRIMARY KEY REFERENCES orders(id), customer_id INTEGER NOT NULL REFERENCES customers(id), pump_id INTEGER REFERENCES pumps(id))')
        db.execute('CREATE TABLE IF NOT EXISTS order_activities (order_id INTEGER NOT NULL REFERENCES orders(id), name TEXT NOT NULL, status TEXT NOT NULL, notes TEXT NOT NULL, PRIMARY KEY(order_id, name))')
        # Önceki sürümün kayıtlarını bir kez ilişkilendir.
        rows = db.execute('SELECT id, data FROM orders WHERE id NOT IN (SELECT order_id FROM order_links) ORDER BY id').fetchall()
        for row in rows:
            link_order(db, row['id'], json.loads(row['data']))

def identity_key(value):
    return ' '.join(str(value or '').split()).casefold()

def link_order(db, order_id, record):
    customer = record.get('customer', '')
    db.execute("INSERT INTO customers(name_key,name,contact) VALUES (?,?,?) ON CONFLICT(name_key) DO UPDATE SET contact=CASE WHEN excluded.contact<>'' THEN excluded.contact ELSE customers.contact END",
               (identity_key(customer), customer, record.get('contact', '')))
    customer_id = db.execute('SELECT id FROM customers WHERE name_key=?', (identity_key(customer),)).fetchone()['id']
    serial = record.get('serial', '')
    pump_id = None
    if identity_key(serial):
        db.execute("INSERT INTO pumps(serial_key,serial,product,model) VALUES (?,?,?,?) ON CONFLICT(serial_key) DO UPDATE SET product=CASE WHEN excluded.product<>'' THEN excluded.product ELSE pumps.product END,model=CASE WHEN excluded.model<>'' THEN excluded.model ELSE pumps.model END",
                   (identity_key(serial), serial, record.get('product', ''), record.get('model', '')))
        pump_id = db.execute('SELECT id FROM pumps WHERE serial_key=?', (identity_key(serial),)).fetchone()['id']
    db.execute('INSERT INTO order_links(order_id,customer_id,pump_id) VALUES (?,?,?) ON CONFLICT(order_id) DO UPDATE SET customer_id=excluded.customer_id,pump_id=excluded.pump_id',
               (order_id, customer_id, pump_id))
    db.execute('DELETE FROM order_activities WHERE order_id=?', (order_id,))
    db.executemany('INSERT OR IGNORE INTO order_activities(order_id,name,status,notes) VALUES (?,?,?,?)',
                   [(order_id, a['name'], a.get('status', 'Yeni'), a.get('notes', '')) for a in record.get('activities', []) if a.get('name') in ACTIVITIES])

def read_orders(db, pump_id=None):
    query = 'SELECT o.id, o.data FROM orders o'
    params = ()
    if pump_id is not None:
        query += ' JOIN order_links l ON l.order_id=o.id WHERE l.pump_id=?'
        params = (pump_id,)
    rows = db.execute(query + ' ORDER BY o.id DESC', params).fetchall()
    result = []
    for row in rows:
        record = json.loads(row['data'])
        record['id'] = row['id']
        record['activities'] = [dict(a) for a in db.execute('SELECT name,status,notes FROM order_activities WHERE order_id=? ORDER BY rowid', (row['id'],))]
        result.append(record)
    return result

class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ('/', '/share'):
            page = ROOT / ('index.html' if path == '/' else 'demo-paylasim/index.html')
            if not page.exists():
                self.send_json(404, {'error': 'Demo henüz oluşturulmadı.'})
                return
            body = page.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == '/api/orders':
            with connect() as db:
                orders = read_orders(db)
            self.send_json(200, orders)
        elif path == '/api/pumps/history':
            serial = parse_qs(urlparse(self.path).query).get('serial', [''])[0]
            if not identity_key(serial):
                self.send_json(400, {'error': 'Seri numarası gerekli.'})
                return
            with connect() as db:
                pump = db.execute('SELECT id,serial,product,model FROM pumps WHERE serial_key=?', (identity_key(serial),)).fetchone()
                if not pump:
                    self.send_json(404, {'error': 'Pompa bulunamadı.'})
                    return
                history = read_orders(db, pump['id'])
            self.send_json(200, {'pump': dict(pump), 'orders': history})
        elif path == '/api/options':
            self.send_json(200, {'activities': ACTIVITIES, 'statuses': STATUSES})
        else:
            self.send_json(404, {'error': 'Sayfa bulunamadı.'})

    def save_order(self, order_id=None):
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 8_000_000:
                raise ValueError('Dosya boyutu sınırı aşıldı.')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError('İş emri bilgileri geçersiz.')
            fields = ['number', 'customer', 'contact', 'product', 'serial', 'model', 'technician', 'status', 'start', 'due', 'notes', 'photo']
            record = {key: str(data.get(key) or '').strip() for key in fields}
            if not record['number'] or not record['customer']:
                raise ValueError('İş emri numarası ve müşteri zorunludur.')
            if record['status'] not in STATUSES:
                raise ValueError('Geçersiz durum.')
            for key in ('start', 'due'):
                if record[key]:
                    try:
                        date.fromisoformat(record[key])
                    except ValueError:
                        raise ValueError('Tarih YYYY-AA-GG biçiminde olmalıdır.')
            if record['start'] and record['due'] and record['due'] < record['start']:
                raise ValueError('Termin, başlangıç tarihinden önce olamaz.')
            activities = data.get('activities', [])
            if not isinstance(activities, list):
                raise ValueError('Geçersiz faaliyet.')
            if any(not isinstance(a, dict) or a.get('name') not in ACTIVITIES or a.get('status', 'Yeni') not in STATUSES for a in activities):
                raise ValueError('Faaliyet veya faaliyet durumu geçersiz.')
            if len({a['name'] for a in activities}) != len(activities):
                raise ValueError('Aynı faaliyet birden fazla eklenemez.')
            record['activities'] = [{'name': a['name'], 'status': a.get('status') if a.get('status') in STATUSES else 'Yeni', 'notes': str(a.get('notes', ''))} for a in activities if isinstance(a, dict) and a.get('name') in ACTIVITIES]
            if record['photo']:
                if not record['photo'].startswith(('data:image/jpeg;base64,', 'data:image/png;base64,', 'data:image/webp;base64,')):
                    raise ValueError('JPEG, PNG veya WebP fotoğrafı seçin.')
                base64.b64decode(record['photo'].split(',', 1)[1], validate=True)
            with connect() as db:
                if order_id is None:
                    cur = db.execute('INSERT INTO orders(number,data) VALUES (?,?)', (record['number'], json.dumps(record, ensure_ascii=False)))
                    order_id = cur.lastrowid
                else:
                    cur = db.execute('UPDATE orders SET number=?,data=? WHERE id=?', (record['number'], json.dumps(record, ensure_ascii=False), order_id))
                    if not cur.rowcount:
                        self.send_json(404, {'error': 'Kayıt bulunamadı.'})
                        return
                link_order(db, order_id, record)
            self.send_json(200, {'id': order_id})
        except sqlite3.IntegrityError:
            self.send_json(400, {'error': 'Bu iş emri numarası zaten kayıtlı.'})
        except (ValueError, TypeError, KeyError) as exc:
            self.send_json(400, {'error': str(exc)})

    def do_POST(self):
        if self.path == '/api/orders':
            self.save_order()
        else:
            self.send_json(404, {'error': 'Bulunamadı.'})

    def do_PUT(self):
        parts = self.path.split('/')
        if len(parts) == 4 and parts[1:3] == ['api', 'orders'] and parts[3].isdigit():
            self.save_order(int(parts[3]))
        else:
            self.send_json(404, {'error': 'Bulunamadı.'})

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Pompa servis iş takibi')
    parser.add_argument('--db', type=Path, default=DB, help='SQLite dosyası')
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    DB = args.db.resolve()
    initialize()
    print(f'Pompa Servis: http://127.0.0.1:{args.port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
