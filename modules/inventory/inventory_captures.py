"""Fotogrametrías y RTI de cada material.

Los archivos se copian a una carpeta junto al inventario y aquí sólo quedan sus datos y su huella.
Nunca se mueve, modifica ni borra un original ni una copia ya guardada.
"""
from datetime import date
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import shutil
import stat
import time
import unicodedata
import uuid

METHODS = {'photogrammetry': 'Fotogrametría', 'rti': 'RTI'}
KINDS = {'model': 'Modelo 3D', 'rti': 'Resultado RTI', 'photo': 'Imagen', 'report': 'Informe o documento', 'other': 'Otro archivo'}
SUFFIXES = {
    'model': ('.obj', '.ply', '.glb', '.gltf', '.stl', '.3mf', '.fbx', '.dae', '.usdz', '.x3d', '.wrl', '.las', '.laz', '.e57'),
    'rti': ('.ptm', '.rti', '.relight'),
    'photo': ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.tif', '.tiff', '.heic', '.heif', '.dng', '.nef', '.cr2', '.cr3', '.arw', '.raf', '.orf', '.rw2'),
    'report': ('.pdf', '.txt', '.csv', '.doc', '.docx', '.odt', '.xlsx', '.rtf')}
JUNK = ('thumbs.db', 'desktop.ini', '.ds_store')
MAX_FILES = 5000
MAX_DEPTH = 8
# Con rutas más largas, muchos programas de Windows no abren el archivo.
MAX_PATH = 250
BLOCK = 1024 * 1024
COVER_LIMIT = 100 * 1024 * 1024
TEXTS = (('title', 'Nombre de la captura', 200), ('author', 'Quién la hizo', 200), ('equipment', 'Equipo', 300),
         ('software', 'Programa y versión', 200), ('notes', 'Observaciones', 4000), ('lights', 'Cómo se registró la luz', 300),
         ('face', 'Cara registrada', 200))
CHOICES = {'scaleUnit': ('', 'mm', 'cm', 'm'), 'lightMethod': ('', 'dome', 'spheres', 'other')}
LIGHT_NAMES = {'': '', 'dome': 'Domo de luces', 'spheres': 'Esferas reflectantes', 'other': 'Otro método'}
NUMBERS = (('photos', 'Número de fotografías', True), ('scale', 'Longitud de la escala', False), ('error', 'Error (mm)', False))
ONLY = {'photogrammetry': ('scale', 'scaleUnit', 'error'), 'rti': ('lightMethod', 'lights', 'face')}


def initialize(con):
    for statement in (
            'CREATE TABLE IF NOT EXISTS capture_sets(id TEXT PRIMARY KEY,record_id TEXT NOT NULL REFERENCES records(id),method TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,cover TEXT NOT NULL DEFAULT \'\',voided TEXT NOT NULL DEFAULT \'\')',
            'CREATE TABLE IF NOT EXISTS capture_files(id TEXT PRIMARY KEY,capture_id TEXT NOT NULL REFERENCES capture_sets(id),path TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,bytes INTEGER NOT NULL,sha256 TEXT NOT NULL,added_at TEXT NOT NULL,voided TEXT NOT NULL DEFAULT \'\')',
            'CREATE TABLE IF NOT EXISTS capture_events(id INTEGER PRIMARY KEY,capture_id TEXT NOT NULL,at TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL)',
            'CREATE TABLE IF NOT EXISTS capture_folder(id INTEGER PRIMARY KEY CHECK(id=1),name TEXT NOT NULL)',
            'CREATE INDEX IF NOT EXISTS capture_sets_record ON capture_sets(record_id)',
            'CREATE INDEX IF NOT EXISTS capture_files_set ON capture_files(capture_id)'):
        con.execute(statement)


def exists(con):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='capture_folder'").fetchone())


# --- Carpeta de archivos ----------------------------------------------------

