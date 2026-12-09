"""Formularios versionados y etiquetas locales; los adjuntos viven en el mismo inventario."""
from pathlib import Path
from datetime import datetime, timezone
import base64
import csv
import hashlib
import io
import json
import os
import math
import re
import sqlite3
import uuid
from xml.sax.saxutils import escape

FIELD_TYPES = ('text', 'textarea', 'email', 'number', 'select', 'radio', 'checkbox', 'file')
from inventory_marks import CHECKS, KEYS

MAPPINGS = ('operacion', 'pozo', 'contexto', 'trinchera', 'unidad', 'nivel_std',
            'prof_desde_cm', 'prof_hasta_cm', 'caja', 'bolsa_grande', 'bolsita',
            'fecha', 'cantidad_original', 'comentarios_laboratorio', 'q_arc',
            'q_arc_coc', 'q_cer', 'q_ind', 'q_lit', 'q_const', 'q_muestra', 'q_vidrio',
            # Colección y campos especializados de los seis formularios MNCR (ver
            # MNCR_FORMS en inventory_worker.py): sólo los que el Hub puede capturar
            # sin ambigüedad (las casillas de marca van al final de esta lista).
            'collection_type', 'numero_especimen', 'numero_especimen_lab',
            'numero_individuo', 'sexo', 'edad_estimada', 'descripcion_especimen',
            'clasificacion_especimen', 'nombre_cientifico', 'nombre_comun',
            'peso_g', 'radiometria', 'resultados_radiometria',
            # Tipos de unidad del Anexo 2 (ver UNIT_FIELDS en inventory_worker.py).
            'sector', 'parcela', 'canal', 'suboperacion', 'sondeo', 'punteo',
            'cuadro', 'estructura', 'monticulo', 'basamento', 'basurero', 'conchero',
            'fogon', 'hornilla', 'cementerio', 'rasgo_funerario', 'rasgo_cultural',
            # Referencia a la Bitácora de Rescate Arqueológico.
            'bra_folio', 'bra_linea',
            # Casillas de marca de los anexos (ver inventory_marks.py).
            *KEYS)
MAX_FILE = 10 * 1024 * 1024


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def limited(value, label, limit=200, required=False):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value or (required and not value.strip()):
        raise ValueError(f'{label}: texto inválido o demasiado largo (máximo {limit}).')
    return value.strip()


def initialize(con):
    # Esquema aditivo: los lectores anteriores siguen leyendo los registros existentes.
    statements = (
        'CREATE TABLE IF NOT EXISTS form_templates(id TEXT PRIMARY KEY,slug TEXT UNIQUE NOT NULL,title TEXT NOT NULL,revision INTEGER NOT NULL,schema_json TEXT NOT NULL,archived INTEGER NOT NULL DEFAULT 0)',
        'CREATE TABLE IF NOT EXISTS form_responses(id TEXT PRIMARY KEY,form_id TEXT NOT NULL REFERENCES form_templates(id),revision INTEGER NOT NULL,schema_json TEXT NOT NULL,values_json TEXT NOT NULL,record_id TEXT REFERENCES records(id),created_at TEXT NOT NULL)',
        'CREATE TABLE IF NOT EXISTS form_attachments(id TEXT PRIMARY KEY,response_id TEXT NOT NULL REFERENCES form_responses(id),field_id TEXT NOT NULL,name TEXT NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL)',
        'CREATE TABLE IF NOT EXISTS inventory_labels(id TEXT PRIMARY KEY,kind TEXT NOT NULL,target TEXT NOT NULL,UNIQUE(kind,target))',
        'CREATE TABLE IF NOT EXISTS container_locations(container_id INTEGER PRIMARY KEY REFERENCES containers(id),location TEXT NOT NULL,updated_at TEXT NOT NULL)',
        'CREATE TABLE IF NOT EXISTS form_events(id INTEGER PRIMARY KEY,action TEXT NOT NULL,target TEXT NOT NULL,at TEXT NOT NULL,detail TEXT NOT NULL)',
    )
    for statement in statements:
        con.execute(statement)
    from inventory_lab import initialize as initialize_lab
    initialize_lab(con)
    from inventory_captures import initialize as initialize_captures
    initialize_captures(con)
    con.execute('INSERT OR IGNORE INTO metadata VALUES(?,?)', ('inventory_uuid', encode(str(uuid.uuid4()))))


def event(con, action, target, detail):
    con.execute('INSERT INTO form_events(action,target,at,detail) VALUES(?,?,?,?)', (action, target, now(), encode(detail)))


