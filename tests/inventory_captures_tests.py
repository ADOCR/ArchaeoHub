"""Contratos sintéticos de fotogrametría y RTI: copia verificada, integridad, consulta y exportación."""
from pathlib import Path
from unittest import mock
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modules/inventory'))
import inventory_captures as captures
import inventory_worker as worker
from PIL import Image


class CaptureContracts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.base = Path(self.temp.name)
        self.root = self.base / 'inventario'; self.root.mkdir(); self.db = self.root / 'QA.ahinv'
        self.media = self.base / 'media'; self.media.mkdir()
        worker.dispatch({'op': 'create', 'database': str(self.db), 'metadata': {'project': 'Sintético', 'site': 'QA'}})
        silent = mock.patch.object(worker, 'progress'); silent.start(); self.addCleanup(silent.stop)
        self.rid = self.add(collection_type='artefactos', numero_especimen='7', cantidad_original=1)

    def add(self, **record):
        before = {r[0] for r in self.sql('SELECT id FROM records')}
        worker.dispatch({'op': 'add', 'database': str(self.db), 'record': {'operacion': '2', 'pozo': '3', **record}})
        return ({r[0] for r in self.sql('SELECT id FROM records')} - before).pop()

    def call(self, op, **values):
        return worker.dispatch({'database': str(self.db), 'op': op, 'values': values, 'mediaDir': str(self.media)})

    def save(self, **values):
        if 'capture' not in values:
            values = {'record': self.rid, 'method': 'photogrammetry', **values}
        return self.call('captures.save', **values)['captures']

    def sql(self, statement, *args):
        con = sqlite3.connect(self.db)
        try:
            with con:
                return con.execute(statement, args).fetchall()
        finally:
            con.close()

    def sets(self, rid=None):
        return self.call('explore.record', record=rid or self.rid)['explorer']['record']['captureSets']

    @property
    def store(self):
        return self.root / 'QA - capturas'

    def model(self, name='modelo', text='v 0 0 0\n'):
        folder = self.base / name; (folder / 'tex').mkdir(parents=True)
        (folder / 'pieza.obj').write_text('mtllib pieza.mtl\n' + text); (folder / 'pieza.mtl').write_text('map_Kd tex/textura.png\n')
        Image.new('RGB', (40, 30), '#884422').save(folder / 'tex/textura.png'); Image.new('RGB', (90, 60), '#226688').save(folder / 'vista previa.jpg')
        (folder / 'Thumbs.db').write_bytes(b'x')
        return folder

    def snapshot(self, folder):
        return {p.relative_to(folder).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in folder.rglob('*') if p.is_file()}

    def leftovers(self):
        return [p.name for p in self.store.iterdir() if p.name.startswith('.parcial')] if self.store.exists() else []

    def test_folder_copy_keeps_the_model_together_and_the_original_untouched(self):
        folder = self.model(); before = self.snapshot(folder)
        result = self.save(folder=str(folder), title='Cara dorsal', date='2026-01-02', photos='120', scale='5', scaleUnit='cm', error='0,4')
        self.assertEqual(result['copied'], 4); self.assertEqual(self.snapshot(folder), before); self.assertEqual(self.leftovers(), [])
        item = self.sets()['sets'][0]; files = {f['name']: f for f in item['files']}
        self.assertEqual(set(files), {'pieza.obj', 'pieza.mtl', 'tex/textura.png', 'vista previa.jpg'})
        obj = self.store / files['pieza.obj']['path']
        self.assertTrue((obj.parent / 'pieza.mtl').is_file() and (obj.parent / 'tex/textura.png').is_file())
        self.assertEqual(item['cover'], files['vista previa.jpg']['id'])
        self.assertEqual({f['label']: f['value'] for f in item['facts']}['Error (mm)'], '0.4')
        self.assertEqual((item['problems'], item['method'], files['pieza.obj']['kind']), (0, 'photogrammetry', 'model'))

    def test_rti_keeps_its_own_fields_and_several_captures_per_artifact(self):
        a = self.base / 'a.ptm'; a.write_bytes(b'PTM'); self.save(method='rti', sources=[str(a)], lightMethod='dome', lights='48 luces', face='Reverso', scale='5', scaleUnit='cm')
        self.save(title='Sin archivos todavía'); row = self.call('explore.search')['explorer']['records']['rows'][0]
        self.assertEqual(row['captures'], {'photogrammetry': 1, 'rti': 1})
        item = next(s for s in self.sets()['sets'] if s['method'] == 'rti'); facts = {f['label']: f['value'] for f in item['facts']}
        self.assertEqual((facts['Método de luz'], facts['Cara registrada'], 'Escala' in facts, item['files'][0]['kind']), ('Domo de luces', 'Reverso', False, 'rti'))

    def test_adding_again_never_replaces_and_keeps_batches_complete(self):
        first = self.save(folder=str(self.model())); cid = first['capture']; kept = self.snapshot(self.store)
        self.assertEqual(self.save(capture=cid, folder=str(self.base / 'modelo'))['copied'], 0)
        new = self.model('nuevo', 'v 1 1 1\n'); self.assertEqual(self.save(capture=cid, folder=str(new))['copied'], 4)
        self.assertEqual(self.save(capture=cid, folder=str(new))['copied'], 0)
        now = self.snapshot(self.store); self.assertEqual({k: now[k] for k in kept}, kept)
        self.assertEqual(sum('/v2/' in k for k in now), 4)
        extra = self.base / 'nota.txt'; extra.write_text('x'); self.assertEqual(self.save(capture=cid, sources=[str(extra)])['copied'], 1)

    def test_missing_files_are_reported_and_put_back(self):
        folder = self.model(); cid = self.save(folder=str(folder))['capture']
        path = self.store / next(f for f in self.sets()['sets'][0]['files'] if f['name'] == 'pieza.obj')['path']; path.unlink()
        self.assertEqual(self.sets()['sets'][0]['problems'], 1)
        self.assertEqual(self.call('captures.verify', capture=cid)['captures']['missing'], ['pieza.obj'])
        self.assertEqual(self.save(capture=cid, folder=str(folder))['copied'], 1)
        self.assertEqual((self.sets()['sets'][0]['problems'], self.sets()['sets'][0]['fileCount']), (0, 4))

    def test_verify_finds_a_change_of_the_same_size(self):
        cid = self.save(folder=str(self.model()))['capture']
        path = self.store / next(f for f in self.sets()['sets'][0]['files'] if f['name'] == 'pieza.obj')['path']
        path.write_bytes(b'#' * path.stat().st_size)
        self.assertEqual(self.sets()['sets'][0]['problems'], 0)
        result = self.call('captures.verify', capture=cid)['captures']
        self.assertEqual((result['checked'], result['changed'], result['missingCount']), (4, ['pieza.obj'], 0))

    def test_cancel_or_failure_leaves_nothing(self):
        folder = self.model(); flag = self.base / 'cancel'; real = captures.digest

        def stop(*args):
            flag.write_text('x'); return real(*args)
        request = {'database': str(self.db), 'op': 'captures.save', 'cancelFile': str(flag), 'values': {'record': self.rid, 'method': 'rti', 'folder': str(folder)}}
        with mock.patch.object(captures, 'digest', stop), self.assertRaisesRegex(ValueError, 'cancelada'):
            worker.dispatch(request)
        self.assertFalse(self.store.exists()); self.assertEqual(self.sql('SELECT COUNT(*) FROM capture_sets')[0][0], 0)
        with mock.patch.object(captures, 'choose_cover', side_effect=sqlite3.OperationalError('disco')), self.assertRaises(Exception):
            self.save(folder=str(folder))
        self.assertFalse(self.store.exists()); self.assertEqual(self.sql('SELECT COUNT(*) FROM capture_files')[0][0], 0)
        cid = self.save(folder=str(folder))['capture']; kept = self.snapshot(self.store)
        with mock.patch.object(captures, 'choose_cover', side_effect=sqlite3.OperationalError('disco')), self.assertRaises(Exception):
            self.save(capture=cid, folder=str(self.model('otro', 'v 9 9 9\n')))
        self.assertEqual(self.snapshot(self.store), kept)

    def test_a_source_that_changes_or_a_bad_copy_is_refused(self):
        folder = self.model(); real = captures.mark_of; calls = []

        def moving(path):
            calls.append(path); size, at = real(path); return size, at + len(calls)
        with mock.patch.object(captures, 'mark_of', moving), self.assertRaisesRegex(ValueError, 'cambió durante la copia'):
            self.save(folder=str(folder))
        with mock.patch.object(captures, 'digest', return_value='0' * 64), self.assertRaisesRegex(ValueError, 'no coincide'):
            self.save(folder=str(folder))
        with mock.patch.object(captures.shutil, 'disk_usage', return_value=mock.Mock(free=10)), self.assertRaisesRegex(ValueError, 'espacio'):
            self.save(folder=str(folder))
        self.assertFalse(self.store.exists())

    def test_links_and_unsafe_paths_are_refused(self):
        folder = self.model()
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(self.model('otra')), str(folder / 'enlace'))
        else:
            os.symlink(folder / 'pieza.obj', folder / 'enlace.obj')
        with self.assertRaisesRegex(ValueError, 'enlace'):
            self.save(folder=str(folder))

    def test_stored_paths_cannot_leave_the_folder(self):
        self.save(folder=str(self.model())); (self.root / 'secreto.jpg').write_bytes(b'x')
        for bad in ('../secreto.jpg', 'a/../../secreto.jpg', 'C:/secreto.jpg', '/secreto.jpg', 'a\\..\\..\\secreto.jpg'):
            with self.subTest(bad), self.assertRaises(ValueError):
                captures.located(self.store, bad)
        self.sql('UPDATE capture_folder SET name=?', '..')
        with self.assertRaisesRegex(ValueError, 'no es válida'):
            self.sets()

    def test_moving_or_renaming_the_inventory_with_its_folder(self):
        self.save(folder=str(self.model())); other = self.base / 'respaldo'; shutil.copytree(self.root, other)
        self.db = other / 'Otro nombre.ahinv'; (other / 'QA.ahinv').rename(self.db)
        found = self.sets(); self.assertEqual((found['available'], found['sets'][0]['problems']), (True, 0))
        shutil.rmtree(other / 'QA - capturas'); found = self.sets()
        self.assertEqual((found['available'], found['sets'][0]['problems'], found['sets'][0]['cover']), (False, 4, ''))

    def test_retire_and_restore_never_delete(self):
        cid = self.save(folder=str(self.model()))['capture']; kept = self.snapshot(self.store)
        with self.assertRaises(ValueError):
            self.call('captures.retire', capture=cid)
        item = self.sets()['sets'][0]; self.call('captures.retire', capture=cid, file=item['cover'], reason='Borrosa')
        item = self.sets()['sets'][0]; self.assertEqual((item['cover'], item['fileCount']), ('', 3))
        self.call('captures.retire', capture=cid, reason='Repetida')
        self.assertEqual(self.call('explore.search', captures='photogrammetry')['explorer']['records']['total'], 0)
        self.assertEqual(self.sets()['sets'][0]['voided']['reason'], 'Repetida')
        with self.assertRaisesRegex(ValueError, 'retirada'):
            self.save(capture=cid)
        self.call('captures.retire', capture=cid, restore=True); self.assertIsNone(self.sets()['sets'][0]['voided'])
        self.assertEqual(self.snapshot(self.store), kept)
        self.assertEqual([r[0] for r in self.sql('SELECT action FROM capture_events ORDER BY id')], ['create', 'void', 'void', 'restore'])

    def test_filters_and_cover(self):
        other = self.add(collection_type='artefactos', numero_especimen='8'); cid = self.save(folder=str(self.model()))['capture']
        ids = lambda **v: [r['id'] for r in self.call('explore.search', **v)['explorer']['records']['rows']]
        self.assertEqual((ids(captures='photogrammetry'), ids(captures='rti'), ids(captures='without')), ([self.rid], [], [other]))
        with self.assertRaises(ValueError):
            ids(captures='x')
        key = 'capture:' + self.sets()['sets'][0]['cover']; found = self.call('explore.thumbnails', attachments=[key, 'capture:no'])['thumbnails']
        self.assertTrue((self.media / found[key]['file']).is_file()); self.assertIn('error', found['capture:no'])
        texture = next(f for f in self.sets()['sets'][0]['files'] if f['name'] == 'tex/textura.png')
        self.call('captures.cover', capture=cid, file=texture['id']); self.assertEqual(self.sets()['sets'][0]['cover'], texture['id'])
        (self.store / texture['path']).write_bytes(b'#' * texture['bytes'])
        self.assertIn('cambió', self.call('explore.thumbnails', attachments=['capture:' + texture['id']])['thumbnails']['capture:' + texture['id']]['error'])

    def test_backup_includes_captures_and_opens_elsewhere(self):
        cid = self.save(folder=str(self.model()))['capture']; texture = next(f for f in self.sets()['sets'][0]['files'] if f['name'] == 'tex/textura.png')
        self.call('captures.retire', capture=cid, file=texture['id'], reason='QA'); before = self.snapshot(self.root)
        # En la misma carpeta que el original: el respaldo no comparte sus archivos.
        output = self.root / 'Respaldo.ahinv'; result = self.call('forms.backup', output=str(output))
        self.assertEqual((result['backupCaptures']['files'], result['backupCaptures']['missingCount'], result['backupCaptures']['changedCount']), (4, 0, 0))
        self.assertIn('Respaldo - capturas', result['backupNote']); now = self.snapshot(self.root)
        self.assertEqual({k: now[k] for k in before if not k.endswith('.ahinv')}, {k: v for k, v in before.items() if not k.endswith('.ahinv')})
        self.assertEqual(self.sql('SELECT name FROM capture_folder')[0][0], 'QA - capturas')
        other = self.base / 'otra unidad'; other.mkdir(); shutil.copy2(output, other); shutil.copytree(self.root / 'Respaldo - capturas', other / 'Respaldo - capturas')
        self.db = other / 'Respaldo.ahinv'; found = self.sets(); self.assertEqual((found['root'], found['sets'][0]['problems'], found['sets'][0]['fileCount']), ('Respaldo - capturas', 0, 3))
        self.assertEqual(self.call('captures.verify', capture=cid)['captures']['changedCount'], 0)
        with self.assertRaises(Exception):
            self.call('forms.backup', output=str(output))
        with self.assertRaisesRegex(ValueError, 'Ya existe la carpeta'):
            (other / 'X - capturas').mkdir(); self.call('forms.backup', output=str(other / 'X.ahinv'))
        self.assertFalse((other / 'X.ahinv').exists())

    def test_backup_reports_damage_and_leaves_nothing_on_failure(self):
        self.assertEqual(self.call('forms.backup', output=str(self.base / 'vacio.ahinv'))['backupNote'], ''); self.assertFalse((self.base / 'vacio - capturas').exists())
        self.save(folder=str(self.model())); files = {f['name']: f for f in self.sets()['sets'][0]['files']}
        (self.store / files['pieza.mtl']['path']).unlink(); obj = self.store / files['pieza.obj']['path']; obj.write_bytes(b'#' * obj.stat().st_size)
        result = self.call('forms.backup', output=str(self.base / 'a.ahinv')); found = result['backupCaptures']
        self.assertEqual((found['files'], found['missingCount'], found['changedCount']), (3, 1, 1)); self.assertIn('ATENCIÓN', result['backupNote'])
        before = sorted(p.name for p in self.base.iterdir())
        for patch in (mock.patch.object(captures.shutil, 'disk_usage', return_value=mock.Mock(free=1)), mock.patch.object(captures.os, 'rename', side_effect=OSError('x'))):
            with patch, self.assertRaises(Exception):
                self.call('forms.backup', output=str(self.base / 'b.ahinv'))
            self.assertEqual(sorted(p.name for p in self.base.iterdir()), before)
        flag = self.base / 'cancel'; real = captures.copy_in

        def stop(*args):
            flag.write_text('x'); return real(*args)
        with mock.patch.object(captures, 'copy_in', stop), self.assertRaisesRegex(ValueError, 'cancelada'):
            worker.dispatch({'database': str(self.db), 'op': 'forms.backup', 'cancelFile': str(flag), 'values': {'output': str(self.base / 'c.ahinv')}})
        self.assertEqual(sorted(p.name for p in self.base.iterdir() if p != flag), before)

    def test_invalid_data(self):
        for bad in ({'method': 'otro'}, {'record': 'no'}, {'date': '2/1/26'}, {'photos': '1.5'}, {'photos': '-2'}, {'error': 'nan'}, {'scale': '5'}, {'scaleUnit': 'cm'},
                    {'sources': ['no.obj']}, {'folder': str(self.base / 'nada')}, {'lightMethod': 'x'}):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.save(**bad)
        twice = self.base / 'b'; twice.mkdir(); (twice / 'A.obj').write_text('1'); (self.base / 'a.obj').write_text('2')
        with self.assertRaisesRegex(ValueError, 'mismo nombre'):
            self.save(sources=[str(twice / 'A.obj'), str(self.base / 'a.obj')])

    def test_export_uses_its_own_sheets(self):
        from openpyxl import load_workbook

        def export(name):
            worker.dispatch({'op': 'export', 'database': str(self.db), 'output': str(self.base / name)})
            book = load_workbook(self.base / name); found = {s.title: [list(r) for r in s.values] for s in book}; book.close(); return found
        self.call('labels.open'); before = export('a.xlsx'); cid = self.save(folder=str(self.model()), notes='=1+1')['capture']; after = export('b.xlsx')
        self.assertEqual(set(after) - set(before), {'Capturas - 3D y RTI', 'Capturas - Archivos'})
        for name in before:
            self.assertEqual(before[name], after[name], name)
        self.assertEqual(len(after['Capturas - Archivos']), 5); self.assertIn("'=1+1", after['Capturas - 3D y RTI'][1])
        self.call('captures.retire', capture=cid, reason='x'); self.assertEqual(export('c.xlsx')['Capturas - 3D y RTI'][1][17], 'Sí')

    def test_consulting_does_not_change_and_old_inventories_open(self):
        self.save(folder=str(self.model())); tables = ('records', 'audit', 'capture_sets', 'capture_files', 'capture_events', 'capture_folder')
        dump = lambda: {t: self.sql(f'SELECT * FROM {t}') for t in tables}
        before = dump(); files = self.snapshot(self.store); self.sets(); self.call('explore.search', captures='without'); self.assertEqual((dump(), self.snapshot(self.store)), (before, files))
        for table in ('capture_events', 'capture_folder', 'capture_files', 'capture_sets'):
            self.sql(f'DROP TABLE {table}')
        self.assertEqual(self.sets()['sets'], [])

    def test_captures_survive_withdrawal_and_do_not_count_as_pending(self):
        pending = self.call('explore.record', record=self.rid)['explorer']['record']['pending']; self.save(folder=str(self.model()))
        self.assertEqual(self.call('explore.record', record=self.rid)['explorer']['record']['pending'], pending)
        self.call('lab.responsible', responsible='Persona QA');
        self.call('lab.situation', records=[self.rid], kind='loan', situation='loan', reason='QA')
        self.assertEqual(len(self.sets()['sets']), 1)


if __name__ == '__main__':
    unittest.main()
