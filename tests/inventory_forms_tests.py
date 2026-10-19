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