def validate_schema(schema):
    if not isinstance(schema, dict) or len(encode(schema)) > 128 * 1024:
        raise ValueError('La plantilla debe ser un objeto de hasta 128 KiB.')
    title = limited(schema.get('title'), 'Nombre', required=True)
    slug = limited(schema.get('slug'), 'Identificador', 64, True)
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ValueError('El identificador admite letras minúsculas, números y guiones.')
    fields = schema.get('fields')
    if not isinstance(fields, list) or not 1 <= len(fields) <= 64:
        raise ValueError('Agrega entre 1 y 64 campos.')
    seen = {}; mappings = set(); result = []
    for source in fields:
        if not isinstance(source, dict):
            raise ValueError('Cada campo debe ser un objeto.')
        key = limited(source.get('id'), 'ID del campo', 64, True)
        if not re.fullmatch(r'[a-z][a-z0-9_]*', key) or key in seen:
            raise ValueError('Los campos requieren ID únicos, en minúsculas y sin espacios.')
        kind = source.get('type')
        if kind not in FIELD_TYPES:
            raise ValueError('Tipo de campo no admitido.')
        if type(source.get('required', False)) is not bool:
            raise ValueError('Obligatorio debe ser un booleano.')
        item = {'id': key, 'type': kind, 'label': limited(source.get('label'), 'Etiqueta', required=True),
                'required': source.get('required', False)}
        if kind in ('select', 'radio'):
            options = source.get('options', [])
            if not isinstance(options, list) or not 1 <= len(options) <= 100:
                raise ValueError('Las listas necesitan entre 1 y 100 opciones.')
            item['options'] = [limited(v, 'Opción', 200, True) for v in options]
            if len(set(item['options'])) != len(item['options']):
                raise ValueError('No repitas opciones.')
        mapping = source.get('mapping', '')
        if mapping:
            if mapping not in MAPPINGS or mapping in mappings or kind == 'file' or (kind == 'checkbox') != (mapping in CHECKS):
                raise ValueError('Vinculación de inventario inválida o repetida.')
            if mapping == 'collection_type':
                from inventory_worker import COLLECTIONS
                allowed = [c for c in COLLECTIONS if c != 'pendiente']
                if kind != 'select' or not item['required'] or source.get('visibleWhen') or set(item['options']) - set(allowed):
                    raise ValueError('El campo de colección MNCR debe ser una lista fija, obligatoria y sin condición, con colecciones admitidas.')
            item['mapping'] = mapping; mappings.add(mapping)
        condition = source.get('visibleWhen')
        if condition:
            if not isinstance(condition, dict) or condition.get('field') not in seen:
                raise ValueError('La condición debe referirse a un campo anterior.')
            parent = seen[condition['field']]; expected = condition.get('equals')
            if (parent['type'] == 'checkbox' and type(expected) is bool) or (parent['type'] in ('select', 'radio') and expected in parent['options']):
                item['visibleWhen'] = {'field': parent['id'], 'equals': expected}
            else:
                raise ValueError('La condición necesita una opción válida o una casilla anterior.')
        result.append(item); seen[key] = item
    link = schema.get('createMaterial', False)
    if type(link) is not bool or (link and not any(f.get('mapping') == 'operacion' and f['required'] and not f.get('visibleWhen') for f in result)):
        raise ValueError('Para crear materiales, agrega Operación obligatoria y sin condición.')
    return {'schemaVersion': 1, 'title': title, 'slug': slug, 'fields': result, 'createMaterial': link,
            'thankYou': limited(schema.get('thankYou', 'Ingreso guardado.'), 'Confirmación', 1000)}


def template(con, identifier, active=False):
    row = con.execute('SELECT id,revision,schema_json,archived FROM form_templates WHERE id=? OR slug=?', (identifier, identifier)).fetchone()
    if not row or (active and row[3]):
        raise ValueError('No se encuentra una plantilla activa con ese identificador.')
    return {'id': row[0], 'revision': row[1], **json.loads(row[2]), 'archived': bool(row[3])}


def save_template(con, values):
    schema = validate_schema(values.get('schema'))
    identifier = values.get('id')
    if identifier:
        previous = template(con, identifier)
        if previous['revision'] != values.get('revision'):
            raise ValueError('La plantilla cambió. Recarga antes de guardar; no se sobrescribió.')
        revision = previous['revision'] + 1
        if schema['slug'] != previous['slug']:
            raise ValueError('El identificador estable no se puede cambiar; crea otra plantilla.')
        con.execute('UPDATE form_templates SET title=?,revision=?,schema_json=? WHERE id=?', (schema['title'], revision, encode(schema), identifier))
    else:
        if con.execute('SELECT COUNT(*) FROM form_templates').fetchone()[0] >= 100:
            raise ValueError('Máximo 100 plantillas por inventario; reutiliza o edita las existentes.')
        identifier = str(uuid.uuid4()); revision = 1
        con.execute('INSERT INTO form_templates(id,slug,title,revision,schema_json) VALUES(?,?,?,?,?)', (identifier, schema['slug'], schema['title'], revision, encode(schema)))
    event(con, 'template.save', identifier, {'revision': revision})
    return template(con, identifier)


