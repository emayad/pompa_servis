"""Ayrı bir SQLite dosyası için tekrarlanabilir, kurgusal servis kayıtları."""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path

import server

CUSTOMERS = ['Örnek Su Tesisi', 'Mavi Fabrika', 'Deneme Otel', 'Kuzey Isıtma', 'Örnek Belediye', 'Atlas Üretim']
MODELS = ['CR 10', 'NB 32', 'MAGNA3 40', 'SL 1', 'TP 50', 'CM 5']
TECHNICIANS = ['Teknisyen A', 'Teknisyen B', 'Teknisyen C', 'Teknisyen D']
NOTES = ['Saha ziyareti planlanacak.', 'Müşteri onayı bekleniyor.', 'Ölçüm kaydı alındı.', 'Servis raporu hazırlanacak.']


def make_orders(today=None, count=40):
    today = today or date.today()
    result = []
    for i in range(count):
        status = server.STATUSES[i % len(server.STATUSES)]
        start = today + timedelta(days=(i % 15) - 9)
        due = start + timedelta(days=2 + i % 4)
        activity_ids = [i % 8]
        if i % 3 == 0:
            activity_ids.append((i + 3) % 8)
        result.append({
            'number': f'MOCK-SO-{i + 1:04d}',
            'customer': CUSTOMERS[i % len(CUSTOMERS)],
            'contact': f'Örnek iletişim {i % len(CUSTOMERS) + 1}',
            'product': f'MOCK-P-{i % 12 + 1:03d}',
            'serial': f'MOCK-SN-{i % 12 + 1:03d}',
            'model': MODELS[i % len(MODELS)],
            'technician': TECHNICIANS[i % len(TECHNICIANS)] if i % 7 else '',
            'status': status, 'start': start.isoformat(), 'due': due.isoformat(),
            'notes': NOTES[i % len(NOTES)], 'photo': '',
            'activities': [{'name': server.ACTIVITIES[j], 'status': status,
                            'notes': 'Örnek faaliyet notu'} for j in activity_ids],
        })
    return result


def create_demo(path, count=40):
    path = Path(path).resolve()
    # Var olan bir veritabanına yazma.
    with path.open('xb'):
        pass
    server.DB = path
    server.initialize()
    with server.connect() as db:
        for record in make_orders(count=count):
            cursor = db.execute('INSERT INTO orders(number,data) VALUES (?,?)',
                                (record['number'], json.dumps(record, ensure_ascii=False)))
            server.link_order(db, cursor.lastrowid, record)
    return path


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path(__file__).with_name('demo.db'))
    parser.add_argument('--count', type=int, default=40)
    args = parser.parse_args()
    if args.count < 1:
        parser.error('Kayıt sayısı en az 1 olmalı.')
    try:
        print(create_demo(args.output, args.count))
    except FileExistsError:
        parser.error('Dosya zaten var. Farklı bir çıktı adı seçin.')
