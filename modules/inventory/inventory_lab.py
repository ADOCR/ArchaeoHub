"""Trabajo de laboratorio: movimientos, descartes, situaciones y asociaciones.

Nada se borra. El estado vive en tablas propias; `raw_data` y las respuestas de ficha
conservan lo ingresado y `lab_records.overrides` guarda lo que cambió después.
"""
import json
import math
import uuid

PACKING = ('caja', 'bolsa_grande', 'bolsita')
KINDS = ('box', 'large_bag', 'small_bag')
FIELD_OF = dict(zip(KINDS, PACKING))
KIND_NAMES = {'box': 'Caja', 'large_bag': 'Bolsa grande', 'small_bag': 'Bolsita'}
LIMIT = 5000
STATUS = {'': 'En laboratorio', 'proposed': 'Apartado: descarte solicitado', 'authorized': 'Apartado: descarte autorizado',
          'natural': 'Fuera: no es material arqueológico', 'discarded': 'Descartado con autorización',
          'analysis': 'En análisis', 'loan': 'En préstamo o en otro lugar', 'missing': 'Faltante',
          'consumed': 'Consumido en análisis', 'delivered': 'Entregado', 'reintegrated': 'Reintegrado a su registro de origen'}
# Ya no están en su envase.
WITHDRAWN = ('natural', 'discarded', 'consumed', 'reintegrated')
# No se preparan para entregar: además de lo anterior, lo que hoy no está en el laboratorio.
NOT_DELIVERED = (*WITHDRAWN, 'analysis', 'loan', 'missing')
# tipo: (nombre, estados de partida, estado final). None: cualquiera, o conserva el actual.
SITUATIONS = {
    'analysis': ('Sale a análisis', ('',), 'analysis'),
    'consumed': ('Se consumió en análisis', ('', 'analysis'), 'consumed'),
    'loan': ('Sale en préstamo o a otro lugar', ('',), 'loan'),
    'returned': ('Regresa al laboratorio', ('analysis', 'loan', 'delivered'), ''),
    'missing': ('No aparece', ('',), 'missing'),
    'found': ('Apareció', ('missing',), ''),
    'delivered': ('Se entregó al museo', ('',), 'delivered'),
    'broken': ('Se rompió', None, None),
    'joined': ('Se unieron o pegaron piezas', None, None),
    'late': ('Apareció al lavar o procesar', None, None),
    'label': ('Etiqueta perdida o ilegible', None, None),
    'contaminated': ('Contaminado o mezclado', None, None),
    'structure': ('Es parte de una estructura o rasgo', None, None),
    'note': ('Otra observación', None, None)}
EVENTS = {'move': 'Movimiento', 'split': 'Se separó una parte', 'discard_natural': 'No es material arqueológico',
          'discard_proposed': 'Descarte solicitado', 'discard_authorized': 'Descarte autorizado',
          'discard_rejected': 'Descarte no autorizado', 'discard_executed': 'Descarte realizado',
          'recount': 'Nuevo conteo', 'reclassify': 'Cambio de clasificación', 'renumber': 'Reajuste de números de artefacto', **{k: v[0] for k, v in SITUATIONS.items()}}
LINKS = {'inside': ('Dentro de', 'Contiene'), 'attached': ('Adherido a', 'Tiene adherido'), 'beside': ('Junto a', 'Junto a'),
         'same': ('Misma muestra o pieza que', 'Misma muestra o pieza que'), 'refit': ('Remonta con', 'Remonta con'),
         'other': ('Asociado con', 'Asociado con')}
CERTAINTY = {'field': 'Observado en campo', 'lab': 'Observado en laboratorio', 'doubt': 'Por confirmar'}
# Salidas parciales que reducen lo contado, posteriores al último conteo del registro.
REMOVED = """SELECT l.record_id,l.category,SUM(l.quantity) FROM lab_lines l JOIN lab_events e ON e.id=l.event_id
 WHERE l.whole=0 AND l.quantity IS NOT NULL AND e.reverted='' AND e.kind IN ('discard_natural','discard_proposed','consumed','missing','delivered')
 AND e.id NOT IN (SELECT json_extract(x.detail,'$.discard') FROM lab_events x WHERE x.kind='discard_rejected' AND x.reverted='')
 AND e.rowid>COALESCE((SELECT MAX(y.rowid) FROM lab_events y JOIN lab_lines z ON z.event_id=y.id WHERE y.kind='recount' AND y.reverted='' AND z.record_id=l.record_id),0)"""


def initialize(con):
    for statement in (
            "CREATE TABLE IF NOT EXISTS lab_events(id TEXT PRIMARY KEY,kind TEXT NOT NULL,at TEXT NOT NULL,responsible TEXT NOT NULL,reason TEXT NOT NULL,note TEXT NOT NULL,reference TEXT NOT NULL,detail TEXT NOT NULL,reverted TEXT NOT NULL DEFAULT '')",
            'CREATE TABLE IF NOT EXISTS lab_lines(event_id TEXT NOT NULL REFERENCES lab_events(id),record_id TEXT NOT NULL REFERENCES records(id),whole INTEGER NOT NULL,category TEXT NOT NULL,quantity REAL,weight REAL,PRIMARY KEY(event_id,record_id,category))',
            "CREATE TABLE IF NOT EXISTS lab_records(record_id TEXT PRIMARY KEY REFERENCES records(id),overrides TEXT NOT NULL,status TEXT NOT NULL DEFAULT '',parent TEXT NOT NULL DEFAULT '')",
            'CREATE TABLE IF NOT EXISTS lab_containers(container_id INTEGER PRIMARY KEY REFERENCES containers(id),event_id TEXT NOT NULL,destination TEXT NOT NULL)',
            "CREATE TABLE IF NOT EXISTS lab_links(id TEXT PRIMARY KEY,a TEXT NOT NULL REFERENCES records(id),b TEXT NOT NULL REFERENCES records(id),kind TEXT NOT NULL,certainty TEXT NOT NULL,part TEXT NOT NULL,note TEXT NOT NULL,responsible TEXT NOT NULL,at TEXT NOT NULL,voided TEXT NOT NULL DEFAULT '')",
            'CREATE INDEX IF NOT EXISTS lab_lines_record ON lab_lines(record_id)'):
        con.execute(statement)


def exists(con):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lab_links'").fetchone())


def text_of(values, key, label, limit=200, required=False):
    from inventory_forms import limited
    value = values.get(key)
    if required and (value is None or not str(value).strip()):
        raise ValueError('Completa: ' + label + '.')
    return limited('' if value is None else value, label, limit)


def same(a, b):
    return ('' if a is None else str(a).strip()) == ('' if b is None else str(b).strip())


# --- Estado de registros ---------------------------------------------------

def state(con, rid):
    row = con.execute('SELECT overrides,status,parent FROM lab_records WHERE record_id=?', (rid,)).fetchone()
    return (json.loads(row[0]), row[1], row[2]) if row else ({}, '', '')


