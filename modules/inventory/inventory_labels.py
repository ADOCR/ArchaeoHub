"""Etiquetas para imprimir según el Manual MNCR 2016 (pp. 25-27 y 61-64), en PDF tamaño carta y medidas reales.

El QR es del Hub: va fuera del cuadro oficial para no alterar su formato.
"""
from pathlib import Path
import io
import json
import os
import re

DPI = 300
PAGE = (215.9, 279.4)
BLANK = '____________________'
SETTINGS = {'project': 'Nombre del proyecto', 'siteName': 'Nombre del monumento', 'site': 'Clave del monumento',
            'investigator': 'Investigador', 'excavator': 'Responsable de la excavación', 'year': 'Año del estudio'}
# Manual p. 61, punto 5. Lo que no tiene casilla propia se rotula «otro»; «arcilla» no equivale a «adobe».
FRAGMENTS = (('q_cer', 'cerámica'), ('q_lit', 'lítica'), ('q_vidrio', 'vidrio'))
OTHERS = ('q_arc', 'q_arc_coc', 'q_const', 'q_ind', 'q_muestra')
ORGANIC = {'botanica': 'restos botánicos', 'fauna': 'fauna', 'humanos': 'restos humanos', 'carbon': 'carbón'}
LOOSE = ('fragmentaria', 'pendiente', None)


def mm(value):
    return round(value * DPI / 25.4)


def font(size, bold=False):
    from PIL import ImageFont
    folder = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    names = (folder / ('arialbd.ttf' if bold else 'arial.ttf'),
             Path('/usr/share/fonts/truetype/liberation') / ('LiberationSans-Bold.ttf' if bold else 'LiberationSans-Regular.ttf'))
    for name in names:
        if name.is_file():
            return ImageFont.truetype(str(name), round(size * DPI / 72))
    raise ValueError('No se encuentra la letra Arial que pide el manual MNCR para las etiquetas.')


def wrap(draw, text, face, width):
    lines = []; current = ''
    for word in str(text).split(' '):
        while draw.textlength(word, font=face) > width and len(word) > 1:
            cut = len(word)
            while cut > 1 and draw.textlength(word[:cut], font=face) > width:
                cut -= 1
            if current:
                lines.append(current); current = ''
            lines.append(word[:cut]); word = word[cut:]
        attempt = (current + ' ' + word).strip()
        if draw.textlength(attempt, font=face) <= width:
            current = attempt
        else:
            lines.append(current); current = word
    return lines + [current]


def text_of(value):
    return '' if value is None else str(value).strip()


def bare(value, prefix):
    """Quita el prefijo si la persona ya lo escribió («Op 2» → «2») para no duplicar la abreviatura."""
    value = text_of(value)
    return re.sub(r'^(?:' + prefix + r')(?:\s*[.:]\s*|\s+)(?=\S)', '', value, flags=re.I) or value


def parts(row):
    """Contexto con las abreviaturas del Anexo 2 del manual, en el orden de los formularios."""
    from inventory_worker import UNIT_FIELDS
    found = []
    units = {key: (key, short, name, prefix) for key, short, name, prefix in UNIT_FIELDS}
    order = [units['sector'], units['parcela'], units['canal'], ('operacion', 'Op.', 'Op.', r'op|operaci[oó]n'),
             units['suboperacion'], units['sondeo'], units['punteo'], ('pozo', 'Pz.', 'Pozo', r'pz|pozo'), units['cuadro'],
             ('trinchera', 'Tr.', 'Trinchera', r'tr|trinchera'), *(units[u[0]] for u in UNIT_FIELDS[7:]),
             ('unidad', '', 'Unidad', r'unidad'), ('contexto', '', 'Otro', r'(?!)')]
    for key, short, head, prefix in order:
        value = bare(row.get(key), prefix)
        if value:
            found.append((head, value, (short + ' ' + value).strip()))
    return found


def level(row):
    value = bare(row.get('nivel_std'), r'nv|nivel')
    depth = [str(v) for v in (row.get('prof_desde_cm'), row.get('prof_hasta_cm')) if v is not None]
    return (value + (' (' + '-'.join(depth) + ')' if depth else '')).strip()


def context_line(row):
    items = [p[2] for p in parts(row)]; nv = level(row)
    if nv:
        items.append('Nv. ' + nv + (' cm' if nv.endswith(')') else ''))
    return ' / '.join(items)