def folder_name(con, database):
    """Nombre de la carpeta junto al inventario; no cambia aunque después se renombre el inventario."""
    row = con.execute('SELECT name FROM capture_folder WHERE id=1').fetchone()
    name = row[0] if row else Path(database).stem + ' - capturas'
    if not name.strip() or name in ('.', '..') or any(c in name for c in '/\\:'):
        raise ValueError('La carpeta de capturas registrada no es válida.')
    return name


def is_link(path):
    """Enlace simbólico o punto de reanálisis (por ejemplo, una unión de Windows)."""
    info = os.lstat(path)
    if not getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0):
        return stat.S_ISLNK(info.st_mode)
    # OneDrive y la deduplicación usan otras marcas y sí son archivos normales.
    return getattr(info, 'st_reparse_tag', 0) in (0xA000000C, 0xA0000003)


def root_of(con, database, create=False):
    root = Path(database).resolve().parent / folder_name(con, database)
    if create:
        root.mkdir(exist_ok=True)
    if os.path.lexists(root) and (is_link(root) or not root.is_dir()):
        raise ValueError('La carpeta de capturas no es una carpeta normal. Revísala antes de continuar.')
    return root


def located(root, relative):
    """Ruta real de un archivo guardado, sin salir nunca de la carpeta de capturas."""
    parts = PurePosixPath(relative).parts
    if not parts or PurePosixPath(relative).is_absolute() or any(p in ('..', '.') or ':' in p or '\\' in p for p in parts):
        raise ValueError('La ruta de un archivo de captura no es válida.')
    path = root.joinpath(*parts)
    if root.is_dir() and not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('La ruta de un archivo de captura no es válida.')
    return path


def kind_of(name):
    suffix = Path(name).suffix.lower()
    return next((k for k, values in SUFFIXES.items() if suffix in values), 'other')


def slug(value, limit=24):
    plain = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode()
    return ('-'.join(''.join(c if c.isalnum() else ' ' for c in plain).split())[:limit].strip('-')) or 'material'


# --- Lectura de lo elegido --------------------------------------------------

def chosen(values):
    """Lista [(origen, ruta relativa)] de archivos sueltos o de una carpeta con sus subcarpetas."""
    sources = values.get('sources') or []; folder = values.get('folder') or ''
    if not isinstance(sources, list) or any(not isinstance(s, str) for s in sources) or not isinstance(folder, str):
        raise ValueError('La selección de archivos no es válida.')
    found = []
    for text in sources:
        path = Path(text)
        if not path.is_file() or is_link(path):
            raise ValueError(f'No se puede leer «{path.name}». Elige archivos locales, sin enlaces.')
        found.append((path, path.name))
    if folder:
        base = Path(folder)
        if not base.is_dir() or is_link(base):
            raise ValueError('Elige una carpeta local, sin enlaces.')
        walk_folder(base, base, 1, found)
    found = [(p, r) for p, r in found if p.name.lower() not in JUNK]
    if len(found) > MAX_FILES:
        raise ValueError(f'La selección supera {MAX_FILES} archivos.')
    if (sources or folder) and not found:
        raise ValueError('No hay archivos en lo que elegiste.')
    seen = set()
    for _, relative in found:
        if relative.casefold() in seen:
            raise ValueError(f'Elegiste dos archivos con el mismo nombre: «{relative}». Ponlos en una carpeta y elige la carpeta.')
        seen.add(relative.casefold())
    return found


def walk_folder(base, current, level, found):
    if level > MAX_DEPTH:
        raise ValueError('La carpeta tiene demasiadas subcarpetas, una dentro de otra.')
    with os.scandir(current) as entries:
        for entry in sorted(entries, key=lambda e: e.name.casefold()):
            path = Path(entry.path)
            if is_link(path):
                raise ValueError(f'«{entry.name}» es un enlace. Elige una carpeta sin enlaces.')
            if entry.is_dir():
                walk_folder(base, path, level + 1, found)
            elif entry.is_file():
                found.append((path, path.relative_to(base).as_posix()))
            if len(found) > MAX_FILES:
                raise ValueError(f'La carpeta supera {MAX_FILES} archivos.')


