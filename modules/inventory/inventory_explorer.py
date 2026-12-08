"""Consulta de colecciones y localización por QR. No modifica registros, conteos ni ubicaciones."""
from pathlib import Path
import hashlib
import io
import json
import math
import os
import re
import tempfile
import unicodedata

PAGE = 60
CONTAINER_PAGE = 100
MAX_PIXELS = 80_000_000
IMAGE_FORMATS = ('JPEG', 'PNG', 'WEBP', 'BMP', 'GIF', 'TIFF', 'HEIF')
PHOTO_SUFFIXES = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.tif', '.tiff', '.heic', '.heif')
KIND_NAMES = {'box': 'Caja', 'large_bag': 'Bolsa grande', 'small_bag': 'Bolsita'}
COLLECTION_NAMES = {'fragmentaria': 'Fragmentaria', 'artefactos': 'Artefactos', 'humanos': 'Restos óseos humanos',
                    'fauna': 'Fauna', 'botanica': 'Muestras botánicas', 'carbon': 'Carbón vegetal',
                    'pendiente': 'Colección pendiente'}
# Campos que admite la búsqueda; el resto de la fila no se compara.
SEARCH_FIELDS = ('registro', 'numero_especimen', 'numero_especimen_lab', 'numero_individuo', 'contexto', 'unidad',
                 'trinchera', 'clasificacion_especimen', 'descripcion_especimen', 'nombre_cientifico', 'nombre_comun',
                 'comentarios_laboratorio')
FILTERS = ('operacion', 'pozo', 'nivel_std')
TABLES = {'form_templates', 'form_responses', 'form_attachments', 'inventory_labels', 'container_locations', 'form_events',
          'lab_events', 'lab_lines', 'lab_records', 'lab_containers', 'lab_links',
          'capture_sets', 'capture_files', 'capture_events', 'capture_folder'}
INDEXES = {
    'explorer_records_container': 'records(container_id)',
    'explorer_containers_parent': 'containers(parent_id)',
    'explorer_responses_record': 'form_responses(record_id)',
    'explorer_attachments_response': 'form_attachments(response_id)',
}
UNLABELED = '''SELECT EXISTS(SELECT 1 FROM records r WHERE NOT EXISTS(SELECT 1 FROM inventory_labels l WHERE l.kind='record' AND l.target=r.id))
 OR EXISTS(SELECT 1 FROM containers c WHERE NOT EXISTS(SELECT 1 FROM inventory_labels l WHERE l.kind='container' AND l.target=CAST(c.id AS TEXT)))'''
PHOTO_SQL = '''EXISTS(SELECT 1 FROM form_responses q JOIN form_attachments a ON a.response_id=q.id
 WHERE q.record_id=r.id AND instr(q.values_json,a.id)>0 AND is_photo(substr(a.content,1,16),a.name))'''

CAPTURE_SQL = "EXISTS(SELECT 1 FROM capture_sets s WHERE s.record_id=r.id AND s.voided='')"


class Notice(ValueError):
    """Aviso propio sobre una fotografía, ya redactado para el usuario."""


def prepare(con):
    """Completa el esquema aditivo y las etiquetas que falten; después la conexión sólo permite consultar."""
    from inventory_forms import initialize, sync_labels
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table','index')")}
    if not (TABLES | set(INDEXES)) <= names or con.execute(UNLABELED).fetchone()[0]:
        with con:
            initialize(con); sync_labels(con)
            for name, columns in INDEXES.items():
                con.execute(f'CREATE INDEX IF NOT EXISTS {name} ON {columns}')
    con.execute('PRAGMA query_only=ON')


def fold(value):
    plain = unicodedata.normalize('NFKD', '' if value is None else str(value)).casefold()
    return ''.join(c for c in plain if not unicodedata.combining(c))


def natural(value):
    return [(0, int(p), '') if p.isdecimal() else (1, 0, p) for p in re.split(r'(\d+)', fold(value)) if p]


def blank(value):
    return value is None or not str(value).strip()


def is_photo(head, name):
    """Decide por la firma del contenido; la extensión sólo sirve para avisar de una foto dañada."""
    head = head or b''
    if head[:3] == b'\xff\xd8\xff' or head[:8] == b'\x89PNG\r\n\x1a\n' or head[:6] in (b'GIF87a', b'GIF89a') or head[:2] == b'BM' \
            or head[:4] in (b'II*\x00', b'MM\x00*') or (head[:4] == b'RIFF' and head[8:12] == b'WEBP') \
            or (head[4:8] == b'ftyp' and head[8:12] in (b'heic', b'heix', b'heim', b'heis', b'hevc', b'hevx', b'mif1', b'msf1')):
        return True
    return str(name).lower().endswith(PHOTO_SUFFIXES)