def upgrade(con, values):
    """Vista previa (o aplicación) de los campos nuevos de la ficha incluida."""
    from inventory_upgrade import merge
    form = template(con, limited(values.get('form'), 'Ficha', required=True))
    included = validate_schema(values.get('schema'))
    if included['slug'] != form['slug']:
        raise ValueError('Esa ficha incluida no corresponde a la ficha guardada.')
    if values.get('revision') != form['revision']:
        raise ValueError('La plantilla cambió. Recarga antes de actualizar; no se sobrescribió.')
    result, report = merge(validate_schema(form), included)
    apply = values.get('apply') is True
    changes = bool(report['added'] or report['updated'])
    if not report['blocked'] and changes:
        validate_schema(result)
    elif apply:
        raise ValueError(report['blocked'] or 'La ficha no tiene nada que actualizar.')
    if apply:
        save_template(con, {'id': form['id'], 'revision': form['revision'], 'schema': result})
        event(con, 'template.upgrade', form['id'], {'added': report['added'], 'updated': report['updated']})
    return {**report, 'form': form['id'], 'revision': form['revision'], 'applied': apply}


def read_attachment(path, request):
    from inventory_worker import cancelled
    p = Path(path)
    if not p.is_file() or p.is_symlink() or p.stat().st_size > MAX_FILE:
        raise ValueError('Selecciona un archivo local de hasta 10 MiB, sin enlaces simbólicos.')
    chunks = []; length = 0
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(256 * 1024), b''):
            cancelled(request); length += len(block)
            if length > MAX_FILE:
                raise ValueError('El adjunto supera 10 MiB.')
            chunks.append(block)
    data = b''.join(chunks)
    return {'name': p.name[:200], 'sha256': hashlib.sha256(data).hexdigest(), 'content': data}


def collect(con, form, supplied, request, previous=None):
    """Valida los valores contra los campos; `previous` permite conservar adjuntos ya guardados al corregir."""
    previous = previous or {}
    if not isinstance(supplied, dict) or len(encode(supplied)) > 64 * 1024:
        raise ValueError('Respuesta inválida o demasiado grande.')
    if set(supplied) - {f['id'] for f in form['fields']}:
        raise ValueError('La respuesta incluye campos ajenos a la plantilla.')
    cleaned = {}; raw = {}; files = []; total = 0; count = 0
    for field in form['fields']:
        key = field['id']; condition = field.get('visibleWhen')
        if condition and cleaned.get(condition['field']) != condition['equals']:
            continue
        value = supplied.get(key); kind = field['type']
        empty = value is None or (isinstance(value, str) and not value.strip())
        if field['required'] and (empty or (kind == 'checkbox' and value is not True)):
            raise ValueError('Completa el campo obligatorio: ' + field['label'])
        if empty:
            cleaned[key] = False if kind == 'checkbox' else None
        elif kind == 'checkbox':
            if type(value) is not bool:
                raise ValueError('Casilla inválida: ' + field['label'])
            cleaned[key] = value
        elif kind == 'number':
            if isinstance(value, bool):
                raise ValueError('Número inválido: ' + field['label'])
            try:
                n = float(value)
            except (TypeError, ValueError):
                raise ValueError('Número inválido: ' + field['label'])
            if not math.isfinite(n) or abs(n) > 1e12:
                raise ValueError('Número fuera de rango: ' + field['label'])
            cleaned[key] = int(n) if n.is_integer() else n
        elif kind == 'file':
            if isinstance(value, dict):
                kept = previous.get(key)
                row = con.execute('SELECT length(content) FROM form_attachments WHERE id=?', (value.get('id'),)).fetchone()
                if not isinstance(kept, dict) or value.get('id') != kept['id'] or not row:
                    raise ValueError('El adjunto no pertenece a esta respuesta: ' + field['label'])
                item = None; total += row[0]
            else:
                item = read_attachment(limited(value, field['label'], 32768, True), request)
                total += len(item['content'])
            count += 1
            if count > 8 or total > 20 * 1024 * 1024:
                raise ValueError('Máximo 8 adjuntos y 20 MiB por respuesta.')
            if item is None:
                cleaned[key] = kept
            else:
                item['id'] = str(uuid.uuid4()); item['field'] = key; files.append(item)
                cleaned[key] = {k: item[k] for k in ('id', 'name', 'sha256')}
        else:
            cleaned[key] = limited(value, field['label'], 16000)
            if kind in ('select', 'radio') and cleaned[key] not in field['options']:
                raise ValueError('Opción no admitida: ' + field['label'])
            if kind == 'email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', cleaned[key]):
                raise ValueError('Correo inválido: ' + field['label'])
        if field.get('mapping'):
            raw[field['mapping']] = cleaned[key]
    return cleaned, raw, files