def mark_of(path):
    info = path.stat()
    return info.st_size, info.st_mtime_ns


def digest(path, request, report=None):
    from inventory_worker import cancelled
    found = hashlib.sha256()
    with path.open('rb') as stream:
        while block := stream.read(BLOCK):
            cancelled(request); found.update(block)
            if report:
                report(len(block))
    return found.hexdigest()


class Progress:
    """Avisa como mucho dos veces por segundo, también para que el programa sepa que sigue vivo."""
    def __init__(self, total, message):
        self.total = max(1, total); self.message = message; self.done = 0; self.last = 0

    def __call__(self, amount):
        from inventory_worker import progress
        self.done += amount
        if time.monotonic() - self.last >= .5:
            self.last = time.monotonic(); progress(min(1, self.done / self.total), self.message)


def copy_in(root, target, files, request):
    """Copia verificada a una carpeta provisional. Devuelve lo copiado, sin dejar nada en su sitio final."""
    from inventory_worker import cancelled
    marks = [mark_of(p) for p, _ in files]; total = sum(m[0] for m in marks)
    if shutil.disk_usage(root).free < total + 64 * BLOCK:
        raise ValueError('No hay espacio suficiente en el disco de destino para copiar estos archivos.')
    for _, relative in files:
        if len(str(target / relative)) > MAX_PATH:
            raise ValueError(f'La ruta de «{relative}» quedaría demasiado larga. Acorta los nombres o usa una carpeta más cerca de la raíz del disco.')
    staging = root / ('.parcial-' + uuid.uuid4().hex[:12]); staging.mkdir()
    report = Progress(total * 2, 'Copiando y comprobando archivos…'); copied = []
    try:
        for (source, relative), mark in zip(files, marks):
            cancelled(request)
            destination = staging / relative; destination.parent.mkdir(parents=True, exist_ok=True)
            found = hashlib.sha256()
            with source.open('rb') as origin, destination.open('xb') as stream:
                while block := origin.read(BLOCK):
                    cancelled(request); found.update(block); stream.write(block); report(len(block))
                stream.flush(); os.fsync(stream.fileno())
            if mark_of(source) != mark:
                raise ValueError(f'«{source.name}» cambió durante la copia. Espera a que termine el otro programa y vuelve a intentarlo.')
            sha = found.hexdigest()
            # Se vuelve a leer la copia: así se detecta un disco o una memoria que escribe mal.
            if digest(destination, request, report) != sha:
                raise ValueError(f'La copia de «{source.name}» no coincide con el original. Revisa el disco.')
            copied.append({'relative': relative, 'name': source.name, 'bytes': mark[0], 'sha256': sha})
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True); raise
    return staging, copied


def arrange(root, base, copied, old):
    """Decide dónde queda cada archivo: (nuevos, ya presentes). Lo guardado nunca se reemplaza.

    Si algún nombre ya existe con otro contenido, el lote completo va a otra subcarpeta:
    un modelo encuentra sus texturas por el nombre y no puede quedar repartido.
    """
    known = {path.casefold(): (identifier, size, sha) for identifier, path, size, sha, _ in old}; number = 1
    while True:
        batch = base if number == 1 else f'{base}/v{number}'; fresh = []; present = []; clash = False
        for item in copied:
            path = f"{batch}/{item['relative']}"; row = known.get(path.casefold())
            state = state_of(root, path, item['bytes'])
            if row is None and state == 'missing':
                fresh.append({**item, 'path': path, 'id': ''})
            elif row and row[2] == item['sha256'] and state == 'missing':
                # Estaba registrado y faltaba en el disco: se repone.
                fresh.append({**item, 'path': path, 'id': row[0]})
            elif row and row[2] == item['sha256'] and state == 'ok':
                present.append(row[0])
            else:
                clash = True; break
        if not clash:
            return fresh, present
        number += 1


# --- Datos de la captura ----------------------------------------------------