def container_title(row):
    return KIND_NAMES.get(row['kind'], 'Envase') + ' ' + row['code']


class Places:
    """Jerarquía de envases en memoria: evita una consulta por fila."""
    def __init__(self, con):
        self.rows = {i: {'id': i, 'parent': p, 'kind': k, 'code': c, 'location': l or ''} for i, p, k, c, l in con.execute(
            'SELECT c.id,c.parent_id,c.kind,c.code,l.location FROM containers c LEFT JOIN container_locations l ON l.container_id=c.id')}
        order = list(KIND_NAMES); self.children = {}; self.text = {}
        for row in self.rows.values():
            self.children.setdefault(row['parent'], []).append(row['id'])
        for ids in self.children.values():
            ids.sort(key=lambda i: (order.index(self.rows[i]['kind']) if self.rows[i]['kind'] in order else 9, natural(self.rows[i]['code'])))

    def path(self, identifier):
        found = []; seen = set()
        while identifier is not None and identifier in self.rows:
            if identifier in seen or len(seen) >= 8:
                raise ValueError('La jerarquía de envases requiere revisión.')
            seen.add(identifier); row = self.rows[identifier]; found.insert(0, row); identifier = row['parent']
        return found

    def crumbs(self, identifier):
        return [{'id': r['id'], 'title': container_title(r)} for r in self.path(identifier)]

    def location(self, identifier):
        """Ubicación vigente y su procedencia: propia, heredada o sin registrar."""
        for row in reversed(self.path(identifier)):
            if row['location']:
                own = row['id'] == identifier
                return {'text': row['location'], 'state': 'own' if own else 'inherited', 'from': '' if own else container_title(row)}
        return {'text': '', 'state': 'none', 'from': ''}

    def tree(self, identifier):
        found = []; pending = [identifier]; seen = set()
        while pending:
            current = pending.pop()
            if current not in seen:
                seen.add(current); found.append(current); pending.extend(self.children.get(current, []))
        return found

    def searchable(self, identifier):
        if identifier is None:
            return ''
        if identifier not in self.text:
            self.text[identifier] = fold(' / '.join(c['title'] for c in self.crumbs(identifier)) + ' ' + self.location(identifier)['text'])
        return self.text[identifier]


def labels_of(con, kind, targets):
    targets = [str(t) for t in targets]; found = {}
    for start in range(0, len(targets), 500):
        part = targets[start:start + 500]
        found.update(con.execute('SELECT target,id FROM inventory_labels WHERE kind=? AND target IN (%s)' % ','.join('?' * len(part)), [kind, *part]))
    return found


def parse_code(text, inventory):
    """Etiqueta de un código leído, o None si el texto es una búsqueda.

    Un lector con otra distribución de teclado cambia «:» y «-» por otros signos; los
    identificadores no se alteran, así que se aceptan si el resto coincide por completo.
    """
    lowered = text.strip().casefold()
    if lowered.count('archaeohub') > 1:
        raise ValueError('La entrada contiene más de un código. Vuelve a leer una sola etiqueta.')
    sep = '[^0-9a-z]'
    identifier = '([0-9a-f]{8})' + (sep + '([0-9a-f]{4})') * 3 + sep + '([0-9a-f]{12})'
    match = re.fullmatch('archaeohub' + sep + 'inventory' + sep + identifier + sep + identifier, lowered)
    if not match:
        if lowered.startswith('archaeohub'):
            raise ValueError('El código está incompleto o no es válido. Vuelve a leer la etiqueta.')
        return None
    parts = match.groups()
    if '-'.join(parts[:5]) != inventory.casefold():
        raise ValueError('La etiqueta pertenece a otro inventario. Abre su archivo .ahinv.')
    return '-'.join(parts[5:])


def resolve(con, text):
    """(tipo, destino) del código, del UUID o del código corto impreso; None si hay que buscar el texto."""
    from inventory_forms import inventory_id
    identifier = parse_code(text, inventory_id(con)); compact = text.strip().lower(); scanned = identifier is not None
    if identifier is None:
        if re.fullmatch('[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', compact):
            identifier = compact
        elif re.fullmatch('[0-9a-f]{8}', compact):
            rows = con.execute('SELECT kind,target FROM inventory_labels WHERE substr(id,1,8)=? LIMIT 2', (compact,)).fetchall()
            return rows[0] if len(rows) == 1 else None
        else:
            return None
    row = con.execute('SELECT kind,target FROM inventory_labels WHERE id=?', (identifier,)).fetchone()
    if not row and scanned:
        raise ValueError('No existe ninguna etiqueta con ese código en este inventario.')
    return row


