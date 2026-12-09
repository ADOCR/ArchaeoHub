"""Lleva a una ficha ya guardada los campos que ganó su versión incluida.

Sólo ocurre cuando la persona lo pide. Agrega campos; no quita ni reordena los guardados.
Un texto, lista o vínculo existente cambia sólo si sigue idéntico a una versión anterior
nuestra, de modo que nunca se pisa algo editado a mano. Las respuestas ya guardadas
conservan su propia versión de la ficha.
"""

MAX_FIELDS = 64
_NOTE = ' (completa las casillas{} a mano; el Hub no las adivina)'
# Valores con que se publicaron antes las fichas incluidas.
OLD_LABELS = {
    'material_notes': 'Anexo 4 · Material y técnica observados' + _NOTE.format(' de material del formulario oficial'),
    'taxon_notes': 'Anexo 6 · Clase/grupo taxonómico y partes anatómicas presentes' + _NOTE.format(' del formulario oficial'),
    'anatomy_notes': 'Anexo 5 · Partes anatómicas presentes y su estado' + _NOTE.format(' óseas del formulario oficial'),
}
OLD_OPTIONS = {'unit_kind': ['Pozo', 'Trinchera', 'Unidad', 'Recolección superficial', 'Otra unidad', 'No determinada']}
_SAVED = 'Ingreso guardado y vinculado al inventario como colección '
_APART = ' No se mezcla con material fragmentario. '
OLD_THANKS = {
    'ingreso-artefactos-v1': _SAVED + 'Artefactos. Las casillas de material del Anexo 4 siguen pendientes de completar a mano en el formulario oficial.',
    'ingreso-fauna-v1': _SAVED + 'Fauna.' + _APART + 'Las casillas anatómicas y taxonómicas del Anexo 6 siguen pendientes de completar a mano.',
    'ingreso-restos-humanos-v1': _SAVED + 'Restos óseos humanos.' + _APART + 'Las casillas anatómicas del Anexo 5 siguen pendientes de completar a mano por personal especializado.',
}


def outdated(form):
    """Si la ficha conserva algún texto o lista de una versión publicada antes."""
    return (form.get('thankYou') == OLD_THANKS.get(form.get('slug'), object())
            or any(f['label'] == OLD_LABELS.get(f['id']) or ('options' in f and f['options'] == OLD_OPTIONS.get(f['id']))
                   for f in form['fields']))


def merge(stored, included):
    """Devuelve (ficha resultante, informe). Ambas fichas ya vienen validadas."""
    fields = [dict(field) for field in stored['fields']]
    report = {'added': [], 'updated': [], 'skipped': [], 'blocked': ''}
    used = {f['mapping'] for f in fields if f.get('mapping')}
    index = lambda key: next((i for i, f in enumerate(fields) if f['id'] == key), None)
    previous = -1
    for source in included['fields']:
        key = source['id']; mapping = source.get('mapping'); at = index(key)
        if at is not None:
            field = fields[at]; previous = at
            if field['type'] != source['type'] or (mapping and field.get('mapping') not in (None, mapping)):
                report['skipped'].append(source['label'] + ': tu ficha ya usa ese identificador para otra cosa.')
                continue
            changed = False
            untouched = field['label'] == OLD_LABELS.get(key)
            if untouched:
                # El vínculo nuevo sólo se pone en un campo que nadie reescribió.
                if mapping and not field.get('mapping') and mapping not in used:
                    field['mapping'] = mapping; used.add(mapping)
                field['label'] = source['label']; changed = True
            if key in OLD_OPTIONS and field.get('options') == OLD_OPTIONS[key] and source['options'] != field['options']:
                field['options'] = list(source['options']); changed = True
            if changed:
                report['updated'].append(field['label'])
            continue
        if mapping and mapping in used:
            report['skipped'].append(source['label'] + ': otro campo de tu ficha ya llena ese dato.')
            continue
        position = previous + 1
        condition = source.get('visibleWhen')
        if condition:
            parent = index(condition['field'])
            owner = None if parent is None else fields[parent]
            valid = owner is not None and (owner['type'] == 'checkbox' if type(condition['equals']) is bool
                                           else condition['equals'] in owner.get('options', []))
            if not valid:
                report['skipped'].append(source['label'] + ': depende de una opción que tu ficha no tiene.')
                continue
            position = max(position, parent + 1)
        fields.insert(position, dict(source)); previous = position
        if mapping:
            used.add(mapping)
        report['added'].append(source['label'])
    result = {**stored, 'fields': fields}
    old = OLD_THANKS.get(stored['slug'])
    if old and stored.get('thankYou') == old and included['thankYou'] != old:
        result['thankYou'] = included['thankYou']; report['updated'].append('Mensaje al guardar')
    if len(fields) > MAX_FIELDS:
        report['blocked'] = (f'La ficha quedaría con {len(fields)} campos y el máximo es {MAX_FIELDS}. '
                             f'Quita {len(fields) - MAX_FIELDS} en «Editar campos» y vuelve a intentarlo. No se cambió nada.')
    return result, report