def fields_of(method, values):
    from inventory_lab import text_of
    data = {}
    for key, label, limit in TEXTS:
        data[key] = text_of(values, key, label, limit)
    for key, allowed in CHOICES.items():
        data[key] = text_of(values, key, 'Opción', 20)
        if data[key] not in allowed:
            raise ValueError('Una opción de la captura no es válida.')
    data['date'] = text_of(values, 'date', 'Fecha', 20)
    if data['date']:
        try:
            data['date'] = date.fromisoformat(data['date']).isoformat()
        except ValueError:
            raise ValueError('Escribe la fecha como AAAA-MM-DD.')
    for key, label, whole in NUMBERS:
        data[key] = number_of(values.get(key), label, whole)
    if (data['scale'] is None) != (not data['scaleUnit']):
        raise ValueError('La escala necesita su longitud y su unidad; completa las dos o deja las dos vacías.')
    other = ONLY['rti' if method == 'photogrammetry' else 'photogrammetry']
    for key in other:
        data[key] = None if key in ('scale', 'error') else ''
    return data


def number_of(value, label, whole):
    if value is None or not str(value).strip():
        return None
    try:
        number = float(str(value).strip().replace(',', '.'))
    except ValueError:
        raise ValueError(f'{label}: escribe sólo un número.')
    if isinstance(value, bool) or not 0 <= number < 1e9 or (whole and number != int(number)):
        raise ValueError(f'{label}: escribe un número válido.')
    return int(number) if whole else number


def capture_of(con, values):
    from inventory_lab import text_of
    identifier = text_of(values, 'capture', 'Captura', 64, True)
    row = con.execute('SELECT id,record_id,method,data,created_at,updated_at,cover,voided FROM capture_sets WHERE id=?', (identifier,)).fetchone()
    if not row:
        raise ValueError('No se encuentra esa captura en el inventario.')
    return row


def log(con, capture, action, detail):
    from inventory_worker import stamp
    con.execute('INSERT INTO capture_events(capture_id,at,action,detail) VALUES(?,?,?,?)', (capture, stamp(), action, json.dumps(detail, ensure_ascii=False)))


def save(request, values):
    """Crea o corrige una captura y agrega archivos. Copia primero; sólo después escribe en el inventario."""
    from inventory_forms import initialize as prepare, sync_labels
    from inventory_lab import text_of, title
    from inventory_worker import database, cancelled, stamp
    files = chosen(values); path = request['database']
    with database(path) as con:
        with con:
            prepare(con); sync_labels(con)
        if values.get('capture'):
            row = capture_of(con, values); identifier, rid, method = row[:3]; before = json.loads(row[3])
            if row[7]:
                raise ValueError('Esta captura está retirada. Recupérala antes de cambiarla.')
        else:
            identifier = str(uuid.uuid4()); before = None
            rid = text_of(values, 'record', 'Registro', 256, True); method = text_of(values, 'method', 'Tipo de captura', 20, True)
            if method not in METHODS:
                raise ValueError('Elige fotogrametría o RTI.')
            if not con.execute('SELECT 1 FROM records WHERE id=?', (rid,)).fetchone():
                raise ValueError('No se encuentra el material de esta captura.')
        data = fields_of(method, values)
        root = root_of(con, path); old = con.execute('SELECT id,path,bytes,sha256,voided FROM capture_files WHERE capture_id=?', (identifier,)).fetchall()
        base = old[0][1].split('/')[0] if old else slug(METHODS[method] + ' ' + title(con, rid)) + '-' + identifier[:8]
    created = False; staging = None; copied = []; present = []; moved = []
    try:
        if files:
            created = not root.exists(); root.mkdir(exist_ok=True)
            staging, copied = copy_in(root, root / base / 'v99', files, request)
            copied, present = arrange(root, base, copied, old)
            for item in copied:
                cancelled(request); final = located(root, item['path']); final.parent.mkdir(parents=True, exist_ok=True)
                os.rename(staging / item['relative'], final); moved.append(final)
        cancelled(request)
        with database(path) as con, con:
            con.execute('INSERT OR IGNORE INTO capture_folder VALUES(1,?)', (root.name,))
            if before is None:
                con.execute('INSERT INTO capture_sets(id,record_id,method,data,created_at,updated_at) VALUES(?,?,?,?,?,?)',
                            (identifier, rid, method, json.dumps(data, ensure_ascii=False), stamp(), stamp()))
                log(con, identifier, 'create', {'data': data, 'files': len(copied)})
            else:
                con.execute('UPDATE capture_sets SET data=?,updated_at=? WHERE id=?', (json.dumps(data, ensure_ascii=False), stamp(), identifier))
                if data != before or files:
                    log(con, identifier, 'update', {'before': before, 'data': data, 'files': len(copied)})
            con.executemany('INSERT INTO capture_files(id,capture_id,path,name,kind,bytes,sha256,added_at) VALUES(?,?,?,?,?,?,?,?)',
                            [(str(uuid.uuid4()), identifier, c['path'], c['name'], kind_of(c['name']), c['bytes'], c['sha256'], stamp()) for c in copied if not c['id']])
            con.executemany("UPDATE capture_files SET voided='' WHERE id=?", [(i,) for i in (*present, *(c['id'] for c in copied if c['id']))])
            choose_cover(con, identifier)
    except BaseException:
        # Sólo se retira lo que esta misma operación copió; los originales siguen en su sitio.
        for final in moved:
            final.unlink(missing_ok=True)
        for final in moved:
            drop_empty(final.parent, root)
        if staging:
            shutil.rmtree(staging, ignore_errors=True)
        if created:
            drop_empty(root, root.parent)
        raise
    if staging:
        shutil.rmtree(staging, ignore_errors=True)
    return {'capture': identifier, 'record': rid, 'copied': len(copied), 'repeated': len(files) - len(copied)}


