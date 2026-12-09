"""Actualizar una ficha guardada con los campos de la incluida (datos sintéticos)."""
from pathlib import Path
import copy
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'modules/inventory'))
import inventory_forms as forms
import inventory_upgrade
import inventory_worker as worker

NAMES = ('material', 'artefactos', 'humanos', 'fauna', 'botanica', 'carbon')


def included(name):
    return json.loads((ROOT / f'resources/form-templates/{name}-intake.json').read_text(encoding='utf-8'))


def earlier(name):
    """La ficha como era antes: sin los campos nuevos ni los textos de ahora."""
    schema = forms.validate_schema(included(name))
    new = ('bra_', 'presente_', 'naturaleza_', 'parte_', 'clase_', 'fauna_concha', 'square', 'sector', 'suboperation',
           'structure', 'cultural_feature', 'funerary_feature')
    fields = [f for f in schema['fields'] if not f['id'].startswith(new)]
    for field in fields:
        if field['id'] in inventory_upgrade.OLD_OPTIONS:
            field['options'] = list(inventory_upgrade.OLD_OPTIONS[field['id']])
        if field['id'] in inventory_upgrade.OLD_LABELS:
            field['label'] = inventory_upgrade.OLD_LABELS[field['id']]; field.pop('mapping', None)
    thanks = inventory_upgrade.OLD_THANKS.get(schema['slug'], schema['thankYou'])
    return {**schema, 'fields': fields, 'thankYou': thanks}


def answers(schema, extra=None):
    result = {}
    for field in schema['fields']:
        if field['required']:
            result[field['id']] = True if field['type'] == 'checkbox' else field['options'][0] if field.get('options') else '1'
    result.update(extra or {})
    return result


class UpgradeContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.db = Path(self.temp.name) / 'QA.ahinv'
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values})

    def stored(self, schema):
        return self.call('forms.save', schema=schema)['savedForm']

    def current(self, slug):
        return next(f for f in self.call('forms.open')['workspace']['forms'] if f['slug'] == slug)

    def upgrade(self, form, name, apply=True):
        return self.call('forms.upgrade', form=form['id'], revision=form['revision'], schema=included(name), apply=apply)['upgrade']

    def test_every_earlier_form_ends_like_the_included_one(self):
        for name in NAMES:
            with self.subTest(name):
                form = self.stored(earlier(name))
                preview = self.upgrade(form, name, apply=False)
                self.assertEqual((preview['skipped'], preview['blocked']), ([], ''))
                self.assertEqual(self.current(form['slug'])['revision'], 1)  # mirar no cambia nada
                self.upgrade(form, name)
                after = self.current(form['slug']); expected = forms.validate_schema(included(name))
                self.assertEqual(after['revision'], 2)
                self.assertEqual(after['fields'], expected['fields'])
                self.assertEqual(after['thankYou'], expected['thankYou'])
                with self.assertRaisesRegex(ValueError, 'nada que actualizar'):
                    self.upgrade(after, name)

    def test_forms_as_published_before_the_changes(self):
        # Las fichas reales de la versión anterior, si el historial de Git está disponible.
        for name in NAMES:
            old = subprocess.run(['git', 'show', f'1e51dd4:resources/form-templates/{name}-intake.json'], cwd=ROOT, capture_output=True)
            if old.returncode:
                self.skipTest('Sin historial de Git')
            with self.subTest(name):
                form = self.stored(json.loads(old.stdout.decode('utf-8-sig')))
                self.upgrade(form, name)
                self.assertEqual(self.current(form['slug'])['fields'], forms.validate_schema(included(name))['fields'])

    def test_only_stale_messages_still_show_the_notice(self):
        # La 0.7.1 instalada el 8-12-2026 ya tenía los campos, pero tres mensajes anticuados.
        for name in ('artefactos', 'fauna', 'humanos'):
            with self.subTest(name):
                form = self.stored({**included(name), 'thankYou': inventory_upgrade.OLD_THANKS[included(name)['slug']]})
                self.assertTrue(self.current(form['slug'])['outdated'])
                preview = self.upgrade(form, name, apply=False)
                self.assertEqual((preview['added'], preview['updated']), ([], ['Mensaje al guardar']))
                self.upgrade(form, name)
                self.assertFalse(self.current(form['slug'])['outdated'])

    def test_current_and_own_forms_show_no_notice(self):
        for name in NAMES:
            with self.subTest(name):
                self.assertFalse(self.current(self.stored(included(name))['slug'])['outdated'])
        own = self.stored({'title': 'Propia', 'slug': 'propia', 'fields': [{'id': 'a', 'type': 'text', 'label': 'a', 'required': False}]})
        self.assertFalse(self.current(own['slug'])['outdated'])

    def test_own_edits_stay_and_old_answers_are_kept(self):
        schema = earlier('humanos')
        schema['fields'].insert(3, {'id': 'mi_nota', 'type': 'text', 'label': 'Mi nota', 'required': False})
        notes = next(f for f in schema['fields'] if f['id'] == 'anatomy_notes'); notes['label'] = 'Mis partes'
        schema['thankYou'] = 'Mi mensaje'
        form = self.stored(schema)
        sent = self.call('forms.submit', form=form['id'], revision=1, values=answers(form, {'mi_nota': 'a'}))['submission']
        self.upgrade(form, 'humanos')
        after = self.current(form['slug']); by_id = {f['id']: f for f in after['fields']}
        mine = [f['id'] for f in form['fields']]
        self.assertEqual([f['id'] for f in after['fields'] if f['id'] in mine], mine)  # tus campos conservan su orden
        self.assertEqual((by_id['anatomy_notes']['label'], by_id['anatomy_notes'].get('mapping'), after['thankYou']), ('Mis partes', None, 'Mi mensaje'))
        old = self.call('forms.record', record=sent['record'])['recordInfo']['response']
        self.assertNotIn('parte_craneo', [f['id'] for f in old['fields']])
        values = {k: v for k, v in old['values'].items() if v is not None}; values['mi_nota'] = 'b'
        self.call('forms.amend', response=sent['id'], edits=0, values=values)
        self.call('forms.submit', form=after['id'], revision=2, values=answers(after, {'parte_craneo': True}))
        con = sqlite3.connect(self.db)
        try:
            rows = [json.loads(r[0]) for r in con.execute('SELECT data FROM records')]
        finally:
            con.close()
        self.assertEqual(sum(bool(r.get('parte_craneo')) for r in rows), 1)

    def test_too_many_fields_changes_nothing(self):
        schema = earlier('material')
        for n in range(64 - len(schema['fields'])):
            schema['fields'].append({'id': f'extra_{n}', 'type': 'text', 'label': 'x', 'required': False})
        form = self.stored(schema)
        self.assertIn('máximo es 64', self.upgrade(form, 'material', apply=False)['blocked'])
        with self.assertRaisesRegex(ValueError, 'No se cambió nada'):
            self.upgrade(form, 'material')
        self.assertEqual(self.current(form['slug'])['fields'], form['fields'])

    def test_collisions_are_skipped_and_explained(self):
        schema = earlier('artefactos')
        schema['fields'].append({'id': 'mio', 'type': 'text', 'label': 'Mi folio', 'required': False, 'mapping': 'bra_folio'})
        schema['fields'].append({'id': 'naturaleza_cer', 'type': 'text', 'label': 'Otra cosa', 'required': False})
        unit = next(f for f in schema['fields'] if f['id'] == 'unit_kind'); unit['options'] = ['Pozo', 'Mi tipo']
        for field in schema['fields']:
            if field.get('visibleWhen', {}).get('field') == 'unit_kind' and field['visibleWhen']['equals'] != 'Pozo':
                field.pop('visibleWhen')
        form = self.stored(schema)
        report = self.upgrade(form, 'artefactos')
        text = ' | '.join(report['skipped'])
        for expected in ('otro campo de tu ficha', 'identificador para otra cosa', 'opción que tu ficha no tiene'):
            self.assertIn(expected, text)
        self.assertEqual(next(f for f in self.current(form['slug'])['fields'] if f['id'] == 'unit_kind')['options'], ['Pozo', 'Mi tipo'])

    def test_wrong_form_or_old_revision_is_refused(self):
        form = self.stored(earlier('carbon'))
        with self.assertRaisesRegex(ValueError, 'no corresponde'):
            self.upgrade(form, 'botanica')
        with self.assertRaisesRegex(ValueError, 'cambió'):
            self.upgrade({**form, 'revision': 9}, 'carbon')


if __name__ == '__main__':
    unittest.main()
