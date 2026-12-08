"""Folio y línea de la Bitácora de Rescate Arqueológico (datos sintéticos)."""
from pathlib import Path
import json
import sqlite3
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'modules/inventory'))
import inventory_worker as worker
import inventory_explorer as explorer


class LogbookContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name); self.db = self.root / 'QA.ahinv'
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})
        self.call('lab.responsible', responsible='Persona QA')

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values})

    def sql(self, statement, *args):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(statement, args).fetchall()
        finally:
            con.close()

    def add(self, **record):
        before = {r[0] for r in self.sql('SELECT id FROM records')}
        worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '1', 'q_cer': '4', 'caja': '1', **record}})
        return ({r[0] for r in self.sql('SELECT id FROM records')} - before).pop()

    def data(self, rid):
        return json.loads(self.sql('SELECT data FROM records WHERE id=?', rid)[0][0])

    def search(self, query):
        return {r['id'] for r in self.call('explore.search', query=query)['explorer']['records']['rows']}

    def test_values_are_checked_and_normalized(self):
        rid = self.add(bra_folio=' 003 ', bra_linea='12 - 14,  20')
        self.assertEqual((self.data(rid)['bra_folio'], self.data(rid)['bra_linea']), ('3', '12-14, 20'))
        self.assertNotIn('bra_folio', self.data(self.add(bra_folio='', bra_linea='')))
        for bad in ({'bra_linea': '4'}, {'bra_folio': 'A'}, {'bra_folio': '0'}, {'bra_folio': '1', 'bra_linea': '9-3'}, {'bra_folio': '1', 'bra_linea': 'doce'}):
            with self.assertRaises(ValueError, msg=str(bad)):
                self.add(**bad)

    def test_it_is_not_part_of_the_context(self):
        a = self.add(bra_folio='3', bra_linea='1'); b = self.add(bra_folio='3', bra_linea='2'); c = self.add()
        self.assertEqual(len({self.sql('SELECT context_id FROM records WHERE id=?', r)[0][0] for r in (a, b, c)}), 1)

    def test_search_by_entry_is_exact(self):
        one = self.add(bra_folio='3', bra_linea='1'); twelve = self.add(bra_folio='3', bra_linea='12')
        span = self.add(bra_folio='3', bra_linea='10-12'); other = self.add(bra_folio='31', bra_linea='1'); self.add()
        self.assertEqual(self.search('BRA 3/1'), {one})
        self.assertEqual(self.search('bra 3/12'), {twelve, span})
        self.assertEqual(self.search('BRA 3'), {one, twelve, span})
        self.assertEqual(self.search('BRA folio 31, línea 1'), {other})
        self.assertEqual(self.search('BRA 3/99'), set())

    def test_imported_numbers_and_similar_words(self):
        rid = self.add(); data = {**self.data(rid), 'bra_folio': 3.0, 'bra_linea': 12.0, 'comentarios_laboratorio': 'obra 3'}
        con = sqlite3.connect(self.db)
        try:
            with con:
                con.execute('UPDATE records SET data=? WHERE id=?', (json.dumps(data), rid))
        finally:
            con.close()
        self.assertEqual(self.search('BRA 3/12'), {rid})
        self.assertEqual(explorer.provenance(data).split(' · ')[-1], 'BRA folio 3, línea 12')
        # «obra 3» no es una cita: usa la búsqueda normal por palabras.
        self.assertEqual(self.search('obra 3'), {rid})

    def test_survives_laboratory_and_is_exported_apart(self):
        rid = self.add(bra_folio='3', bra_linea='12', cuadro='N40E20')
        self.call('lab.move', records=[rid], destination={'caja': '2'})
        self.call('lab.split', records=[rid], counts={'q_cer': 1}, destination={'caja': '3'}, reason='Prueba sintética')
        found = self.search('BRA 3/12'); self.assertEqual(len(found), 2); self.assertIn(rid, found)
        self.assertIn('BRA folio 3, línea 12', explorer.provenance(self.data(rid)))
        out = self.root / 'bra.xlsx'; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(out)})
        from openpyxl import load_workbook
        book = load_workbook(out)
        try:
            sheet = book['Bitácora BRA']
            rows = [dict(zip([c.value for c in sheet[1]], [c.value for c in r])) for r in sheet.iter_rows(min_row=2)]
            self.assertEqual({(r['Folio'], r['Línea(s)'], r['Procedencia'], r['Tipo de material']) for r in rows}, {('3', '12', 'Op. 1 · Cuadro N40E20', 'Cerámica')})
            self.assertEqual(sorted(r['Caja'] for r in rows), ['2', '3'])
            for form in worker.MNCR_FORMS.values():
                self.assertEqual([c.value for c in book[form['sheet']][1]], [c for c, _ in form['columns']])
                self.assertNotIn('Folio', [c.value for c in book[form['sheet']][1]])
        finally:
            book.close()

    def test_sheet_follows_the_order_of_each_logbook_line(self):
        self.add(bra_folio='1', bra_linea='1', collection_type='artefactos', numero_especimen='7', clasificacion_especimen='Hacha', descripcion_especimen='Completa',
                 pozo='40', nivel_std='5', fecha='2018-07-28', q_cer='')
        self.add(bra_folio='1', bra_linea='3', q_cer='4', q_lit='2', q_vidrio='0')
        out = self.root / 'orden.xlsx'; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(out)})
        from openpyxl import load_workbook
        book = load_workbook(out)
        try:
            rows = [[c.value for c in r] for r in book['Bitácora BRA'].iter_rows()]
        finally:
            book.close()
        self.assertEqual(rows[0][:7], ['Folio', 'Línea(s)', 'Número de bien o muestra', 'Tipo de material', 'Descripción breve', 'Procedencia', 'Fecha de recolección'])
        self.assertEqual(rows[1][:7], ['1', '1', '7', 'Artefactos', 'Hacha · Completa', 'Op. 1 · Pozo 40 · Nivel 5', '28-07-2018'])
        self.assertEqual(rows[2][3], 'Cerámica, Lítica')

    def test_correction_can_remove_it_and_no_sheet_without_entries(self):
        rid = self.add(bra_folio='3', bra_linea='12')
        self.call('forms.updateRecord', record=rid, values={'bra_folio': '', 'bra_linea': ''})
        self.assertNotIn('bra_folio', self.data(rid))
        out = self.root / 'sin.xlsx'; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(out)})
        from openpyxl import load_workbook
        book = load_workbook(out, read_only=True)
        try:
            self.assertNotIn('Bitácora BRA', book.sheetnames)
        finally:
            book.close()

    def test_included_templates_ask_for_it(self):
        for path in (ROOT / 'resources/form-templates').glob('*-intake.json'):
            fields = {f['id']: f for f in json.loads(path.read_text(encoding='utf-8'))['fields']}
            self.assertEqual((fields['bra_folio']['mapping'], fields['bra_line']['mapping']), ('bra_folio', 'bra_linea'), path.name)
            self.assertFalse(fields['bra_folio']['required'])


if __name__ == '__main__':
    unittest.main()