def record_location(con, rid):
    """Ubicación vigente del material: la del envase más cercano que la tenga."""
    row = con.execute('SELECT container_id FROM records WHERE id=?', (rid,)).fetchone() if rid else None
    current = row[0] if row else None
    while current is not None:
        location = con.execute('SELECT location FROM container_locations WHERE container_id=?', (current,)).fetchone()
        if location and location[0]:
            return location[0]
        current = con.execute('SELECT parent_id FROM containers WHERE id=?', (current,)).fetchone()[0]
    return ''


def set_record_location(con, rid, location):
    """Anota dónde queda el envase exterior (la caja). Vacío no borra una ubicación existente."""
    location = limited('' if location is None else location, 'Ubicación', 500)
    if not location or location == record_location(con, rid):
        return
    row = con.execute('SELECT container_id FROM records WHERE id=?', (rid,)).fetchone() if rid else None
    current = row[0] if row else None
    if current is None:
        raise ValueError('Indica la caja o bolsa para poder anotar su ubicación.')
    while True:
        parent = con.execute('SELECT parent_id FROM containers WHERE id=?', (current,)).fetchone()[0]
        own = con.execute('SELECT location FROM container_locations WHERE container_id=?', (current,)).fetchone()
        if parent is None or (own and own[0]):
            break
        current = parent
    con.execute('INSERT INTO container_locations VALUES(?,?,?) ON CONFLICT(container_id) DO UPDATE SET location=excluded.location,updated_at=excluded.updated_at', (current, location, now()))
    event(con, 'container.location', str(current), {'location': location})


def edits(con, identifier):
    return con.execute("SELECT COUNT(*) FROM form_events WHERE action='response.amend' AND target=?", (identifier,)).fetchone()[0]


def amend(con, values, request):
    """Corrige una respuesta con los campos de su propia versión; los valores anteriores quedan en el historial."""
    from inventory_worker import update_manual, cancelled
    identifier = limited(values.get('response'), 'Respuesta', required=True)
    row = con.execute('SELECT schema_json,values_json,record_id FROM form_responses WHERE id=?', (identifier,)).fetchone()
    if not row:
        raise ValueError('No se encuentra la respuesta que quieres corregir.')
    if values.get('edits') != edits(con, identifier):
        raise ValueError('La respuesta cambió. Vuelve a abrirla antes de corregir; no se sobrescribió.')
    form = json.loads(row[0]); before = json.loads(row[1]); rid = row[2]
    cleaned, raw, files = collect(con, form, values.get('values'), request, before)
    if rid:
        update_manual(con, rid, raw)
    con.execute('UPDATE form_responses SET values_json=? WHERE id=?', (encode(cleaned), identifier))
    for item in files:
        cancelled(request)
        con.execute('INSERT INTO form_attachments VALUES(?,?,?,?,?,?)', (item['id'], identifier, item['field'], item['name'], item['sha256'], item['content']))
    event(con, 'response.amend', identifier, {'before': before, 'record': rid})
    set_record_location(con, rid, values.get('location'))
    return {'id': identifier, 'record': rid, 'amended': True, 'message': 'Corrección guardada. Los valores anteriores quedan en el historial del inventario.'}


def record_info(con, rid):
    """Todo lo necesario para corregir un registro desde la lista de materiales."""
    row = con.execute('SELECT raw_data,source_id FROM records WHERE id=?', (rid,)).fetchone()
    if not row:
        raise ValueError('No se encuentra el registro.')
    from inventory_lab import state, STATUS, WITHDRAWN
    current, status, _ = state(con, rid)
    info = {'id': rid, 'location': record_location(con, rid), 'imported': row[1] is not None, 'raw': {**json.loads(row[0]), **current},
            'status': STATUS[status], 'withdrawn': status in WITHDRAWN}
    response = con.execute('SELECT id,form_id FROM form_responses WHERE record_id=?', (rid,)).fetchone()
    if response:
        info['form'] = response[1]; info['response'] = describe_response(con, response[0])
    return info


def describe_response(con, identifier):
    rid, rev, data, record, at, schema = con.execute('SELECT id,revision,values_json,record_id,created_at,schema_json FROM form_responses WHERE id=?', (identifier,)).fetchone()
    values = json.loads(data); current = {v['id'] for v in values.values() if isinstance(v, dict)}
    return {'id': rid, 'revision': rev, 'values': values, 'record': record, 'at': at, 'fields': json.loads(schema)['fields'],
            'edits': edits(con, rid), 'location': record_location(con, record),
            'attachments': [{'id': a, 'field': f, 'name': n, 'sha256': h} for a, f, n, h in con.execute('SELECT id,field_id,name,sha256 FROM form_attachments WHERE response_id=?', (rid,)) if a in current]}