def drop_empty(folder, stop):
    while folder != stop and folder.is_relative_to(stop):
        try:
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent


def choose_cover(con, identifier):
    """Miniatura inicial: una vista previa si la hay; si no, una fotografía que no sea textura."""
    if con.execute('SELECT cover FROM capture_sets WHERE id=?', (identifier,)).fetchone()[0]:
        return
    from inventory_explorer import PHOTO_SUFFIXES
    rows = [(i, n.lower(), b) for i, n, b in con.execute("SELECT id,name,bytes FROM capture_files WHERE capture_id=? AND kind='photo' AND voided='' ORDER BY rowid", (identifier,))]
    rows = [r for r in rows if r[1].endswith(PHOTO_SUFFIXES) and r[2] <= COVER_LIMIT]
    named = [r for r in rows if any(w in r[1] for w in ('preview', 'vista', 'miniatura', 'thumb', 'captura', 'screenshot', 'portada'))]
    plain = [r for r in rows if not any(w in r[1] for w in ('text', 'normal', 'diffuse', 'albedo', 'ambient', '_ao', 'occlusion', 'mask'))]
    if named or plain:
        con.execute('UPDATE capture_sets SET cover=? WHERE id=?', ((named or plain)[0][0], identifier))


def set_cover(con, values):
    from inventory_explorer import PHOTO_SUFFIXES
    row = capture_of(con, values); file = str(values.get('file') or '')
    found = con.execute("SELECT name,bytes FROM capture_files WHERE id=? AND capture_id=? AND voided=''", (file, row[0])).fetchone()
    if not found or not found[0].lower().endswith(PHOTO_SUFFIXES):
        raise ValueError('Elige una imagen de esta captura.')
    if found[1] > COVER_LIMIT:
        raise ValueError('Esa imagen supera 100 MB. Elige otra como miniatura.')
    con.execute('UPDATE capture_sets SET cover=? WHERE id=?', (file, row[0])); log(con, row[0], 'cover', {'file': file})
    return row[1]


