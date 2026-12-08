"""Casillas de marca de los formularios del MNCR (datos sintéticos)."""
from pathlib import Path
import json
import sqlite3
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'modules/inventory'))
import inventory_worker as worker
import inventory_marks as marks


class MarkContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name); self.db = self.root / 'QA.ahinv'
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values})

    def sql(self, statement, *args):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(statement, args).fetchall()
        finally:
            con.close()

    def add(self, collection='fragmentaria', **record):
        before = {r[0] for r in self.sql('SELECT id FROM records')}
        worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '1', 'caja': '1', 'collection_type': collection, **record}})
        return ({r[0] for r in self.sql('SELECT id FROM records')} - before).pop()

    def sheet(self, name):
        out = self.root / f'{len(list(self.root.glob("*.xlsx")))}.xlsx'
        worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(out)})
        from openpyxl import load_workbook
        book = load_workbook(out)
        try:
            if name not in book.sheetnames:
                return None
            rows = [[c.value for c in r] for r in book[name].iter_rows()]
        finally:
            book.close()
        return rows

    def official(self, collection):
        rows = self.sheet(worker.MNCR_FORMS[collection]['sheet'])
        head = rows[0]
        self.assertEqual(head, [c for c, _ in worker.MNCR_FORMS[collection]['columns']])  # ni una columna más
        return head, rows[1]

    def cells(self, collection, *names):
        head, row = self.official(collection)
        return [row[len(head) - 1 - head[::-1].index(name)] for name in names]

    def test_fragmentary_marks_presence_not_counts(self):
        self.add(q_cer='12', q_lit='0', q_vidrio='', presente_metal=True, presente_otros='Suelo', q_arc='3')
        self.assertEqual(self.cells('fragmentaria', 'Cer.', 'Lít.', 'Vd.', 'Mt.', 'Ad.', 'Lz.', 'Otros'), ['X', None, None, 'X', None, None, 'Suelo'])

    def test_artifact_nature_does_not_touch_the_context_cell(self):
        self.add('artefactos', numero_especimen='7', naturaleza_lit=True, naturaleza_otro='Resina', fecha='2026-03-09', cantidad_original=1)
        head, row = self.official('artefactos')
        first = head.index('Otro')
        self.assertEqual((row[first], self.cells('artefactos', 'Otro')[0]), (None, 'Resina'))
        self.assertEqual(self.cells('artefactos', 'Lit.', 'Cer.', 'Año', 'Excavación'), ['X', None, 2026, '09/03/2026'])

    def test_bones_and_fauna(self):
        self.add('humanos', parte_craneo=True, observaciones_partes='N.I.')
        self.add('fauna', parte_vertebras=True, parte_otras='Aleta', clase_pez=True, fauna_concha=False)
        self.assertEqual(self.cells('humanos', 'Cráneo', 'Dentales', 'Observaciones (partes anatómicas)'), ['X', None, 'N.I.'])
        self.assertEqual(self.cells('fauna', 'Vértebras', 'Pez', 'Ave', 'Concha', 'Otros (partes anatómicas)'), ['X', 'X', None, None, 'Aleta'])

    def test_every_mark_has_a_real_official_column(self):
        # Un nombre mal escrito dejaría la casilla en blanco sin avisar.
        every = {key: True for key in marks.CHECKS}
        every.update({key: 'texto ' + key for key in marks.TEXTS})
        every.update(q_cer='1', q_lit='1', q_vidrio='1')
        for collection in ('fragmentaria', 'artefactos', 'humanos', 'fauna'):
            self.add(collection, **every)
            head, row = self.official(collection)
            for column, key in marks.columns(collection).items():
                with self.subTest(collection=collection, column=column):
                    self.assertIn(column, head)
                    expected = 'X' if key in marks.CHECKS or key in marks.COUNTED else 'texto ' + key
                    self.assertEqual(self.cells(collection, column), [expected])

    def test_investigator_comes_from_the_inventory(self):
        self.add(q_cer='1'); self.assertEqual(self.cells('fragmentaria', 'Investigador'), [None])
        self.call('lab.responsible', responsible='Persona QA')
        self.assertEqual(self.cells('fragmentaria', 'Investigador'), ['Persona QA'])

    def test_what_is_missing_is_listed_and_never_blocks(self):
        art = self.add('artefactos', caja='')
        rows = {r[0]: r[2] for r in self.sheet('MNCR - Por revisar')[1:]}
        self.assertEqual(rows[art], 'Número de caja, Fecha de recolección, N° de artefacto, Marca de naturaleza')
        self.assertEqual(marks.missing({'collection_type': 'fragmentaria', 'caja': '1', 'fecha': '2026-01-01', 'q_cer': 2}), [])

    def test_a_split_part_is_marked_again(self):
        self.call('lab.responsible', responsible='Persona QA')
        rid = self.add(q_cer='4', presente_metal=True)
        before = {r[0] for r in self.sql('SELECT id FROM records')}
        self.call('lab.split', records=[rid], counts={'q_cer': 1}, destination={'caja': '2'}, reason='x')
        child = ({r[0] for r in self.sql('SELECT id FROM records')} - before).pop()
        read = lambda r: json.loads(self.sql('SELECT data FROM records WHERE id=?', r)[0][0])
        self.assertNotIn('presente_metal', read(child))
        self.assertTrue(read(rid)['presente_metal'])

    def test_included_forms_fill_the_marks_and_can_correct_them(self):
        schema = json.loads((ROOT / 'resources/form-templates/artefactos-intake.json').read_text(encoding='utf-8'))
        form = self.call('forms.save', schema=schema)['savedForm']
        answers = {'collection_fixed': 'artefactos'}
        for field in schema['fields']:
            if not field.get('required') or field['id'] in answers:
                continue
            answers[field['id']] = True if field['type'] == 'checkbox' else field['options'][0] if field.get('options') else '1'
        answers['naturaleza_cer'] = True; answers['naturaleza_oro'] = False
        sent = self.call('forms.submit', form=form['id'], revision=form['revision'], values=answers)['submission']
        data = json.loads(self.sql('SELECT data FROM records WHERE id=?', sent['record'])[0][0])
        self.assertTrue(data['naturaleza_cer']); self.assertNotIn('naturaleza_oro', data)

    def test_every_included_form_is_accepted_and_only_checkboxes_take_marks(self):
        for path in (ROOT / 'resources/form-templates').glob('*-intake.json'):
            schema = json.loads(path.read_text(encoding='utf-8'))
            self.call('forms.save', schema=schema)
        bad = {'title': 'x', 'slug': 'x-v1', 'schemaVersion': 1, 'fields': [{'id': 'a', 'type': 'text', 'label': 'a', 'required': False, 'mapping': 'naturaleza_cer'}]}
        with self.assertRaisesRegex(ValueError, 'Vinculación'):
            self.call('forms.save', schema=bad)


if __name__ == '__main__':
    unittest.main()
