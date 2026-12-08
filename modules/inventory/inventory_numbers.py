"""Número de artefacto por sitio (cada inventario es de un sitio).

El Museo entrega sólo el número inicial y el equipo continúa la serie. Sin serie guardada,
el inventario se comporta como antes. El reajuste previo a una entrega corre toda la serie
lo mismo, conserva los saltos y queda en la bitácora de laboratorio. Los QR no cambian.
"""
import hashlib
import json
import re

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


def split(value):
    """(número, letra). La letra marca un artefacto que apareció dentro de otro: 50a (manual MNCR 2016, Anexo 2)."""
    number = parse(value)
    if number:
        return number, ''
    found = re.fullmatch(r'([0-9]{1,9})([A-Za-z])', str(value or '').strip())
    return (int(found[1]), found[2]) if found and int(found[1]) else None


def base(value):
    found = split(value)
    return found[0] if found else None


def same(value):
    """Para comparar: 50A y 050a son el mismo número."""
    found = split(value)
    return (found[0], found[1].lower()) if found else None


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


def holder(con, key, rid):
    """Otro artefacto que ya tiene ese número."""
    for other, data, _ in artifacts(con):
        if other != rid and not copy_of(data) and same(written(data)) == key:
            return other
    return None


def issued(con, number):
    """El siguiente propuesto nunca retrocede por sí solo."""
    if number and number > (read(con, LAST) or 0):
        store(con, LAST, number)


def highest(con):
    return max((n for _, data, _ in artifacts(con) if (n := base(written(data)))), default=0)


def next_number(con):
    series = read(con, KEY)
    return max(series['first'], (read(con, LAST) or 0) + 1) if series else None


def taken(con, value, rid):
    from inventory_lab import title
    other = holder(con, same(value), rid)
    if other:
        hint = 'Usa otra letra.' if split(value)[1] else f'El siguiente libre es {next_number(con)}.'
        raise ValueError(f'El número de artefacto {value} ya lo tiene «{title(con, other)}». {hint}')


def check(con, rid, data, previous=None):
    """Sólo revisa cuando el número o la colección cambian: lo ya guardado no bloquea otros cambios."""
    series = read(con, KEY)
    if not series or data.get('collection_type') != 'artefactos' or not written(data):
        return
    if previous and previous.get('collection_type') == 'artefactos' and written(previous) == written(data):
        return
    if copy_of(data):
        return
    number = base(written(data))
    if number is None:
        raise ValueError('Con la serie del sitio activa, el número de artefacto es un entero, uno por registro; con una letra si apareció dentro de otro (50a).')
    if number < series['first']:
        raise ValueError(f'El número {written(data)} es anterior al inicio de la serie ({series["first"]}) que dio el Museo.')
    taken(con, written(data), rid)
    # 50a pertenece al 50: sólo adelanta el siguiente si el 50 aún no estaba contado.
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
        elif (key := same(written(data))) is None:
            other += 1
        else:
            seen[key] = seen.get(key, 0) + 1
            below += bool(series) and key[0] < series['first']
    repeated = [f'{n}{letter}' if letter else n for n, letter in sorted(seen) if seen[n, letter] > 1]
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
    issued(con, highest(con))


def plan(con, values):
    """Qué cambiaría al correr la serie para que empiece en otro número."""
    from inventory_lab import state, title, STATUS
    first = start_of(values)
    if not read(con, KEY):
        raise ValueError('Guarda primero el número inicial de la serie.')
    delivered = {r[0] for r in con.execute("SELECT l.record_id FROM lab_lines l JOIN lab_events e ON e.id=l.event_id WHERE e.kind='delivered' AND e.reverted=''")}
    found = []
    for rid, data, source in artifacts(con):
        key = split(written(data)); status = state(con, rid)[1]
        why = ('Viene de una tabla importada' if source is not None else
               'Ya se entregó al museo' if rid in delivered else
               STATUS[status] if status in FIXED else
               'Sin número' if not written(data) else
               'No es un número de artefacto' if key is None else '')
        found.append((rid, data, key, why))
    # Un artefacto y los que aparecieron dentro cambian juntos: si uno no puede, ninguno del grupo.
    lettered = {key[0] for _, _, key, _ in found if key and key[1]}
    stuck = {key[0] for _, _, key, why in found if key and why and key[0] in lettered}
    moving = []; staying = []; held = set()
    for rid, data, key, why in found:
        if not why and key[0] in stuck:
            why = f'Va ligado al {key[0]}, que no cambia'
        if why:
            staying.append({'id': rid, 'title': title(con, rid), 'number': written(data), 'why': why})
            if key and not copy_of(data):
                held.add(key[0])
        else:
            moving.append((key[0], key[1], rid))
    if not moving:
        raise ValueError('No hay artefactos con número que se puedan reajustar.')
    if len(moving) > LIMIT:
        raise ValueError(f'El reajuste admite hasta {LIMIT} registros.')
    offset = first - min(m[0] for m in moving)
    if not offset:
        raise ValueError(f'La serie por reajustar ya empieza en {first}.')
    moving.sort(key=lambda m: (m[0], m[1].lower()))
    clashes = sorted({m[0] + offset for m in moving} & held)
    if clashes:
        raise ValueError('No se puede reajustar: estos números quedarían repetidos con artefactos que no cambian: ' + ', '.join(map(str, clashes[:20])) + '.')
    shown = lambda number, letter: f'{number}{letter}' if letter else number
    changes = [{'id': rid, 'title': title(con, rid), 'old': shown(n, letter), 'new': shown(n + offset, letter)} for n, letter, rid in moving]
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
    # El reajuste es el único paso que libera números: la serie entera cambió de lugar.
    store(con, LAST, highest(con))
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