def linked(con, ids):
    """Respuestas y adjuntos vigentes de cada registro, sin leer el contenido de los archivos."""
    found = {i: {'responses': [], 'photos': [], 'documents': []} for i in ids}; owner = {}; rows = {}
    if not ids:
        return found
    for rid, record, form, revision, at, values, schema, title in con.execute(
            'SELECT r.id,r.record_id,r.form_id,r.revision,r.created_at,r.values_json,r.schema_json,t.title FROM form_responses r JOIN form_templates t ON t.id=r.form_id WHERE r.record_id IN (%s) ORDER BY r.rowid' % ','.join('?' * len(ids)), ids):
        values = json.loads(values); fields = json.loads(schema)['fields']
        item = {'id': rid, 'form': form, 'title': title, 'revision': revision, 'at': at, 'values': values, 'fields': fields}
        found[record]['responses'].append(item)
        for field in fields:
            value = values.get(field['id'])
            if field['type'] == 'file' and isinstance(value, dict):
                owner[value['id']] = (record, item, field, value)
    keys = list(owner)
    for start in range(0, len(keys), 500):
        part = keys[start:start + 500]
        rows.update({r[0]: r for r in con.execute('SELECT id,response_id,name,sha256,length(content),substr(content,1,16) FROM form_attachments WHERE id IN (%s)' % ','.join('?' * len(part)), part)})
    for key, (record, response, field, value) in owner.items():
        row = rows.get(key); missing = row is None or row[1] != response['id']
        name = value.get('name', '') if missing else row[2]
        item = {'id': key, 'name': name, 'field': field['label'], 'fieldId': field['id'], 'sha256': value.get('sha256', ''),
                'bytes': None if missing else row[4], 'missing': missing, 'response': response['id'],
                'responseTitle': response['title'], 'at': response['at']}
        found[record]['photos' if is_photo(None if missing else row[5], name) else 'documents'].append(item)
    for item in found.values():
        # Primero la foto del contenido; las de etiqueta o documento quedan después, en el orden de la ficha.
        item['photos'].sort(key=lambda p: 'contents' not in p['fieldId'] and 'contenido' not in p['fieldId'])
    return found


def response_value(responses, key):
    return next((r['values'][key] for r in responses if not blank(r['values'].get(key))), None)


def granularity(collection, row):
    """Nivel real de individualización; no deduce piezas a partir de una cantidad."""
    number = row.get('numero_especimen'); count = row.get('cantidad_original')
    if collection == 'fragmentaria':
        return 'group', 'Conjunto de fragmentaria, sin piezas individualizadas'
    if collection == 'pendiente':
        return 'unknown', 'Colección por definir; no se individualiza'
    if blank(number):
        return 'group', 'Sin número propio: se muestra como conjunto'
    if blank(count):
        return 'single', 'Registro individual con número propio; conteo no registrado'
    if str(count).strip() in ('1', '1.0'):
        return 'single', 'Registro individual con número propio'
    return 'group', f'Conjunto con número propio: {count} unidades en un solo registro'


def row_title(collection, row):
    if not blank(row.get('numero_especimen')):
        prefix = {'artefactos': 'Artefacto', 'humanos': 'Resto humano', 'fauna': 'Fauna', 'botanica': 'Muestra botánica', 'carbon': 'Muestra de carbón'}
        return prefix.get(collection, 'Registro') + ' ' + str(row['numero_especimen']).strip()
    if not blank(row.get('descripcion_especimen')):
        return str(row['descripcion_especimen']).strip()[:120]
    return COLLECTION_NAMES.get(collection, collection)


def depth(row):
    low, high = row.get('prof_desde_cm'), row.get('prof_hasta_cm')
    if blank(low) and blank(high):
        return None
    return f"{'?' if blank(low) else low}–{'?' if blank(high) else high} cm"