def set_state(con, rid, overrides=None, status=None, parent=None):
    old = state(con, rid)
    new = (old[0] if overrides is None else overrides, old[1] if status is None else status, old[2] if parent is None else parent)
    con.execute('INSERT INTO lab_records VALUES(?,?,?,?) ON CONFLICT(record_id) DO UPDATE SET overrides=excluded.overrides,status=excluded.status,parent=excluded.parent',
                (rid, json.dumps(new[0], ensure_ascii=False), new[1], new[2]))


def keep_changes(con, rid, raw, changes):
    """Una corrección no deshace lo hecho en laboratorio: devuelve lo vigente o rechaza el conflicto."""
    if not exists(con):
        return {}
    overrides, status, _ = state(con, rid)
    if status in WITHDRAWN:
        raise ValueError('Este registro ya salió del inventario activo. Revierte ese paso en «Laboratorio» antes de corregirlo.')
    for key, current in overrides.items():
        if key in changes and not same(changes[key], raw.get(key)) and not same(changes[key], current):
            what = 'su envase' if key in PACKING else 'su número de artefacto' if key == 'numero_especimen' else 'su cantidad o clasificación'
            raise ValueError(f'En laboratorio ya se cambió {what}. Cámbialo otra vez desde «Laboratorio»; aquí se corrige lo demás.')
    return overrides


def snapshot_of(con, rid):
    row = con.execute('SELECT container_id,context_id,collection,data,revision FROM records WHERE id=?', (rid,)).fetchone()
    overrides, status, parent = state(con, rid)
    return {'id': rid, 'container': row[0], 'context': row[1], 'collection': row[2], 'data': row[3], 'revision': row[4],
            'overrides': overrides, 'status': status, 'parent': parent}


def write_record(con, rid, data):
    """Guarda los datos vigentes sin tocar lo ingresado; el valor anterior queda en audit."""
    from inventory_worker import place, put_materials, dumps, stamp
    before, source = con.execute('SELECT data,source_id FROM records WHERE id=?', (rid,)).fetchone()
    context, container, collection = place(con, data, source)
    con.execute('UPDATE records SET context_id=?,container_id=?,collection=?,data=?,revision=revision+1 WHERE id=?', (context, container, collection, dumps(data), rid))
    con.execute('DELETE FROM materials WHERE record_id=?', (rid,)); put_materials(con, rid, data)
    con.execute('INSERT INTO audit(record_id,action,at,before_data,after_data) VALUES(?,?,?,?,?)', (rid, 'laboratory', stamp(), before, dumps(data)))


def override(con, rid, changes, status=None):
    from inventory_worker import prepare_manual
    data, raw, source = con.execute('SELECT data,raw_data,source_id FROM records WHERE id=?', (rid,)).fetchone()
    data = json.loads(data); merged = {**state(con, rid)[0], **changes}
    if source is None and not set(changes) <= set(PACKING):
        data = prepare_manual({**json.loads(raw), **merged, 'registro': rid})
    else:
        data.update(changes)
    write_record(con, rid, data); set_state(con, rid, merged, status)


def withdraw(con, rid, status):
    """Sale de su envase; la procedencia y lo ingresado se conservan."""
    override(con, rid, {k: None for k in PACKING}, status)


def title(con, rid):
    from inventory_explorer import row_title, provenance
    row = con.execute('SELECT collection,data FROM records WHERE id=?', (rid,)).fetchone()
    if not row:
        return rid
    data = json.loads(row[1]); where = provenance(data)
    return row_title(row[0], data) + (' · ' + where if where else '')


# --- Envases ---------------------------------------------------------------

def path(con, identifier):
    found = []
    while identifier is not None:
        row = con.execute('SELECT parent_id,kind,code FROM containers WHERE id=?', (identifier,)).fetchone()
        if not row or len(found) >= 8:
            raise ValueError('No se encuentra ese envase o su jerarquía requiere revisión.')
        found.insert(0, (identifier, row[1], row[2])); identifier = row[0]
    return found


def named(parts):
    return ' › '.join(KIND_NAMES.get(k, 'Envase') + ' ' + c for k, c in parts)


def container_name(con, identifier):
    return named([p[1:] for p in path(con, identifier)]) if identifier is not None else 'Sin envase'


def tree(con, identifier):
    return [r[0] for r in con.execute('WITH RECURSIVE t(id) AS (SELECT ? UNION SELECT c.id FROM containers c JOIN t ON c.parent_id=t.id) SELECT id FROM t', (identifier,))]


def records_in(con, identifier):
    marks = ','.join(str(int(i)) for i in tree(con, identifier))
    return [r[0] for r in con.execute(f'SELECT id FROM records WHERE container_id IN ({marks}) ORDER BY rowid')]


def ensure_container(con, parts):
    from inventory_worker import dumps
    parent = None; done = []
    for kind, code in parts:
        done.append([kind, code]); signature = dumps(done)
        con.execute('INSERT OR IGNORE INTO containers(parent_id,kind,code,signature) VALUES(?,?,?,?)', (parent, kind, code, signature))
        parent = con.execute('SELECT id FROM containers WHERE signature=?', (signature,)).fetchone()[0]
    return parent


def destination_of(values):
    supplied = values.get('destination')
    parts = [(kind, code) for kind, field in FIELD_OF.items() if (code := text_of(supplied, field, KIND_NAMES[kind]))] if isinstance(supplied, dict) else []
    if not parts:
        raise ValueError('Indica la caja o bolsa de destino.')
    return parts


def packing_of(parts):
    codes = dict(parts)
    return {field: codes.get(kind) for kind, field in FIELD_OF.items()}


def container_snapshot(con, identifier):
    parent, signature = con.execute('SELECT parent_id,signature FROM containers WHERE id=?', (identifier,)).fetchone()
    location = con.execute('SELECT location FROM container_locations WHERE container_id=?', (identifier,)).fetchone()
    return {'id': identifier, 'parent': parent, 'signature': signature, 'location': location[0] if location else ''}


def set_location(con, identifier, location):
    from inventory_forms import now
    if location:
        con.execute('INSERT INTO container_locations VALUES(?,?,?) ON CONFLICT(container_id) DO UPDATE SET location=excluded.location,updated_at=excluded.updated_at', (identifier, location, now()))
    else:
        con.execute('DELETE FROM container_locations WHERE container_id=?', (identifier,))


