"""Contratos sintéticos de formularios, envases, adjuntos y etiquetas estables."""
from pathlib import Path
import io
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modules/inventory'))
import inventory_worker as worker


class FormContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name); self.db = self.root / 'QA.ahinv'
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})

    def tearDown(self):
        self.temp.cleanup()

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values})

    def schema(self):
        return {'title': 'Ingreso sintético', 'slug': 'ingreso', 'createMaterial': True, 'fields': [
            {'id': 'op', 'label': 'Operación', 'type': 'text', 'mapping': 'operacion', 'required': True},
            {'id': 'box', 'label': 'Caja', 'type': 'text', 'mapping': 'caja'},
            {'id': 'bag', 'label': 'Bolsa', 'type': 'text', 'mapping': 'bolsa_grande'},
            {'id': 'piece', 'label': 'Bolsita', 'type': 'text', 'mapping': 'bolsita'},
            {'id': 'ceramics', 'label': 'Cerámica', 'type': 'number', 'mapping': 'q_cer'},
            {'id': 'photo', 'label': 'Adjunto', 'type': 'file'},
        ]}

    def save(self, schema=None):
        return self.call('forms.save', schema=schema or self.schema())['savedForm']

    def send(self, form, **values):
        return self.call('forms.submit', form=form['id'], revision=form['revision'], values={'op': '2', 'box': '01', 'bag': 'A', 'piece': '1', 'ceramics': '4', **values})

    def test_end_to_end_material_response_label_and_relocation(self):
        form = self.save(); result = self.send(form)
        self.assertEqual(result['stats']['quantity'], 4)
        labels = result['workspace']['labels']; self.assertEqual(len(labels), 4)
        box = next(r for r in labels if r['title'] == '01')
        self.call('labels.location', label=box['id'], location='Depósito A · Estante 2')
        material = next(r for r in labels if r['kind'] == 'record')
        selected = self.call('labels.resolve', payload=material['payload'])['selection']
        self.assertEqual(selected['location'], 'Depósito A · Estante 2')
        self.assertEqual(len(selected['containers']), 3)
        self.assertEqual(len(self.call('labels.resolve', payload=box['payload'])['selection']['records']), 1)
        moved = self.root / 'Otra carpeta'; moved.mkdir(); new = moved / self.db.name
        shutil.copy2(self.db, new); self.db = new
        self.assertEqual(self.call('labels.resolve', payload=material['payload'])['selection']['material']['q_cer'], 4)

    def test_validation_is_atomic_and_honors_required_number_email(self):
        form = self.save()
        for values in ({'op': ''}, {'ceramics': -1}, {'ceramics': 'nan'}, {'ceramics': 2.5}, {'unknown': 'x'}):
            with self.assertRaises(ValueError): self.send(form, **values)
        self.assertEqual(self.call('forms.responses', form=form['id'])['responses']['total'], 0)
        self.assertEqual(worker.snapshot({'database': str(self.db)})['stats']['records'], 0)
        schema = self.schema(); schema['fields'].append({'id': 'email', 'type': 'email', 'label': 'Correo'})
        form = self.save({**schema, 'slug': 'correo'})
        with self.assertRaises(ValueError): self.send(form, email='no-es-correo')

    def test_branch_ignores_hidden_values_and_requires_visible(self):
        schema = {'title': 'Conservación', 'slug': 'conservacion', 'fields': [
            {'id': 'damaged', 'label': 'Daño', 'type': 'checkbox'},
            {'id': 'notes', 'label': 'Descripción', 'type': 'textarea', 'required': True, 'visibleWhen': {'field': 'damaged', 'equals': True}}]}
        form = self.save(schema)
        self.call('forms.submit', form=form['id'], revision=1, values={'damaged': False, 'notes': 'oculto'})
        with self.assertRaises(ValueError): self.call('forms.submit', form=form['id'], revision=1, values={'damaged': True})
        rows = self.call('forms.responses', form=form['id'])['responses']['rows']
        self.assertNotIn('notes', rows[0]['values'])

    def test_revisions_preserve_historical_schema_and_reject_stale_saves(self):
        form = self.save(); self.send(form)
        schema = self.schema(); schema['fields'][0]['label'] = 'Operación revisada'
        edited = self.call('forms.save', id=form['id'], revision=1, schema=schema)['savedForm']
        self.assertEqual(edited['revision'], 2)
        with self.assertRaises(ValueError): self.send(form)
        with self.assertRaises(ValueError): self.call('forms.save', id=form['id'], revision=1, schema=schema)
        with sqlite3.connect(self.db) as con:
            old = json.loads(con.execute('SELECT schema_json FROM form_responses').fetchone()[0])
            self.assertEqual(old['fields'][0]['label'], 'Operación')
        con.close()

    def test_amend_keeps_identity_history_attachment_and_location(self):
        form = self.save(); one = self.root / 'uno.txt'; one.write_text('UNO')
        first = self.call('forms.submit', form=form['id'], revision=1, location='Depósito A', values={'op': '2', 'box': '10', 'ceramics': '4', 'photo': str(one)})
        row = self.call('forms.responses', form=form['id'])['responses']['rows'][0]
        self.assertEqual((row['edits'], row['location']), (0, 'Depósito A'))
        values = {k: v for k, v in row['values'].items() if v is not None}
        fixed = {**values, 'box': '01', 'ceramics': 7}
        result = self.call('forms.amend', response=row['id'], edits=0, values=fixed, location='Depósito B')
        self.assertEqual((result['stats']['records'], result['stats']['quantity'], result['containers']), (1, 7, {'box': 1}))
        again = self.call('forms.record', record=row['record'])['recordInfo']
        self.assertEqual((again['location'], again['response']['edits'], again['response']['record']), ('Depósito B', 1, first['submission']['record']))
        self.assertEqual(again['response']['values']['photo'], row['values']['photo'])
        for bad in ({'edits': 0}, {'edits': 1, 'values': {**fixed, 'op': ''}}, {'edits': 1, 'values': {**fixed, 'photo': {'id': 'ajeno'}}}):
            with self.assertRaises(ValueError): self.call('forms.amend', **{'response': row['id'], 'values': fixed, **bad})
        two = self.root / 'dos.txt'; two.write_text('DOS')
        self.call('forms.amend', response=row['id'], edits=1, values={**fixed, 'photo': str(two)})
        self.assertEqual([a['name'] for a in self.call('forms.responses', form=form['id'])['responses']['rows'][0]['attachments']], ['dos.txt'])
        con = sqlite3.connect(self.db)
        try:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM form_attachments').fetchone()[0], 2)
            before, after = con.execute("SELECT before_data,after_data FROM audit WHERE action='update' ORDER BY id LIMIT 1").fetchone()
            self.assertEqual((json.loads(before)['q_cer'], json.loads(after)['q_cer']), (4, 7))
            self.assertEqual(con.execute('SELECT quantity FROM materials WHERE field=?', ('q_cer',)).fetchall(), [(7.0,)])
        finally: con.close()
        with self.assertRaises(ValueError): self.call('forms.updateRecord', record=row['record'], values={'operacion': '3'})

    def test_quick_record_update_and_imported_rejected(self):
        added = worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '2', 'caja': '1', 'q_cer': '3', 'ubicacion_fisica': 'Estante 4'}})
        rid = added['rows'][0]['registro']; self.assertNotIn('ubicacion_fisica', added['rows'][0])
        self.assertEqual(self.call('forms.record', record=rid)['recordInfo']['location'], 'Estante 4')
        result = self.call('forms.updateRecord', record=rid, values={'operacion': '2', 'caja': '1', 'q_cer': '9'})
        self.assertEqual((result['rows'][0]['registro'], result['stats']['quantity']), (rid, 9))
        table = self.root / 'fuente.json'; table.write_text(json.dumps([{'registro': 'A1', 'cantidad_original': 1, 'cantidad_analisis': 1, 'usar_analisis': 'Sí'}]))
        preview = worker.dispatch({'op': 'preview', 'database': str(self.db), 'source': str(table)})
        worker.dispatch({'op': 'import', 'database': str(self.db), 'source': str(table), 'sourceDigest': preview['sourceDigest']})
        self.call('forms.open')
        self.assertTrue(self.call('forms.record', record='A1')['recordInfo']['imported'])
        with self.assertRaises(ValueError): self.call('forms.updateRecord', record='A1', values={'operacion': '9'})

    def test_mncr_label_sheets(self):
        import inventory_labels
        try: inventory_labels.font(11)
        except ValueError: self.skipTest('Sin Arial ni Liberation Sans en este equipo.')
        form = self.save(); saved = self.send(form, op='Op 2')['submission']['labels']
        self.assertEqual(set(saved), {'box', 'bag'})
        settings = {'siteName': 'Siglo Nuevo', 'investigator': 'Ana Vega', 'excavator': 'Ana Vega A.', 'year': '2026'}
        out = self.root / 'cajas.pdf'
        result = self.call('labels.sheet', style='box', labels=[saved['box']], settings=settings, output=str(out))
        self.assertEqual((result['labelCount'], result['labelPages'], result['labelWarnings']), (1, 1, []))
        self.assertTrue(out.read_bytes().startswith(b'%PDF'))
        self.assertEqual(result['workspace']['labelSettings']['investigator'], 'Ana Vega')
        bags = self.call('labels.sheet', style='bag', all=True, output=str(self.root / 'bolsas.pdf'))
        self.assertEqual(bags['labelCount'], 2); self.assertTrue(any('fecha' in w for w in bags['labelWarnings']))
        for bad in ({'style': 'bag', 'labels': [saved['box']]}, {'style': 'box', 'labels': [saved['bag']]}, {'style': 'otro', 'labels': [saved['box']]}, {'style': 'individual', 'labels': [saved['box']], 'number': '1'}):
            with self.assertRaises(ValueError): self.call('labels.sheet', output=str(self.root / 'x.pdf'), **bad)
        self.assertFalse((self.root / 'x.pdf').exists())
        with self.assertRaises(FileExistsError): self.call('labels.sheet', style='box', labels=[saved['box']], output=str(out))
        import inventory_labels as labels
        self.assertEqual(labels.context_line({'operacion': 'Op 2', 'pozo': 'Pozo 7', 'nivel_std': '1', 'prof_desde_cm': 0, 'prof_hasta_cm': 10}), 'Op. 2 / Pz. 7 / Nv. 1 (0-10) cm')
        self.assertEqual(labels.bare('Operculo', 'op'), 'Operculo')

    def test_attachments_are_copied_hashed_and_exported_without_overwrite(self):
        form = self.save(); source = self.root / 'prueba á.txt'; source.write_text('ORIGINAL')
        self.send(form, photo=str(source)); source.write_text('CAMBIÓ')
        item = self.call('forms.responses', form=form['id'])['responses']['rows'][0]['attachments'][0]
        output = self.root / 'copia.txt'; self.call('forms.exportAttachment', attachment=item['id'], output=str(output))
        self.assertEqual(output.read_text(), 'ORIGINAL')
        with self.assertRaises(FileExistsError): self.call('forms.exportAttachment', attachment=item['id'], output=str(output))
        self.assertEqual(source.read_text(), 'CAMBIÓ')

    def test_limits_unknown_database_and_cancel_preserve_data(self):
        form = self.save(); large = self.root / 'grande.txt'
        with large.open('wb') as stream: stream.truncate(10*1024*1024+1)
        with self.assertRaises(ValueError): self.send(form, photo=str(large))
        flag = self.root / 'cancel'; flag.touch()
        with self.assertRaises(ValueError): worker.dispatch({'op': 'forms.save', 'database': str(self.db), 'values': {'schema': self.schema()}, 'cancelFile': str(flag)})
        other = self.root / 'ajeno.db'
        with sqlite3.connect(other) as con: con.execute('CREATE TABLE personal(value)')
        con.close()
        before = other.read_bytes(); self.db = other
        with self.assertRaises(ValueError): self.call('forms.open')
        self.assertEqual(other.read_bytes(), before)

    def test_qr_preview_exports_and_cross_inventory_rejection(self):
        self.send(self.save()); label = self.call('forms.open')['workspace']['labels'][0]
        preview = self.call('labels.preview', label=label['id'])['qrPreview']
        self.assertTrue(preview.startswith('data:image/png;base64,'))
        for suffix in ('.svg', '.png'):
            output = self.root / ('etiqueta' + suffix)
            self.call('labels.export', label=label['id'], output=str(output), rounded=True)
            self.assertGreater(output.stat().st_size, 100)
            with self.assertRaises(FileExistsError): self.call('labels.export', label=label['id'], output=str(output))
        with self.assertRaises(ValueError): self.call('labels.preview', label=label['id'], foreground='#ffffff', background='#ffffff')
        with self.assertRaises(ValueError): self.call('labels.resolve', payload='https://example.invalid')
        with self.assertRaises(ValueError): self.call('labels.resolve', payload=label['payload'].replace(self.call('forms.open')['workspace']['inventoryId'], str(__import__('uuid').uuid4())))

    def test_exports_are_formula_safe_and_templates_portable(self):
        form = self.save(); self.send(form, op='=1+1')
        for suffix in ('.csv', '.xlsx'):
            output = self.root / ('respuestas' + suffix)
            self.call('forms.exportResponses', form=form['id'], output=str(output))
            if suffix == '.csv': self.assertIn("'=1+1", output.read_text(encoding='utf-8-sig'))
            else:
                from openpyxl import load_workbook
                book = load_workbook(output); self.assertFalse(any(c.data_type == 'f' for s in book for r in s for c in r)); book.close()
        output = self.root / 'plantilla.json'; self.call('forms.exportTemplate', form=form['id'], output=str(output))
        schema = json.loads(output.read_text()); schema['slug'] = 'importado'; output.write_text(json.dumps(schema))
        self.assertEqual(self.call('forms.importTemplate', source=str(output))['savedForm']['slug'], 'importado')

    def test_archive_search_and_schema_rejections(self):
        form = self.save(); self.send(form)
        self.assertEqual(self.call('forms.responses', form=form['id'], query='inexistente')['responses']['filtered'], 0)
        self.call('forms.archive', form=form['id'], archived=True)
        with self.assertRaises(ValueError): self.send(form)
        for changed in ({'slug': '../escape'}, {'fields': []}, {'fields': self.schema()['fields'] * 2}, {'fields': [{'id': 'sql', 'type': 'text', 'label': 'SQL', 'mapping': 'registro'}]}):
            with self.assertRaises(ValueError): self.save({**self.schema(), **changed})

    def test_print_sheets_escape_text_and_backup_includes_attachments(self):
        form = self.save(); source = self.root / 'adjunto.txt'; source.write_bytes(b'CONSERVAR')
        result = self.send(form, photo=str(source), box='<script>alert(1)</script>')
        label = next(r for r in result['workspace']['labels'] if r['kind'] == 'container')
        output = self.root / 'etiquetas.html'; self.call('labels.print', labels=[label['id']], output=str(output))
        html = output.read_text(encoding='utf-8')
        self.assertIn('&lt;script&gt;', html); self.assertNotIn('<script>', html); self.assertIn('data:image/png;base64,', html)
        copied = self.root / 'respaldo.ahinv'; self.call('forms.backup', output=str(copied)); self.db = copied
        response = self.call('forms.responses', form=form['id'])['responses']['rows'][0]
        recovered = self.root / 'recuperado.txt'; self.call('forms.exportAttachment', attachment=response['attachments'][0]['id'], output=str(recovered))
        self.assertEqual(recovered.read_bytes(), b'CONSERVAR')
        self.assertEqual(self.call('labels.resolve', payload=label['payload'])['selection']['id'], label['id'])


if __name__ == '__main__':
    unittest.main()