def provenance(row):
    from inventory_worker import UNIT_FIELDS, bra_reference
    parts = (('Op.', 'operacion'), ('Pozo', 'pozo'), ('Trinchera', 'trinchera'), ('Unidad', 'unidad'),
             *((name, key) for key, _, name, _ in UNIT_FIELDS), ('Contexto', 'contexto'), ('Nivel', 'nivel_std'))
    found = [f'{name} {row[key]}' for name, key in parts if not blank(row.get(key))]
    return ' · '.join(found + ([bra_reference(row)] if bra_reference(row) else []))


def categories(row):
    """Cantidades declaradas tal como se registraron; un vacío sigue siendo desconocido."""
    from inventory_worker import CATEGORIES
    declared = row.get('desglose_declarado') if isinstance(row.get('desglose_declarado'), dict) else row
    return [{'id': k, 'label': label, 'value': declared[k]} for k, label in CATEGORIES.items() if not blank(declared.get(k))]


def pending(collection, row, item):
    """Datos que faltan para consultar el registro. Es una ayuda del Hub; no certifica la ficha."""
    from inventory_worker import UNIT_FIELDS
    missing = []
    if all(blank(row.get(k)) for k in ('pozo', 'trinchera', 'unidad', 'contexto', *(u[0] for u in UNIT_FIELDS))):
        missing.append('unidad o contexto')
    if blank(row.get('nivel_std')) and item['depth'] is None:
        missing.append('nivel o profundidad')
    if item['container'] is None:
        missing.append('envase')
    if item['location']['state'] == 'none':
        missing.append('ubicación física')
    if collection == 'fragmentaria' and not item['categories']:
        missing.append('desglose de material')
    if collection not in ('fragmentaria', 'pendiente') and blank(row.get('numero_especimen')):
        missing.append('número propio')
    if collection == 'artefactos' and not item['photoCount']:
        missing.append('fotografía')
    return missing


def summarize(places, label, rid, container, collection, row, links, captures=None):
    responses = links['responses']; level, note = granularity(collection, row)
    weight = response_value(responses, 'weight_g') if blank(row.get('peso_g')) else row['peso_g']
    item = {'id': rid, 'label': label, 'collection': collection, 'collectionName': COLLECTION_NAMES.get(collection, collection),
            'title': row_title(collection, row), 'granularity': level, 'granularityNote': note, 'provenance': provenance(row),
            'depth': depth(row), 'container': container, 'path': places.crumbs(container), 'location': places.location(container),
            'classification': row.get('clasificacion_especimen'), 'description': row.get('descripcion_especimen'),
            'material': response_value(responses, 'material_notes'), 'quantity': row.get('cantidad_original'),
            'quantityState': row.get('cantidad_estado'), 'categories': categories(row), 'weight': weight,
            'notes': row.get('comentarios_laboratorio'), 'photoCount': len(links['photos']), 'documentCount': len(links['documents']),
            'captures': {'photogrammetry': 0, 'rti': 0, **(captures or {})},
            'photo': next((p['id'] for p in links['photos'] if not p['missing']), '')}
    item['pending'] = pending(collection, row, item)
    return item


def text_of(values, key, label, limit=200):
    from inventory_forms import limited
    value = values.get(key, '')
    return limited('' if value is None else value, label, limit)


def page_of(values, key='page'):
    value = values.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1_000_000:
        raise ValueError('Página inválida.')
    return int(value)