def retire(con, values):
    """Retira o recupera una captura o uno de sus archivos. En el disco no se borra nada."""
    from inventory_lab import text_of
    from inventory_worker import stamp
    row = capture_of(con, values); back = values.get('restore') is True; file = str(values.get('file') or '')
    reason = text_of(values, 'reason', 'Motivo', 500, not back); mark = '' if back else json.dumps({'at': stamp(), 'reason': reason}, ensure_ascii=False)
    if file:
        if not con.execute('SELECT 1 FROM capture_files WHERE id=? AND capture_id=?', (file, row[0])).fetchone():
            raise ValueError('No se encuentra ese archivo en la captura.')
        con.execute('UPDATE capture_files SET voided=? WHERE id=?', (mark, file))
        if not back and row[6] == file:
            con.execute("UPDATE capture_sets SET cover='' WHERE id=?", (row[0],))
        choose_cover(con, row[0])
    else:
        con.execute('UPDATE capture_sets SET voided=? WHERE id=?', (mark, row[0]))
    log(con, row[0], 'restore' if back else 'void', {'file': file, 'reason': reason})
    return row[1]


# --- Consulta ---------------------------------------------------------------

def state_of(root, relative, size):
    """Revisión rápida, sin leer el contenido."""
    try:
        path = located(root, relative); info = os.lstat(path)
    except (OSError, ValueError):
        return 'missing'
    return 'ok' if stat.S_ISREG(info.st_mode) and info.st_size == size else 'changed'


def counts_of(con, ids):
    found = {}
    for start in range(0, len(ids), 500):
        part = ids[start:start + 500]
        for rid, method, n in con.execute("SELECT record_id,method,COUNT(*) FROM capture_sets WHERE voided='' AND record_id IN (%s) GROUP BY record_id,method" % ','.join('?' * len(part)), part):
            found.setdefault(rid, {})[method] = n
    return found


def describe(data):
    """Datos registrados, listos para mostrar; lo vacío no aparece."""
    scale = '' if data.get('scale') is None else f"{data['scale']:g} {data['scaleUnit']}"
    rows = (('Fecha', data.get('date')), ('Quién la hizo', data.get('author')), ('Equipo', data.get('equipment')), ('Programa', data.get('software')),
            ('Fotografías', data.get('photos')), ('Escala', scale), ('Error (mm)', '' if data.get('error') is None else f"{data['error']:g}"),
            ('Método de luz', LIGHT_NAMES.get(data.get('lightMethod') or '', '')), ('Luces', data.get('lights')), ('Cara registrada', data.get('face')),
            ('Observaciones', data.get('notes')))
    return [{'label': label, 'value': str(value)} for label, value in rows if value is not None and str(value).strip()]


def of_record(con, database, rid):
    """Capturas de un material con el estado de sus archivos."""
    from inventory_explorer import PHOTO_SUFFIXES
    root = root_of(con, database); order = list(KINDS); found = []
    for identifier, method, data, created, cover, voided in con.execute('SELECT id,method,data,created_at,cover,voided FROM capture_sets WHERE record_id=? ORDER BY voided<>\'\',rowid', (rid,)).fetchall():
        data = json.loads(data); files = []
        for fid, relative, name, kind, size, sha, gone in con.execute('SELECT id,path,name,kind,bytes,sha256,voided FROM capture_files WHERE capture_id=? ORDER BY rowid', (identifier,)).fetchall():
            files.append({'id': fid, 'path': relative, 'name': relative.split('/', 1)[1] if '/' in relative else name, 'kind': kind, 'kindName': KINDS.get(kind, kind), 'bytes': size, 'sha256': sha,
                          'state': state_of(root, relative, size), 'voided': json.loads(gone) if gone else None, 'image': name.lower().endswith(PHOTO_SUFFIXES)})
        files.sort(key=lambda f: (f['voided'] is not None, order.index(f['kind']) if f['kind'] in order else 9))
        active = [f for f in files if not f['voided']]
        found.append({'id': identifier, 'method': method, 'methodName': METHODS.get(method, method), 'title': data.get('title') or METHODS.get(method, method),
                      'data': data, 'facts': describe(data), 'at': created, 'cover': cover if any(f['id'] == cover and f['state'] == 'ok' for f in active) else '',
                      'voided': json.loads(voided) if voided else None, 'bytes': sum(f['bytes'] for f in active), 'fileCount': len(active),
                      'problems': sum(f['state'] != 'ok' for f in active), 'folder': files[0]['path'].split('/')[0] if files else '',
                      'kinds': [{'kind': k, 'name': n, 'count': c} for k, n in KINDS.items() if (c := sum(f['kind'] == k for f in active))],
                      # La ficha muestra los principales; un RTI puede traer cientos de fotografías.
                      'files': files[:200], 'hidden': max(0, len(files) - 200)})
    return {'root': root.name, 'available': root.is_dir(), 'sets': found}