def reparent(con, identifier, parts):
    """Cambia una bolsa de lugar conservando su identidad y su QR."""
    from inventory_worker import dumps
    kind, code = con.execute('SELECT kind,code FROM containers WHERE id=?', (identifier,)).fetchone()
    if any(KINDS.index(k) >= KINDS.index(kind) for k, _ in parts):
        raise ValueError(f'{KIND_NAMES[kind]} {code} no cabe dentro de ese destino. Elige un envase más grande.')
    parent = ensure_container(con, parts); plan = []
    for current in tree(con, identifier):
        chain = path(con, current); index = next(i for i, c in enumerate(chain) if c[0] == identifier)
        new = [*parts, *[(k, c) for _, k, c in chain[index:]]]; signature = dumps([list(p) for p in new])
        if con.execute('SELECT 1 FROM containers WHERE signature=? AND id<>?', (signature, current)).fetchone():
            raise ValueError(f'En el destino ya existe {KIND_NAMES[kind]} {code}. Pasa su contenido a esa bolsa o usa otro destino.')
        plan.append((current, new, signature))
    con.execute('UPDATE containers SET parent_id=? WHERE id=?', (parent, identifier))
    for current, new, signature in plan:
        con.execute('UPDATE containers SET signature=? WHERE id=?', (signature, current))
    for current, new, _ in plan:
        for (rid,) in con.execute('SELECT id FROM records WHERE container_id=?', (current,)).fetchall():
            override(con, rid, packing_of(new))
    # La ubicación propia deja de valer: ahora está donde esté su nuevo envase.
    set_location(con, identifier, '')


def retired(con, identifier):
    """Destino de un envase fuera de uso, o None. Si volvió a recibir material, está en uso."""
    if not exists(con):
        return None
    row = con.execute('SELECT destination,event_id FROM lab_containers WHERE container_id=?', (identifier,)).fetchone()
    if not row or records_in(con, identifier):
        return None
    event = con.execute('SELECT at FROM lab_events WHERE id=?', (row[1],)).fetchone()
    target = int(row[0])
    return {'at': event[0] if event else '', 'id': target, 'title': container_name(con, target)}


# --- Bitácora ----------------------------------------------------------------

def responsible_of(con, values):
    """Arqueólogo a cargo: se escribe una sola vez y es el mismo de las etiquetas."""
    from inventory_labels import settings_of
    name = text_of(values, 'responsible', 'Arqueólogo a cargo')
    current = settings_of(con, {'investigator': name} if name else None)['investigator']
    if not current:
        raise ValueError('Escribe una vez el nombre del arqueólogo a cargo; quedará guardado en este inventario.')
    return current


def log(con, values, kind, detail, lines=(), reason_required=False):
    from inventory_forms import now
    identifier = str(uuid.uuid4())
    con.execute('INSERT INTO lab_events VALUES(?,?,?,?,?,?,?,?,?)', (
        identifier, kind, now(), responsible_of(con, values), text_of(values, 'reason', 'Motivo', 300, reason_required),
        text_of(values, 'note', 'Nota', 4000), text_of(values, 'reference', 'Documento de referencia', 300),
        json.dumps(detail, ensure_ascii=False), ''))
    con.executemany('INSERT INTO lab_lines VALUES(?,?,?,?,?,?)', [(identifier, *line) for line in lines])
    return identifier


def whole(records):
    return [(r, 1, '', None, None) for r in records]


def container_id(con, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not con.execute('SELECT 1 FROM containers WHERE id=?', (int(value),)).fetchone():
        raise ValueError('No se encuentra ese envase en el inventario.')
    return int(value)


def selection(con, values):
    """Registros elegidos, o todo lo que hay en un envase."""
    ids = values.get('records')
    if ids is None and values.get('container') is not None:
        ids = records_in(con, container_id(con, values['container']))
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids):
        raise ValueError('Selecciona al menos un material.')
    ids = list(dict.fromkeys(ids))
    if len(ids) > LIMIT:
        raise ValueError(f'Selecciona hasta {LIMIT} registros por operación.')
    for rid in ids:
        if not con.execute('SELECT 1 FROM records WHERE id=?', (rid,)).fetchone():
            raise ValueError('Uno de los materiales no está en el inventario.')
    return ids


def single(con, values, action):
    ids = selection(con, values)
    if len(ids) != 1:
        raise ValueError(f'Para {action}, selecciona un único registro.')
    return ids[0]


def require(con, ids, allowed, action):
    for rid in ids:
        status = state(con, rid)[1]
        if status not in allowed:
            raise ValueError(f'No se puede {action}: «{title(con, rid)}» está como «{STATUS[status]}».')


def finish(con, detail):
    """Anota cómo quedó todo, para saber si después algo cambió."""
    detail['after'] = [{k: v for k, v in snapshot_of(con, r['id']).items() if k in ('id', 'revision', 'status')} for r in detail['before']]
    detail['containersAfter'] = [container_snapshot(con, c['id']) for c in detail.get('containers', [])]
    return detail


# --- Operaciones ---------------------------------------------------------------

def move(con, values):
    """Todo el contenido de un envase, una bolsa completa o los registros elegidos."""
    parts = destination_of(values); mode = values.get('mode', 'records')
    if mode not in ('records', 'contents', 'bag'):
        raise ValueError('Tipo de movimiento no reconocido.')
    origin = container_id(con, values.get('container')) if mode != 'records' else None
    ids = selection(con, values) if mode == 'records' else records_in(con, origin)
    if len(ids) > LIMIT:
        raise ValueError(f'Mueve hasta {LIMIT} registros por operación.')
    require(con, ids, [s for s in STATUS if s not in (*WITHDRAWN, 'delivered')], 'mover')
    origins = {}
    detail = {'before': [snapshot_of(con, r) for r in ids], 'containers': [], 'retired': [], 'mode': mode}
    for item in detail['before']:
        name = container_name(con, item['container']); origins[name] = origins.get(name, 0) + 1
    detail['from'] = origins if mode == 'records' else {container_name(con, origin): len(ids)}
    target = None
    if mode == 'bag':
        chain = path(con, origin)
        if chain[-1][1] == 'box':
            raise ValueError('Una caja no va dentro de otra. Cambia su ubicación o pasa su contenido.')
        if [tuple(p[1:]) for p in chain[:-1]] == parts:
            raise ValueError('Esa bolsa ya está en ese destino.')
        detail['containers'] = [container_snapshot(con, c) for c in tree(con, origin)]
        reparent(con, origin, parts)
        detail['to'] = container_name(con, origin)
    else:
        target = ensure_container(con, parts); direct = ids
        if mode == 'contents':
            if target in tree(con, origin):
                raise ValueError('El destino está dentro del mismo envase.')
            # Una bolsa vacía y fuera de uso no se arrastra al nuevo envase.
            children = [r[0] for r in con.execute('SELECT id FROM containers WHERE parent_id=?', (origin,)).fetchall() if not retired(con, r[0])]
            direct = [r[0] for r in con.execute('SELECT id FROM records WHERE container_id=?', (origin,))]
            if not ids and not children:
                raise ValueError('Ese envase ya está vacío.')
            detail['containers'] = [container_snapshot(con, c) for child in children for c in tree(con, child)]
            for child in children:
                reparent(con, child, parts)
        moved = [r for r in direct if con.execute('SELECT container_id FROM records WHERE id=?', (r,)).fetchone()[0] != target]
        if mode == 'records' and not moved:
            raise ValueError('Los materiales ya están en ese destino.')
        for rid in moved:
            override(con, rid, packing_of(parts))
        detail['to'] = container_name(con, target)
        if values.get('retire', True) is not False:
            emptied = {origin} if mode == 'contents' else {b['container'] for b in detail['before']} - {None, target}
            detail['retired'] = sorted(c for c in emptied if not records_in(con, c) and target not in tree(con, c))
    event = log(con, values, 'move', finish(con, detail), whole(ids))
    for c in detail['retired']:
        con.execute('INSERT INTO lab_containers VALUES(?,?,?) ON CONFLICT(container_id) DO UPDATE SET event_id=excluded.event_id,destination=excluded.destination', (c, event, str(target)))
    return event