def list_records(con, places, values, scope, request):
    """Página de registros. `scope` es None (todo), 'loose' (sin envase) o una lista de envases."""
    from inventory_worker import cancelled
    where = []; args = []
    if scope == 'loose':
        where.append('r.container_id IS NULL')
    elif scope is not None:
        # Los identificadores son enteros propios de la base, no texto del usuario.
        where.append('r.container_id IN (%s)' % ','.join(str(int(i)) for i in scope))
    collection = text_of(values, 'collection', 'Colección')
    if collection:
        if collection not in COLLECTION_NAMES:
            raise ValueError('Colección no reconocida.')
        where.append('r.collection=?'); args.append(collection)
    photos = text_of(values, 'photos', 'Filtro de fotografías')
    if photos not in ('', 'with', 'without'):
        raise ValueError('Filtro de fotografías no reconocido.')
    if photos:
        where.append(('' if photos == 'with' else 'NOT ') + PHOTO_SQL)
    captured = text_of(values, 'captures', 'Filtro de capturas')
    if captured not in ('', 'photogrammetry', 'rti', 'without'):
        raise ValueError('Filtro de capturas no reconocido.')
    if captured == 'without':
        where.append('NOT ' + CAPTURE_SQL)
    elif captured:
        where.append(CAPTURE_SQL[:-1] + ' AND s.method=?)'); args.append(captured)
    for key in FILTERS:
        value = text_of(values, key, 'Filtro', 256)
        if value:
            where.append(f"trim(CAST(json_extract(r.data,'$.{key}') AS TEXT))=?"); args.append(value)
    words = fold(text_of(values, 'query', 'Búsqueda')).split()
    # «BRA 3/12» busca esa línea exacta de la bitácora; «BRA 3», todo el folio.
    entry = re.fullmatch(r'bra (?:folio )?(\d+)(?: ?(?:[/:]|,? ?lineas?) ?(\d+))?', ' '.join(words))
    if entry:
        from inventory_worker import bra_lines, bra_text
        def cited(data):
            row = json.loads(data); folio = bra_text(row.get('bra_folio'))
            if not folio.isdecimal() or int(folio) != int(entry[1]):
                return 0
            return int(entry[2] is None or int(entry[2]) in (bra_lines(row.get('bra_linea')) or ()))
        con.create_function('cited', 1, cited)
        where.append('cited(r.data)')
    elif words:
        from inventory_worker import UNIT_FIELDS
        labels_for = (('op. operacion', 'operacion'), ('pozo', 'pozo'), ('nivel', 'nivel_std'),
                      *((fold(f'{short} {name}'), key) for key, short, name, _ in UNIT_FIELDS))
        def matches(data, container, kind):
            row = json.loads(data); parts = [fold(row[k]) for k in SEARCH_FIELDS if not blank(row.get(k))]
            for label, key in labels_for:
                if not blank(row.get(key)):
                    parts.append(label + ' ' + fold(row[key]))
            joined = '\n'.join([*parts, fold(COLLECTION_NAMES.get(kind, kind)), places.searchable(container)])
            return int(all(w in joined for w in words))
        con.create_function('matches', 3, matches)
        where.append('matches(r.data,r.container_id,r.collection)')
    condition = ' WHERE ' + ' AND '.join(where) if where else ''
    counts = dict(con.execute('SELECT r.collection,COUNT(*) FROM records r' + condition + ' GROUP BY r.collection', args))
    cancelled(request)
    total = sum(counts.values()); pages = max(1, math.ceil(total / PAGE)); page = min(page_of(values), pages - 1)
    rows = con.execute('SELECT r.id,r.container_id,r.collection,r.data FROM records r' + condition + ' ORDER BY r.rowid LIMIT ? OFFSET ?', [*args, PAGE, page * PAGE]).fetchall()
    ids = [r[0] for r in rows]; links = linked(con, ids); labels = labels_of(con, 'record', ids)
    cancelled(request)
    from inventory_captures import counts_of
    captures = counts_of(con, ids)
    return {'rows': [summarize(places, labels.get(i, ''), i, c, k, json.loads(d), links[i], captures.get(i)) for i, c, k, d in rows],
            'total': total, 'page': page, 'pages': pages, 'pageSize': PAGE, 'collections': named(counts)}


def named(counts):
    return [{'id': k, 'name': name, 'count': counts[k]} for k, name in COLLECTION_NAMES.items() if counts.get(k)]


def list_containers(con, places, ids, page):
    """Página de envases con sus conteos directos y totales, sin una consulta por fila."""
    pages = max(1, math.ceil(len(ids) / CONTAINER_PAGE)); page = min(page, pages - 1)
    shown = ids[page * CONTAINER_PAGE:(page + 1) * CONTAINER_PAGE]; rows = []
    direct = dict(con.execute('SELECT container_id,COUNT(*) FROM records WHERE container_id IS NOT NULL GROUP BY container_id')) if shown else {}
    labels = labels_of(con, 'container', shown)
    for i in shown:
        tree = places.tree(i); row = places.rows[i]
        rows.append({'id': i, 'label': labels.get(str(i), ''), 'kind': row['kind'], 'code': row['code'], 'title': container_title(row),
                     'path': places.crumbs(i), 'location': places.location(i), 'containers': len(tree) - 1,
                     'direct': direct.get(i, 0), 'records': sum(direct.get(t, 0) for t in tree)})
    return {'rows': rows, 'total': len(ids), 'page': page, 'pages': pages}


def facets(con):
    found = {}
    for key in FILTERS:
        values = [r[0] for r in con.execute(f"SELECT DISTINCT trim(CAST(json_extract(data,'$.{key}') AS TEXT)) FROM contexts WHERE id IN (SELECT context_id FROM records)") if not blank(r[0])]
        found[key] = sorted(values, key=natural)[:500]
    return found