def cover_content(con, database, identifier):
    """Imagen de una captura con su huella comprobada: (nombre, sha256, contenido, fecha)."""
    row = con.execute("SELECT name,sha256,path,bytes,added_at FROM capture_files WHERE id=? AND voided=''", (identifier,)).fetchone()
    if not row:
        raise ValueError('La imagen no está en este inventario.')
    path = located(root_of(con, database), row[2])
    if not path.is_file() or is_link(path):
        raise ValueError('Falta el archivo de esta imagen en la carpeta de capturas.')
    if row[3] > COVER_LIMIT or path.stat().st_size != row[3]:
        raise ValueError('La imagen cambió desde que se guardó. Recupera un respaldo.')
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != row[1]:
        raise ValueError('La imagen cambió desde que se guardó. Recupera un respaldo.')
    return row[0], row[1], content, row[4]


def verify(request, values):
    """Relee los archivos de una captura y compara su huella con la guardada."""
    from inventory_worker import database, cancelled
    with database(request['database']) as con:
        row = capture_of(con, values); root = root_of(con, request['database'])
        files = con.execute("SELECT path,bytes,sha256 FROM capture_files WHERE capture_id=? AND voided='' ORDER BY rowid", (row[0],)).fetchall()
    report = Progress(sum(f[1] for f in files), 'Comprobando archivos…'); missing = []; changed = []
    for relative, size, sha in files:
        cancelled(request); state = state_of(root, relative, size); name = relative.split('/', 1)[-1]
        if state == 'missing':
            missing.append(name)
        elif state == 'changed' or digest(located(root, relative), request, report) != sha:
            changed.append(name)
    return {'capture': row[0], 'record': row[1], 'checked': len(files), 'missing': missing[:50], 'changed': changed[:50],
            'missingCount': len(missing), 'changedCount': len(changed)}


def backup_folder(output):
    return output.parent / (output.stem + ' - capturas')


def backup_files(copy, database, output, request):
    """Copia las capturas registradas junto al respaldo `copy`, ya completo. Incluye las retiradas.

    Un archivo que falta o cambió no impide respaldar lo demás, pero se informa.
    """
    rows = copy.execute('SELECT path,sha256 FROM capture_files ORDER BY rowid').fetchall() if exists(copy) else []
    result = {'files': 0, 'missing': [], 'changed': [], 'missingCount': 0, 'changedCount': 0, 'folder': ''}
    if not rows:
        return result
    root = root_of(copy, database); target = backup_folder(output); files = []; missing = []; expected = dict(rows)
    for relative, _ in rows:
        try:
            path = located(root, relative); info = os.lstat(path)
            if not stat.S_ISREG(info.st_mode) or is_link(path):
                raise ValueError
            files.append((path, relative))
        except (OSError, ValueError):
            missing.append(relative)
    result.update(missing=missing[:50], missingCount=len(missing))
    if files:
        try:
            staging, copied = copy_in(output.parent, target, files, request)
        except OSError as exc:
            raise ValueError('No se pudieron copiar las fotogrametrías y RTI. Revisa el disco de destino y sus permisos.') from exc
        try:
            with copy:
                # El respaldo usa su propia carpeta: nunca comparte archivos con el inventario original.
                copy.execute('INSERT INTO capture_folder VALUES(1,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name', (target.name,))
            os.rename(staging, target)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True); raise
        changed = [c['relative'] for c in copied if expected[c['relative']] != c['sha256']]
        result.update(files=len(copied), folder=str(target), changed=changed[:50], changedCount=len(changed))
    return result