def submit(con, values, request):
    from inventory_worker import prepare_manual, put_record, cancelled
    form = template(con, values.get('form', ''), True)
    if con.execute('SELECT COUNT(*) FROM form_responses').fetchone()[0] >= 100000:
        raise ValueError('El inventario alcanzó 100.000 respuestas. Inicia otro archivo para continuar.')
    if values.get('revision') != form['revision']:
        raise ValueError('La plantilla cambió. Vuelve a abrirla antes de enviar.')
    cleaned, raw, files = collect(con, form, values.get('values'), request)
    rid = None
    if form['createMaterial']:
        row = prepare_manual(raw); rid = row['registro']; put_record(con, row, raw)
    identifier = str(uuid.uuid4())
    con.execute('INSERT INTO form_responses VALUES(?,?,?,?,?,?,?)', (identifier, form['id'], form['revision'], encode(form), encode(cleaned), rid, now()))
    for item in files:
        cancelled(request)
        con.execute('INSERT INTO form_attachments VALUES(?,?,?,?,?,?)', (item['id'], identifier, item['field'], item['name'], item['sha256'], item['content']))
    event(con, 'response.create', identifier, {'form': form['id'], 'record': rid})
    set_record_location(con, rid, values.get('location'))
    return {'id': identifier, 'record': rid, 'message': form['thankYou']}


def sync_labels(con):
    for kind, sql in (('container', 'SELECT CAST(id AS TEXT) FROM containers'), ('record', 'SELECT id FROM records')):
        for (target,) in con.execute(sql):
            con.execute('INSERT OR IGNORE INTO inventory_labels VALUES(?,?,?)', (str(uuid.uuid4()), kind, target))


def inventory_id(con):
    return json.loads(con.execute('SELECT value FROM metadata WHERE key=?', ('inventory_uuid',)).fetchone()[0])


def payload(con, identifier):
    return 'archaeohub:inventory:' + inventory_id(con) + ':' + identifier


def describe_label(con, identifier):
    row = con.execute('SELECT kind,target FROM inventory_labels WHERE id=?', (identifier,)).fetchone()
    if not row:
        raise ValueError('La etiqueta no pertenece a este inventario.')
    kind, target = row; containers = []
    if kind == 'record':
        record = con.execute('SELECT data,container_id FROM records WHERE id=?', (target,)).fetchone()
        if not record:
            raise ValueError('No se encuentra el material vinculado.')
        material = json.loads(record[0]); current = record[1]; records = [material]
        title = target
    else:
        current = int(target); material = None
        records = []
        title = ''
    visited = set()
    while current is not None:
        if current in visited or len(visited) >= 8:
            raise ValueError('La jerarquía de envases requiere revisión.')
        visited.add(current)
        parent, container_kind, code = con.execute('SELECT parent_id,kind,code FROM containers WHERE id=?', (current,)).fetchone()
        location = con.execute('SELECT location FROM container_locations WHERE container_id=?', (current,)).fetchone()
        containers.insert(0, {'id': current, 'kind': container_kind, 'code': code, 'location': location[0] if location else ''})
        current = parent
    if kind == 'container':
        title = ' / '.join(c['code'] for c in containers)
        # Incluye el contenido de todos los descendientes; no sólo la bolsa final.
        rows = con.execute('WITH RECURSIVE tree(id) AS (SELECT ? UNION SELECT c.id FROM containers c JOIN tree t ON c.parent_id=t.id) SELECT r.data FROM records r JOIN tree t ON r.container_id=t.id LIMIT 101', (int(target),))
        records = [json.loads(r[0]) for r in rows]
    return {'id': identifier, 'kind': kind, 'target': target, 'title': title, 'payload': payload(con, identifier),
            'containers': containers, 'location': next((c['location'] for c in reversed(containers) if c['location']), ''),
            'records': records[:100], 'moreRecords': len(records) > 100, 'material': material}


def resolve(con, text):
    parts = text.strip().split(':')
    if len(parts) != 4 or parts[:2] != ['archaeohub', 'inventory']:
        raise ValueError('Pega un código de etiqueta ArchaeoHub. No se abren enlaces externos.')
    if parts[2] != inventory_id(con):
        raise ValueError('La etiqueta pertenece a otro inventario. Abre su archivo .ahinv.')
    return describe_label(con, parts[3])