def metadata(con):
    return {k: json.loads(v) for k, v in con.execute("SELECT key,value FROM metadata WHERE key IN ('project','site')")}


def browse(con, places, values, request):
    """Contenido de un envase o, sin envase, los envases exteriores del inventario."""
    from inventory_forms import payload
    identifier = values.get('container'); page = page_of(values, 'containerPage')
    if identifier is None:
        return {'view': 'home', **metadata(con), 'containers': list_containers(con, places, places.children.get(None, []), page),
                'loose': con.execute('SELECT COUNT(*) FROM records WHERE container_id IS NULL').fetchone()[0],
                'totalRecords': con.execute('SELECT COUNT(*) FROM records').fetchone()[0], 'totalContainers': len(places.rows)}
    if isinstance(identifier, bool) or not isinstance(identifier, (int, float)) or int(identifier) not in places.rows:
        raise ValueError('No se encuentra ese envase en el inventario.')
    identifier = int(identifier); tree = places.tree(identifier); row = places.rows[identifier]
    scope = text_of(values, 'scope', 'Alcance') or 'all'
    if scope not in ('all', 'direct'):
        raise ValueError('Alcance no reconocido.')
    inside = ','.join(str(i) for i in tree)
    counts = dict(con.execute(f'SELECT collection,COUNT(*) FROM records WHERE container_id IN ({inside}) GROUP BY collection'))
    direct = con.execute('SELECT COUNT(*) FROM records WHERE container_id=?', (identifier,)).fetchone()[0]
    photos = con.execute(f'SELECT COUNT(*) FROM records r JOIN form_responses q ON q.record_id=r.id JOIN form_attachments a ON a.response_id=q.id WHERE r.container_id IN ({inside}) AND instr(q.values_json,a.id)>0 AND is_photo(substr(a.content,1,16),a.name)').fetchone()[0]
    label = labels_of(con, 'container', [identifier]).get(str(identifier), '')
    from inventory_lab import retired
    return {'view': 'container', **metadata(con), 'retired': retired(con, identifier), 'id': identifier, 'label': label, 'payload': payload(con, label), 'kind': row['kind'],
            'code': row['code'], 'title': container_title(row), 'path': places.crumbs(identifier), 'location': places.location(identifier),
            'containerCount': len(tree) - 1, 'recordCount': sum(counts.values()), 'directCount': direct, 'photoCount': photos,
            'collectionCounts': named(counts), 'containers': list_containers(con, places, places.children.get(identifier, []), page),
            'records': list_records(con, places, values, tree if scope == 'all' else [identifier], request), 'scope': scope}


def search(con, places, values, request):
    words = fold(text_of(values, 'query', 'Búsqueda')).split(); loose = values.get('loose') is True; matching = []
    if words and not loose and not any(values.get(k) for k in ('collection', 'photos', 'captures', *FILTERS)):
        # Un envase coincide por su código o ubicación propia; no por la caja que lo contiene.
        for row in places.rows.values():
            own = fold(container_title(row) + ' ' + row['location'])
            if all(w in own for w in words):
                matching.append(row['id'])
        matching.sort(key=lambda i: [natural(c['title']) for c in places.crumbs(i)])
    return {'view': 'search', 'loose': loose, 'containers': list_containers(con, places, matching, page_of(values, 'containerPage')),
            'records': list_records(con, places, values, 'loose' if loose else None, request)}


def shown_value(value):
    if blank(value):
        return None
    if isinstance(value, bool):
        return 'Sí' if value else 'No'
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)