def specimen(row):
    return text_of(row.get('numero_especimen'))


def day(value):
    match = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', text_of(value))
    return f'{match[3]}-{match[2]}-{match[1]}' if match else text_of(value)


def years(rows):
    return sorted({m[0] for row in rows if (m := re.match(r'\d{4}', text_of(row.get('fecha'))))})


def collection_lines(rows, warnings, name):
    groups = {}
    for row in rows:
        groups.setdefault(row.get('collection_type') or 'pendiente', []).append(row)
    lines = []
    if 'fragmentaria' in groups:
        present = set(); other = False
        for row in groups['fragmentaria']:
            declared = row.get('desglose_declarado') or row
            present |= {label for key, label in FRAGMENTS if (declared.get(key) or 0) > 0}
            other = other or any((declared.get(key) or 0) > 0 for key in OTHERS)
        kinds = [label for _, label in FRAGMENTS if label in present] + (['otro'] if other else [])
        if not kinds:
            warnings.append(f'{name}: falta el desglose de materiales; completa la línea a mano.')
        lines.append('Colección Fragmentaria: ' + (', '.join(kinds) or BLANK))
    if 'artefactos' in groups:
        warnings.append(f'{name}: escribe a mano la materia prima de los artefactos; el Hub no la deduce.')
        lines.append('Colección Artefactual: ' + BLANK)
    organic = [label for key, label in ORGANIC.items() if key in groups]
    if organic:
        lines.append('Colección Orgánica: ' + ', '.join(organic))
    if organic and len(lines) > 1:
        warnings.append(f'{name}: el manual (p. 59) pide embalar los restos orgánicos aparte de artefactos y fragmentos.')
    if 'pendiente' in groups:
        warnings.append(f'{name}: hay registros con la colección pendiente de asignar.')
    return lines or ['Colección: ' + BLANK]


class Sheet:
    def __init__(self):
        self.pages = []; self.new()

    def new(self):
        from PIL import Image, ImageDraw
        if len(self.pages) >= 300:
            raise ValueError('Las etiquetas superan 300 hojas; imprime por partes.')
        # Un bit por punto: texto y QR nítidos, poca memoria y archivo pequeño.
        self.image = Image.new('1', (mm(PAGE[0]), mm(PAGE[1])), 1)
        self.draw = ImageDraw.Draw(self.image); self.pages.append(self.image)

    def bytes(self):
        from PIL import PdfImagePlugin  # noqa: F401  registra la salida PDF también en el motor congelado
        stream = io.BytesIO()
        self.pages[0].save(stream, format='PDF', save_all=True, append_images=self.pages[1:], resolution=DPI)
        return stream.getvalue()

    def lines(self, rows, face, x, y, width, align='center'):
        height = round(face.size * 1.25)
        for line in rows:
            length = self.draw.textlength(line, font=face)
            left = x + (width - length) / 2 if align == 'center' else x + width - length if align == 'right' else x
            self.draw.text((left, y), line, font=face, fill=0)
            y += height
        return y

    def cell(self, x, y, width, height, rows, face):
        self.draw.rectangle((x, y, x + width, y + height), outline=0, width=mm(.3))
        self.lines(rows, face, x, y + (height - round(face.size * 1.25) * len(rows)) / 2, width)

    def qr(self, data, x, y, size):
        from PIL import Image
        from inventory_forms import qr_bytes
        with Image.open(io.BytesIO(qr_bytes(data, {'foreground': '#000000', 'background': '#ffffff'}, '.png'))) as source:
            modules = source.width // 8
            small = source.convert('L').resize((modules, modules), Image.BOX)
        scale = mm(size) // modules
        # Escala entera: cada módulo ocupa los mismos puntos de impresión.
        self.image.paste(small.resize((modules * scale, modules * scale), Image.NEAREST).point(lambda v: 255 if v > 127 else 0).convert('1'), (x, y))


def heading(settings, third, lines, year):
    monument = (settings['siteName'] or BLANK) + ' (' + (settings['site'] or '________') + ')'
    return [settings['project'] or BLANK, settings['investigator'] or BLANK, monument, third, *lines, year or BLANK]