def declared(data):
    from inventory_worker import CATEGORIES
    source = data.get('desglose_declarado') if isinstance(data.get('desglose_declarado'), dict) else data
    return {k: source.get(k) for k in CATEGORIES}


def amounts(values):
    """Cantidades escritas por la persona; vacío es «sin contar», nunca cero."""
    from inventory_worker import CATEGORIES, count, number
    supplied = values.get('counts') or {}
    if not isinstance(supplied, dict) or set(supplied) - set(CATEGORIES):
        raise ValueError('Cantidades no reconocidas.')
    counts = {k: n for k, v in supplied.items() if (n := count(v, CATEGORIES[k])) is not None}
    return counts, count(values.get('quantity'), 'Cantidad'), number(values.get('weight'), 'Peso')


def removed(con, rid):
    """Lo que ya salió por partes de un registro y sigue vigente."""
    return {c: q for _, c, q in con.execute(REMOVED + ' AND l.record_id=? GROUP BY l.record_id,l.category', (rid,))}


def numeric(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def part_lines(con, rid, values):
    """Salida de una parte: se comprueba sólo contra lo que sí se contó."""
    counts, quantity, weight = amounts(values)
    data = json.loads(con.execute('SELECT data FROM records WHERE id=?', (rid,)).fetchone()[0]); have = declared(data); gone = removed(con, rid)
    message = 'La parte supera lo contado en el registro. Revisa la cantidad o registra primero el nuevo conteo.'
    for key, value in counts.items():
        if numeric(have.get(key)) is not None and value + gone.get(key, 0) > have[key]:
            raise ValueError(message)
    if counts and quantity is not None and quantity != sum(counts.values()):
        raise ValueError('La cantidad no coincide con la suma por material.')
    total = quantity if quantity is not None else sum(counts.values()) if counts else None
    known = [v for v in have.values() if numeric(v) is not None]
    limit = numeric(data.get('cantidad_original')); limit = sum(known) if limit is None and known else limit
    if total is not None and limit is not None and total + sum(gone.values()) > limit:
        raise ValueError(message)
    return [(rid, 0, k, n, weight if i == 0 else None) for i, (k, n) in enumerate(counts.items())] or [(rid, 0, '', quantity, weight)]


def event_lines(con, ids, values):
    if values.get('part') is not True:
        return whole(ids), False
    if len(ids) != 1:
        raise ValueError('Para registrar sólo una parte, selecciona un único registro.')
    return part_lines(con, ids[0], values), True


def discard(con, values):
    """Lo no arqueológico lo decide el arqueólogo a cargo; lo arqueológico sólo se solicita."""
    ids = selection(con, values); natural = values.get('natural') is True
    require(con, ids, ('',), 'descartar')
    lines, part = event_lines(con, ids, values)
    detail = {'before': [snapshot_of(con, r) for r in ids], 'part': part}
    if not part:
        for rid in ids:
            if natural:
                withdraw(con, rid, 'natural')
            else:
                set_state(con, rid, status='proposed')
    return log(con, values, 'discard_natural' if natural else 'discard_proposed', finish(con, detail), lines, True)


def discard_state(con, identifier):
    row = con.execute("SELECT kind FROM lab_events WHERE json_extract(detail,'$.discard')=? AND reverted='' ORDER BY rowid DESC LIMIT 1", (identifier,)).fetchone()
    return row[0] if row else 'discard_proposed'


def resolve_discard(con, values):
    identifier = text_of(values, 'event', 'Descarte', 64, True); step = values.get('step')
    row = con.execute("SELECT detail FROM lab_events WHERE id=? AND kind='discard_proposed' AND reverted=''", (identifier,)).fetchone()
    if not row:
        raise ValueError('No se encuentra esa solicitud de descarte.')
    current = discard_state(con, identifier)
    if step not in {'discard_proposed': ('authorized', 'rejected'), 'discard_authorized': ('executed', 'rejected')}.get(current, ()):
        raise ValueError('Primero anota la autorización del descarte.' if step == 'executed' and current == 'discard_proposed' else 'Ese descarte ya se resolvió.')
    text_of(values, 'reference', 'número de resolución, oficio o acta', 300, step != 'rejected')
    request = json.loads(row[0]); ids = [r['id'] for r in request['before']]; part = request['part']
    if not part:
        require(con, ids, ('proposed', 'authorized'), 'resolver el descarte')
    detail = {'discard': identifier, 'before': [snapshot_of(con, r) for r in ids], 'part': part}
    if not part:
        for rid in ids:
            if step == 'executed':
                withdraw(con, rid, 'discarded')
            else:
                set_state(con, rid, status='authorized' if step == 'authorized' else '')
    lines = con.execute('SELECT record_id,whole,category,quantity,weight FROM lab_lines WHERE event_id=?', (identifier,)).fetchall()
    return log(con, values, 'discard_' + step, finish(con, detail), lines, step == 'rejected')


def situation(con, values):
    kind = values.get('situation')
    if kind not in SITUATIONS:
        raise ValueError('Elige qué ocurrió.')
    name, origins, target = SITUATIONS[kind]; ids = selection(con, values)
    if origins is not None:
        require(con, ids, origins, 'registrar «' + name + '»')
    lines, part = event_lines(con, ids, values)
    if part and kind in ('returned', 'found'):
        raise ValueError('Para lo que regresa en parte, registra una observación con la cantidad.')
    detail = {'before': [snapshot_of(con, r) for r in ids], 'part': part}
    if kind == 'delivered':
        # Copia fija de lo entregado: los cambios posteriores no la alteran.
        detail['delivery'] = [{'record': b['id'], 'container': container_name(con, b['container']), 'data': json.loads(b['data'])} for b in detail['before']]
    if target is not None and not part:
        for rid in ids:
            if target in WITHDRAWN:
                withdraw(con, rid, target)
            else:
                set_state(con, rid, status=target)
    return log(con, values, kind, finish(con, detail), lines, kind in ('missing', 'note', 'contaminated', 'structure'))


def manual_only(con, rid, action):
    row = con.execute('SELECT data,raw_data,source_id FROM records WHERE id=?', (rid,)).fetchone()
    if row[2] is not None:
        raise ValueError(f'Este registro viene de una tabla importada; no se puede {action} aquí sin alterar su procedencia. Sí puedes moverlo, descartarlo o registrar lo ocurrido.')
    return json.loads(row[0]), json.loads(row[1])


def split(con, values):
    """Separa una parte en otro registro: otra bolsa, otra clasificación o un artefacto identificado."""
    from inventory_worker import COLLECTIONS, CATEGORIES, prepare_manual, put_record, number as to_number
    rid = single(con, values, 'separar una parte'); require(con, [rid], ('',), 'separar una parte'); data, raw = manual_only(con, rid, 'dividirlo')
    parts = destination_of(values); counts, quantity, weight = amounts(values); have = declared(data); original = numeric(data.get('cantidad_original'))
    if removed(con, rid):
        raise ValueError('Este registro ya tiene salidas parciales. Registra su nuevo conteo antes de separar otra parte.')
    known = {k: v for k, v in have.items() if v is not None}; left = {}; everything = 'Para pasar todo, usa «Mover». La parte debe ser menor que el total.'
    if known:
        if not counts:
            raise ValueError('Este registro ya está contado: escribe cuánto pasas de cada material.')
        for key, value in counts.items():
            if key not in known or value > known[key]:
                raise ValueError('La parte supera lo contado en ' + CATEGORIES[key] + '.')
            left[key] = known[key] - value
        if quantity is not None and quantity != sum(counts.values()):
            raise ValueError('La cantidad no coincide con la suma por material.')
        quantity = sum(counts.values())
        if quantity >= sum(known.values()):
            raise ValueError(everything)
    elif counts:
        raise ValueError('El registro no tiene desglose por material: usa la cantidad total o déjala sin contar.')
    if original is not None:
        if quantity is None:
            raise ValueError('Este registro ya está contado: escribe cuánto pasas.')
        if quantity >= original:
            raise ValueError(everything)
        left['cantidad_original'] = original - quantity
    if quantity == 0:
        raise ValueError('La parte separada no puede ser cero.')
    have_weight = to_number(data.get('peso_g'), 'Peso')
    if have_weight is not None:
        if weight is None or weight >= have_weight:
            raise ValueError('Escribe el peso de la parte; debe ser menor que el del registro.')
        left['peso_g'] = round(have_weight - weight, 6)
    collection = text_of(values, 'collection', 'Colección') or data.get('collection_type')
    if collection not in COLLECTIONS:
        raise ValueError('Tipo de colección no reconocido.')
    keep_total = original is not None or not known or collection != 'fragmentaria'
    child = {**raw, **state(con, rid)[0], **{k: counts.get(k) for k in CATEGORIES}, 'cantidad_original': quantity if keep_total else None,
             'peso_g': weight, **packing_of(parts), 'collection_type': collection, 'numero_especimen': text_of(values, 'number', 'Número propio', 100) or None}
    child.pop('registro', None); child.pop('duplicado_de', None)
    # Las marcas describen el conjunto original; la parte separada se vuelve a marcar.
    from inventory_marks import KEYS
    for key in KEYS:
        child.pop(key, None)
    detail = {'before': [snapshot_of(con, rid)], 'to': named(parts)}
    if left:
        override(con, rid, left)
    row = prepare_manual(child); new = row['registro']; put_record(con, row, child); set_state(con, new, parent=rid)
    detail.update(child=new, childRevision=1)
    lines = [(rid, 0, k, n, weight if i == 0 else None) for i, (k, n) in enumerate(counts.items())] or [(rid, 0, '', quantity, weight)]
    return log(con, values, 'split', finish(con, detail), [*lines, (new, 1, '', quantity, weight)], True)


def recount(con, values):
    """Conteo de laboratorio. El anterior queda en la bitácora."""
    rid = single(con, values, 'anotar un nuevo conteo'); require(con, [rid], ('',), 'contar'); data, _ = manual_only(con, rid, 'cambiar su conteo')
    counts, quantity, weight = amounts(values)
    if not counts and quantity is None and weight is None:
        raise ValueError('Escribe al menos una cantidad o un peso.')
    changes = dict(counts)
    if quantity is not None:
        changes['cantidad_original'] = quantity
    elif counts and data.get('collection_type', 'fragmentaria') == 'fragmentaria':
        # El total se deriva del desglose explícito; el conteo anterior deja de ser comparable.
        changes['cantidad_original'] = None
    if weight is not None:
        changes['peso_g'] = weight
    detail = {'before': [snapshot_of(con, rid)]}
    override(con, rid, changes)
    return log(con, values, 'recount', finish(con, detail), [(rid, 1, '', quantity, weight)])


def reclassify(con, values):
    from inventory_worker import COLLECTIONS
    rid = single(con, values, 'reclasificar'); require(con, [rid], ('',), 'reclasificar'); data, _ = manual_only(con, rid, 'reclasificarlo')
    collection = text_of(values, 'collection', 'Colección', 200, True); number = text_of(values, 'number', 'Número propio', 100)
    if collection not in COLLECTIONS:
        raise ValueError('Tipo de colección no reconocido.')
    if collection == data.get('collection_type') and not number:
        raise ValueError('El registro ya tiene esa clasificación.')
    changes = {'collection_type': collection}
    if number:
        changes['numero_especimen'] = number
    detail = {'before': [snapshot_of(con, rid)], 'to': collection}
    override(con, rid, changes)
    from inventory_numbers import check
    check(con, rid, json.loads(snapshot_of(con, rid)['data']), data)
    return log(con, values, 'reclassify', finish(con, detail), whole([rid]), True)


def revert(con, values):
    """Deshace el paso si nada posterior depende de él; ambos quedan en la bitácora."""
    from inventory_worker import stamp, dumps, put_materials, CATEGORIES
    identifier = text_of(values, 'event', 'Paso', 64, True)
    row = con.execute('SELECT kind,detail,reverted FROM lab_events WHERE id=?', (identifier,)).fetchone()
    if not row or row[2]:
        raise ValueError('Ese paso no existe o ya se revirtió.')
    reason = text_of(values, 'reason', 'Motivo de la reversión', 300, True); who = responsible_of(con, values)
    kind = row[0]; detail = json.loads(row[1])
    if kind == 'discard_executed':
        raise ValueError('Un descarte realizado no se deshace. Si hubo un error, agrega una observación que lo explique.')
    if kind == 'discard_proposed' and discard_state(con, identifier) != 'discard_proposed':
        raise ValueError('Primero revierte la resolución de este descarte.')
    if kind == 'discard_authorized' and discard_state(con, detail['discard']) != 'discard_authorized':
        raise ValueError('Primero revierte el último paso de este descarte.')
    if kind in ('discard_natural', 'discard_proposed', 'discard_rejected', 'consumed', 'missing', 'delivered') and detail.get('part') and con.execute(
            "SELECT 1 FROM lab_lines l JOIN lab_events e ON e.id=l.event_id WHERE e.reverted='' AND e.rowid>(SELECT rowid FROM lab_events WHERE id=?) AND l.record_id=?", (identifier, detail['before'][0]['id'])).fetchone():
        raise ValueError('Después hay otros pasos sobre este registro. Revierte primero lo más reciente.')
    known = {a['id']: a for a in detail['after']}; changed = {}
    for before in detail['before']:
        then = known[before['id']]
        if (before['revision'], before['status']) == (then['revision'], then['status']):
            continue
        current = snapshot_of(con, before['id'])
        if (current['revision'], current['status']) != (then['revision'], then['status']):
            raise ValueError(f'«{title(con, before["id"])}» cambió después. Revierte primero lo más reciente o registra un paso nuevo.')
        changed[before['id']] = before
    moving = []
    for before, then in zip(detail.get('containers', []), detail.get('containersAfter', [])):
        if container_snapshot(con, before['id'])['signature'] != then['signature']:
            raise ValueError('Uno de los envases se movió después. Revierte primero lo más reciente.')
        if before != then:
            moving.append(before)
        # Lo que entró después en una bolsa movida la acompaña; devolverla sola lo dejaría con otro envase.
        for (rid,) in con.execute('SELECT id FROM records WHERE container_id=?', (before['id'],)).fetchall():
            if rid not in known:
                raise ValueError('Después entró otro material en esa bolsa. Registra un movimiento nuevo.')
    if kind == 'split':
        child = detail['child']; current = snapshot_of(con, child)
        if current['revision'] != detail['childRevision'] or current['status'] or con.execute("SELECT 1 FROM lab_lines l JOIN lab_events e ON e.id=l.event_id WHERE l.record_id=? AND e.id<>? AND e.reverted=''", (child, identifier)).fetchone():
            raise ValueError('La parte separada cambió después. Revierte primero lo más reciente.')
        # No se borra: queda vacía y dice adónde volvió.
        override(con, child, {**{k: None for k in (*PACKING, *CATEGORIES)}, 'cantidad_original': None, 'peso_g': None}, 'reintegrated')
    for before in moving:
        con.execute('UPDATE containers SET signature=? WHERE id=?', ('revert:' + str(before['id']), before['id']))
    for before in moving:
        if con.execute('SELECT 1 FROM containers WHERE signature=?', (before['signature'],)).fetchone():
            raise ValueError('El lugar anterior ya lo ocupa otro envase con el mismo código. Registra un movimiento nuevo.')
        con.execute('UPDATE containers SET parent_id=?,signature=? WHERE id=?', (before['parent'], before['signature'], before['id']))
        set_location(con, before['id'], before['location'])
    replaced = {}
    for rid, before in changed.items():
        replaced[rid] = json.loads(con.execute('SELECT data FROM records WHERE id=?', (rid,)).fetchone()[0])
        if snapshot_of(con, rid)['revision'] != before['revision']:
            old = con.execute('SELECT data FROM records WHERE id=?', (rid,)).fetchone()[0]
            con.execute('UPDATE records SET container_id=?,context_id=?,collection=?,data=?,revision=revision+1 WHERE id=?', (before['container'], before['context'], before['collection'], before['data'], rid))
            con.execute('DELETE FROM materials WHERE record_id=?', (rid,)); put_materials(con, rid, json.loads(before['data']))
            con.execute('INSERT INTO audit(record_id,action,at,before_data,after_data) VALUES(?,?,?,?,?)', (rid, 'laboratory-revert', stamp(), old, before['data']))
        set_state(con, rid, before['overrides'], before['status'], before['parent'])
    restore_numbers(con, kind, detail, changed, replaced)
    con.execute('DELETE FROM lab_containers WHERE event_id=?', (identifier,))
    con.execute('UPDATE lab_events SET reverted=? WHERE id=?', (dumps({'at': stamp(), 'responsible': who, 'reason': reason}), identifier))
    return identifier


def restore_numbers(con, kind, detail, changed, replaced):
    """Deshacer no puede dejar dos artefactos con el mismo número."""
    from inventory_numbers import KEY, LAST, read, store, taken, highest, base, written, copy_of
    if not read(con, KEY):
        return
    if kind == 'renumber':
        store(con, KEY, detail['series']); store(con, LAST, max(detail['last'] or 0, highest(con)))
    # Se comprueba al final: a mitad de camino la serie se cruza consigo misma.
    for rid, before in changed.items():
        data = json.loads(before['data']); was = replaced[rid]
        number = base(written(data))
        # Deshacer un movimiento no toca el número: los repetidos antiguos no lo impiden.
        same_number = was.get('collection_type') == data.get('collection_type') and written(was) == written(data)
        if before['collection'] == 'artefactos' and number and not copy_of(data) and not same_number:
            taken(con, written(data), rid)


# --- Asociaciones ------------------------------------------------------------------

def link(con, values):
    from inventory_forms import now
    a = text_of(values, 'record', 'Material', 256, True); b = text_of(values, 'other', 'Material asociado', 256, True)
    kind = values.get('kind'); certainty = values.get('certainty')
    if kind not in LINKS or certainty not in CERTAINTY:
        raise ValueError('Elige el tipo de asociación y cómo se sabe.')
    selection(con, {'records': [a, b]})
    if a == b:
        raise ValueError('Elige dos materiales distintos.')
    if con.execute("SELECT 1 FROM lab_links WHERE kind=? AND voided='' AND ((a=? AND b=?) OR (a=? AND b=?))", (kind, a, b, b, a)).fetchone():
        raise ValueError('Esa asociación ya está registrada.')
    identifier = str(uuid.uuid4())
    con.execute('INSERT INTO lab_links VALUES(?,?,?,?,?,?,?,?,?,?)', (
        identifier, a, b, kind, certainty, text_of(values, 'part', 'Parte asociada', 300), text_of(values, 'note', 'Nota', 4000), responsible_of(con, values), now(), ''))
    return identifier


def unlink(con, values):
    from inventory_worker import dumps, stamp
    identifier = text_of(values, 'link', 'Asociación', 64, True); reason = text_of(values, 'reason', 'Motivo', 300, True)
    if con.execute("UPDATE lab_links SET voided=? WHERE id=? AND voided=''", (dumps({'at': stamp(), 'responsible': responsible_of(con, values), 'reason': reason}), identifier)).rowcount != 1:
        raise ValueError('Esa asociación no existe o ya se anuló.')
    return identifier


def links_of(con, rid):
    found = []
    for identifier, a, b, kind, certainty, part, note, who, at in con.execute(
            "SELECT id,a,b,kind,certainty,part,note,responsible,at FROM lab_links WHERE voided='' AND (a=? OR b=?) ORDER BY rowid", (rid, rid)).fetchall():
        other = b if a == rid else a
        found.append({'id': identifier, 'record': other, 'title': title(con, other), 'kind': LINKS[kind][0 if a == rid else 1],
                      'certainty': CERTAINTY[certainty], 'part': part, 'note': note, 'responsible': who, 'at': at})
    return found


def candidates(con, values):
    """Materiales para asociar: los del mismo contexto primero; nunca se asocian solos."""
    from inventory_explorer import fold
    rid = text_of(values, 'record', 'Material', 256, True)
    context = con.execute('SELECT context_id FROM records WHERE id=?', (rid,)).fetchone()
    if not context:
        raise ValueError('No se encuentra el registro.')
    words = fold(text_of(values, 'query', 'Búsqueda')).split(); found = []
    hidden = {r[0] for r in con.execute("SELECT record_id FROM lab_records WHERE status IN ('natural','reintegrated')")}
    for other, where in con.execute('SELECT id,context_id FROM records WHERE id<>? ORDER BY context_id<>?,rowid', (rid, context[0])):
        if other in hidden:
            continue
        name = title(con, other)
        if all(w in fold(name + ' ' + other) for w in words):
            found.append({'id': other, 'title': name, 'near': where == context[0]})
            if len(found) >= 60:
                break
    return found


# --- Consulta -------------------------------------------------------------------------

def plain(value):
    return f'{value:.10g}' if isinstance(value, float) else str(value)


def quantity_text(data):
    from inventory_worker import CATEGORIES
    items = [f'{CATEGORIES[k]}: {plain(v)}' for k, v in declared(data).items() if v is not None]
    if items:
        return ' · '.join(items)
    total = data.get('cantidad_original')
    return 'Sin contar' if total is None or total == '' else plain(total) + ' unidades'


def item_of(con, rid):
    container, collection, data, source = con.execute('SELECT container_id,collection,data,source_id FROM records WHERE id=?', (rid,)).fetchone()
    data = json.loads(data); _, status, parent = state(con, rid)
    return {'id': rid, 'title': title(con, rid), 'collection': collection, 'container': container_name(con, container), 'amount': quantity_text(data),
            'status': status, 'statusName': STATUS[status], 'parent': parent, 'imported': source is not None,
            'categories': [k for k, v in declared(data).items() if v is not None]}


def target(con, values):
    info = {'items': [], 'container': None, 'title': '', 'isBox': False}; ids = []
    if values.get('container') is not None:
        identifier = container_id(con, values['container'])
        info.update(container=identifier, title=container_name(con, identifier), isBox=path(con, identifier)[-1][1] == 'box')
        ids = records_in(con, identifier)
    elif values.get('records'):
        ids = selection(con, values)
    info.update(total=len(ids), items=[item_of(con, r) for r in ids[:1000]])
    if not info['title'] and len(info['items']) == 1:
        info['title'] = info['items'][0]['title']
    return info


def describe_event(con, row):
    from inventory_worker import CATEGORIES
    identifier, kind, at, who, reason, note, reference, detail, reverted = row; detail = json.loads(detail)
    lines = con.execute('SELECT record_id,whole,category,quantity,weight FROM lab_lines WHERE event_id=? ORDER BY rowid', (identifier,)).fetchall()
    parts = [CATEGORIES.get(c, 'Parte') + ': ' + (plain(q) if q is not None else 'sin contar') + (f' ({plain(w)} g)' if w is not None else '')
             for _, full, c, q, w in lines if not full]
    records = list(dict.fromkeys(line[0] for line in lines))
    summary = title(con, detail['before'][0]['id']) if len(records) == 1 or kind == 'split' else f'{len(records)} registros'
    moved = ''
    if kind in ('move', 'split'):
        origin = ', '.join(detail['from']) if kind == 'move' else container_name(con, detail['before'][0]['container'])
        moved = origin[:300] + ' → ' + detail['to']
    return {'id': identifier, 'kind': kind, 'name': EVENTS[kind], 'at': at, 'responsible': who, 'reason': reason, 'note': note, 'reference': reference,
            'summary': summary, 'records': records[:50], 'parts': ' · '.join(parts), 'moved': moved, 'reverted': json.loads(reverted) if reverted else None,
            'step': discard_state(con, identifier) if kind == 'discard_proposed' else '', 'canRevert': not reverted and kind != 'discard_executed'}


def history(con, values):
    record = text_of(values, 'record', 'Registro', 256); where = ' WHERE 1'; args = []
    if record:
        where += ' AND e.id IN (SELECT event_id FROM lab_lines WHERE record_id=?)'; args.append(record)
    if values.get('openDiscards') is True:
        where += " AND e.kind='discard_proposed' AND e.reverted='' AND NOT EXISTS(SELECT 1 FROM lab_events x WHERE json_extract(x.detail,'$.discard')=e.id AND x.reverted='' AND x.kind IN ('discard_executed','discard_rejected'))"
    total = con.execute('SELECT COUNT(*) FROM lab_events e' + where, args).fetchone()[0]
    page = values.get('historyPage', 0)
    page = int(page) if isinstance(page, (int, float)) and not isinstance(page, bool) and page >= 0 else 0
    pages = max(1, math.ceil(total / 40)); page = min(page, pages - 1)
    rows = con.execute('SELECT e.* FROM lab_events e' + where + ' ORDER BY e.rowid DESC LIMIT 40 OFFSET ?', [*args, page * 40]).fetchall()
    return {'rows': [describe_event(con, r) for r in rows], 'total': total, 'page': page, 'pages': pages}


def balance(con):
    """Qué pasó con cada registro. Las piezas sólo se suman cuando alguien las contó."""
    from inventory_explorer import COLLECTION_NAMES
    rows = {}; gone = {}
    states = {r: (s, p) for r, s, p in con.execute('SELECT record_id,status,parent FROM lab_records')}
    for rid, _, quantity in con.execute(REMOVED + ' GROUP BY l.record_id,l.category'):
        gone[rid] = gone.get(rid, 0) + quantity
    for rid, collection, data in con.execute('SELECT id,collection,data FROM records'):
        status, parent = states.get(rid, ('', '')); data = json.loads(data)
        row = rows.setdefault(collection, {'collection': COLLECTION_NAMES.get(collection, collection), 'entered': 0, 'separated': 0, 'counted': 0, 'uncounted': 0, 'status': {}})
        row['separated' if parent else 'entered'] += 1
        row['status'][status] = row['status'].get(status, 0) + 1
        if status not in WITHDRAWN:
            known = [v for v in declared(data).values() if numeric(v) is not None]
            amount = sum(known) if known else numeric(data.get('cantidad_original'))
            if amount is None:
                row['uncounted'] += 1
            else:
                row['counted'] += amount - gone.get(rid, 0)
    result = []
    for collection in COLLECTION_NAMES:
        if collection in rows:
            row = rows[collection]
            row['status'] = [{'id': k, 'name': name, 'count': row['status'][k]} for k, name in STATUS.items() if row['status'].get(k)]
            result.append(row)
    partial = [{'name': EVENTS[k], 'events': n, 'counted': q or 0, 'uncounted': u or 0} for k, n, q, u in con.execute(
        "SELECT e.kind,COUNT(DISTINCT e.id),SUM(l.quantity),SUM(l.quantity IS NULL) FROM lab_lines l JOIN lab_events e ON e.id=l.event_id WHERE l.whole=0 AND e.reverted='' AND e.kind IN ('discard_natural','discard_executed','consumed','missing','delivered') GROUP BY e.kind")]
    return {'collections': result, 'partial': partial}


def record_lab(con, rid):
    """Resumen de laboratorio para la ficha del explorador."""
    _, status, parent = state(con, rid)
    raw, current = con.execute('SELECT raw_data,container_id FROM records WHERE id=?', (rid,)).fetchone(); raw = json.loads(raw)
    entered = named([(k, str(raw[f]).strip()) for k, f in FIELD_OF.items() if not same(raw.get(f), '')]) or 'Sin envase'
    moved = any(k in state(con, rid)[0] for k in PACKING) and entered != container_name(con, current)
    return {'status': status, 'statusName': STATUS[status], 'withdrawn': status in WITHDRAWN, 'parent': parent, 'parentTitle': title(con, parent) if parent else '',
            'entered': entered if moved else '', 'links': links_of(con, rid),
            'events': [{k: e[k] for k in ('name', 'at', 'responsible', 'reason', 'note', 'moved', 'parts', 'reference', 'reverted')} for e in history(con, {'record': rid})['rows'][:20]]}


def not_delivered(con):
    if not exists(con):
        return {}
    return {r: STATUS[s] for r, s in con.execute('SELECT record_id,status FROM lab_records WHERE status IN (%s)' % ','.join('?' * len(NOT_DELIVERED)), NOT_DELIVERED)}


def stale_weights(con):
    """Registros cuyo peso guardado es anterior a una salida parcial; el Hub no lo recalcula."""
    if not exists(con):
        return set()
    query = REMOVED.replace("l.quantity IS NOT NULL AND ", '').replace("'delivered')", "'delivered','analysis','loan')")
    return {r[0] for r in con.execute(query + ' GROUP BY l.record_id,l.category')}


def export_sheets(con):
    """Hojas de laboratorio para el Excel; nada de esto altera los formularios MNCR."""
    if not exists(con):
        return []
    sheets = []; events = []; deliveries = []
    for row in con.execute('SELECT * FROM lab_events ORDER BY rowid').fetchall():
        item = describe_event(con, row); reverted = item['reverted'] or {}; mark = 'Sí' if reverted else 'No'
        ids = [r[0] for r in con.execute('SELECT DISTINCT record_id FROM lab_lines WHERE event_id=?', (item['id'],))]
        events.append([item['at'], item['name'], item['summary'], item['moved'], item['parts'], item['reason'], item['note'], item['reference'],
                       item['responsible'], mark, reverted.get('reason'), '\n'.join(ids)[:32000]])
        for part in json.loads(row[7]).get('delivery', []):
            deliveries.append([item['at'], part['container'], part['record'], part['data'].get('collection_type'), part['data'].get('numero_especimen'),
                               quantity_text(part['data']), item['parts'], item['reference'], mark])
    if events:
        sheets.append(('Laboratorio - Bitácora', ['Fecha', 'Qué pasó', 'Material', 'Movimiento', 'Parte', 'Motivo', 'Nota', 'Referencia', 'Arqueólogo a cargo', 'Revertido', 'Motivo de reversión', 'Registros'], events))
    if deliveries:
        sheets.append(('Laboratorio - Entregas', ['Fecha', 'Envase', 'Registro', 'Colección', 'N.º propio', 'Cantidad del registro', 'Parte entregada', 'Referencia', 'Revertido'], deliveries))
    links = [[a, title(con, a), LINKS[k][0], b, title(con, b), CERTAINTY[c], p, n, w, at, 'Sí' if v else 'No'] for a, b, k, c, p, n, w, at, v in
             con.execute('SELECT a,b,kind,certainty,part,note,responsible,at,voided FROM lab_links ORDER BY rowid').fetchall()]
    if links:
        sheets.append(('Laboratorio - Asociaciones', ['Registro', 'Material', 'Relación', 'Registro asociado', 'Material asociado', 'Cómo se sabe', 'Parte', 'Nota', 'Arqueólogo a cargo', 'Fecha', 'Anulada'], links))
    if events:
        rows = [[c['collection'], s['name'], s['count'], c['counted'], c['uncounted']] for c in balance(con)['collections'] for s in c['status']]
        sheets.append(('Laboratorio - Balance', ['Colección', 'Situación', 'Registros', 'Piezas contadas que quedan (colección)', 'Registros sin contar (colección)'], rows))
    return sheets


OPERATIONS = {'lab.move': move, 'lab.split': split, 'lab.discard': discard, 'lab.resolve': resolve_discard, 'lab.situation': situation,
              'lab.recount': recount, 'lab.reclassify': reclassify, 'lab.revert': revert, 'lab.link': link, 'lab.unlink': unlink}


def dispatch(request):
    from inventory_forms import initialize as prepare, sync_labels
    from inventory_labels import settings_of
    from inventory_worker import database, cancelled, snapshot
    op = request['op']; values = request.get('values', {})
    if not isinstance(values, dict):
        raise ValueError('Parámetros de laboratorio inválidos.')
    if op not in OPERATIONS and op not in ('lab.open', 'lab.candidates', 'lab.responsible'):
        raise ValueError('Operación de laboratorio no compatible.')
    lab = {}
    with database(request['database']) as con, con:
        prepare(con); cancelled(request)
        if op in OPERATIONS:
            lab['event'] = OPERATIONS[op](con, values)
        elif op == 'lab.responsible':
            responsible_of(con, values)
        elif op == 'lab.candidates':
            lab['candidates'] = candidates(con, values)
        sync_labels(con)
        if op != 'lab.candidates':
            shown = {k: values[k] for k in ('openDiscards', 'historyPage') if k in values}
            lab.update(responsible=settings_of(con)['investigator'], history=history(con, shown), balance=balance(con))
            if op == 'lab.open':
                lab['target'] = target(con, values)
            if values.get('record'):
                lab['links'] = links_of(con, text_of(values, 'record', 'Registro', 256))
        cancelled(request)
    result = {'lab': lab}
    if op in OPERATIONS:
        result.update(snapshot(request))
    return result
