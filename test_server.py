import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from urllib.parse import urlencode
from http.server import ThreadingHTTPServer
from pathlib import Path

import server


class OrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        server.DB = Path(cls.tmp.name) / 'test.db'
        server.initialize()
        cls.http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:' + str(cls.http.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()
        cls.tmp.cleanup()

    def request(self, path, method='GET', data=None):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(self.base + path, data=body, method=method,
                                     headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req) as response:
            return json.load(response)

    def test_order_lifecycle(self):
        record = {'number': 'SO-1001', 'customer': 'Test firma', 'status': 'Yeni',
                  'activities': [{'name': 'Bakım hizmeti', 'status': 'Yeni', 'notes': ''}]}
        result = self.request('/api/orders', 'POST', record)
        with self.assertRaises(urllib.error.HTTPError) as duplicate:
            self.request('/api/orders', 'POST', record)
        self.assertEqual(duplicate.exception.code, 400)
        duplicate.exception.close()
        record['status'] = 'Tamamlandı'
        self.request('/api/orders/' + str(result['id']), 'PUT', record)
        orders = self.request('/api/orders')
        self.assertEqual(next(o for o in orders if o['id'] == result['id'])['status'], 'Tamamlandı')
        self.assertEqual(len(self.request('/api/options')['activities']), 8)

    def test_pump_history_and_relink(self):
        first = {'number': 'H-1', 'customer': 'Firma A', 'serial': 'SN-123',
                 'product': 'P-1', 'model': 'Model A', 'status': 'Yeni',
                 'activities': [{'name': 'Bakım hizmeti', 'status': 'Tamamlandı', 'notes': 'Kontrol'}]}
        second = dict(first, number='H-2', serial=' sn-123 ', customer='Firma B', status='Bekliyor')
        a = self.request('/api/orders', 'POST', first)
        self.request('/api/orders', 'POST', second)
        history = self.request('/api/pumps/history?' + urlencode({'serial': 'SN-123'}))
        self.assertEqual({o['number'] for o in history['orders']}, {'H-1', 'H-2'})
        self.assertEqual(history['orders'][0]['activities'][0]['notes'], 'Kontrol')
        self.request('/api/orders/' + str(a['id']), 'PUT', dict(first, serial='SN-456'))
        history = self.request('/api/pumps/history?serial=SN-123')
        self.assertEqual([o['number'] for o in history['orders']], ['H-2'])

    def test_form_validation(self):
        valid = {'number': 'V-1', 'customer': 'Firma', 'status': 'Planlandı', 'activities': []}
        cases = [dict(valid, customer=' '), dict(valid, number=None),
                 dict(valid, status='Bilinmiyor'), dict(valid, start='2026-02-30'),
                 dict(valid, start='2026-12-22', due='2026-12-21'),
                 dict(valid, activities=[{'name': 'Olmayan faaliyet'}]),
                 dict(valid, activities=[{'name': 'Onarım'}, {'name': 'Onarım'}])]
        for record in cases:
            with self.subTest(record=record):
                with self.assertRaises(urllib.error.HTTPError) as error:
                    self.request('/api/orders', 'POST', record)
                self.assertEqual(error.exception.code, 400)
                error.exception.close()
        self.request('/api/orders', 'POST', valid)

    def test_all_activity_scenarios(self):
        import mock_data
        for record in mock_data.make_orders(count=40):
            self.request('/api/orders', 'POST', record)
        orders = [o for o in self.request('/api/orders') if o['number'].startswith('MOCK-SO-')]
        self.assertEqual(len(orders), 40)
        self.assertEqual({o['status'] for o in orders}, set(server.STATUSES))
        self.assertEqual({a['name'] for o in orders for a in o['activities']}, set(server.ACTIVITIES))

    def test_legacy_migration(self):
        old = {'number': 'LEGACY-1', 'customer': 'Eski firma', 'serial': 'OLD-1',
               'status': 'Tamamlandı', 'activities': [{'name': 'Onarım', 'status': 'Tamamlandı', 'notes': ''}]}
        with server.connect() as db:
            db.execute('INSERT INTO orders(number,data) VALUES (?,?)', (old['number'], json.dumps(old)))
        server.initialize()
        server.initialize()
        history = self.request('/api/pumps/history?serial=OLD-1')
        self.assertEqual(len(history['orders']), 1)
        self.assertEqual(history['orders'][0]['activities'][0]['name'], 'Onarım')


if __name__ == '__main__':
    unittest.main()
