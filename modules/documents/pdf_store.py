"""Almacén PDF local: originales conservados, salidas únicas y bitácora encadenada."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import uuid
import zipfile
import tempfile
import errno
from contextlib import closing

MAX_FILE = 256 * 1024 * 1024
WARNING = ('Uso personal y de bajo riesgo. Las marcas de firma no verifican identidad ni son firmas '
           'cualificadas. Revisa el resultado antes de compartirlo. No uses este flujo para trámites regulados.')


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe_name(value):
    value = re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', str(value)).strip(' .')
    suffix=Path(value).suffix
    if not re.fullmatch(r'\.[A-Za-z0-9]{1,10}',suffix):suffix=''
    stem=value[:-len(suffix)] if suffix else value
    if not stem or stem.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:
        stem = 'documento'
    return stem[:100-len(suffix)].rstrip(' .')+suffix


def publish_new(temporary, target):
    """Publica sin sobrescribir; Windows también admite unidades sin enlaces duros, como exFAT."""
    if os.name=='nt':
        os.rename(temporary,target)
        return
    try:
        os.link(temporary,target)
    except OSError as exc:
        if exc.errno not in (errno.EPERM,errno.EXDEV,errno.ENOTSUP,errno.EOPNOTSUPP):raise
        created=False
        try:
            with Path(target).open('xb') as dst:
                created=True
                with Path(temporary).open('rb') as src:shutil.copyfileobj(src,dst,1024*1024)
            if sha(target)!=sha(temporary):raise ValueError('La copia publicada no coincide con su hash.')
        except Exception:
            if created:Path(target).unlink(missing_ok=True)
            raise


class Store:
    def __init__(self, root):
        raw = Path(root).expanduser().absolute()
        if any(p.is_symlink() or (hasattr(p,'is_junction') and p.is_junction()) for p in [raw,*raw.parents]):
            raise ValueError('El almacén no admite enlaces de directorio.')
        raw.mkdir(parents=True, exist_ok=True)
        self.root = raw.resolve()
        marker = self.root / 'pdf-store.json'
        if marker.is_symlink() or (self.root/'catalog.sqlite').is_symlink():
            raise ValueError('Los archivos de control del almacén no admiten enlaces.')
        if not marker.exists():
            if any(self.root.iterdir()):
                raise ValueError('Selecciona una carpeta vacía para crear el almacén PDF.')
            marker.write_text(canonical({'schemaVersion':1,'id':uuid.uuid4().hex}), encoding='utf-8')
        if json.loads(marker.read_text(encoding='utf-8')).get('schemaVersion') != 1:
            raise ValueError('Versión del almacén no compatible.')
        self.db = sqlite3.connect(self.root / 'catalog.sqlite', timeout=2)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,
          relative TEXT NOT NULL UNIQUE,sha256 TEXT NOT NULL,bytes INTEGER NOT NULL,created TEXT NOT NULL,
          expires TEXT,state TEXT NOT NULL DEFAULT 'available',parents TEXT NOT NULL,details TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,at TEXT NOT NULL,action TEXT NOT NULL,
          payload TEXT NOT NULL,previous TEXT NOT NULL,hash TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append-only'); END;
        CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append-only'); END;
        CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,document TEXT NOT NULL,body TEXT NOT NULL,sealed TEXT);
        CREATE TABLE IF NOT EXISTS consents(session TEXT NOT NULL,signer TEXT NOT NULL,body TEXT NOT NULL,
          PRIMARY KEY(session,signer),FOREIGN KEY(session) REFERENCES sessions(id));
        ''')
        self.db.commit()
        self.pending = []
        for name in ('originals','outputs','previews','invitations'):
            folder = self.root / name
            if folder.is_symlink():
                raise ValueError('El almacén contiene una carpeta enlazada.')
            folder.mkdir(exist_ok=True)

    def close(self):
        self.db.close()

    def __enter__(self):
        try:
            self.db.execute('BEGIN IMMEDIATE')
            self.verify_log()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, typ, value, tb):
        if typ:
            self.db.rollback()
            for path in self.pending:
                if path.is_file() and path.parent in [self.root/n for n in ('originals','outputs','previews','invitations')]:
                    path.chmod(stat.S_IWRITE | stat.S_IREAD)
                    path.unlink()
            try:
                self.event('operation.failed', {'error':str(value)[:1000],'operation':getattr(self,'operation','unknown'),'outcome':'cancelled' if issubclass(typ,InterruptedError) else 'failed'})
                self.db.commit()
            except Exception:
                self.db.rollback()
        else:
            self.db.commit()
        self.close()

    def event(self, action, payload):
        last = self.db.execute('SELECT hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
        previous = last[0] if last else '0'*64
        at = utc()
        body = canonical(payload)
        digest = hashlib.sha256(canonical([at, action, payload, previous]).encode()).hexdigest()
        self.db.execute('INSERT INTO events(at,action,payload,previous,hash) VALUES(?,?,?,?,?)', (at, action, body, previous, digest))
        return digest

    def verify_log(self):
        previous = '0'*64
        count = 0
        for row in self.db.execute('SELECT * FROM events ORDER BY seq'):
            expected = hashlib.sha256(canonical([row['at'],row['action'],json.loads(row['payload']),previous]).encode()).hexdigest()
            if row['previous'] != previous or row['hash'] != expected:
                raise ValueError('La cadena del historial no coincide; restaura una copia verificada.')
            previous = expected
            count += 1
        return {'events':count,'head':previous}

    def path(self, row, allow_expired=False):
        if row['state'] != 'available':
            raise ValueError('El archivo fue eliminado del almacén.')
        if not allow_expired and row['expires'] and row['expires'] <= utc():
            raise ValueError('El archivo ha caducado. Puedes respaldarlo o eliminarlo; no se exportará.')
        path = self.root / row['relative']
        if path.is_symlink() or not path.resolve().is_relative_to(self.root) or not path.is_file():
            raise ValueError('Archivo del almacén no disponible; revisa la unidad o el respaldo.')
        if sha(path) != row['sha256']:
            raise ValueError('El hash del archivo cambió. No se procesará una copia alterada.')
        return path

    def get(self, ident):
        row = self.db.execute('SELECT * FROM documents WHERE id=?', (ident,)).fetchone()
        if row is None:
            raise ValueError('Documento no encontrado en este almacén.')
        result=dict(row);result['isPdf']=self.is_pdf(result)
        return result

    def is_pdf(self,row):
        if Path(row['name']).suffix.lower()=='.pdf':return True
        if row['state']!='available':return False
        # Versiones anteriores cortaban la extensión de nombres largos. Sólo se lee la cabecera dentro del almacén.
        path=self.root/row['relative']
        if path.is_symlink() or not path.resolve().is_relative_to(self.root):return False
        try:
            with path.open('rb') as stream:return b'%PDF-' in stream.read(1024)
        except OSError:return False

    def listing(self):
        rows = [dict(r) for r in self.db.execute("SELECT * FROM documents WHERE kind!='preview' ORDER BY created DESC LIMIT 1000")]
        for row in rows:
            row['isPdf']=self.is_pdf(row)
            row['expired'] = bool(row['expires'] and row['expires'] <= utc())
            row['details'] = json.loads(row['details'])
        return rows

    def reserve(self, name, kind='output'):
        ident = uuid.uuid4().hex
        folder = {'original':'originals','preview':'previews','invitation':'invitations'}.get(kind,'outputs')
        path = self.root / folder / (utc()[:19].replace(':','').replace('-','') + '-' + ident + '-' + safe_name(name))
        self.pending.append(path)
        return ident, path

    def register(self, reserved, name, kind='output', parents=(), details=None, expires=None):
        ident, path = reserved
        if not path.is_file() or path.stat().st_size > MAX_FILE:
            raise ValueError('El resultado excede 256 MB o no se pudo escribir.')
        if expires:
            parsed = datetime.fromisoformat(expires)
            if parsed.tzinfo is None or parsed <= datetime.now(timezone.utc):
                raise ValueError('La caducidad debe indicar una fecha futura con zona horaria.')
            expires = parsed.astimezone(timezone.utc).isoformat(timespec='microseconds')
        self.db.execute('INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (ident,safe_name(name),kind,path.relative_to(self.root).as_posix(),sha(path),path.stat().st_size,utc(),expires,'available',canonical(list(parents)),canonical(details or {})))
        path.chmod(stat.S_IREAD | (stat.S_IRGRP | stat.S_IROTH if os.name != 'nt' else 0))
        row = self.get(ident)
        self.event('document.created', {'id':ident,'sha256':row['sha256'],'kind':kind,'parents':list(parents),'expires':expires})
        return row

    def import_file(self, source):
        path = Path(source).absolute()
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_FILE or path.suffix.lower() not in ('.pdf','.doc','.docx','.odt','.xlsx','.xls','.ods','.pptx','.ppt','.odp'):
            raise ValueError('Selecciona un PDF o documento Office local, sin enlaces, de hasta 256 MB.')
        if path.resolve().is_relative_to(self.root):
            raise ValueError('Selecciona el documento ya registrado desde la lista del almacén.')
        before = sha(path)
        reserved = self.reserve(path.name,'original')
        with path.open('rb') as original, reserved[1].open('xb') as output:
            shutil.copyfileobj(original,output,1024*1024)
        if before != sha(reserved[1]) or before != sha(path):
            raise ValueError('El original cambió durante la importación. Intenta de nuevo.')
        return self.register(reserved,path.name,'original', details={'sourceName':safe_name(path.name)})

    def export(self, ident, directory):
        row = self.get(ident)
        source = self.path(row)
        directory = Path(directory).resolve()
        if not directory.is_dir() or directory.is_relative_to(self.root):
            raise ValueError('Elige una carpeta de exportación fuera del almacén.')
        filename=Path(row['relative']).name
        if row['isPdf'] and not filename.lower().endswith('.pdf'):filename+='.pdf'
        target = directory / filename
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(prefix='.archaeohub-export-',suffix='.tmp',dir=directory,delete=False) as dst:
                temporary=Path(dst.name)
                with source.open('rb') as src:shutil.copyfileobj(src,dst,1024*1024)
            if sha(temporary) != row['sha256']:
                raise ValueError('La copia exportada no coincide.')
            # El enlace se crea de forma exclusiva y se retira el nombre temporal; no comparte bytes con el original.
            publish_new(temporary,target)
        except Exception:
            self.event('delivery.failed',{'document':ident,'sha256':row['sha256'],'outcome':'failed'})
            raise
        finally:
            if temporary is not None:temporary.unlink(missing_ok=True)
        self.event('delivery.exported',{'document':ident,'sha256':row['sha256'],'outcome':'saved-to-user-folder'})
        return str(target)

    def delete(self, ident, confirmation):
        if confirmation != 'DELETE':
            raise ValueError('Confirma el borrado del archivo administrado. El original externo se conserva.')
        row = self.get(ident)
        path = self.path(row,allow_expired=True)
        # La bitácora conserva el hash incluso después de retirar los bytes del almacén.
        path.chmod(stat.S_IWRITE | stat.S_IREAD)
        path.unlink()
        self.db.execute("UPDATE documents SET state='deleted' WHERE id=?",(ident,))
        self.event('document.deleted',{'document':ident,'sha256':row['sha256'],'scope':'managed-copy-only'})

    def backup(self, directory, progress=lambda **_:None, cancelled=lambda:False):
        directory = Path(directory).resolve()
        if not directory.is_dir() or directory.is_relative_to(self.root):
            raise ValueError('Elige una carpeta externa para el respaldo.')
        target = directory / ('ArchaeoHub-PDF-' + uuid.uuid4().hex + '.zip')
        temporary=directory/('.archaeohub-backup-'+uuid.uuid4().hex+'.tmp')
        self.event('backup.prepared',{'name':target.name,'outcome':'local-backup'})
        self.db.commit()
        self.db.execute('BEGIN')
        self.verify_log()
        # La transacción de lectura fija la instantánea y mantiene el bloqueo compartido durante la copia.
        # La copia SQLite evita respaldar una base a medio escribir.
        snapshot = self.root / ('snapshot-' + uuid.uuid4().hex + '.sqlite')
        try:
            with closing(sqlite3.connect(snapshot)) as out:
                self.db.backup(out)
            files = [(self.root/'pdf-store.json','pdf-store.json'),(snapshot,'catalog.sqlite')]
            rows=self.db.execute("SELECT * FROM documents WHERE state='available'").fetchall()
            if len(rows)>9997:raise ValueError('El respaldo admite hasta 9.997 archivos administrados por lote.')
            if sum(row['bytes'] for row in rows)+snapshot.stat().st_size>8*1024**3-8*1024**2:
                raise ValueError('El respaldo excede 8 GB. Exporta los documentos por lotes o separa tu trabajo en varios almacenes.')
            for index,row in enumerate(rows):
                if cancelled():raise InterruptedError('Respaldo cancelado. El almacén original se conservó.')
                progress(progress=.4*index/max(1,len(rows)),message=f'Verificando respaldo: {index+1} de {len(rows)}…')
                files.append((self.path(dict(row),allow_expired=True),row['relative']))
            manifest={}
            with zipfile.ZipFile(temporary,'x',compression=zipfile.ZIP_DEFLATED) as archive:
                for index,(path,name) in enumerate(files):
                    if cancelled():raise InterruptedError('Respaldo cancelado. No se publicó un ZIP incompleto.')
                    progress(progress=.4+.6*index/len(files),message=f'Copiando respaldo: {index+1} de {len(files)}…')
                    manifest[name]=sha(path)
                    archive.write(path,name)
                archive.writestr('backup-manifest.json',canonical(manifest))
            publish_new(temporary,target)
            return str(target)
        except Exception:
            raise
        finally:
            temporary.unlink(missing_ok=True)
            snapshot.unlink(missing_ok=True)


def restore(archive_path, destination):
    destination = Path(destination).absolute()
    if destination.exists():
        raise ValueError('Restaura en una carpeta nueva que no exista.')
    if any(p.is_symlink() for p in destination.parents):
        raise ValueError('El destino no admite enlaces.')
    with zipfile.ZipFile(archive_path) as archive:
        entries = archive.infolist()
        if len(entries)>10000 or sum(e.file_size for e in entries)>8*1024**3:
            raise ValueError('Respaldo demasiado grande.')
        names = [e.filename for e in entries]
        normalized=['/'.join(Path(name.replace('\\','/')).parts).casefold() for name in names]
        if len(normalized)!=len(set(normalized)):
            raise ValueError('Respaldo con rutas duplicadas.')
        for entry in entries:
            parts = Path(entry.filename.replace('\\','/')).parts
            if not parts or any(part in ('.','..') or ':' in part for part in parts) or entry.filename.startswith(('/','\\')) or stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError('Ruta no segura en el respaldo.')
        manifest = json.loads(archive.read('backup-manifest.json'))
        if set(names) != set(manifest)|{'backup-manifest.json'}:
            raise ValueError('El respaldo no coincide con su manifiesto.')
        destination.mkdir(parents=True)
        try:
            for name,digest in manifest.items():
                data = archive.read(name)
                if hashlib.sha256(data).hexdigest()!=digest:
                    raise ValueError('El respaldo contiene un archivo alterado.')
                path = destination/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(data)
            with Store(destination) as store:
                store.verify_log()
                if store.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('La base del respaldo está dañada.')
                for row in store.db.execute("SELECT * FROM documents WHERE state='available'"):
                    path=store.path(dict(row),allow_expired=True)
                    path.chmod(stat.S_IREAD | (stat.S_IRGRP | stat.S_IROTH if os.name!='nt' else 0))
                store.event('backup.restored',{'outcome':'restored-to-new-folder'})
            return str(destination)
        except Exception:
            # Sólo se retira la carpeta nueva creada en esta operación.
            shutil.rmtree(destination)
            raise