def qr_bytes(data, options, fmt):
    import qrcode
    from PIL import Image
    foreground = options.get('foreground', '#102724'); background = options.get('background', '#ffffff')
    for color in (foreground, background):
        if not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            raise ValueError('Usa colores hexadecimales #RRGGBB.')
    def luminance(color):
        rgb = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
        return sum((v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) * weight for v, weight in zip(rgb, (.2126, .7152, .0722)))
    dark, light = luminance(foreground), luminance(background)
    if dark >= light or (light + .05) / (dark + .05) < 4.5:
        raise ValueError('El QR necesita fondo claro, módulos oscuros y contraste mínimo de 4,5:1.')
    if not isinstance(data, str) or not 1 <= len(data.encode('utf-8')) <= 1024:
        raise ValueError('El contenido QR admite entre 1 y 1.024 bytes UTF-8.')
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=8, border=4)
    qr.add_data(data); qr.make(fit=True); matrix = qr.get_matrix(); n = len(matrix); size = n * 8
    rounded = options.get('rounded', False)
    def radius(x, y):
        finder = (x < 13 and y < 13) or (x >= n-13 and y < 13) or (x < 13 and y >= n-13)
        return 1 if rounded and not finder else 0
    if fmt == '.svg':
        modules = ''.join(f'<rect x="{x*8}" y="{y*8}" width="8" height="8" rx="{radius(x,y)}"/>' for y, row in enumerate(matrix) for x, v in enumerate(row) if v)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}"><rect width="100%" height="100%" fill="{background}"/><g fill="{foreground}">{modules}</g></svg>').encode()
    from PIL import ImageDraw
    image = Image.new('RGB', (size, size), background); draw = ImageDraw.Draw(image)
    for y, row in enumerate(matrix):
        for x, v in enumerate(row):
            if v:
                draw.rounded_rectangle((x*8, y*8, x*8+7, y*8+7), radius=radius(x,y), fill=foreground)
    stream = io.BytesIO(); image.save(stream, format='PNG'); image.close(); return stream.getvalue()


def publish(path, data, request):
    from inventory_worker import cancelled
    target = Path(path)
    with target.open('xb') as stream:
        try:
            for offset in range(0, len(data), 256 * 1024):
                cancelled(request); stream.write(data[offset:offset+256*1024])
            cancelled(request)
        except BaseException:
            stream.close(); target.unlink(missing_ok=True); raise
    return {'output': str(target), 'sha256': hashlib.sha256(data).hexdigest()}


def responses(con, values):
    form_id = values.get('form', ''); query = limited(values.get('query', ''), 'Búsqueda', 200).casefold()
    sort = values.get('sort', 'newest')
    if sort not in ('newest', 'oldest'):
        raise ValueError('Orden de respuestas inválido.')
    total = con.execute('SELECT COUNT(*) FROM form_responses WHERE form_id=?', (form_id,)).fetchone()[0]
    # La búsqueda usa parámetros; no interpreta expresiones SQL ni comodines del usuario.
    candidates = con.execute('SELECT id,revision,values_json,record_id,created_at,schema_json FROM form_responses WHERE form_id=? ORDER BY rowid ' + ('DESC' if sort == 'newest' else 'ASC'), (form_id,))
    page = max(0, min(100000, int(values.get('page', 0)))); found = []; count = 0
    for rid, rev, data, record, at, schema in candidates:
        if query and query not in data.casefold() and query not in (record or '').casefold():
            continue
        if page * 25 <= count < (page+1) * 25:
            found.append(describe_response(con, rid))
        count += 1
    return {'rows': found, 'total': total, 'filtered': count, 'page': page, 'pages': max(1, math.ceil(count / 25))}


def export_responses(con, values, request):
    from inventory_worker import safe_cell, cancelled
    form = template(con, values['form']); headers = ['response_id', 'date', 'revision', 'record_id']
    data = []; keys = []
    for rid, at, rev, record, encoded in con.execute('SELECT id,created_at,revision,record_id,values_json FROM form_responses WHERE form_id=? ORDER BY rowid', (form['id'],)):
        cancelled(request); row = json.loads(encoded); keys.extend(k for k in row if k not in keys); data.append(([rid, at, rev, record], row))
    headers += keys; suffix = Path(values['output']).suffix.lower()
    rows = [[*meta, *[row.get(k) for k in keys]] for meta, row in data]
    if suffix == '.csv':
        stream = io.StringIO(newline=''); writer = csv.writer(stream); writer.writerow([safe_cell(h) for h in headers])
        writer.writerows([[safe_cell(v) for v in row] for row in rows]); content = stream.getvalue().encode('utf-8-sig')
    elif suffix == '.xlsx':
        from openpyxl import Workbook
        book = Workbook(write_only=True); sheet = book.create_sheet('Respuestas'); sheet.append([safe_cell(h) for h in headers])
        for row in rows:
            cancelled(request); sheet.append([safe_cell(v) for v in row])
        stream = io.BytesIO(); book.save(stream); book.close(); content = stream.getvalue()
    else:
        raise ValueError('Exporta respuestas a CSV o XLSX.')
    return publish(values['output'], content, request)


