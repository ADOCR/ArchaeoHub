"""Tipos de unidad del Anexo 2: contexto, exportación MNCR, fichas, etiquetas y explorador (datos sintéticos)."""
from pathlib import Path
import json
import re
import sqlite3
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'modules/inventory'))
import inventory_worker as worker
import inventory_forms as forms
import inventory_labels as labels
import inventory_explorer as explorer

KEYS = [u[0] for u in worker.UNIT_FIELDS]
# Casillas de «Información contextual» tal como aparecen en los Anexos 3-8; no deben cambiar.
CONTEXTUAL = ['Coord.', 'Sc.', 'Pc.', 'C.', 'Op.', 'Subop.', 'Sd.', 'Pt.', 'Pz.', 'Cd.', 'Tr.', 'Est.', 'M.', 'B.', 'Bas.',
              'Con.', 'Fg.', 'Hn.', 'Cem.', 'RF.', 'RC.', 'Dentro Art. #', 'Otro', 'Nv.', 'Prof.(cm)', 'Observaciones']


class UnitContracts(unittest.TestCase):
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
        worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '1', 'q_cer': '2', **record}})
        return ({r[0] for r in self.sql('SELECT id FROM records')} - before).pop()

    def context(self, rid):
        return self.sql('SELECT context_id FROM records WHERE id=?', rid)[0][0]

    def data(self, rid):
        return json.loads(self.sql('SELECT data FROM records WHERE id=?', rid)[0][0])

    def test_existing_contexts_do_not_change(self):
        blank = {k: '' for k in KEYS}
        rid = self.add(pozo='3', caja='1'); before = self.context(rid)
        signature = self.sql('SELECT signature FROM contexts WHERE id=?', before)[0][0]
        self.assertEqual(sorted(json.loads(signature)), sorted(worker.CONTEXT_FIELDS))
        self.call('forms.updateRecord', record=rid, values={**blank, 'comentarios_laboratorio': 'revisado'})
        self.assertEqual(self.context(rid), before)
        self.call('lab.move', records=[rid], destination={'caja': '2'})
        self.assertEqual(self.context(rid), before)
        self.assertFalse(set(KEYS) & set(self.data(rid)))

    def test_square_separates_contexts_and_can_be_cleared(self):
        a = self.add(cuadro='N40E20'); b = self.add(cuadro='N40E22'); c = self.add(cuadro=' N40E20 ', caja='9')
        self.assertNotEqual(self.context(a), self.context(b)); self.assertEqual(self.context(a), self.context(c))
        self.call('lab.move', records=[a], destination={'caja': '2'})
        self.assertEqual(self.context(a), self.context(c))
        self.call('forms.updateRecord', record=b, values={'cuadro': ''})
        self.assertNotIn('cuadro', self.data(b))

    def test_each_unit_fills_its_own_official_column(self):
        self.add(**{k: 'v-' + k for k in KEYS})
        out = self.root / 'unidades.xlsx'; worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(out)})
        from openpyxl import load_workbook
        book = load_workbook(out)
        try:
            for form in worker.MNCR_FORMS.values():
                head = [c.value for c in book[form['sheet']][1]]
                start = head.index('Coord.')
                self.assertEqual(head[start:start + len(CONTEXTUAL)], CONTEXTUAL)
            sheet = book['MNCR Anexo 3 - Fragmentarias']
            row = dict(zip([c.value for c in sheet[1]], [c.value for c in sheet[2]]))
            for key, short, _, _ in worker.UNIT_FIELDS:
                self.assertEqual(row[short], 'v-' + key, short)
            self.assertIsNone(row['Coord.']); self.assertIsNone(row['Dentro Art. #']); self.assertIsNone(row['Otro'])
        finally:
            book.close()

    def test_labels_explorer_and_pending_show_the_square(self):
        row = {'operacion': '1', 'cuadro': 'Cd. N40E20', 'rasgo_cultural': '3', 'nivel_std': '2'}
        self.assertEqual(labels.context_line(row), 'Op. 1 / Cd. N40E20 / RC. 3 / Nv. 2')
        self.assertIn('Cuadro N40E20', explorer.provenance({'cuadro': 'N40E20'}))
        self.add(cuadro='N40E20'); self.add(cuadro='N40E22')
        found = self.call('explore.search', query='cuadro N40E20')['explorer']
        self.assertEqual(found['records']['total'], 1)
        record = self.call('explore.record', record=found['records']['rows'][0]['id'])['explorer']['record']
        self.assertNotIn('unidad o contexto', json.dumps(record, ensure_ascii=False))

    def test_included_templates_offer_square_and_submit_it(self):
        paths = sorted((ROOT / 'resources/form-templates').glob('*-intake.json'))
        self.assertEqual(len(paths), 6)
        for path in paths:
            with self.subTest(path.name):
                schema = forms.validate_schema(json.loads(path.read_text(encoding='utf-8')))
                fields = {f['id']: f for f in schema['fields']}
                self.assertIn('Cuadro', fields['unit_kind']['options'])
                self.assertEqual(fields['square']['mapping'], 'cuadro')
                self.assertEqual(fields['square']['visibleWhen'], {'field': 'unit_kind', 'equals': 'Cuadro'})
                self.assertFalse(fields['cultural_feature']['required'])
        form = self.call('forms.save', schema=json.loads((ROOT / 'resources/form-templates/carbon-intake.json').read_text(encoding='utf-8')))['savedForm']
        self.call('forms.submit', form=form['id'], revision=form['revision'], values={
            'collection_fixed': 'carbon', 'received_by': 'A', 'operation': '1', 'unit_kind': 'Cuadro', 'square': 'N40E20', 'cultural_feature': '3',
            'provenance_status': 'Contrastada con el registro de campo', 'box': 'C-05', 'field_number': '10', 'lab_number': 'LAB-10',
            'sample_description': 'Carbón sintético', 'weight_g': 1.1, 'radiometry_status': 'No',
            'condition_status': 'Sin evaluación especializada', 'entry_checked': True})
        data = self.data(self.sql('SELECT id FROM records')[0][0])
        self.assertEqual((data['cuadro'], data['rasgo_cultural']), ('N40E20', '3'))

    def test_screens_and_mappings_stay_in_step(self):
        self.assertTrue(set(KEYS) <= set(forms.MAPPINGS))
        page = (ROOT / 'ui/pages/InventoryPage.qml').read_text(encoding='utf-8')
        self.assertEqual(json.loads(re.search(r'unitKeys: (\[.*?\])', page)[1]), KEYS)
        names = re.findall(r'qsTr\("([^"]*)"\)', re.search(r'id: unitFields; model: \[(.*?)\]\n', page)[1])
        self.assertEqual(names, [u[2] for u in worker.UNIT_FIELDS])
        editor = (ROOT / 'ui/pages/InventoryForms.qml').read_text(encoding='utf-8')
        ids = json.loads(re.search(r'mappingIds: (\[.*?\])\n', editor.replace('\r', ''))[1])
        shown = re.findall(r'qsTr\("([^"]*)"\)', re.search(r'mappingNames: (\[.*?\])\n', editor.replace('\r', ''))[1])
        self.assertEqual(len(ids), len(shown)); self.assertEqual(ids, list(('',) + forms.MAPPINGS))


if __name__ == '__main__':
    unittest.main()