def table(sheet, title, head, columns, widths, body, size, payload, first):
    """Cuadro oficial; si no cabe, sigue en otra hoja repitiendo el encabezado."""
    left = mm((PAGE[0] - 170) / 2); width = sum(widths); bottom = mm(PAGE[1] - 14)
    bold = font(size, True); cells = font(11); cellsbold = font(11, True)

    def measure(values, face):
        wrapped = [wrap(sheet.draw, v, face, w - mm(2)) for v, w in zip(values, widths)]
        return wrapped, round(face.size * 1.25) * max(map(len, wrapped)) + mm(1.4)

    def draw_row(values, face, y):
        wrapped, height = measure(values, face); x = left
        for rows, w in zip(wrapped, widths):
            sheet.cell(x, y, w, height, rows, face); x += w
        return y + height

    def top():
        y = mm(14)
        for value in head:
            rows = wrap(sheet.draw, value, bold, width - mm(4)); height = round(bold.size * 1.25) * len(rows) + mm(1.4)
            sheet.cell(left, y, width, height, rows, bold); y += height
        return draw_row(columns, cellsbold, y)

    if not first:
        sheet.new()
    y = top()
    for values in body:
        if y + measure(values, cells)[1] > bottom:
            sheet.new(); y = top()
        y = draw_row(values, cells, y)
    if y + mm(42) > bottom:
        sheet.new(); y = mm(8)
    y += mm(8); sheet.qr(payload, left, y, 30)
    sheet.lines([title, 'Código interno de ArchaeoHub. No es parte del formato', 'del MNCR: recórtalo y pégalo aparte de la etiqueta.'], font(8), left + mm(33), y + mm(8), mm(100), 'left')


def box(sheet, settings, item, first, warnings):
    code = bare(item['code'], 'caja'); rows = item['records']; name = 'Caja ' + code
    found = years(rows); year = settings['year'] or ' - '.join(found)
    if not year:
        warnings.append(f'{name}: falta el año del estudio.')
    if len(found) > 1 and not settings['year']:
        warnings.append(f'{name}: tiene fechas de varios años; indica el año del estudio.')
    from inventory_worker import UNIT_FIELDS
    # Los de siempre van primero: sin datos, la etiqueta conserva «Op.» y «Pozo».
    order = ('Op.', 'Pozo', 'Trinchera', 'Unidad', *(u[2] for u in UNIT_FIELDS))
    used = [h for h in order if any(h == p[0] for r in rows for p in parts(r))]
    heads = used[:2] + [h for h in order if h not in used][:max(0, 2 - len(used))]
    body = {}
    for row in rows:
        items = parts(row); values = {h: v for h, v, _ in items}
        rest = ' / '.join(short for h, _, short in items if h not in heads)
        numbers = body.setdefault(tuple(values.get(h, '') for h in heads) + (rest, level(row)), [])
        if row.get('collection_type') not in LOOSE and specimen(row) and specimen(row) not in numbers:
            numbers.append(specimen(row))
    kinds = {r.get('collection_type') for r in rows}
    last = 'Observaciones' if kinds <= set(LOOSE) else 'Artefactos' if kinds == {'artefactos'} else 'Observaciones / N.º'
    lines = collection_lines(rows, warnings, name)
    third = name + (f' ({year})' if settings['seasons'] and year else '')
    table(sheet, name, heading(settings, third, lines, year), [*heads, 'Otro', 'Nv / Profundidad (cm b/s)', last],
          [mm(v) for v in (22, 28, 40, 42, 38)], [[*k, ', '.join(v)] for k, v in body.items()] or [[''] * 5], 14, item['payload'], first)


def individual(sheet, settings, item, warnings, number):
    row = item['records'][0]; name = 'Empaque Individual ' + number
    year = settings['year'] or ' - '.join(years([row]))
    if not year:
        warnings.append(f'{name}: falta el año del estudio.')
    table(sheet, name, heading(settings, name, collection_lines([row], warnings, name), year), ['Nº Artefacto', 'Contexto'],
          [mm(65), mm(105)], [[specimen(row) or BLANK, context_line(row)]], 20, item['payload'], True)