def workspace(con, values):
    from inventory_upgrade import outdated
    # La marca va sólo en la vista: no se guarda en la plantilla ni en las respuestas.
    forms = [template(con, r[0]) for r in con.execute('SELECT id FROM form_templates ORDER BY title')]
    for form in forms:
        form['outdated'] = outdated(form)
    query = limited(values.get('labelQuery', ''), 'Búsqueda de etiquetas', 200).casefold()
    labels = []; matched = 0; page = max(0, int(values.get('labelPage', 0)))
    for identifier, kind, target in con.execute('SELECT id,kind,target FROM inventory_labels ORDER BY kind,target'):
        name = target
        if kind == 'container':
            row = con.execute('SELECT code,signature FROM containers WHERE id=?', (target,)).fetchone()
            name = ' / '.join(v[1] for v in json.loads(row[1]))
        if query and query not in name.casefold():
            continue
        if page * 100 <= matched < (page + 1) * 100:
            labels.append({'id': identifier, 'kind': kind, 'title': name, 'payload': payload(con, identifier)})
        matched += 1
    from inventory_labels import settings_of
    return {'labelSettings': settings_of(con), 'forms': forms, 'labels': labels, 'labelTotal': matched, 'labelPage': page, 'labelPages': max(1, math.ceil(matched / 100)), 'inventoryId': inventory_id(con)}


def record_labels(con, rid):
    """Etiquetas físicas de un material: su caja y su bolsa más interna."""
    found = {}
    current = con.execute('SELECT container_id FROM records WHERE id=?', (rid,)).fetchone()[0]
    while current is not None:
        parent, kind = con.execute('SELECT parent_id,kind FROM containers WHERE id=?', (current,)).fetchone()
        identifier = con.execute("SELECT id FROM inventory_labels WHERE kind='container' AND target=?", (str(current),)).fetchone()[0]
        found.setdefault('box' if kind == 'box' else 'bag', identifier); current = parent
    return found


def print_labels(con, values, request):
    from inventory_worker import cancelled
    identifiers = values.get('labels', [])
    if not isinstance(identifiers, list) or not 1 <= len(identifiers) <= 200 or len(set(identifiers)) != len(identifiers):
        raise ValueError('Selecciona entre 1 y 200 etiquetas distintas por hoja de impresión.')
    if Path(values['output']).suffix.lower() != '.html':
        raise ValueError('Guarda la hoja imprimible como HTML.')
    cards = []
    for identifier in identifiers:
        cancelled(request); selected = describe_label(con, identifier)
        image = base64.b64encode(qr_bytes(selected['payload'], values, '.png')).decode()
        cards.append('<section><img alt="Código QR" src="data:image/png;base64,' + image + '"><strong>' + escape(selected['title']) + '</strong><span>' + escape(selected['location']) + '</span><small>' + escape(selected['id'][:8]) + '</small></section>')
    html = '<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><title>Etiquetas de inventario</title><style>body{font:12px sans-serif;margin:12mm;display:flex;flex-wrap:wrap;gap:4mm}section{width:55mm;min-height:68mm;border:1px solid #aaa;padding:3mm;box-sizing:border-box;break-inside:avoid;display:flex;align-items:center;flex-direction:column;text-align:center;overflow-wrap:anywhere}img{width:43mm;height:43mm;image-rendering:pixelated}span,small{display:block;margin-top:2mm}@page{size:A4;margin:10mm}@media print{body{margin:0}}</style>' + ''.join(cards) + '</html>'
    return publish(values['output'], html.encode('utf-8'), request)


def backup(con, values, request):
    from inventory_captures import backup_files, backup_folder, backup_note
    from inventory_worker import cancelled, digest
    output = Path(values['output'])
    if output.suffix.lower() != '.ahinv':
        raise ValueError('El respaldo debe terminar en .ahinv.')
    if os.path.lexists(backup_folder(output)):
        raise ValueError(f'Ya existe la carpeta «{backup_folder(output).name}». Elige otro nombre para el respaldo.')
    with output.open('xb'):
        pass
    destination = None
    try:
        destination = sqlite3.connect(output)
        con.backup(destination, pages=128, progress=lambda *_: cancelled(request))
        cancelled(request)
        if destination.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('El respaldo no superó la comprobación de integridad.')
        captures = backup_files(destination, request['database'], output, request)
        destination.close(); destination = None
        return {'output': str(output), 'sha256': digest(output), 'backupCaptures': captures, 'backupNote': backup_note(captures)}
    except BaseException:
        if destination is not None:
            destination.close()
        output.unlink(missing_ok=True)
        raise