def detail(con, places, values, database):
    """Ficha completa de consulta, con las etiquetas de campo de la versión con que se guardó."""
    from inventory_forms import limited, payload, edits
    rid = limited(values.get('record'), 'Registro', 256, True)
    found = con.execute('SELECT container_id,collection,data,source_id,revision FROM records WHERE id=?', (rid,)).fetchone()
    if not found:
        raise ValueError('No se encuentra el registro.')
    container, collection, data, source, revision = found; row = json.loads(data)
    links = linked(con, [rid])[rid]; label = labels_of(con, 'record', [rid]).get(rid, '')
    from inventory_captures import counts_of, of_record
    item = summarize(places, label, rid, container, collection, row, links, counts_of(con, [rid]).get(rid))
    item['captureSets'] = of_record(con, database, rid)
    forms = [{'id': r['id'], 'form': r['form'], 'title': r['title'], 'revision': r['revision'], 'at': r['at'], 'edits': edits(con, r['id']),
              'fields': [{'label': f['label'], 'value': shown_value(r['values'][f['id']])} for f in r['fields'] if f['type'] != 'file' and f['id'] in r['values']]}
             for r in links['responses']]
    origin = con.execute('SELECT path,imported_at FROM sources WHERE id=?', (source,)).fetchone() if source is not None else None
    item.update({'payload': payload(con, label), 'revision': revision, 'imported': source is not None,
                 'source': {'name': re.split(r'[\\/]', origin[0])[-1], 'at': origin[1]} if origin else None,
                 'forms': forms, 'photos': links['photos'], 'documents': links['documents'],
                 # Sin ficha de origen, la fila completa es la única documentación disponible.
                 'fields': [] if forms else [{'label': k, 'value': shown_value(v)} for k, v in row.items() if k != 'desglose_declarado'],
                 'row': row})
    from inventory_lab import record_lab
    item['lab'] = record_lab(con, rid)
    if item['lab']['withdrawn']:
        item['pending'] = []
    return item


