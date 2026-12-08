"""Número de artefacto por sitio (cada inventario es de un sitio).

El Museo entrega sólo el número inicial y el equipo continúa la serie. Sin serie guardada,
el inventario se comporta como antes. El reajuste previo a una entrega corre toda la serie
lo mismo, conserva los saltos y queda en la bitácora de laboratorio. Los QR no cambian.
"""
import hashlib
import json

KEY = 'artifact_numbering'
LAST = 'artifact_last_issued'
LIMIT = 5000
# Lo que ya salió o está apartado conserva su número.
FIXED = ('proposed', 'authorized', 'delivered', 'natural', 'discarded', 'consumed', 'reintegrated')


def parse(value):
    """Entero desde 1; None si no lo es. Una tabla importada puede traer 3.0."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    value = str(value).strip()
    return int(value) if value.isascii() and value.isdecimal() and 0 < len(value) <= 9 and int(value) > 0 else None


def written(data):
    value = data.get('numero_especimen')
    return '' if value is None else str(value).strip()


def copy_of(data):
    """Un duplicado documentado comparte el número del original."""
    return bool(str(data.get('duplicado_de') or '').strip())


def read(con, key):
    row = con.execute('SELECT value FROM metadata WHERE key=?', (key,)).fetchone()
    return json.loads(row[0]) if row else None


def store(con, key, value):
    if value is None:
        con.execute('DELETE FROM metadata WHERE key=?', (key,))
    else:
        con.execute('INSERT INTO metadata VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, json.dumps(value, ensure_ascii=False)))


def artifacts(con):
    for rid, encoded, source in con.execute("SELECT id,data,source_id FROM records WHERE collection='artefactos' ORDER BY rowid").fetchall():
        yield rid, json.loads(encoded), source


def holder(con, number, rid):
    """Otro artefacto que ya tiene ese número."""
    for other, data, _ in artifacts(con):
        if other != rid and not copy_of(data) and parse(written(data)) == number:
            return other
    return None


def issued(con, number):
    """El siguiente propuesto nunca retrocede por sí solo."""
    if number and number > (read(con, LAST) or 0):
        store(con, LAST, number)


def recompute(con):
    numbers = [n for _, data, _ in artifacts(con) if (n := parse(written(data)))]
    store(con, LAST, max(numbers, default=0))


def next_number(con):
    series = read(con, KEY)
    return max(series['first'], (read(con, LAST) or 0) + 1) if series else None


def taken(con, number, rid):
    from inventory_lab import title
    other = holder(con, number, rid)
    if other:
        raise ValueError(f'El número de artefacto {number} ya lo tiene «{title(con, other)}». El siguiente libre es {next_number(con)}.')


def check(con, rid, data, previous=None):
    """Sólo revisa cuando el número o la colección cambian: lo ya guardado no bloquea otros cambios."""
    series = read(con, KEY)
    if not series or data.get('collection_type') != 'artefactos' or not written(data):
        return
    if previous and previous.get('collection_type') == 'artefactos' and written(previous) == written(data):
        return
    number = parse(written(data))
    if copy_of(data):
        return
    if number is None:
        raise ValueError('Con la serie del sitio activa, el número de artefacto es un entero, uno por registro.')
    if number < series['first']:
        raise ValueError(f'El número {number} es anterior al inicio de la serie ({series["first"]}) que dio el Museo.')
    taken(con, number, rid)
    issued(con, number)


def summary(con):
    """Estado de la serie, para las pantallas."""
    series = read(con, KEY)
    seen = {}; blank = other = below = 0
    for rid, data, _ in artifacts(con):
        if copy_of(data):
            continue
        if not written(data):
            blank += 1
        elif (number := parse(written(data))) is None:
            other += 1
        else:
            seen[number] = seen.get(number, 0) + 1
            below += bool(series) and number < series['first']
    repeated = sorted(n for n, count in seen.items() if count > 1)
    return {'series': series, 'next': next_number(con), 'numbered': sum(seen.values()), 'blank': blank, 'notInteger': other,
            'belowFirst': below, 'repeated': repeated[:30], 'repeatedCount': len(repeated)}


def start_of(values):
    number = parse(values.get('first'))
    if number is None:
        raise ValueError('Escribe el número inicial como un entero desde 1.')
    return number


def save_series(con, values):
    """Guarda el número que entregó el Museo; no cambia ningún registro."""
    from inventory_forms import now
    from inventory_lab import responsible_of, text_of
    series = {'first': start_of(values), 'reference': text_of(values, 'reference', 'Cómo y cuándo se recibió', 300, True),
              'responsible': responsible_of(con, values), 'at': now()}
    store(con, KEY, series)
    # Acción explícita: el siguiente vuelve a calcularse desde lo que hay, por si hubo un error de tecleo.
    recompute(con)


def plan(con, values):
    """Qué cambiaría al correr la serie para que empiece en otro número."""
    from inventory_lab import state, title, STATUS
    first = start_of(values)
    if not read(con, KEY):
        raise ValueError('Guarda primero el número inicial de la serie.')
    delivered = {r[0] for r in con.execute("SELECT l.record_id FROM lab_lines l JOIN lab_events e ON e.id=l.event_id WHERE e.kind='delivered' AND e.reverted=''")}
    moving = []; staying = []; held = {}
    for rid, data, source in artifacts(con):
        number = parse(written(data)); status = state(con, rid)[1]
        why = ('Viene de una tabla importada' if source is not None else
               'Ya se entregó al museo' if rid in delivered else
               STATUS[status] if status in FIXED else
               'Sin número' if not written(data) else
               'No es un número entero' if number is None else '')
        if why:
            staying.append({'id': rid, 'title': title(con, rid), 'number': written(data), 'why': why})
            if number and not copy_of(data):
                held[number] = rid
        else:
            moving.append((number, rid))
    if not moving:
        raise ValueError('No hay artefactos con número que se puedan reajustar.')
    if len(moving) > LIMIT:
        raise ValueError(f'El reajuste admite hasta {LIMIT} registros.')
    offset = first - min(n for n, _ in moving)
    if not offset:
        raise ValueError(f'La serie por reajustar ya empieza en {first}.')
    moving.sort()
    clashes = sorted({n + offset for n, _ in moving} & set(held))
    if clashes:
        raise ValueError('No se puede reajustar: estos números quedarían repetidos con artefactos que no cambian: ' + ', '.join(map(str, clashes[:20])) + '.')
    changes = [{'id': rid, 'title': title(con, rid), 'old': n, 'new': n + offset} for n, rid in moving]
    token = hashlib.sha256(json.dumps([[c['id'], c['old'], c['new']] for c in changes]).encode()).hexdigest()
    return {'first': first, 'offset': offset, 'changes': changes, 'staying': staying, 'token': token}


def shift(con, values):
    from inventory_lab import override, log, snapshot_of, finish, whole, responsible_of, text_of
    found = plan(con, values)
    if values.get('token') != found['token']:
        raise ValueError('El inventario cambió desde la vista previa. Revisa nuevamente la lista de cambios.')
    text_of(values, 'reason', 'Motivo', 300, True); responsible_of(con, values)
    ids = [c['id'] for c in found['changes']]; series = read(con, KEY)
    detail = {'before': [snapshot_of(con, rid) for rid in ids], 'series': series, 'last': read(con, LAST),
              'numbers': [[c['id'], c['old'], c['new']] for c in found['changes']]}
    for change in found['changes']:
        override(con, change['id'], {'numero_especimen': str(change['new'])})
    store(con, KEY, {**series, 'first': found['first']})
    recompute(con)
    return log(con, values, 'renumber', finish(con, detail), whole(ids), True)


def export_sheets(con):
    from inventory_lab import exists
    if not exists(con):
        return []
    rows = []
    for at, who, reason, detail, reverted in con.execute("SELECT at,responsible,reason,detail,reverted FROM lab_events WHERE kind='renumber' ORDER BY rowid"):
        rows += [[at, rid, old, new, who, reason, 'Sí' if reverted else 'No'] for rid, old, new in json.loads(detail)['numbers']]
    return [('Numeración - Reajustes', ['Fecha', 'Registro', 'Número anterior', 'Número nuevo', 'Arqueólogo a cargo', 'Motivo', 'Revertido'], rows)] if rows else []


def dispatch(request):
    from inventory_forms import initialize as prepare
    from inventory_worker import database, cancelled, snapshot
    op = request['op']; values = request.get('values', {})
    if not isinstance(values, dict) or op not in ('numbers.open', 'numbers.series', 'numbers.preview', 'numbers.shift'):
        raise ValueError('Operación de numeración no compatible.')
    result = {}
    with database(request['database']) as con, con:
        prepare(con); cancelled(request)
        if op == 'numbers.series':
            save_series(con, values)
        elif op == 'numbers.preview':
            result['preview'] = plan(con, values)
        elif op == 'numbers.shift':
            shift(con, values)
        from inventory_labels import settings_of
        result.update(numbering=summary(con), responsible=settings_of(con)['investigator'])
        cancelled(request)
    if op in ('numbers.series', 'numbers.shift'):
        result.update(snapshot(request))
    return result
