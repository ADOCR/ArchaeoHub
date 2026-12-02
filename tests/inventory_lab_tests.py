"""Contratos sintéticos de laboratorio: movimientos, descartes, balance, asociaciones y reversión."""
from pathlib import Path
import json
import sqlite3
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modules/inventory'))
import inventory_worker as worker


class LabContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name); self.db = self.root / 'QA.ahinv'
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})
        self.call('lab.responsible', responsible='Persona QA')

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values})

    def lab(self, op, **values):
        return self.call('lab.' + op, **values)['lab']

    def add(self, **record):
        before = {r[0] for r in self.sql('SELECT id FROM records')}
        worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '2', **record}})
        return ({r[0] for r in self.sql('SELECT id FROM records')} - before).pop()

    def sql(self, statement, *args):
        con = sqlite3.connect(self.db)
        try:
            with con:
                return con.execute(statement, args).fetchall()
        finally:
            con.close()

    def data(self, rid):
        return json.loads(self.sql('SELECT data FROM records WHERE id=?', rid)[0][0])

    def status(self, rid):
        row = self.sql('SELECT status FROM lab_records WHERE record_id=?', rid)
        return row[0][0] if row else ''

    def container(self, *parts):
        return self.sql('SELECT id FROM containers WHERE signature=?', json.dumps([list(p) for p in parts], ensure_ascii=False))[0][0]

    def code(self, kind, target):
        return self.call('labels.open')['workspace']['inventoryId'] and 'archaeohub:inventory:%s:%s' % (
            self.call('labels.open')['workspace']['inventoryId'], self.sql('SELECT id FROM inventory_labels WHERE kind=? AND target=?', kind, str(target))[0][0])

    def locate(self, code):
        return self.call('explore.locate', text=code)['explorer']

    def form(self):
        return self.call('forms.save', schema={'title': 'Ficha QA', 'slug': 'ficha-qa', 'createMaterial': True, 'fields': [
            {'id': 'op', 'label': 'Operación', 'type': 'text', 'mapping': 'operacion', 'required': True},
            {'id': 'box', 'label': 'Caja', 'type': 'text', 'mapping': 'caja'}, {'id': 'cer', 'label': 'Cerámica', 'type': 'number', 'mapping': 'q_cer'},
            {'id': 'notes', 'label': 'Notas', 'type': 'textarea', 'mapping': 'comentarios_laboratorio'}]})['savedForm']

    def test_move_survives_corrections_and_export(self):
        form = self.form()
        sent = self.call('forms.submit', form=form['id'], revision=form['revision'], values={'op': '2', 'box': '1', 'cer': 5, 'notes': 'a'})['submission']
        rid = sent['record']; code = self.code('record', rid)
        self.lab('move', records=[rid], destination={'caja': '9', 'bolsita': '4'})
        raw = self.sql('SELECT raw_data FROM records WHERE id=?', rid)[0][0]
        self.assertEqual(json.loads(raw)['caja'], '1')
        # Corregir otra cosa con la ficha original no devuelve el material a la caja vieja.
        self.call('forms.amend', response=sent['id'], edits=0, values={'op': '2', 'box': '1', 'cer': 6, 'notes': 'b'})
        row = self.data(rid); self.assertEqual((row['caja'], row['bolsita'], row['q_cer'], row['comentarios_laboratorio']), ('9', '4', 6, 'b'))
        with self.assertRaisesRegex(ValueError, 'envase'):
            self.call('forms.amend', response=sent['id'], edits=1, values={'op': '2', 'box': '77', 'cer': 6})
        self.assertEqual(self.data(rid)['caja'], '9')
        found = self.locate(code)['record']
        self.assertEqual([p['title'] for p in found['path']], ['Caja 9', 'Bolsita 4']); self.assertEqual(found['lab']['entered'], 'Caja 1')
        output = self.root / 'x.xlsx'; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(output)})
        from openpyxl import load_workbook
        book = load_workbook(output); sheet = book['MNCR Anexo 3 - Fragmentarias']
        head = [c.value for c in sheet[1]]; self.assertEqual(sheet.cell(2, head.index('No. Caja') + 1).value, '9')
        self.assertIn('Caja 1 → Caja 9 › Bolsita 4', [r[3].value for r in book['Laboratorio - Bitácora'].iter_rows(min_row=2)])
        book.close()

    def test_manual_correction_dialog_uses_current_packing(self):
        rid = self.add(caja='1', q_cer='2'); self.lab('move', records=[rid], destination={'caja': '2'})
        raw = self.call('forms.record', record=rid)['recordInfo']['raw']; self.assertEqual(raw['caja'], '2')
        self.call('forms.updateRecord', record=rid, values={'caja': '2', 'comentarios_laboratorio': 'ok'}); self.assertEqual(self.data(rid)['caja'], '2')
        with self.assertRaisesRegex(ValueError, 'envase'):
            self.call('forms.updateRecord', record=rid, values={'caja': '3'})
        self.assertEqual(json.loads(self.sql('SELECT raw_data FROM records WHERE id=?', rid)[0][0])['caja'], '1')

    def test_whole_bag_keeps_identity_and_qr(self):
        a = self.add(caja='1', bolsa_grande='B1', bolsita='x', q_cer='2'); b = self.add(caja='1', bolsa_grande='B1'); c = self.add(caja='1')
        bag = self.container(('box', '1'), ('large_bag', 'B1')); code = self.code('container', bag)
        event = self.lab('move', mode='bag', container=bag, destination={'caja': '2'})['event']
        view = self.locate(code); self.assertEqual([p['title'] for p in view['path']], ['Caja 2', 'Bolsa grande B1']); self.assertEqual(view['recordCount'], 2)
        self.assertEqual((self.data(a)['caja'], self.data(b)['caja'], self.data(c)['caja']), ('2', '2', '1'))
        # Un ingreso nuevo en el lugar viejo crea otra bolsa; no cae en la que se movió.
        d = self.add(caja='1', bolsa_grande='B1'); self.assertNotEqual(self.sql('SELECT container_id FROM records WHERE id=?', d)[0][0], bag)
        with self.assertRaisesRegex(ValueError, 'ocupa'):
            self.lab('revert', event=event, reason='x')
        self.assertEqual(self.data(a)['caja'], '2')
        e = self.add(caja='2', bolsa_grande='B1', bolsita='x'); self.assertEqual(self.sql('SELECT container_id FROM records WHERE id=?', e), self.sql('SELECT container_id FROM records WHERE id=?', a))

    def test_bag_move_reverts_with_its_location(self):
        a = self.add(caja='1', bolsa_grande='B1'); bag = self.container(('box', '1'), ('large_bag', 'B1'))
        label = self.sql("SELECT id FROM inventory_labels WHERE kind='container' AND target=?", str(bag)) or self.call('labels.open') and self.sql("SELECT id FROM inventory_labels WHERE kind='container' AND target=?", str(bag))
        self.call('labels.location', label=label[0][0], location='Estante 3')
        before = self.data(a); event = self.lab('move', mode='bag', container=bag, destination={'caja': '2'})['event']
        self.assertEqual(self.sql('SELECT * FROM container_locations WHERE container_id=?', bag), [])
        self.lab('revert', event=event, reason='equivocado')
        self.assertEqual(self.data(a), before); self.assertEqual(self.sql('SELECT location FROM container_locations WHERE container_id=?', bag), [('Estante 3',)])
        self.assertEqual(self.container(('box', '1'), ('large_bag', 'B1')), bag)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM lab_events')[0][0], 1)
        with self.assertRaisesRegex(ValueError, 'ya se revirtió'):
            self.lab('revert', event=event, reason='otra vez')

    def test_whole_box_contents_and_retired_qr(self):
        a = self.add(caja='1', bolsa_grande='B1'); b = self.add(caja='1'); box = self.container(('box', '1')); code = self.code('container', box)
        event = self.lab('move', mode='contents', container=box, destination={'caja': '2'})['event']
        view = self.locate(code); self.assertEqual(view['retired']['title'], 'Caja 2'); self.assertEqual(view['recordCount'], 0)
        self.assertEqual((self.data(a)['caja'], self.data(a)['bolsa_grande'], self.data(b)['caja']), ('2', 'B1', '2'))
        self.lab('revert', event=event, reason='x'); self.assertIsNone(self.locate(code)['retired']); self.assertEqual(self.data(a)['caja'], '1')
        self.lab('move', mode='contents', container=box, destination={'caja': '2'})
        self.add(caja='1'); self.assertIsNone(self.locate(code)['retired'])

    def test_part_of_a_box_and_removed_bag(self):
        a = self.add(caja='1', bolsita='x'); b = self.add(caja='1', bolsita='y'); bag = self.container(('box', '1'), ('small_bag', 'x')); code = self.code('container', bag)
        self.lab('move', records=[a], destination={'caja': '1', 'bolsita': 'y'})
        self.assertEqual(self.locate(code)['retired']['title'], 'Caja 1 › Bolsita y'); self.assertEqual(self.data(b)['bolsita'], 'y')
        with self.assertRaisesRegex(ValueError, 'ya están'):
            self.lab('move', records=[a], destination={'caja': '1', 'bolsita': 'y'})

    def test_invalid_moves_change_nothing(self):
        a = self.add(caja='1', bolsa_grande='B', bolsita='x'); self.add(caja='2', bolsa_grande='B')
        box = self.container(('box', '1')); bag = self.container(('box', '1'), ('large_bag', 'B'))
        before = self.sql('SELECT * FROM containers') + self.sql('SELECT * FROM records')
        for values, message in (({'mode': 'bag', 'container': box, 'destination': {'caja': '2'}}, 'no va dentro'), ({'mode': 'bag', 'container': bag, 'destination': {'caja': '2'}}, 'ya existe'),
                                ({'mode': 'bag', 'container': bag, 'destination': {'caja': '9', 'bolsa_grande': 'Z'}}, 'no cabe'), ({'mode': 'contents', 'container': box, 'destination': {'caja': '1', 'bolsita': 'q'}}, 'dentro del mismo'),
                                ({'mode': 'contents', 'container': box, 'destination': {'caja': '2'}}, 'ya existe'), ({'mode': 'bag', 'container': bag, 'destination': {'caja': '1'}}, 'ya está'),
                                ({'records': [a], 'destination': {}}, 'destino'), ({'records': [], 'destination': {'caja': '4'}}, 'Selecciona'), ({'records': ['no'], 'destination': {'caja': '4'}}, 'no está')):
            with self.assertRaisesRegex(ValueError, message):
                self.lab('move', **values)
        self.assertEqual(self.sql('SELECT * FROM containers') + self.sql('SELECT * FROM records'), before); self.assertEqual(self.sql('SELECT * FROM lab_events'), [])

    def test_responsible_is_written_once(self):
        other = self.root / 'B.ahinv'; worker.dispatch({'op': 'create', 'database': str(other), 'metadata': {'project': 'P', 'site': 'S'}}); self.db = other
        a = self.add(caja='1')
        with self.assertRaisesRegex(ValueError, 'arqueólogo a cargo'):
            self.lab('move', records=[a], destination={'caja': '2'})
        self.assertEqual(self.data(a)['caja'], '1')
        self.lab('move', records=[a], destination={'caja': '2'}, responsible='Ana QA'); result = self.lab('move', records=[a], destination={'caja': '3'})
        self.assertEqual({e['responsible'] for e in result['history']['rows']}, {'Ana QA'})
        self.assertEqual(self.call('labels.open')['workspace']['labelSettings']['investigator'], 'Ana QA')

    def test_natural_discard_needs_no_count_and_keeps_everything(self):
        a = self.add(caja='1', pozo='7'); b = self.add(caja='1', q_lit='3'); raw = self.sql('SELECT raw_data FROM records WHERE id=?', a)
        with self.assertRaisesRegex(ValueError, 'Motivo'):
            self.lab('discard', records=[a], natural=True)
        event = self.lab('discard', records=[a], natural=True, reason='Piedra natural')['event']
        self.assertEqual(self.status(a), 'natural'); self.assertEqual(self.sql('SELECT raw_data FROM records WHERE id=?', a), raw); self.assertEqual(self.data(a)['pozo'], '7'); self.assertIsNone(self.data(a)['caja'])
        self.assertEqual(self.call('explore.browse', container=self.container(('box', '1')))['explorer']['recordCount'], 1)
        output = self.root / 'x.xlsx'; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(output)})
        from openpyxl import load_workbook
        book = load_workbook(output); self.assertEqual(book['MNCR Anexo 3 - Fragmentarias'].max_row, 2); self.assertEqual(book['Inventario'].max_row, 3)
        self.assertEqual([r[0].value for r in book['Laboratorio - Fuera'].iter_rows(min_row=2)], [a]); self.assertTrue(all(len(n) <= 31 for n in book.sheetnames)); book.close()
        with self.assertRaisesRegex(ValueError, 'ya salió'):
            self.call('forms.updateRecord', record=a, values={'caja': '1'})
        with self.assertRaisesRegex(ValueError, 'No se puede mover'):
            self.lab('move', records=[a], destination={'caja': '2'})
        self.lab('revert', event=event, reason='Sí era lítica'); self.assertEqual((self.status(a), self.data(a)['caja']), ('', '1'))
        self.assertEqual(self.data(b)['q_lit'], 3)

    def test_archaeological_discard_requires_resolution(self):
        a = self.add(caja='1', q_cer='40'); event = self.lab('discard', records=[a], reason='Reducción de muestra')['event']
        self.assertEqual((self.status(a), self.data(a)['caja']), ('proposed', '1'))
        with self.assertRaisesRegex(ValueError, 'Primero anota'):
            self.lab('resolve', event=event, step='executed', reference='R')
        with self.assertRaisesRegex(ValueError, 'resolución'):
            self.lab('resolve', event=event, step='authorized')
        self.lab('resolve', event=event, step='authorized', reference='OF-1'); done = self.lab('resolve', event=event, step='executed', reference='Acta 1')
        self.assertEqual((self.status(a), self.data(a)['caja'], self.data(a)['q_cer']), ('discarded', None, 40))
        for target in (event, done['event']):
            with self.assertRaises(ValueError):
                self.lab('revert', event=target, reason='x')
        with self.assertRaisesRegex(ValueError, 'ya se resolvió'):
            self.lab('resolve', event=event, step='rejected', reason='x')
        b = self.add(caja='1'); event = self.lab('discard', records=[b], reason='x')['event']
        self.assertEqual(len(self.lab('open', openDiscards=True)['history']['rows']), 1)
        self.lab('resolve', event=event, step='rejected', reason='No procede'); self.assertEqual(self.status(b), '')

    def test_partial_discards_compare_only_known_counts(self):
        a = self.add(caja='1', q_cer='40', q_lit='5'); b = self.add(caja='1')
        event = self.lab('discard', records=[a], natural=True, part=True, counts={'q_lit': 2}, weight=12.5, reason='Natural')['event']
        self.assertEqual((self.status(a), self.data(a)['q_lit'], self.data(a)['caja']), ('', 5, '1'))
        with self.assertRaisesRegex(ValueError, 'supera'):
            self.lab('discard', records=[a], natural=True, part=True, counts={'q_lit': 4}, reason='x')
        with self.assertRaisesRegex(ValueError, 'supera'):
            self.lab('discard', records=[a], natural=True, part=True, quantity=44, reason='x')
        self.lab('discard', records=[b], natural=True, part=True, reason='Raíces')
        balance = self.lab('open')['balance']; row = balance['collections'][0]
        self.assertEqual((row['counted'], row['uncounted']), (43, 1)); self.assertEqual((balance['partial'][0]['counted'], balance['partial'][0]['uncounted']), (2, 1))
        self.assertIn('Lítica: 2 (12.5 g)', [e['parts'] for e in self.lab('open')['history']['rows']])
        self.lab('recount', records=[a], counts={'q_cer': 40, 'q_lit': 3}); self.assertEqual(self.lab('open')['balance']['collections'][0]['counted'], 43)
        with self.assertRaisesRegex(ValueError, 'más reciente'):
            self.lab('revert', event=event, reason='x')

    def test_rejected_partial_discard_returns_to_balance(self):
        a = self.add(caja='1', q_cer='10'); event = self.lab('discard', records=[a], part=True, counts={'q_cer': 4}, reason='x')['event']
        self.assertEqual(self.lab('open')['balance']['collections'][0]['counted'], 6)
        self.lab('resolve', event=event, step='rejected', reason='no'); self.assertEqual(self.lab('open')['balance']['collections'][0]['counted'], 10)

    def test_split_counted_uncounted_and_revert(self):
        a = self.add(caja='1', pozo='3', q_cer='40', q_lit='5', cantidad_original='45')
        for values, message in (({}, 'ya está contado'), ({'counts': {'q_cer': 41}}, 'supera'), ({'counts': {'q_cer': 40, 'q_lit': 5}}, 'Mover'), ({'counts': {'q_vidrio': 1}}, 'supera')):
            with self.assertRaisesRegex(ValueError, message):
                self.lab('split', records=[a], destination={'caja': '2'}, reason='x', **values)
        event = self.lab('split', records=[a], destination={'caja': '2'}, counts={'q_lit': 1}, collection='artefactos', number='AR-1', reason='Pieza identificada')['event']
        child = self.sql("SELECT record_id FROM lab_records WHERE parent=?", a)[0][0]; row = self.data(child)
        self.assertEqual((row['collection_type'], row['numero_especimen'], row['caja'], row['pozo'], row['cantidad_original']), ('artefactos', 'AR-1', '2', '3', 1))
        self.assertEqual((self.data(a)['q_lit'], self.data(a)['q_cer'], self.data(a)['cantidad_original'], self.data(a)['cantidad_estado']), (4, 40, 44, 'Coincide'))
        with self.assertRaisesRegex(ValueError, 'cantidad'):
            self.call('forms.updateRecord', record=a, values={'q_lit': 9})
        self.call('forms.updateRecord', record=a, values={'q_lit': 5, 'q_vidrio': '', 'comentarios_laboratorio': 'n'}); self.assertEqual(self.data(a)['q_lit'], 4)
        with self.assertRaisesRegex(ValueError, 'cambió después'):
            self.lab('revert', event=event, reason='x')
        b = self.add(caja='1'); event = self.lab('split', records=[b], destination={'caja': '5'}, reason='Sin contar')['event']
        child = self.sql("SELECT record_id FROM lab_records WHERE parent=?", b)[0][0]; self.assertIsNone(self.data(child)['cantidad_original'])
        self.lab('revert', event=event, reason='x'); self.assertEqual(self.status(child), 'reintegrated'); self.assertEqual(self.sql('SELECT COUNT(*) FROM records')[0][0], 4)

    def test_split_weight_is_explicit(self):
        a = self.add(caja='1', collection_type='carbon', peso_g='10')
        with self.assertRaisesRegex(ValueError, 'peso'):
            self.lab('split', records=[a], destination={'caja': '2'}, reason='C14')
        self.lab('split', records=[a], destination={'caja': '2'}, weight=2.5, reason='C14')
        self.assertEqual(self.data(a)['peso_g'], 7.5)

    def test_counted_split_reverts_counts(self):
        a = self.add(caja='1', q_cer='40', q_lit='5', cantidad_original='45'); before = self.data(a)
        event = self.lab('split', records=[a], destination={'caja': '2'}, counts={'q_cer': 10}, reason='x')['event']; self.assertEqual(self.data(a)['q_cer'], 30)
        child = self.sql('SELECT record_id FROM lab_records WHERE parent=?', a)[0][0]
        self.lab('revert', event=event, reason='x'); self.assertEqual(self.data(a), before); self.assertEqual((self.status(child), self.data(child)['q_cer']), ('reintegrated', None))
        self.assertEqual(self.lab('open')['balance']['collections'][0]['counted'], 45)

    def test_partial_exit_does_not_deliver_an_old_weight(self):
        from openpyxl import load_workbook
        a = self.add(caja='1', collection_type='carbon', peso_g='10')
        def weight(name):
            output = self.root / name; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(output)})
            book = load_workbook(output); sheet = book['MNCR Anexo 8 - Carbón Vegetal']
            value = sheet.cell(2, [c.value for c in sheet[1]].index('Peso (gr.)') + 1).value; listed = 'Laboratorio - Peso por revisar' in book.sheetnames
            self.assertTrue(all(len(n) <= 31 for n in book.sheetnames)); book.close(); return value, listed
        self.assertEqual(float(weight('a.xlsx')[0]), 10)
        self.lab('situation', records=[a], situation='analysis', part=True, weight=2); self.assertEqual(weight('b.xlsx'), (None, True)); self.assertEqual(float(self.data(a)['peso_g']), 10)
        self.lab('recount', records=[a], weight=8); self.assertEqual(weight('c.xlsx'), (8, False))

    def test_absent_material_is_not_prepared_for_delivery(self):
        from openpyxl import load_workbook
        ids = [self.add(caja=str(i), q_cer='1') for i in range(5)]
        def exported(name):
            output = self.root / name; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(output)}); book = load_workbook(output)
            sheet = book['MNCR Anexo 3 - Fragmentarias']; boxes = {r[0].value for r in sheet.iter_rows(min_row=2)}
            outside = {r[0].value for r in book['Laboratorio - Fuera'].iter_rows(min_row=2)} if 'Laboratorio - Fuera' in book.sheetnames else set()
            rows = book['Inventario'].max_row - 1; book.close(); return boxes, outside, rows
        for rid, kind in zip(ids, ('analysis', 'loan', 'missing', 'delivered')):
            self.lab('situation', records=[rid], situation=kind, reason='x')
        self.assertEqual(exported('a.xlsx'), ({'3', '4'}, set(ids[:3]), 5))
        self.lab('situation', records=ids[:2], situation='returned'); self.lab('situation', records=[ids[2]], situation='found')
        self.assertEqual(exported('b.xlsx'), ({'0', '1', '2', '3', '4'}, set(), 5))

    def test_situations_and_delivery_snapshot(self):
        a = self.add(caja='1', q_cer='3'); b = self.add(caja='1', collection_type='carbon')
        self.lab('situation', records=[b], situation='analysis', note='C14'); self.assertEqual(self.status(b), 'analysis')
        with self.assertRaisesRegex(ValueError, 'Entreg|entreg'):
            self.lab('situation', records=[a, b], situation='delivered')
        self.assertEqual(self.status(a), '')
        self.lab('situation', records=[b], situation='returned'); self.lab('situation', records=[a, b], situation='delivered', reference='Oficio 1')
        with self.assertRaisesRegex(ValueError, 'mover'):
            self.lab('move', records=[a], destination={'caja': '2'})
        self.lab('situation', records=[a], situation='returned', note='Observación del museo'); self.lab('move', records=[a], destination={'caja': '2'})
        delivered = json.loads(self.sql("SELECT detail FROM lab_events WHERE kind='delivered'")[0][0])['delivery']; self.assertEqual([d['container'] for d in delivered], ['Caja 1', 'Caja 1'])
        self.lab('situation', records=[a], situation='missing', reason='No está'); self.lab('situation', records=[a], situation='found'); self.lab('situation', records=[a], situation='structure', reason='Muro 2'); self.assertEqual(self.status(a), '')
        with self.assertRaisesRegex(ValueError, 'Motivo'):
            self.lab('situation', records=[a], situation='note')

    def test_reclassify_and_imported_records(self):
        a = self.add(caja='1'); self.lab('reclassify', records=[a], collection='artefactos', number='A1', reason='Es una pieza'); self.assertEqual(self.sql('SELECT collection FROM records WHERE id=?', a), [('artefactos',)])
        source = self.root / 'f.json'; source.write_text(json.dumps([{'registro': 'I1', 'cantidad_original': 4, 'cantidad_analisis': 4, 'usar_analisis': 'Sí', 'caja': '1', 'q_cer': 4, 'operacion': '2'}]), encoding='utf-8')
        review = worker.dispatch({'op': 'preview', 'database': str(self.db), 'source': str(source)}); worker.dispatch({'op': 'import', 'database': str(self.db), 'source': str(source), 'sourceDigest': review['sourceDigest']})
        raw = self.sql("SELECT raw_data,source_id FROM records WHERE id='I1'"); before = self.data('I1')
        for op, values in (('split', {'destination': {'caja': '2'}, 'reason': 'x'}), ('recount', {'quantity': 2}), ('reclassify', {'collection': 'artefactos', 'reason': 'x'})):
            with self.assertRaisesRegex(ValueError, 'importada'):
                self.lab(op, records=['I1'], **values)
        self.lab('move', records=['I1'], destination={'caja': '3'}); self.assertEqual(self.data('I1'), {**before, 'caja': '3', 'bolsa_grande': None, 'bolsita': None}); self.assertEqual(self.sql("SELECT raw_data,source_id FROM records WHERE id='I1'"), raw)
        self.assertEqual(worker.dispatch({'op': 'open', 'database': str(self.db)})['stats']['quantity'], 4)

    def test_links(self):
        a = self.add(caja='1', collection_type='carbon', numero_especimen='C1', pozo='7'); b = self.add(caja='1', collection_type='artefactos', numero_especimen='A1', pozo='7'); c = self.add(caja='2', pozo='8')
        found = self.lab('candidates', record=a)['candidates']; self.assertEqual([(x['id'], x['near']) for x in found], [(b, True), (c, False)])
        link = self.lab('link', record=a, other=b, kind='inside', certainty='field', note='Interior de la vasija')['event']
        self.assertEqual([x['kind'] for x in self.lab('open', record=a)['links']], ['Dentro de']); self.assertEqual([x['kind'] for x in self.lab('open', record=b)['links']], ['Contiene'])
        for values, message in (({'record': b, 'other': a, 'kind': 'inside', 'certainty': 'lab'}, 'ya está'), ({'record': a, 'other': a, 'kind': 'beside', 'certainty': 'lab'}, 'distintos'), ({'record': a, 'other': 'z', 'kind': 'beside', 'certainty': 'lab'}, 'no está'), ({'record': a, 'other': c, 'kind': 'zzz', 'certainty': 'lab'}, 'tipo')):
            with self.assertRaisesRegex(ValueError, message):
                self.lab('link', **values)
        self.lab('move', records=[a], destination={'caja': '6'}); self.assertEqual(self.locate(self.code('record', a))['record']['lab']['links'][0]['record'], b)
        self.lab('unlink', link=link, reason='Error', record=a); self.assertEqual(self.lab('open', record=b)['links'], []); self.assertEqual(self.sql('SELECT COUNT(*) FROM lab_links')[0][0], 1)
        self.lab('link', record=a, other=b, kind='inside', certainty='doubt')

    def test_revert_waits_for_later_changes(self):
        a = self.add(caja='1'); first = self.lab('move', records=[a], destination={'caja': '2'})['event']; second = self.lab('move', records=[a], destination={'caja': '3'})['event']
        with self.assertRaisesRegex(ValueError, 'cambió después'):
            self.lab('revert', event=first, reason='x')
        self.lab('revert', event=second, reason='x'); self.assertEqual(self.data(a)['caja'], '2')

    def test_schema_stays_readable_by_previous_version(self):
        self.add(caja='1'); self.call('labels.open')
        widths = {t: len(self.sql(f'PRAGMA table_info({t})')) for t in ('records', 'containers', 'container_locations', 'inventory_labels', 'form_responses', 'form_attachments', 'materials', 'audit')}
        self.assertEqual(widths, {'records': 8, 'containers': 5, 'container_locations': 3, 'inventory_labels': 3, 'form_responses': 7, 'form_attachments': 6, 'materials': 3, 'audit': 6})
        self.assertEqual(self.sql('PRAGMA user_version'), [(1,)]); self.assertEqual(self.sql('PRAGMA foreign_key_check'), [])


if __name__ == '__main__':
    unittest.main()