def open_record(con, places, rid, request):
    """Material localizado: su ficha y el contenido directo de su envase, en la página donde aparece."""
    row = con.execute('SELECT container_id,rowid FROM records WHERE id=?', (rid,)).fetchone()
    if not row:
        raise ValueError('No se encuentra el material vinculado.')
    item = detail(con, places, {'record': rid}, request['database'])
    if row[0] is None:
        position = con.execute('SELECT COUNT(*) FROM records WHERE container_id IS NULL AND rowid<?', (row[1],)).fetchone()[0]
        view = search(con, places, {'loose': True, 'page': position // PAGE}, request)
    else:
        position = con.execute('SELECT COUNT(*) FROM records WHERE container_id=? AND rowid<?', row).fetchone()[0]
        view = browse(con, places, {'container': row[0], 'scope': 'direct', 'page': position // PAGE}, request)
    return {**view, 'record': item}


def locate(con, places, values, request):
    """Entrada única del lector y del teclado: código, identificador o texto de búsqueda."""
    text = text_of(values, 'text', 'Código o búsqueda', 1000)
    if not text:
        raise ValueError('Lee una etiqueta o escribe lo que buscas.')
    target = resolve(con, text)
    if target is None:
        return {**search(con, places, {'query': text}, request), 'query': text}
    if target[0] == 'container':
        return browse(con, places, {'container': int(target[1])}, request)
    return open_record(con, places, target[1], request)


def current_attachment(con, identifier):
    """Adjunto vigente de una respuesta de este inventario, con su integridad comprobada."""
    row = con.execute('SELECT a.name,a.sha256,a.content,q.values_json,q.created_at,q.schema_json,a.field_id FROM form_attachments a JOIN form_responses q ON q.id=a.response_id WHERE a.id=?', (identifier,)).fetchone()
    if not row or not any(isinstance(v, dict) and v.get('id') == identifier for v in json.loads(row[3]).values()):
        raise ValueError('La fotografía no está en este inventario.')
    if hashlib.sha256(row[2]).hexdigest() != row[1]:
        raise ValueError('La fotografía está dañada: no coincide con su huella SHA-256. Recupera un respaldo.')
    return row


def taken_at(image):
    try:
        exif = image.getexif(); value = str(exif.get_ifd(0x8769).get(36867) or exif.get(306) or '').strip('\x00 ')
    except Exception:
        return ''
    return value[:10].replace(':', '-') + value[10:16] if re.fullmatch(r'\d{4}:\d{2}:\d{2} \d{2}:\d{2}:\d{2}', value) else ''


def render(con, identifier, size, folder, request):
    """Copia reducida en la carpeta temporal; el adjunto original no se toca."""
    import warnings
    from PIL import Image, ImageOps
    from inventory_worker import cancelled
    if identifier.startswith('capture:'):
        from inventory_captures import cover_content
        name, sha, content, at = cover_content(con, request['database'], identifier[8:]); field = 'Captura'
    else:
        row = current_attachment(con, identifier); name, sha, content = row[:3]; at = row[4]
        field = next((f['label'] for f in json.loads(row[5])['fields'] if f['id'] == row[6]), row[6])
    target = folder / f'{sha}-{size}.jpg'
    info = {'id': identifier, 'name': name, 'sha256': sha, 'bytes': len(content), 'at': at, 'file': target.name, 'field': field}
    temp = None
    try:
        if content[4:8] == b'ftyp':
            try:
                from pillow_heif import register_heif_opener
                register_heif_opener()
            except ImportError:
                raise Notice('Falta el componente para ver fotos HEIC. Reinstala ArchaeoHub o exporta el adjunto.')
        Image.init()
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content), formats=[f for f in IMAGE_FORMATS if f in Image.OPEN]) as image:
                info.update(width=image.width, height=image.height, format=image.format, taken=taken_at(image))
                if image.width * image.height > MAX_PIXELS:
                    raise Notice('La fotografía supera 80 megapíxeles. Exporta el adjunto para verla.')
                if not target.is_file():
                    cancelled(request); image.draft('RGB', (size, size)); image.load()
                    shown = ImageOps.exif_transpose(image); shown.thumbnail((size, size))
                    if shown.mode in ('RGBA', 'LA', 'P', 'PA'):
                        shown = shown.convert('RGBA'); base = Image.new('RGB', shown.size, '#ffffff')
                        base.paste(shown, mask=shown.getchannel('A')); shown = base
                    shown = shown.convert('RGB'); cancelled(request)
                    with tempfile.NamedTemporaryFile(dir=folder, suffix='.part', delete=False) as stream:
                        temp = Path(stream.name); shown.save(stream, format='JPEG', quality=86)
                    os.replace(temp, target); temp = None
    except Notice:
        raise
    except (Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise Notice('La fotografía supera 80 megapíxeles. Exporta el adjunto para verla.')
    except Exception as exc:
        # Los decodificadores fallan de formas muy distintas ante un archivo dañado.
        cancelled(request)
        raise Notice('La fotografía está dañada o su formato no es compatible.') from exc
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    return info


def media_folder(request):
    folder = Path(request.get('mediaDir') or '')
    if not request.get('mediaDir') or not folder.is_dir() or folder.is_symlink():
        raise ValueError('No hay carpeta temporal para las fotografías.')
    return folder


def trim_media(folder, keep, limit=300 * 1024 * 1024):
    """Acota la carpeta temporal; conserva lo que se acaba de pedir."""
    files = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in folder.glob('*.jpg')), key=lambda f: f[0])
    total = sum(f[1] for f in files)
    for _, size, path in files:
        if total <= limit:
            break
        if path.name not in keep:
            path.unlink(missing_ok=True); total -= size


def thumbnails(con, values, request):
    from inventory_worker import cancelled
    ids = values.get('attachments')
    if not isinstance(ids, list) or len(ids) > 200 or any(not isinstance(i, str) for i in ids):
        raise ValueError('Solicitud de miniaturas inválida.')
    folder = media_folder(request); found = {}
    for identifier in dict.fromkeys(ids):
        cancelled(request)
        # Una foto dañada no impide mostrar las demás.
        try:
            found[identifier] = {'file': render(con, identifier, 320, folder, request)['file']}
        except ValueError as exc:
            cancelled(request); found[identifier] = {'error': str(exc)}
    trim_media(folder, {v.get('file') for v in found.values()})
    return {'thumbnails': found}


def photo(con, values, request):
    from inventory_forms import limited
    folder = media_folder(request)
    info = render(con, limited(values.get('attachment'), 'Fotografía', 64, True), 2400, folder, request)
    trim_media(folder, {info['file']})
    return {'photo': info}


def dispatch(request):
    from inventory_worker import database, cancelled
    op = request['op']; values = request.get('values', {})
    if not isinstance(values, dict):
        raise ValueError('Parámetros de consulta inválidos.')
    with database(request['database']) as con:
        cancelled(request); prepare(con); cancelled(request)
        con.create_function('is_photo', 2, lambda head, name: int(is_photo(head, name)))
        # Permite cancelar también una consulta larga, sin esperar a que termine.
        con.set_progress_handler(lambda: int(bool(request.get('cancelFile')) and Path(request['cancelFile']).exists()), 200000)
        if op == 'explore.thumbnails':
            return thumbnails(con, values, request)
        if op == 'explore.photo':
            return photo(con, values, request)
        places = Places(con)
        if op == 'explore.browse':
            result = browse(con, places, values, request)
        elif op == 'explore.search':
            result = search(con, places, values, request)
        elif op == 'explore.locate':
            result = locate(con, places, values, request)
        elif op == 'explore.record':
            result = {'view': 'record', 'record': detail(con, places, values, request['database'])}
        else:
            raise ValueError('Operación de consulta no compatible.')
        if values.get('facets') is True:
            result['facets'] = facets(con)
        cancelled(request)
        return {'explorer': result}