def backup_note(found):
    """Resumen para la persona; vacío si el inventario no tiene capturas."""
    if not found['files'] and not found['missingCount']:
        return ''
    note = f"Respaldo listo con {found['files']} archivos de fotogrametría y RTI."
    if found['files']:
        note += f" Guarda juntos el .ahinv y la carpeta «{Path(found['folder']).name}»."
    problems = [f"faltan {found['missingCount']}: " + ', '.join(p.split('/')[-1] for p in found['missing'][:3]) if found['missingCount'] else '',
                f"cambiaron {found['changedCount']}: " + ', '.join(p.split('/')[-1] for p in found['changed'][:3]) if found['changedCount'] else '']
    problems = [p for p in problems if p]
    return note + (' ATENCIÓN: ' + '; '.join(problems) + '. Búscalos en otro respaldo.' if problems else '')


def export_sheets(con, database):
    """Hojas propias para el Excel; no toca los formularios MNCR."""
    if not exists(con):
        return []
    from inventory_lab import title
    root = root_of(con, database); sets = []; files = []
    states = {'ok': 'Presente', 'missing': 'Falta el archivo', 'changed': 'Cambió de tamaño'}
    for identifier, rid, method, data, voided in con.execute('SELECT id,record_id,method,data,voided FROM capture_sets ORDER BY rowid').fetchall():
        d = json.loads(data); name = title(con, rid); mark = json.loads(voided)['reason'] if voided else ''
        own = con.execute('SELECT path,kind,bytes,sha256,voided FROM capture_files WHERE capture_id=? ORDER BY rowid', (identifier,)).fetchall()
        sets.append([rid, name, METHODS.get(method, method), d.get('title'), d.get('date'), d.get('author'), d.get('equipment'), d.get('software'), d.get('photos'),
                     d.get('scale'), d.get('scaleUnit'), d.get('error'), LIGHT_NAMES.get(d.get('lightMethod') or '', ''), d.get('lights'), d.get('face'), d.get('notes'),
                     sum(not f[4] for f in own), 'Sí' if voided else 'No', mark])
        files += [[rid, name, METHODS.get(method, method), root.name + '/' + p, KINDS.get(k, k), b, s, states[state_of(root, p, b)], 'Sí' if g or voided else 'No'] for p, k, b, s, g in own]
    if not sets:
        return []
    return [('Capturas - 3D y RTI', ['Registro', 'Material', 'Tipo', 'Nombre', 'Fecha', 'Quién la hizo', 'Equipo', 'Programa', 'Fotografías', 'Escala', 'Unidad', 'Error (mm)',
                                     'Método de luz', 'Luces', 'Cara', 'Observaciones', 'Archivos', 'Retirada', 'Motivo'], sets),
            *([('Capturas - Archivos', ['Registro', 'Material', 'Tipo', 'Archivo', 'Clase', 'Bytes', 'SHA-256', 'Estado', 'Retirado'], files[:1_000_000])] if files else [])]


def dispatch(request):
    from inventory_forms import initialize as prepare
    from inventory_worker import database, cancelled
    op = request['op']; values = request.get('values', {})
    if not isinstance(values, dict):
        raise ValueError('Parámetros de captura inválidos.')
    cancelled(request)
    if op == 'captures.save':
        result = save(request, values)
    elif op == 'captures.verify':
        result = verify(request, values)
    elif op in ('captures.cover', 'captures.retire'):
        with database(request['database']) as con, con:
            prepare(con)
            result = {'record': (set_cover if op == 'captures.cover' else retire)(con, values)}
    else:
        raise ValueError('Operación de capturas no compatible.')
    return {'captures': result}