def bag(sheet, settings, item, slot, hand, warnings):
    """Tarjeta de 10 x 5,5 cm (p. 25: 5-5,5 por 7-10,5 cm) con la distribución de la Figura 3."""
    left, top = mm(8), mm(10 + slot * 65); width, height = mm(100), mm(55); rows = item['records']
    contexts = list(dict.fromkeys(c for c in map(context_line, rows) if c))
    if len(contexts) > 1:
        warnings.append(f"{item['title']}: reúne {len(contexts)} contextos distintos; revisa si corresponde.")
    if len(contexts) > 3:
        contexts = contexts[:2] + [f'y {len(contexts) - 2} contextos más']
    samples = []
    for row in rows:
        if row.get('collection_type') not in LOOSE and specimen(row):
            if row['collection_type'] == 'artefactos':
                samples.append('Art. ' + specimen(row))
            else:
                # p. 36: las muestras llevan además su número y el año de recuperación.
                samples.append('Muestra ' + specimen(row) + ' - ' + (' - '.join(years([row])) or settings['year'] or '____'))
    samples = list(dict.fromkeys(samples))
    if len(samples) > 2:
        samples = [', '.join(samples)]
    dates = list(dict.fromkeys(day(r.get('fecha')) for r in rows if text_of(r.get('fecha'))))
    if len(dates) != 1:
        warnings.append(f"{item['title']}: " + ('tiene varias fechas de recolección' if dates else 'falta la fecha de recolección') + '; complétala a mano.')
    date = dates[0] if len(dates) == 1 else '__-__-____'; person = settings['excavator'] or BLANK
    center = [settings['site'] or BLANK, settings['siteName'] or BLANK, *(contexts or [BLANK]), *samples]
    sheet.draw.rectangle((left, top, left + width, top + height), outline=0, width=mm(.2))
    if not hand:
        y = top + mm(3)
        for index, value in enumerate(center):
            face = font(14 if index < 2 else 11, index < 2)
            y = sheet.lines(wrap(sheet.draw, value, face, width - mm(6))[:2], face, left + mm(3), y, width - mm(6))
        if y > top + height - mm(8):
            warnings.append(f"{item['title']}: no cabe todo en la tarjeta; usa la opción de escribir a mano.")
        base = top + height - mm(7); size = 10
        sheet.lines([date], font(10), left + mm(3), base, mm(28), 'left')
        while size > 6 and sheet.draw.textlength(person, font=font(size)) > width - mm(36):
            size -= 1
        sheet.lines([person], font(size), left + mm(33), base, width - mm(36), 'right')
    tiny = font(7); x = left + width + mm(3)
    sheet.draw.rectangle((x, top, x + mm(34), top + height), outline=0, width=mm(.2))
    sheet.qr(item['payload'], x + mm(2), top + mm(2), 30)
    sheet.lines(wrap(sheet.draw, item['title'], tiny, mm(32))[:4] + ['QR de ArchaeoHub,', 'aparte de la tarjeta'], tiny, x + mm(1), top + mm(33), mm(32))
    x += mm(37); room = mm(PAGE[0] - 6) - x
    guide = ['Escribe en la tarjeta con marcador indeleble de punta fina (p. 27):', *center, '', 'Abajo a la izquierda:', date, 'Abajo a la derecha:', person, '', 'Dorso: notas contextuales.'] if hand else \
        ['Tarjeta impresa. El manual (p. 27) no recomienda hacerlas con computadora porque la información puede borrarse.', '', 'Dorso: notas contextuales.']
    sheet.lines([line for text in guide for line in wrap(sheet.draw, text, tiny, room)][:18], tiny, x, top, room, 'left')


def settings_of(con, changes=None):
    from inventory_forms import limited, encode
    stored = {k: json.loads(v) for k, v in con.execute("SELECT key,value FROM metadata WHERE key IN ('project','site','label_settings')")}
    current = {**{k: '' for k in SETTINGS}, 'project': text_of(stored.get('project')), 'site': text_of(stored.get('site')), 'seasons': False, **stored.get('label_settings', {})}
    if isinstance(changes, dict):
        for key, label in SETTINGS.items():
            if key in changes:
                current[key] = limited(changes[key], label, 200)
        if type(changes.get('seasons')) is bool:
            current['seasons'] = changes['seasons']
        con.execute('INSERT INTO metadata VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', ('label_settings', encode(current)))
    return current


