"""Contratos sintéticos del explorador: escaneo, jerarquía, fotografías, paginación y sólo consulta."""
from pathlib import Path
import io
import json
import sqlite3
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modules/inventory'))
import inventory_worker as worker
import inventory_explorer as explorer
from PIL import Image

TABLES = ('metadata', 'sources', 'contexts', 'containers', 'records', 'materials', 'audit', 'form_templates',
          'form_responses', 'form_attachments', 'inventory_labels', 'container_locations', 'form_events',
          'lab_events', 'lab_lines', 'lab_records', 'lab_containers', 'lab_links',
          'capture_sets', 'capture_files', 'capture_events', 'capture_folder')


class ExplorerContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name); self.db = self.root / 'QA.ahinv'
        self.media = self.root / 'media'; self.media.mkdir()
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values, 'mediaDir': str(self.media)})

    def explore(self, op, **values):
        return self.call('explore.' + op, **values)['explorer']

    def locate(self, text):
        return self.explore('locate', text=text)

    def add(self, **record):
        before = self.ids()
        worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '2', **record}})
        return (self.ids() - before).pop()

    def ids(self):
        return {r[0] for r in self.sql('SELECT id FROM records')}

    def sql(self, statement, *args):
        con = sqlite3.connect(self.db)
        try:
            with con:
                return con.execute(statement, args).fetchall()
        finally:
            con.close()

    def dump(self):
        return {t: self.sql(f'SELECT * FROM {t}') for t in TABLES}

    def form(self):
        return self.call('forms.save', schema={'title': 'Artefactos QA', 'slug': 'artefactos-qa', 'createMaterial': True, 'fields': [
            {'id': 'collection', 'label': 'Colección', 'type': 'select', 'options': ['artefactos'], 'required': True, 'mapping': 'collection_type'},
            {'id': 'op', 'label': 'Operación', 'type': 'text', 'mapping': 'operacion', 'required': True},
            {'id': 'pit', 'label': 'Pozo', 'type': 'text', 'mapping': 'pozo'},
            {'id': 'box', 'label': 'Caja', 'type': 'text', 'mapping': 'caja'},
            {'id': 'bag', 'label': 'Bolsa', 'type': 'text', 'mapping': 'bolsa_grande'},
            {'id': 'number', 'label': 'N.º de artefacto', 'type': 'text', 'mapping': 'numero_especimen'},
            {'id': 'count', 'label': 'Conteo', 'type': 'number', 'mapping': 'cantidad_original'},
            {'id': 'material_notes', 'label': 'Material observado', 'type': 'textarea'},
            {'id': 'label_photo', 'label': 'Foto de etiqueta', 'type': 'file'},
            {'id': 'contents_photo', 'label': 'Foto del contenido', 'type': 'file'},
            {'id': 'paper', 'label': 'Documento', 'type': 'file'}]})['savedForm']

    def image(self, name, color='#884422', size=(900, 600)):
        path = self.root / name; Image.new('RGB', size, color).save(path); return str(path)

    def artifact(self, form, location='', **values):
        return self.call('forms.submit', form=form['id'], revision=form['revision'], location=location,
                         values={'collection': 'artefactos', 'op': '2', 'pit': '7', 'box': '14', 'bag': 'A', **values})['submission']['record']

    def code(self, kind, title):
        return next(l['payload'] for l in self.call('labels.open')['workspace']['labels'] if l['kind'] == kind and l['title'] == title)

    def test_scans_box_bag_and_record(self):
        rid = self.add(caja='14', bolsa_grande='A', bolsita='1', q_cer='4')
        box = self.locate(self.code('container', '14'))
        self.assertEqual((box['view'], box['title'], box['project'], box['containerCount'], box['recordCount'], box['directCount']), ('container', 'Caja 14', 'Sintético', 2, 1, 0))
        self.assertEqual([(c['title'], c['containers'], c['direct'], c['records']) for c in box['containers']['rows']], [('Bolsa grande A', 1, 0, 1)])
        bag = self.locate(self.code('container', '14 / A'))
        self.assertEqual([c['title'] for c in bag['path']], ['Caja 14', 'Bolsa grande A'])
        item = self.locate(self.code('record', rid))
        self.assertEqual((item['view'], item['title'], item['record']['id']), ('container', 'Bolsita 1', rid))
        self.assertIn(rid, [r['id'] for r in item['records']['rows']])

    def test_codes_invalid_foreign_unknown_repeated_and_other_keyboard(self):
        self.add(caja='1'); good = self.code('container', '1'); parts = good.split(':')
        zero = '00000000-0000-4000-8000-000000000000'
        for text, message in ((':'.join(parts[:3] + [zero]), 'No existe'), (':'.join(parts[:2] + [zero, parts[3]]), 'otro inventario'),
                              (good[:-3], 'incompleto'), (good + good, 'más de un código'), ('archaeohub:otra:cosa', 'incompleto'), ('   ', 'Lee una etiqueta')):
            with self.assertRaisesRegex(ValueError, message): self.locate(text)
        for text in (good.upper(), good.replace(':', 'Ñ').replace('-', "'"), '  ' + good + '\n', parts[3], parts[3][:8]):
            self.assertEqual(self.locate(text)['title'], 'Caja 1')

    def test_hierarchy_counts_do_not_repeat_and_empty_box(self):
        self.add(caja='1', q_cer='1'); self.add(caja='1', bolsa_grande='A', q_cer='2'); self.add(caja='1', bolsa_grande='A', bolsita='x', q_cer='3')
        self.add(caja='10', q_cer='1'); self.add(bolsa_grande='Suelta', q_cer='1'); moved = self.add(caja='2', q_cer='1'); self.add(q_cer='1')
        self.call('forms.updateRecord', record=moved, values={'caja': '1'})
        home = self.explore('browse', facets=True)
        self.assertEqual([c['title'] for c in home['containers']['rows']], ['Caja 1', 'Caja 2', 'Caja 10', 'Bolsa grande Suelta'])
        self.assertEqual((home['loose'], home['totalRecords'], home['facets']['operacion']), (1, 7, ['2']))
        one = home['containers']['rows'][0]; self.assertEqual((one['direct'], one['records'], one['containers']), (2, 4, 2))
        box = self.explore('browse', container=one['id']); self.assertEqual(len({r['id'] for r in box['records']['rows']}), 4)
        self.assertEqual(self.explore('browse', container=one['id'], scope='direct')['records']['total'], 2)
        empty = self.explore('browse', container=home['containers']['rows'][1]['id'])
        self.assertEqual((empty['recordCount'], empty['containerCount'], empty['records']['rows']), (0, 0, []))
        loose = self.explore('search', loose=True); self.assertEqual(loose['records']['total'], 1)
        self.assertIsNone(loose['records']['rows'][0]['container'])

    def test_artifact_with_several_photos_keeps_them_when_moved(self):
        form = self.form(); pdf = self.root / 'nota.pdf'; pdf.write_bytes(b'%PDF-1.4 sintetico')
        disguised = self.root / 'foto.dat'; Image.new('RGB', (30, 20)).save(disguised, format='PNG')
        rid = self.artifact(form, 'Depósito A', number='AR-001', count=1, material_notes='Jade', contents_photo=self.image('uno.jpg'), label_photo=str(disguised), paper=str(pdf))
        item = self.explore('record', record=rid)['record']
        self.assertEqual((item['title'], item['granularity'], item['material'], item['photoCount'], item['documentCount']), ('Artefacto AR-001', 'single', 'Jade', 2, 1))
        self.assertEqual([p['name'] for p in item['photos']], ['uno.jpg', 'foto.dat']); self.assertEqual(item['photo'], item['photos'][0]['id'])
        self.assertIn({'label': 'Material observado', 'value': 'Jade'}, item['forms'][0]['fields'])
        thumbs = self.call('explore.thumbnails', attachments=[p['id'] for p in item['photos']])['thumbnails']
        with Image.open(self.media / thumbs[item['photo']]['file']) as image: self.assertEqual(image.size, (320, 213))
        shown = self.call('explore.photo', attachment=item['photo'])['photo']
        self.assertEqual((shown['width'], shown['height'], shown['format'], shown['field']), (900, 600, 'JPEG', 'Foto del contenido'))
        label = item['payload']; response = self.call('forms.record', record=rid)['recordInfo']['response']
        values = {k: v for k, v in response['values'].items() if v is not None}
        self.call('forms.amend', response=response['id'], edits=0, values={**values, 'box': '99'}, location='Depósito B')
        moved = self.locate(label)['record']
        self.assertEqual((moved['path'][0]['title'], moved['location']['text'], moved['provenance']), ('Caja 99', 'Depósito B', item['provenance']))
        self.assertEqual([p['id'] for p in moved['photos']], [p['id'] for p in item['photos']])
        # Una foto sustituida se conserva en la base, pero deja de mostrarse.
        self.call('forms.amend', response=response['id'], edits=1, values={**values, 'contents_photo': self.image('dos.jpg', '#112233')})
        again = self.explore('record', record=rid)['record']
        self.assertEqual([p['name'] for p in again['photos']], ['dos.jpg', 'foto.dat'])
        with self.assertRaises(ValueError): self.call('explore.photo', attachment=item['photo'])

    def test_photo_filter_and_granularity_are_not_invented(self):
        form = self.form(); self.artifact(form, number='1', contents_photo=self.image('a.png')); self.artifact(form, number='2')
        group = self.artifact(form, number='3', count=12); unnamed = self.artifact(form, count=1)
        fragment = self.add(caja='14', bolsa_grande='F', q_cer='40', q_lit='0', cantidad_original='40')
        unknown = self.add(caja='14', bolsa_grande='F')
        find = lambda **v: self.explore('search', **v)['records']
        self.assertEqual((find(photos='with')['total'], find(photos='without')['total'], find(collection='artefactos')['total']), (1, 5, 4))
        self.assertIn('fotografía', find(collection='artefactos', query='artefacto', photos='without')['rows'][0]['pending'])
        rows = {r['id']: r for r in find()['rows']}
        self.assertEqual([rows[i]['granularity'] for i in (group, unnamed, fragment)], ['group'] * 3)
        self.assertEqual([(c['id'], c['value']) for c in rows[fragment]['categories']], [('q_cer', 40), ('q_lit', 0)])
        self.assertEqual((rows[unknown]['categories'], rows[unknown]['quantity'], rows[unknown]['weight']), ([], None, None))
        self.assertEqual(find()['collections'], [{'id': 'fragmentaria', 'name': 'Fragmentaria', 'count': 2}, {'id': 'artefactos', 'name': 'Artefactos', 'count': 4}])

    def test_manual_search_matches_fields_not_keys(self):
        form = self.form(); rid = self.artifact(form, 'Depósito Óptimo · Estante 3', number='AR-77', pit='3207')
        self.add(caja='20', pozo='8', nivel_std='1')
        for text in ('ar-77', 'pozo 3207', 'deposito optimo', 'caja 14 bolsa', 'artefactos 3207'):
            self.assertIn(rid, [r['id'] for r in self.locate(text)['records']['rows']], text)
        self.assertEqual(self.locate('nivel_std')['records']['total'], 0)
        found = self.locate('caja 14'); self.assertEqual([c['title'] for c in found['containers']['rows']], ['Caja 14'])
        self.assertEqual(self.explore('search', pozo='8')['records']['total'], 1)
        self.assertEqual(self.explore('search', pozo='8', query='ar-77')['records']['total'], 0)
        for bad in ({'collection': 'x'}, {'photos': 'x'}, {'page': -1}, {'query': 'x' * 201}):
            with self.assertRaises(ValueError): self.explore('search', **bad)

    def test_location_states(self):
        self.add(caja='1', bolsa_grande='A', ubicacion_fisica='Estante 3')
        box = self.explore('browse')['containers']['rows'][0]; bag = self.explore('browse', container=box['id'])['containers']['rows'][0]
        self.assertEqual(box['location'], {'text': 'Estante 3', 'state': 'own', 'from': ''})
        self.assertEqual(bag['location'], {'text': 'Estante 3', 'state': 'inherited', 'from': 'Caja 1'})
        self.add(caja='2'); self.assertEqual(self.explore('browse')['containers']['rows'][1]['location']['state'], 'none')

    def test_every_page_is_reachable_and_scan_lands_on_its_page(self):
        worker.dispatch({'op': 'list', 'database': str(self.db)})
        source = self.root / 'fuente.json'
        rows = [{'registro': f'R{i:04}', 'cantidad_original': None, 'cantidad_analisis': None, 'usar_analisis': 'No', 'operacion': 1, 'caja': '5'} for i in range(explorer.PAGE * 2 + 5)]
        source.write_text(json.dumps(rows), encoding='utf-8')
        sha = worker.dispatch({'op': 'preview', 'database': str(self.db), 'source': str(source)})['sourceDigest']
        worker.dispatch({'op': 'import', 'database': str(self.db), 'source': str(source), 'sourceDigest': sha})
        box = self.explore('browse')['containers']['rows'][0]['id']; seen = []
        for page in range(3):
            found = self.explore('browse', container=box, page=page)['records']; seen += [r['id'] for r in found['rows']]
        self.assertEqual((seen, found['pages'], found['total']), ([r['registro'] for r in rows], 3, len(rows)))
        label = explorer.labels_of(self.opened(), 'record', ['R0100'])['R0100']
        landed = self.locate(label); self.assertEqual(landed['records']['page'], 1)
        self.assertIn('R0100', [r['id'] for r in landed['records']['rows']])
        self.assertEqual((landed['record']['imported'], landed['record']['source']['name'], landed['record']['granularity']), (True, 'fuente.json', 'unknown'))
        self.assertIn({'label': 'cantidad_original', 'value': None}, landed['record']['fields'])
        # Más envases que una página: tampoco se truncan.
        for i in range(explorer.CONTAINER_PAGE): self.sql('INSERT INTO containers(parent_id,kind,code,signature) VALUES(NULL,?,?,?)', 'box', f'Z{i}', f'z{i}')
        home = self.explore('browse', containerPage=1)['containers']; self.assertEqual((home['total'], home['pages'], len(home['rows'])), (101, 2, 1))

    def opened(self):
        con = sqlite3.connect(self.db); self.addCleanup(con.close); return con

    def test_damaged_missing_and_incompatible_photos(self):
        form = self.form(); broken = self.root / 'rota.jpg'; broken.write_bytes(b'\xff\xd8\xff\xe0 no es una foto')
        rid = self.artifact(form, number='1', contents_photo=self.image('buena.png'), label_photo=str(broken))
        photos = self.explore('record', record=rid)['record']['photos']; ids = [p['id'] for p in photos]
        thumbs = self.call('explore.thumbnails', attachments=ids)['thumbnails']
        self.assertIn('file', thumbs[ids[0]]); self.assertIn('dañada', thumbs[ids[1]]['error'])
        self.sql('UPDATE form_attachments SET content=? WHERE id=?', b'\x89PNG\r\n\x1a\nalterado', ids[0])
        with self.assertRaisesRegex(ValueError, 'SHA-256'): self.call('explore.photo', attachment=ids[0])
        self.sql('DELETE FROM form_attachments WHERE id=?', ids[0])
        item = self.explore('record', record=rid)['record']
        self.assertEqual(([p['missing'] for p in item['photos']], item['photo']), ([True, False], ids[1]))
        with self.assertRaises(ValueError): self.call('explore.photo', attachment='../fuera')
        self.assertFalse(list(self.media.glob('*.part')))
        big = self.root / 'enorme.png'; Image.new('1', (10000, 9000)).save(big)
        rid = self.artifact(form, number='2', contents_photo=str(big))
        with self.assertRaisesRegex(ValueError, 'megap'): self.call('explore.photo', attachment=self.explore('record', record=rid)['record']['photo'])

    def test_iphone_heic_photo_is_shown_upright(self):
        try:
            import pillow_heif
        except ImportError:
            self.skipTest('pillow-heif no está instalado.')
        pillow_heif.register_heif_opener()
        # Cuadrante rojo arriba a la izquierda; la orientación 6 lo lleva arriba a la derecha.
        source = Image.new('RGB', (800, 600), '#2040c0'); source.paste('#d02020', (0, 0, 400, 300))
        exif = Image.Exif(); exif[274] = 6; exif.get_ifd(0x8769)[36867] = '2026:12:01 10:20:30'
        path = self.root / 'IMG_0001.HEIC'; source.save(path, format='HEIF', exif=exif.tobytes(), quality=90)
        original = path.read_bytes(); form = self.form(); rid = self.artifact(form, number='1', contents_photo=str(path))
        broken = self.root / 'rota.heic'; broken.write_bytes(original[:200])
        bad = self.artifact(form, number='2', contents_photo=str(broken))
        info = self.call('explore.photo', attachment=self.explore('record', record=rid)['record']['photo'])['photo']
        self.assertEqual((info['format'], info['taken']), ('HEIF', '2026-12-01 10:20'))
        with Image.open(self.media / info['file']) as image:
            self.assertEqual(image.size, (600, 800)); red = image.getpixel((450, 100)); blue = image.getpixel((150, 100))
        self.assertGreater(red[0], red[2]); self.assertGreater(blue[2], blue[0])
        with self.assertRaisesRegex(ValueError, 'dañada'):
            self.call('explore.photo', attachment=self.explore('record', record=bad)['record']['photo'])
        self.assertEqual(self.sql('SELECT content FROM form_attachments WHERE name=?', 'IMG_0001.HEIC')[0][0], original)

    def test_photos_belong_only_to_the_open_inventory(self):
        form = self.form(); rid = self.artifact(form, number='1', contents_photo=self.image('a.png'))
        photo = self.explore('record', record=rid)['record']['photo']
        self.db = self.root / 'Otro.ahinv'; worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Otro', 'site': 'B'}})
        with self.assertRaisesRegex(ValueError, 'no está en este inventario'): self.call('explore.photo', attachment=photo)
        self.assertIn('error', self.call('explore.thumbnails', attachments=[photo])['thumbnails'][photo])

    def test_queries_never_change_the_inventory(self):
        form = self.form(); rid = self.artifact(form, 'Depósito', number='1', contents_photo=self.image('a.png')); self.add(caja='9', q_cer='2')
        self.explore('browse'); before = self.dump(); total = worker.snapshot({'database': str(self.db)})['stats']
        photo = self.explore('record', record=rid)['record']['photo']
        self.explore('browse', container=1, facets=True); self.explore('search', query='caja', photos='with'); self.locate(self.code('record', rid))
        self.call('explore.photo', attachment=photo); self.call('explore.thumbnails', attachments=[photo])
        self.assertEqual(self.dump(), before); self.assertEqual(worker.snapshot({'database': str(self.db)})['stats'], total)
        con = sqlite3.connect(self.db); self.addCleanup(con.close); explorer.prepare(con)
        with self.assertRaises(sqlite3.OperationalError): con.execute('DELETE FROM records')

    def test_old_inventory_opens_without_forms_and_keeps_its_version(self):
        rid = self.add(caja='1', q_cer='5'); before = self.sql('SELECT * FROM records')
        self.assertFalse(self.sql("SELECT 1 FROM sqlite_master WHERE name='inventory_labels'"))
        self.assertEqual(self.explore('browse')['containers']['rows'][0]['title'], 'Caja 1')
        self.assertEqual((self.sql('SELECT * FROM records'), self.sql('PRAGMA user_version')), (before, [(1,)]))
        first = self.sql('SELECT * FROM inventory_labels'); self.call('labels.open'); self.explore('browse')
        self.assertEqual(self.sql('SELECT * FROM inventory_labels'), first)
        self.assertEqual(self.locate(self.code('record', rid))['record']['id'], rid)
        self.assertEqual(self.sql('PRAGMA integrity_check'), [('ok',)])
        out = self.root / 'qr.png'; label = self.call('labels.open')['workspace']['labels'][0]['id']
        self.call('labels.export', label=label, output=str(out)); self.assertTrue(out.read_bytes().startswith(b'\x89PNG'))

    def test_cancel_and_recover(self):
        form = self.form(); rid = self.artifact(form, number='1', contents_photo=self.image('a.png')); photo = self.explore('record', record=rid)['record']['photo']
        flag = self.root / 'cancel'; flag.write_text('x')
        for op, values in (('browse', {}), ('photo', {'attachment': photo}), ('thumbnails', {'attachments': [photo]})):
            with self.assertRaisesRegex(ValueError, 'cancelada'):
                worker.dispatch({'op': 'explore.' + op, 'database': str(self.db), 'values': values, 'mediaDir': str(self.media), 'cancelFile': str(flag)})
        self.assertFalse(list(self.media.iterdir())); flag.unlink()
        self.assertIn('file', self.call('explore.photo', attachment=photo)['photo'])


if __name__ == '__main__':
    unittest.main()