def dispatch(request):
    from inventory_worker import database, cancelled, snapshot
    op = request['op']; values = request.get('values', {})
    if not isinstance(values, dict):
        raise ValueError('Parámetros de formularios inválidos.')
    result = {}
    with database(request['database']) as con, con:
        initialize(con); cancelled(request)
        if op == 'forms.save':
            result['savedForm'] = save_template(con, values)
        elif op == 'forms.upgrade':
            result['upgrade'] = upgrade(con, values)
        elif op == 'forms.archive':
            form = template(con, values['form']); archived = values.get('archived', True)
            if type(archived) is not bool:
                raise ValueError('Estado inválido.')
            con.execute('UPDATE form_templates SET archived=? WHERE id=?', (int(archived), form['id'])); event(con, 'template.archive', form['id'], {'archived': archived})
        elif op == 'forms.submit':
            result['submission'] = submit(con, values, request)
        elif op == 'forms.amend':
            result['submission'] = amend(con, values, request)
        elif op == 'forms.record':
            result['recordInfo'] = record_info(con, limited(values.get('record'), 'Registro', 256, True))
        elif op == 'forms.updateRecord':
            from inventory_worker import update_manual
            rid = limited(values.get('record'), 'Registro', 256, True)
            if con.execute('SELECT 1 FROM form_responses WHERE record_id=?', (rid,)).fetchone():
                raise ValueError('Este registro viene de una ficha. Corrígelo desde su ficha para mantenerlas iguales.')
            update_manual(con, rid, values.get('values'))
            set_record_location(con, rid, values.get('location'))
            result['updatedRecord'] = rid
        elif op == 'forms.responses':
            result['responses'] = responses(con, values)
        elif op == 'forms.exportResponses':
            result.update(export_responses(con, values, request))
        elif op == 'forms.exportTemplate':
            form = template(con, values['form']); schema = validate_schema(form)
            result.update(publish(values['output'], (encode(schema)+'\n').encode(), request))
        elif op == 'forms.importTemplate':
            p = Path(values['source'])
            if not p.is_file() or p.is_symlink() or p.stat().st_size > 128 * 1024:
                raise ValueError('Selecciona una plantilla JSON de hasta 128 KiB.')
            result['savedForm'] = save_template(con, {'schema': json.loads(p.read_text(encoding='utf-8-sig'))})
        elif op == 'forms.exportAttachment':
            row = con.execute('SELECT content,sha256 FROM form_attachments WHERE id=?', (values['attachment'],)).fetchone()
            if not row or hashlib.sha256(row[0]).hexdigest() != row[1]:
                raise ValueError('Adjunto ausente o dañado; recupera el respaldo.')
            result.update(publish(values['output'], row[0], request))
        elif op not in ('forms.open', 'forms.backup', 'labels.open', 'labels.resolve', 'labels.location', 'labels.preview', 'labels.export', 'labels.print', 'labels.sheet'):
            raise ValueError('Operación de formularios no compatible.')
        sync_labels(con)
        if op == 'forms.backup':
            con.commit()
            result.update(backup(con, values, request))
        if op in ('forms.submit', 'forms.amend') and result['submission']['record']:
            result['submission']['labels'] = record_labels(con, result['submission']['record'])
        if op == 'labels.sheet':
            from inventory_labels import sheet
            result.update(sheet(con, values, request))
        if op == 'labels.print':
            result.update(print_labels(con, values, request))
        if op == 'labels.resolve':
            result['selection'] = resolve(con, limited(values.get('payload'), 'Código', 200, True))
        if op == 'labels.location':
            selected = describe_label(con, values['label'])
            if selected['kind'] != 'container':
                raise ValueError('La ubicación física se guarda en un envase.')
            location = limited(values.get('location'), 'Ubicación', 500)
            con.execute('INSERT INTO container_locations VALUES(?,?,?) ON CONFLICT(container_id) DO UPDATE SET location=excluded.location,updated_at=excluded.updated_at', (int(selected['target']), location, now()))
            event(con, 'container.location', selected['id'], {'location': location})
            result['selection'] = describe_label(con, selected['id'])
        if op in ('labels.preview', 'labels.export'):
            selected = describe_label(con, values['label']); data = selected['payload']; result['selection'] = selected
            if op == 'labels.preview':
                result['qrPreview'] = 'data:image/png;base64,' + base64.b64encode(qr_bytes(data, values, '.png')).decode()
            else:
                suffix = Path(values['output']).suffix.lower()
                if suffix not in ('.png', '.svg'):
                    raise ValueError('Exporta etiquetas como PNG o SVG.')
                result.update(publish(values['output'], qr_bytes(data, values, suffix), request))
        cancelled(request); result['workspace'] = workspace(con, values)
    if op in ('forms.submit', 'forms.amend', 'forms.updateRecord'):
        result.update(snapshot(request))
    return result