def gather(con, identifier):
    from inventory_forms import describe_label
    item = describe_label(con, identifier)
    if item['kind'] == 'container':
        rows = con.execute('WITH RECURSIVE tree(id) AS (SELECT ? UNION SELECT c.id FROM containers c JOIN tree t ON c.parent_id=t.id) SELECT r.data FROM records r JOIN tree t ON r.container_id=t.id ORDER BY r.rowid LIMIT 5001', (int(item['target']),))
        item['records'] = [json.loads(r[0]) for r in rows]
        if len(item['records']) > 5000:
            raise ValueError('El envase reúne más de 5.000 registros; divide la etiqueta.')
    last = item['containers'][-1] if item['containers'] else None
    item['container'] = last['kind'] if last and item['kind'] == 'container' else None
    item['code'] = last['code'] if last else ''
    names = {'box': 'Caja', 'large_bag': 'Bolsa', 'small_bag': 'Bolsita'}
    item['title'] = ' / '.join(names[c['kind']] + ' ' + bare(c['code'], 'caja|bolsita|bolsa') for c in item['containers']) or 'Material'
    if item['kind'] == 'record' and specimen(item['records'][0]):
        item['title'] += ' / N.º ' + specimen(item['records'][0])
    return item


USED = ('WITH RECURSIVE used(id) AS (SELECT container_id FROM records WHERE container_id IS NOT NULL UNION '
        'SELECT c.parent_id FROM containers c JOIN used u ON c.id=u.id WHERE c.parent_id IS NOT NULL) ')


def sheet(con, values, request):
    from inventory_forms import limited, publish
    from inventory_worker import cancelled
    style = values.get('style'); kinds = {'box': ('box',), 'bag': ('large_bag', 'small_bag')}
    if style not in ('box', 'bag', 'individual'):
        raise ValueError('Tipo de etiqueta no admitido.')
    if Path(values.get('output', '')).suffix.lower() != '.pdf':
        raise ValueError('Guarda las etiquetas como PDF.')
    identifiers = values.get('labels')
    if values.get('all') is True and style in kinds:
        # Sólo envases que guardan materiales; los vacíos quedan fuera.
        identifiers = [r[0] for r in con.execute(
            USED + "SELECT l.id FROM inventory_labels l JOIN containers c ON l.kind='container' AND l.target=CAST(c.id AS TEXT) "
            'WHERE c.id IN (SELECT id FROM used) AND c.kind IN (%s) ORDER BY c.signature' % ','.join('?' * len(kinds[style])), kinds[style])]
    if not isinstance(identifiers, list) or not identifiers:
        raise ValueError({'box': 'Todavía no hay cajas con materiales.', 'bag': 'Todavía no hay bolsas con materiales.'}.get(style, 'Selecciona un artefacto.'))
    if len(identifiers) > 200 or len(set(identifiers)) != len(identifiers):
        raise ValueError('Imprime hasta 200 etiquetas distintas por archivo; selecciónalas por partes.')
    number = limited(text_of(values.get('number')), 'Número de empaque', 20)
    if style == 'individual' and not number:
        raise ValueError('Indica el número del empaque individual.')
    settings = settings_of(con, values.get('settings')); hand = values.get('mode', 'hand') != 'print'
    needed = ('siteName', 'site', 'excavator') if style == 'bag' else ('project', 'siteName', 'site', 'investigator')
    warnings = [f'Falta «{SETTINGS[key]}».' for key in needed if not settings[key]]
    page = Sheet()
    for position, identifier in enumerate(identifiers):
        cancelled(request); item = gather(con, identifier)
        if style == 'box':
            if item['container'] != 'box':
                raise ValueError('Esta etiqueta es sólo para cajas.')
            box(page, settings, item, position == 0, warnings)
        elif style == 'individual':
            if item['kind'] != 'record' or item['records'][0].get('collection_type') != 'artefactos' or len(identifiers) != 1:
                raise ValueError('El empaque individual es para un artefacto (manual p. 62).')
            individual(page, settings, item, warnings, number)
        else:
            if item['container'] == 'box':
                raise ValueError('Para cajas usa la etiqueta de caja.')
            if position and position % 4 == 0:
                page.new()
            bag(page, settings, item, position % 4, hand, warnings)
    result = publish(values['output'], page.bytes(), request)
    return {**result, 'labelCount': len(identifiers), 'labelPages': len(page.pages), 'labelWarnings': list(dict.fromkeys(warnings))}
