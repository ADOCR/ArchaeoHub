"""Casillas de marca de los formularios del MNCR (manual 2016, pp.56-57 y Anexos 3-6).

Se marca con X la presencia que alguien anotó; no son conteos. En fragmentaria, cerámica,
lítica y vidrio salen además de lo contado. Nada se deduce de una descripción.
"""
# (clave del registro, columna oficial, nombre para las personas)
MATERIALS = (('presente_adobe', 'Ad.', 'Adobe'), ('presente_metal', 'Mt.', 'Metal'), ('presente_loza', 'Lz.', 'Loza'))
NATURE = (('naturaleza_cer', 'Cer.', 'Cerámica'), ('naturaleza_lit', 'Lit.', 'Lítica'), ('naturaleza_concha', 'Co.', 'Concha'),
          ('naturaleza_fauna', 'Fa.', 'Fauna'), ('naturaleza_oro', 'Au', 'Oro'), ('naturaleza_cobre', 'Cu', 'Cobre'),
          ('naturaleza_guanin', 'Gn', 'Guanín'), ('naturaleza_madera', 'Md.', 'Madera'), ('naturaleza_vidrio', 'Vi.', 'Vidrio'))
PARTS = (('parte_craneo', 'Cráneo', 'Cráneo'), ('parte_dentales', 'Dentales', 'Dentales'),
         ('parte_ext_superiores', 'Extremidades superiores', 'Extremidades superiores'),
         ('parte_ext_inferiores', 'Extremidades inferiores', 'Extremidades inferiores'),
         ('parte_toracicos', 'Huesos torácicos', 'Huesos torácicos'), ('parte_vertebras', 'Vértebras', 'Vértebras'),
         ('parte_pelvico', 'Cinturón pélvico', 'Cinturón pélvico'))
CLASSES = (('clase_pez', 'Pez', 'Pez'), ('clase_anfibio', 'Anfibio', 'Anfibio'), ('clase_reptil', 'Reptil', 'Reptil'),
           ('clase_ave', 'Ave', 'Ave'), ('clase_mamifero', 'Mamífero', 'Mamífero'), ('fauna_concha', 'Concha', 'Concha'))
CHECKS = tuple(key for group in (MATERIALS, NATURE, PARTS, CLASSES) for key, _, _ in group)
# Casillas donde se escribe.
TEXTS = ('presente_otros', 'naturaleza_otro', 'parte_otras', 'observaciones_partes')
KEYS = CHECKS + TEXTS
# Lo contado en el Hub que corresponde sin ambigüedad a una columna del Anexo 3.
COUNTED = {'Cer.': 'q_cer', 'Lít.': 'q_lit', 'Vd.': 'q_vidrio'}


def filled(value):
    return str(value if value is not None else '').strip() != ''


def marked(value):
    return value is True or str(value or '').strip().lower() in ('x', 'sí', 'si', 'true', '1')


def clean(row):
    """Deja sólo las casillas marcadas: sin marca no es «no hay»."""
    for key in CHECKS:
        value = row.pop(key, None)
        if marked(value):
            row[key] = True
    for key in TEXTS:
        value = str(row.pop(key, None) or '').strip()
        if value:
            row[key] = value


def counted(row, key):
    value = (row.get('desglose_declarado') or row).get(key)
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def columns(collection):
    """Columna oficial → clave, para las columnas de marca de cada colección."""
    if collection == 'fragmentaria':
        return {**{column: key for key, column, _ in MATERIALS}, **{c: c for c in COUNTED}, 'Otros': 'presente_otros'}
    if collection == 'artefactos':
        return {**{column: key for key, column, _ in NATURE}, 'Otro': 'naturaleza_otro'}
    if collection == 'humanos':
        return {**{column: key for key, column, _ in PARTS}, 'Observaciones (partes anatómicas)': 'observaciones_partes'}
    if collection == 'fauna':
        return {**{column: key for key, column, _ in PARTS + CLASSES}, 'Otros (partes anatómicas)': 'parte_otras'}
    return {}


def value(row, key):
    if key in COUNTED:
        return 'X' if counted(row, COUNTED[key]) else None
    if key in CHECKS:
        return 'X' if marked(row.get(key)) else None
    return row.get(key)


def missing(row):
    """Qué conviene completar antes de entregar. No bloquea nada."""
    collection = row.get('collection_type')
    has = lambda group: any(marked(row.get(key)) for key, _, _ in group)
    found = []
    if not filled(row.get('caja')):
        found.append('Número de caja')
    if not filled(row.get('fecha')):
        found.append('Fecha de recolección')
    if collection == 'fragmentaria' and not (has(MATERIALS) or filled(row.get('presente_otros')) or any(counted(row, k) for k in COUNTED.values())):
        found.append('Marca de material')
    if collection == 'artefactos':
        if not filled(row.get('numero_especimen')):
            found.append('N° de artefacto')
        if not (has(NATURE) or filled(row.get('naturaleza_otro'))):
            found.append('Marca de naturaleza')
    if collection == 'humanos' and not (has(PARTS) or filled(row.get('observaciones_partes'))):
        found.append('Partes anatómicas (o «N.I.» en observaciones)')
    if collection == 'fauna':
        if not (has(PARTS) or filled(row.get('parte_otras'))):
            found.append('Partes anatómicas')
        if not has(CLASSES):
            found.append('Clase de fauna o concha')
    return found
