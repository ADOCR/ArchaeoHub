"""Serie de números de artefacto y su reajuste (datos sintéticos)."""
from pathlib import Path
import json
import sqlite3
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'modules/inventory'))
import inventory_worker as worker


class NumberingContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name); self.db = self.root / 'QA.ahinv'
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})
        self.call('lab.responsible', responsible='Persona QA')

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values})

    def sql(self, statement, *args):
        con = sqlite3.connect(self.db)
        try:
            with con:
                return con.execute(statement, args).fetchall()
        finally:
            con.close()

    def add(self, number=None, collection='artefactos', **record):
        before = {r[0] for r in self.sql('SELECT id FROM records')}
        worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '1', 'caja': '1', 'collection_type': collection, 'cantidad_original': 1,
                                                                           'numero_especimen': number, **record}})
        return ({r[0] for r in self.sql('SELECT id FROM records')} - before).pop()

    def number(self, rid):
        return json.loads(self.sql('SELECT data FROM records WHERE id=?', rid)[0][0]).get('numero_especimen')

    def series(self, first):
        return self.call('numbers.series', first=str(first), reference='Oficio sintético')['numbering']

    def shift(self, first):
        token = self.call('numbers.preview', first=str(first))['preview']['token']
        self.call('numbers.shift', first=str(first), token=token, reason='Prueba sintética')

    def refused(self, text, call, *args, **kwargs):
        with self.assertRaisesRegex(ValueError, text):
            call(*args, **kwargs)

    def test_without_a_series_nothing_changes(self):
        a = self.add('7'); b = self.add('7'); c = self.add('AR-1'); d = self.add(None)
        self.assertEqual([self.number(x) for x in (a, b, c, d)], ['7', '7', 'AR-1', None])
        self.assertIsNone(worker.dispatch({'op': 'open', 'database': str(self.db)})['nextArtifact'])
        self.refused('Guarda primero', self.call, 'numbers.preview', first='100')

    def test_series_suggests_the_next_and_rejects_repeats(self):
        self.assertEqual(self.series(251)['next'], 251)
        self.add('251'); self.add('260'); self.add(None)
        self.assertEqual(self.call('numbers.open')['numbering']['next'], 261)
        self.refused('ya lo tiene', self.add, '260')
        self.refused('ya lo tiene', self.add, '0260')
        self.refused('anterior al inicio', self.add, '12')
        self.refused('entero', self.add, 'AR-1')
        self.add('255')  # un salto libre se puede usar
        self.add('251', collection='carbon')  # otras colecciones llevan su propia numeración
        self.assertEqual(worker.dispatch({'op': 'open', 'database': str(self.db)})['nextArtifact'], 261)

    def test_letters_mark_an_artifact_found_inside_another(self):
        self.series(50); self.add('50'); inner = self.add('50a'); self.add('50b'); self.add('51')
        self.assertEqual(self.number(inner), '50a')
        self.assertEqual(self.call('numbers.open')['numbering']['next'], 52)
        self.refused('Usa otra letra', self.add, '50A')
        for bad in ('50ab', 'a50', '50 a', '0a'):
            self.refused('entero', self.add, bad)
        self.refused('anterior al inicio', self.add, '12a')
        self.shift(251)
        self.assertEqual(self.number(inner), '251a')
        numbers = sorted(json.loads(d)['numero_especimen'] for (d,) in self.sql('SELECT data FROM records'))
        self.assertEqual(numbers, ['251', '251a', '251b', '252'])
        event = self.call('lab.open')['lab']['history']['rows'][0]['id']
        self.call('lab.revert', event=event, reason='x')
        self.assertEqual(self.number(inner), '50a')

    def test_a_piece_and_what_was_inside_move_together(self):
        self.series(1); outer = self.add('1'); inner = self.add('1a'); free = self.add('2')
        self.call('lab.situation', records=[outer], situation='delivered', reason='x')
        preview = self.call('numbers.preview', first='10')['preview']
        self.assertEqual([x['id'] for x in preview['changes']], [free])
        self.assertEqual({(x['id'], x['why']) for x in preview['staying']}, {(outer, 'Ya se entregó al museo'), (inner, 'Va ligado al 1, que no cambia')})

    def test_every_way_of_writing_a_number_is_checked(self):
        self.series(10); a = self.add('10'); b = self.add(None, collection='fragmentaria', q_cer='4', cantidad_original=4)
        self.refused('ya lo tiene', self.call, 'lab.reclassify', records=[b], collection='artefactos', number='10', reason='x')
        self.refused('ya lo tiene', self.call, 'lab.split', records=[b], counts={'q_cer': 1}, destination={'caja': '2'}, collection='artefactos', number='10', reason='x')
        c = self.add('11')
        self.refused('ya lo tiene', self.call, 'forms.updateRecord', record=c, values={'numero_especimen': '10'})
        self.assertEqual((self.number(a), self.number(c)), ('10', '11'))

    def test_a_number_is_not_suggested_again(self):
        self.series(1); a = self.add(None, collection='fragmentaria')
        event = self.call('lab.reclassify', records=[a], collection='artefactos', number='1', reason='Pieza')['lab']['event']
        self.call('lab.revert', event=event, reason='Error')
        self.assertEqual(self.call('numbers.open')['numbering']['next'], 2)
        self.assertEqual(self.series(1)['next'], 2)  # guardar de nuevo la serie no retrocede

    def test_old_repeats_do_not_block_other_work(self):
        a = self.add('5'); b = self.add('5'); self.series(1)
        self.assertEqual(self.call('numbers.open')['numbering']['repeated'], [5])
        self.call('lab.move', records=[a], destination={'caja': '9'})
        self.call('forms.updateRecord', record=b, values={'comentarios_laboratorio': 'revisado'})
        event = self.call('lab.move', records=[a], destination={'caja': '8'})['lab']['event']
        self.call('lab.revert', event=event, reason='Deshacer un movimiento')

    def test_undoing_a_shift_keeps_the_next_number_free(self):
        self.series(1); self.add('1')
        self.shift(10)
        event = self.call('lab.open')['lab']['history']['rows'][0]['id']
        self.add('11')
        self.call('lab.revert', event=event, reason='x')
        self.assertEqual(self.call('numbers.open')['numbering']['next'], 12)

    def test_shift_keeps_gaps_and_can_be_undone(self):
        self.series(1); a = self.add('1'); b = self.add('2'); c = self.add('5'); blank = self.add(None); other = self.add('2', collection='carbon')
        preview = self.call('numbers.preview', first='2')['preview']
        self.assertEqual([(x['old'], x['new']) for x in preview['changes']], [(1, 2), (2, 3), (5, 6)])
        self.assertEqual([self.number(a), self.number(c)], ['1', '5'])  # la vista previa no cambia nada
        self.shift(2)
        self.assertEqual([self.number(x) for x in (a, b, c, blank, other)], ['2', '3', '6', None, '2'])
        self.assertEqual(self.call('numbers.open')['numbering']['next'], 7)
        out = self.root / 'n.xlsx'; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(out)})
        from openpyxl import load_workbook
        book = load_workbook(out)
        try:
            self.assertEqual([(r[2].value, r[3].value) for r in book['Numeración - Reajustes'].iter_rows(min_row=2)], [(1, 2), (2, 3), (5, 6)])
            self.assertIn('6', [r[4].value for r in book[worker.MNCR_FORMS['artefactos']['sheet']].iter_rows(min_row=2)])
        finally:
            book.close()
        # Una corrección posterior no devuelve el número anterior sin decirlo.
        self.refused('número de artefacto', self.call, 'forms.updateRecord', record=a, values={'numero_especimen': '40'})
        event = self.call('lab.open')['lab']['history']['rows'][0]
        self.assertEqual(event['kind'], 'renumber')
        self.call('lab.revert', event=event['id'], reason='Prueba')
        self.assertEqual([self.number(x) for x in (a, b, c)], ['1', '2', '5'])
        self.assertEqual(self.call('numbers.open')['numbering']['series']['first'], 1)

    def test_delivered_and_imported_keep_their_number(self):
        self.series(1); a = self.add('1'); b = self.add('2'); self.call('lab.situation', records=[b], situation='delivered', reason='x')
        preview = self.call('numbers.preview', first='10')['preview']
        self.assertEqual([x['id'] for x in preview['changes']], [a])
        self.assertEqual([(x['id'], x['why']) for x in preview['staying']], [(b, 'Ya se entregó al museo')])
        self.refused('quedarían repetidos', self.call, 'numbers.preview', first='2')
        self.refused('cambió desde la vista previa', self.call, 'numbers.shift', first='10', token='x', reason='x')

    def test_undo_cannot_create_a_repeat(self):
        self.series(1); self.add('1'); b = self.add('2')
        self.shift(10)
        event = self.call('lab.open')['lab']['history']['rows'][0]['id']
        self.series(1); self.add('1')
        self.refused('ya lo tiene', self.call, 'lab.revert', event=event, reason='x')
        self.assertEqual(self.number(b), '11')


if __name__ == '__main__':
    unittest.main()
