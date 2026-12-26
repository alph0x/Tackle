"""The markup of the plan view page: its frame, its sections and its two diagrams.

plan_view.py reads and checks the records and passes plain, already public values. This module reads no file. Every
text it receives is escaped here, except the arguments named `*_html`.
"""
import collections
import functools
import html
import json
import math
import textwrap

import plan_diagram

MANY_NODES = 14
MANY_TASKS = 6
ROAD_STEPS = 12
SHEET = 1240
UI = {
    'en': dict(
        index='Plan index', menu='Index', overview='Overview', parts='Parts', related='Related plans', on_page='On this page', roadmap='Roadmap',
        find='Search the whole plan', find_none='Nothing matches in this plan.', export='Export PDF', no_view='No view yet',
        done_of='{done} of {total} tasks done', done_of_one='{done} of 1 task done', of_tasks=' of {total} tasks', status_now='Now', status_word='Status', finished='Everything is done', you='You',
        parts_count='{count}, each with its own plan', parts_count_one='1, with its own plan', part_of='Part {at} of {total}', where='Where this part sits in the plan',
        prev='Previous part', next='Next part', to_plan='Back to the plan', back='You have seen every part. Back to',
        road='Journey', road_lede='Open a step to see what changed, what was accepted and what it leads to.', tasks='Tasks', tasks_lede='What each one leaves, what it needs and what it leads to.',
        count_tasks='{count} tasks', count_tasks_one='1 task', changed='What changed', limit='Accepted limit', needed='Needs', led='Leads to', facts='Needs and results', open_part='Open this part',
        finished_steps='{count} steps complete', out_step='Not in this version', out_text='They are not part of this delivery. Each one keeps its record.',
        process='How it is built', process_lede='An arrow goes from a task to the one that needs it.', process_parts='The bar shows how much of each part is done.', k_done='Done', k_now='Under way', k_you='Waits on you', k_blocked='Blocked', k_later='Not started', k_skip='Not in this version', k_share='Share done', k_outside='Another plan',
        show_all='Show all {count} tasks', show_short='Show the summary', bundle='{count} tasks', bundle_skip='{count} tasks out of this version',
        arch='Architecture', arch_h='Before and after', arch_lede='The whole project: every component and its connections. Choose one to see what it does and what it relates to.', arch_lede_changed='What this plan changes in the project, with its neighbors. Choose a component to see what it does and what it relates to.',
        today='Before', after='After this plan', c_new='New', c_change='Changed', c_partly='Partly done', c_wait='Planned, not done', c_same='Unchanged', c_link='New connection', c_link_wait='New connection, not done', c_parts='{count} components', c_parts_one='1 component', c_links='{count} connections', c_links_one='1 connection', c_stale='These components name files that are gone: {names}.',
        c_hint='Choose a component on the map.', c_before='Before', c_after='After', c_does='What it does', c_in='Receives from', c_out='Goes to', c_none='Nothing', c_was='It did not exist.', c_clear='Clear selection', c_changes='What this plan changes', c_all='See every connection', c_kind='Architecture component', c_none_changed='This plan changes nothing in the map.',
        c_no_map='There is no base map yet. Ask for one and this section shows the project before and after the plan.', c_mismatch='The map was verified at {have}, and the plan expects {want}.',
        outcomes='What it makes possible', outcomes_lede='What people can do once the plan is complete.',
        choices='Decisions that shaped it', choices_lede='The ones that explain why it works this way.', choices_all='See all {count} decisions', choices_all_one='See the record of the decision',
        findings='What went wrong and what changed', findings_lede='Findings that changed the plan while it was being built.', findings_so='What changed',
        open='What stays open', open_you='Waits on you', open_team='Left to do', open_limits='Risks and limits', open_none='Nothing waits on you.',
        links='What it connects to', links_lede='What it needs from other work and what it leaves ready.', received='Receives', gave='Delivers', links_in_none='Nothing from another plan.', links_out_none='Nothing to another plan.',
        tech='Technical detail', tech_lede='For whoever runs or reviews the plan. Codes, files and records live here.', task_in='{state} in {plan}', decision_kind='Decision', part_kind='Part', focused='This plan has no task board. It lists {count} requirements.', requirements='requirements'),
    'es': dict(
        index='Índice del plan', menu='Índice', overview='Resumen', parts='Partes', related='Planes relacionados', on_page='En esta página', roadmap='Roadmap',
        find='Buscar en todo el plan', find_none='Nada coincide en este plan.', export='Exportar PDF', no_view='Sin vista todavía',
        done_of='{done} de {total} tareas hechas', done_of_one='{done} de 1 tarea hecha', of_tasks=' de {total} tareas', status_now='Ahora', status_word='Estado', finished='Todo está hecho', you='Te toca',
        parts_count='{count}, cada una con su plan', parts_count_one='1, con su propio plan', part_of='Parte {at} de {total}', where='Dónde encaja en el plan',
        prev='Parte anterior', next='Parte siguiente', to_plan='Volver al plan', back='Has visto todas las partes. Volver a',
        road='Recorrido', road_lede='Abre una etapa para ver qué cambió, qué límite se aceptó y a qué da paso.', tasks='Tareas', tasks_lede='Qué deja cada una, qué necesita y a qué da paso.',
        count_tasks='{count} tareas', count_tasks_one='1 tarea', changed='Qué cambió', limit='Límite aceptado', needed='Necesita', led='Da paso a', facts='Qué necesita y a qué da paso', open_part='Abrir esta parte',
        finished_steps='{count} etapas completas', out_step='Fuera de esta versión', out_text='No forman parte de esta entrega. Cada una conserva su registro.',
        process='Cómo se construye', process_lede='Una flecha va de una tarea a la que la necesita.', process_parts='La barra muestra cuánto se ha hecho de cada parte.', k_done='Hecho', k_now='En curso', k_you='Te toca', k_blocked='Bloqueado', k_later='Sin empezar', k_skip='Fuera de esta versión', k_share='Parte hecha', k_outside='Otro plan',
        show_all='Ver las {count} tareas', show_short='Ver el resumen', bundle='{count} tareas', bundle_skip='{count} tareas fuera de esta versión',
        arch='Arquitectura', arch_h='Antes y después', arch_lede='El proyecto entero: cada pieza y sus conexiones. Elige una para ver qué hace y con qué se relaciona.', arch_lede_changed='Lo que este plan cambia en el proyecto, con las piezas vecinas. Elige una para ver qué hace y con qué se relaciona.',
        today='Hoy', after='Después de este plan', c_new='Nuevo', c_change='Cambia', c_partly='Hecho en parte', c_wait='Cambio pendiente', c_same='Sin cambios', c_link='Conexión nueva', c_link_wait='Conexión nueva, pendiente', c_parts='{count} piezas', c_parts_one='1 pieza', c_links='{count} conexiones', c_links_one='1 conexión', c_stale='Estas piezas citan archivos que ya no existen: {names}.',
        c_hint='Elige una pieza del mapa.', c_before='Antes', c_after='Después', c_does='Qué hace', c_in='Recibe de', c_out='Va hacia', c_none='Nada', c_was='Antes no existía.', c_clear='Quitar selección', c_changes='Qué cambia este plan', c_all='Ver todas las conexiones', c_kind='Pieza de la arquitectura', c_none_changed='Este plan no cambia nada en el mapa.',
        c_no_map='Todavía no hay mapa base. Pídelo y esta sección mostrará el proyecto antes y después del plan.', c_mismatch='El mapa se verificó en {have}, y el plan espera {want}.',
        outcomes='Qué permite', outcomes_lede='Lo que se puede hacer cuando el plan esté completo.',
        choices='Decisiones que le dieron forma', choices_lede='Las que explican por qué funciona así.', choices_all='Ver las {count} decisiones', choices_all_one='Ver el registro de la decisión',
        findings='Lo que se torció y qué cambió', findings_lede='Hallazgos que cambiaron el plan mientras se construía.', findings_so='Qué cambió',
        open='Qué queda abierto', open_you='Te toca', open_team='Falta por hacer', open_limits='Riesgos y límites', open_none='Nada espera por ti.',
        links='Con qué se conecta', links_lede='Lo que necesita de otros trabajos y lo que deja listo.', received='Recibe', gave='Entrega', links_in_none='Nada de otro plan.', links_out_none='Nada a otro plan.',
        tech='Detalle técnico', tech_lede='Para quien ejecuta o revisa el plan. Aquí sí hay códigos, archivos y registros.', task_in='{state} en {plan}', decision_kind='Decisión', part_kind='Parte', focused='Este plan no tiene tablero. Enumera {count} requisitos.', requirements='requisitos')}
KIND_LABEL = {'done': 'k_done', 'now': 'k_now', 'you': 'k_you', 'blocked': 'k_blocked', 'later': 'k_later', 'skip': 'k_skip'}


def esc(value):
    return html.escape(str(value), quote=True)


def plural(ui, key, count, **values):
    return ui[key + '_one' if count == 1 and key + '_one' in ui else key].format(count=count, **values)


def link(title, href, extra=''):
    return '<a href="%s"%s>%s</a>' % (esc(href), extra, esc(title)) if href else '<span%s>%s</span>' % (extra, esc(title))


def section(ident, title, lede, content_html, extra=''):
    return ('<section class="sec%s" id="%s"><header class="sec-head"><h2>%s</h2>%s</header>%s</section>') % (
        extra, ident, esc(title), '<p class="sec-lede">%s</p>' % esc(lede) if lede else '', content_html)


def share(done, total):
    return 100 * done // total if total else 0


# Frame

def progress(entry, ui):
    return plural(ui, 'done_of', entry['total'], done=entry['done'], total=entry['total']) if entry['total'] else ''


def rail(plan, parts, related, sections, ui):
    """The index: the plan, its parts and the related plans keep their place in every page; the page's own sections come last."""
    def row(entry, name):
        mark = ('<i class="full" aria-hidden="true">✓</i>' if entry.get('finished') else '<i style="--p:%d%%" aria-hidden="true"></i>' % share(entry['done'], entry['total'])) if entry['total'] else ''
        note = '<span class="visually-hidden">%s</span>' % esc(progress(entry, ui)) if mark else ''
        words = '<b>%s</b>%s' % (esc(name), ''.join('<small>%s</small>' % esc(text) for text in (entry.get('relation'), entry.get('note')) if text))
        if entry.get('current'):
            return '<li class="current"><a href="#top" aria-current="page"><span>%s</span>%s%s</a></li>' % (words, mark, note)
        tag = 'a href="%s"' % esc(entry['href']) if entry.get('href') else 'span class="plain"'
        return '<li><%s><span>%s</span>%s%s</%s></li>' % (tag, words, mark, note, tag.split()[0])

    out = ['<p class="rail-plan">%s%s</p>' % (link(plan['title'], '#top' if plan.get('current') else plan.get('href')), '<span>%s</span>' % esc(progress(plan, ui)) if plan['total'] else '')]
    out.append('<ul>%s</ul>' % row(dict(plan, total=0), ui['overview']))
    for label, entries in ((ui['parts'], parts), (ui['related'], related)):
        if entries:
            out.append('<p class="rail-label">%s</p><ul>%s</ul>' % (esc(label), ''.join(row(entry, entry['title']) for entry in entries)))
    out.append('<p class="rail-label">%s</p><div class="rail-here">%s</div>' % (esc(ui['on_page']), ''.join(
        '<a href="#%s">%s</a>' % (ident, esc(name)) for ident, name in sections)))
    return ''.join(out)


def path(plan, part, roadmap, ui):
    """Where the reader is: the roadmap, the plan and the part."""
    steps = [link(ui['roadmap'], roadmap)] if roadmap else []
    steps += [link(plan['title'], plan.get('href'))] if part else []
    return ''.join(step + '<span class="slash" aria-hidden="true">/</span>' for step in steps) + '<b aria-current="page">%s</b>' % esc(part['title'] if part else plan['title'])


def hero(plan, objective, cells, facts, owner, notes_html, ui):
    """The cover of a plan: its name, what it is for and one block with the progress. `cells` holds one (kind, title) per task."""
    marks = ''.join('<i class="k-%s" title="%s"></i>' % (kind, esc(title)) for kind, title in cells)
    figure = '<p class="cover-figure"><b>%d</b><small>%s</small></p>' % (plan['done'], esc(ui['of_tasks'].format(total=plan['total']))) if plan['total'] else ''
    rows = ''.join('<div><dt>%s</dt><dd>%s</dd></div>' % (esc(name), esc(value)) for name, value in facts)
    asked = '<div class="cover-you"><p>%s</p><b>%s</b></div>' % (esc(ui['you']), esc(owner)) if owner else ''
    return ('<section class="hero" data-long="%s"><div class="hero-copy"><h1>%s</h1>%s%s</div><aside class="cover" aria-label="%s">%s%s%s</aside></section>') % (
        'true' if len(plan['title']) > 24 else 'false', esc(plan['title']), '<p class="objective">%s</p>' % esc(objective) if objective else '', notes_html, esc(ui['status_word']),
        '<div>%s%s</div>' % (figure, '<p class="cover-cells" aria-hidden="true" data-many="%s">%s</p>' % ('true' if len(cells) > 24 else 'false', marks) if marks else '') if figure or marks else '',
        '<dl>%s</dl>' % rows if rows else '', asked)


def part_head(part, at, total, objective, minimap_html, notes_html, ui):
    """The compact heading of one part, so it never looks like another plan."""
    return ('<section class="part-head"><div><p class="part-at">%s</p><h1>%s</h1>%s%s%s</div>%s</section>') % (
        esc(ui['part_of'].format(at=at, total=total)), esc(part['title']), '<p class="objective">%s</p>' % esc(objective) if objective else '',
        '<p class="part-progress">%s</p>' % esc(progress(part, ui)) if part['total'] else '', notes_html, minimap_html)


def pager(plan, parts, ui):
    """The part before and the part after, or the plan at both ends."""
    at = next((k for k, part in enumerate(parts) if part.get('current')), None)
    if at is None:
        return ''
    home = dict(plan, title=ui['overview'])
    stops = [(ui['prev'], parts[at - 1]) if at else (ui['to_plan'], home)]
    if len(parts) > 1:
        stops.append((ui['next'], parts[at + 1]) if at + 1 < len(parts) else (ui['back'], home))
    shown = ''
    for label, entry in stops:
        words = '<span>%s</span><b>%s</b>' % (esc(label), esc(entry['title']))
        shown += '<a href="%s">%s</a>' % (esc(entry['href']), words) if entry.get('href') else '<div>%s<span>%s</span></div>' % (words, esc(entry['note']))
    return '<nav class="pager" aria-label="%s">%s</nav>' % (esc(ui['parts']), shown)


# Sections

def task_card(task, ui, brief=False):
    """One task: its line, what changed, the accepted limit and what it needed and led to. A brief card folds the facts."""
    names = lambda items: ''.join('<li>%s</li>' % link(title, href) for title, href in items)
    facts = [(ui[key], '<dd>%s</dd>' % esc(task[key])) for key in ('changed', 'limit') if task.get(key)]
    facts += [(ui[name], '<dd><ul>%s</ul></dd>' % names(task[key])) for name, key in (('needed', 'needs'), ('led', 'opens')) if task.get(key)]
    facts_html = '<dl>%s</dl>' % ''.join('<dt>%s</dt>%s' % (esc(name), value) for name, value in facts) if facts else ''
    if brief and facts:
        facts_html = '<details class="task-facts"><summary>%s</summary>%s</details>' % (esc(ui['facts']), facts_html)
    alias = ' data-alias="%s"' % esc(task['alias']) if task.get('alias') and task['alias'] != task['id'] else ''
    return ('<article class="task k-%s" id="task-%s"%s><h3>%s</h3><p class="task-state"><i class="k-%s" aria-hidden="true"></i>%s</p>%s%s%s</article>') % (
        task['kind'], esc(task['id']), alias, esc(task['title']), task['kind'], esc(task['state']), '<p class="task-line">%s</p>' % esc(task['line']) if task.get('line') else '',
        facts_html,
        '<p class="task-more">%s</p>' % link(ui['open_part'], task['href']) if task.get('href') else '')


def road(steps, cards, ui):
    """The steps of the plan, each one a native disclosure with its tasks. `cards` maps an id to a task; a task that no
    step names closes the list, so every task has one place. Without two steps the tasks show open, in one list. In a long
    road the finished steps that come first fold into one."""
    placed = {ident for step in steps for ident in step['tasks']}
    rest = [ident for ident in cards if ident not in placed]

    def body(idents):
        many = len(idents) > MANY_TASKS
        return '<div class="step-body" data-count="%s">%s</div>' % ('many' if many else len(idents), ''.join(task_card(cards[ident], ui, many) for ident in idents))

    if len(steps) < 2:
        shown = [ident for step in steps for ident in step['tasks']] + rest
        return section('journey', ui['tasks'], ui['tasks_lede'], body(shown)) if shown else ''
    first = next((at for at, step in enumerate(steps) if step['state'] != 'done'), len(steps))
    if len(steps) > ROAD_STEPS and first > 1:
        steps = [dict(title=ui['finished_steps'].format(count=first), text='', state='done', tasks=[ident for step in steps[:first] for ident in step['tasks']])] + steps[first:]
    if rest:
        steps = steps + [dict(title=ui['out_step'], text=ui['out_text'], state='skip', tasks=rest)]
    marks = {'done': '✓', 'you': '!', 'blocked': '!'}
    items = ''.join(
        '<details class="step k-%s" id="step-%d"><summary><span class="step-mark" aria-hidden="true">%s</span><h3>%s</h3><p>%s</p>'
        '<span class="step-count">%s<small>%s</small></span></summary>%s</details>' % (
            step['state'], at, marks.get(step['state'], ''), esc(step['title']), esc(step['text']), esc(plural(ui, 'count_tasks', len(step['tasks']))),
            esc(ui['status_now' if step['state'] == 'now' else KIND_LABEL[step['state']]]), body(step['tasks'])) for at, step in enumerate(steps, 1))
    return section('journey', ui['road'], ui['road_lede'], '<div class="road">%s</div>' % items)


def outcomes(items, ui):
    return section('overview', ui['outcomes'], ui['outcomes_lede'], '<ul class="tiles">%s</ul>' % ''.join(
        '<li><h3>%s</h3><p>%s</p></li>' % (esc(item['title']), esc(item['text'])) for item in items)) if items else ''


def choices(items, total, ui):
    """The decisions a reader needs, with their reason, in the groups that the summary names."""
    if not items:
        return ''
    groups = collections.OrderedDict()
    for item in items:
        groups.setdefault(item.get('group', ''), []).append(item)
    columns = ''.join('<section>%s<ul>%s</ul></section>' % ('<h3>%s</h3>' % esc(name) if name else '', ''.join(
        '<li><b>%s</b>%s</li>' % (esc(item['text']), '<p>%s</p>' % esc(item['why']) if item.get('why') else '') for item in found)) for name, found in groups.items())
    more = '<p class="more"><a href="#records-decisions">%s</a></p>' % esc(plural(ui, 'choices_all', total)) if total else ''
    return section('choices', ui['choices'], ui['choices_lede'], '<div class="columns" data-flat="%s">%s</div>%s' % ('true' if list(groups) == [''] else 'false', columns, more))


def findings(items, ui):
    return section('findings', ui['findings'], ui['findings_lede'], '<ul class="findings">%s</ul>' % ''.join(
        '<li><h3>%s</h3><p>%s</p><p class="so">%s</p></li>' % (esc(item['title']), esc(item['text']), '<b>%s</b>%s' % (esc(ui['findings_so']), esc(item['changed'])) if item['changed'] else '')
        for item in items)) if items else ''


def still_open(now, owner, team, limits, notes_html, ui):
    """Where the plan is, in the curated words. Then what waits on the owner first, then what is left and the known limits. Each item is (title, [line])."""
    def block(title, items, extra=''):
        return '<section%s><h3>%s</h3><ul>%s</ul></section>' % (extra, esc(title), ''.join(
            '<li><b>%s</b>%s</li>' % (esc(head), ''.join('<p>%s</p>' % esc(line) for line in lines)) for head, lines in items)) if items else ''
    first = block(ui['open_you'], owner, ' class="for-you"') or '<section class="nothing"><h3>%s</h3><p>%s</p></section>' % (esc(ui['open_you']), esc(ui['open_none']))
    return section('waiting', ui['open'], now, '%s<div class="columns open">%s%s%s</div>' % (notes_html, first, block(ui['open_team'], team), block(ui['open_limits'], limits)))


def connections(received, delivered, ui):
    """What a part receives and what it delivers. Each item is (title, where, href), and where names the other plan and the state of the task there."""
    def side(title, items, none):
        rows = ''.join('<li>%s<p>%s</p></li>' % (link(name, href), esc(where)) for name, where, href in items)
        return '<section><h3>%s</h3>%s</section>' % (esc(title), '<ul>%s</ul>' % rows if rows else '<p>%s</p>' % esc(none))
    return section('links', ui['links'], ui['links_lede'], '<div class="sides">%s%s</div>' % (
        side(ui['received'], received, ui['links_in_none']), side(ui['gave'], delivered, ui['links_out_none'])))


def technical(tabs, ui):
    """The folded records. Each tab is (id, title, count, note, content_html); without a script every tab shows."""
    menu = ''.join('<button type="button" data-records="%s" aria-pressed="%s">%s<b>%d</b></button>' % (ident, 'false' if at else 'true', esc(title), count) for at, (ident, title, count, _, _) in enumerate(tabs))
    bodies = ''.join('<section class="records" id="records-%s"><h3>%s</h3>%s%s</section>' % (ident, esc(title), '<p class="note">%s</p>' % esc(note) if note else '', content) for ident, title, _, note, content in tabs)
    return ('<section class="sec technical" id="technical"><details class="technical-fold"><summary><h2>%s</h2><span>%s</span></summary>'
            '<div class="technical-body"><nav aria-label="%s">%s</nav><div>%s</div></div></details></section>') % (esc(ui['tech']), esc(ui['tech_lede']), esc(ui['tech']), menu, bodies)


def record(ident, code, title, meta, body_html):
    """One foldable record of the technical part."""
    return '<details class="record" id="%s"><summary><code>%s</code><b>%s</b><span>%s</span></summary><div>%s</div></details>' % (esc(ident), esc(code), esc(title), esc(meta), body_html)


# Process diagram

MARKERS = ('<defs><marker id="arrow" viewBox="0 0 10 10" refX="3" refY="5" markerWidth="10" markerHeight="10" markerUnits="userSpaceOnUse" orient="auto">'
           '<path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs>')


def box_height(titles):
    """The units a box needs so that the longest title fits in it."""
    lines = max(len(textwrap.wrap(title, 16)) for title in titles)
    return max(2.0, math.ceil((lines * 18.5 + 14) / plan_diagram.UNIT * 2) / 2)


def polyline(points):
    return 'M' + 'L'.join('%g %g' % point for point in points)


def draw_process(nodes, edges, label, least=SHEET):
    """The SVG of a process and its geometry. A node is a dict with id, title, kind and optionally note, met, share, href, go and stack."""
    names = {node['id']: node for node in nodes}
    joined = {ident for edge in edges for ident in edge}
    free = [ident for ident in names if ident not in joined]
    height = box_height([node['title'] for node in nodes])
    drawn = plan_diagram.process([ident for ident in names if ident in joined], edges, height, least) if joined else dict(boxes={}, bundles=[], dots=[], size=(least, 0))
    width, low = drawn['size']
    step, tall = plan_diagram.NODE_W + 2 * plan_diagram.UNIT, round(height * plan_diagram.UNIT)
    across = width // step
    for at, ident in enumerate(free):
        drawn['boxes'][ident] = (at % across * step, low + 16 + at // across * (tall + plan_diagram.UNIT), plan_diagram.NODE_W, tall)
        low_free = low + (at // across + 1) * (tall + plan_diagram.UNIT)
    drawn['size'] = width, low_free if free else low
    done = lambda ident: names[ident]['kind'] == 'done' or names[ident].get('met', False)
    lines = []
    for wires in drawn['bundles']:
        paths = [polyline(points) for _, points, _ in wires]
        lines.append((all(done(start) for start, _, _ in wires), ''.join('<path class="halo" d="%s"/>' % d for d in paths) + ''.join(
            '<path class="%s%s" d="%s"/>' % ('met' if done(start) else 'open', '' if arrow else ' bend', d) for d, (start, _, arrow) in zip(paths, wires))))
    body = ''.join(text for _, text in sorted(lines, key=lambda line: line[0])) + ''.join('<circle cx="%g" cy="%g" r="5"/>' % dot for dot in drawn['dots'])
    boxes = ''.join(draw_box(names[ident], drawn['boxes'][ident]) for ident in names)
    return ('<svg class="process" viewBox="0 0 %d %d" %srole="group" aria-label="%s">%s<g class="wires" aria-hidden="true">%s</g>%s</svg>') % (
        width, drawn['size'][1], 'style="min-width:%dpx" ' % round(width * .74), esc(label), MARKERS, body, boxes), drawn


def draw_box(node, box):
    x, y, w, h = box
    bar = ''
    if 'share' in node:
        bar = '<rect class="bar-all" x="%g" y="%g" width="%g" height="6"/><rect class="bar-done" x="%g" y="%g" width="%g" height="6"/>' % (x, y + h - 6, w, x, y + h - 6, w * node['share'] / 100)
    attrs = ' data-go="%s" tabindex="0" role="button"' % esc(node['go']) if node.get('go') else ''
    inner = '<rect class="box" x="%g" y="%g" width="%g" height="%g"/>%s<foreignObject x="%g" y="%g" width="%g" height="%g"><p>%s</p></foreignObject>' % (x, y, w, h, bar, x, y, w, h - (6 if bar else 0), esc(node['title']))
    klass = 'node k-%s%s' % (node['kind'], ' stack' if node.get('stack') else '')
    name = ' aria-label="%s"' % esc(' · '.join(filter(None, (node['title'], node.get('note')))))
    if node.get('href'):
        return '<a class="%s" href="%s"%s>%s</a>' % (klass, esc(node['href']), name, inner)
    return '<g class="%s"%s%s>%s</g>' % (klass, attrs or ' role="img"', name, inner)


def short_process(nodes, edges, ui):
    """The same process with fewer boxes: finished tasks stay, and the open ones that wait behind each become one stack."""
    names = {node['id']: node for node in nodes}
    kept = {ident for ident, node in names.items() if node['kind'] not in ('later', 'skip') or 'share' in node}
    needs = collections.defaultdict(list)
    for start, end in edges:
        needs[end].append(start)

    @functools.lru_cache(None)
    def depth(ident):
        return max([depth(need) + 1 for need in needs[ident]] or [0])

    @functools.lru_cache(None)
    def behind(ident):
        found = [need if need in kept else behind(need) for need in needs[ident]]
        return max((one for one in found if one), key=lambda one: (depth(one), one), default='')

    stacks = collections.OrderedDict()
    for ident, node in names.items():
        if ident not in kept:
            stacks.setdefault((behind(ident), node['kind']), []).append(node)
    shown = [names[ident] for ident in names if ident in kept]
    joined = [(start, end) for start, end in edges if start in kept and end in kept]
    for at, ((start, kind), found) in enumerate(stacks.items()):
        ident = 'stack-%d' % at
        title = found[0]['title'] if len(found) == 1 else ui['bundle_skip' if kind == 'skip' else 'bundle'].format(count=len(found))
        shown.append(dict(id=ident, title=title, kind=kind, stack=len(found) > 1, go=found[0].get('go', '')))
        if start:
            joined.append((start, ident))
    return shown, plan_diagram.reduce_edges(joined)


def process(nodes, edges, ui):
    """The process section. With many tasks it opens with the short drawing and offers the whole one."""
    if not nodes:
        return ''
    edges = plan_diagram.reduce_edges(edges)
    whole, _ = draw_process(nodes, edges, ui['process'])
    sheets = '<div class="sheet">%s</div>' % whole
    if len(nodes) > MANY_NODES:
        fewer = short_process(nodes, edges, ui)
        if len(fewer[0]) < len(nodes):
            brief, _ = draw_process(*fewer, label=ui['process'])
            sheets = ('<div class="two-sheets"><div class="sheet">%s</div><div class="sheet" data-whole>%s</div>'
                      '<button type="button" class="action swap" data-other="%s" hidden>%s</button></div>') % (brief, whole, esc(ui['show_short']), esc(ui['show_all'].format(count=len(nodes))))
    kinds = [kind for kind in ('done', 'now', 'you', 'blocked', 'later', 'skip', 'outside') if any(node['kind'] == kind for node in nodes)]
    legend = ''.join('<li><i class="k-%s" aria-hidden="true"></i>%s</li>' % (kind, esc(ui['k_' + kind])) for kind in kinds)
    parts = any('share' in node for node in nodes)
    if parts:
        legend += '<li><i class="k-share" aria-hidden="true"></i>%s</li>' % esc(ui['k_share'])
    return section('graph', ui['process'], ' '.join([ui['process_lede']] + ([ui['process_parts']] if parts else [])), '%s<ul class="legend">%s</ul>' % (sheets, legend))


def minimap(nodes, edges, current, href, ui):
    """The process of the whole plan without words, with one box marked."""
    _, drawn = draw_process(nodes, plan_diagram.reduce_edges(edges), '')
    lines = ''.join('<path d="%s"/>' % polyline(points) for wires in drawn['bundles'] for _, points, _ in wires)
    boxes = ''.join('<rect%s x="%g" y="%g" width="%g" height="%g"/>' % ((' class="here"' if ident == current else '',) + box) for ident, box in drawn['boxes'].items())
    inner = '<svg viewBox="-3 -3 %d %d" aria-hidden="true">%s%s</svg><span>%s</span>' % (drawn['size'][0] + 6, drawn['size'][1] + 6, lines, boxes, esc(ui['where']))
    return '<a class="minimap" href="%s">%s</a>' % (esc(href), inner) if href else '<div class="minimap">%s</div>' % inner


# Architecture

def architecture(model, ui):
    """The map before and after the plan. Returns the section and its data for the script.

    model: areas [(id, title)], components {id: dict(area, title, before, after, state, added, tasks [(title, href)], sources, stale)},
    relations [(from, to, words, is_new, pending)], whole, mismatch. A state is new, change, partly, wait or same."""
    parts, relations = model['components'], model['relations']
    groups = collections.OrderedDict((area, [ident for ident, part in parts.items() if part['area'] == area]) for area, _ in model['areas'])
    drawn = plan_diagram.architecture(groups, [(start, end) for start, end, *_ in relations])
    known = [relation for relation in relations if not relation[3]]
    counts = ['%s, %s' % (plural(ui, 'c_parts', n), plural(ui, 'c_links', r)) for n, r in ((sum(not part['added'] for part in parts.values()), len(known)), (len(parts), len(relations)))]
    width, height = drawn['size']
    titles = dict(model['areas'])
    out = ''.join('<path class="rule" d="M 0 %g H %g"/>' % (y, width) for y in drawn['rules'])
    out += ''.join('<foreignObject x="0" y="%g" width="%d" height="60"><p class="area">%s</p></foreignObject>' % (y - 18, plan_diagram.MAP_LABEL - 8, esc(titles[area])) for area, y in drawn['labels'].items())
    for (start, end, points, tip), (_, _, _, is_new, pending) in zip(drawn['wires'], relations):
        x, y = points[-1]
        out += '<g class="wire%s%s" data-from="%s" data-to="%s" aria-hidden="true"><path d="%s"/><path class="tip" d="M%g %gl-4.5 %gh9z"/></g>' % (
            ' is-new' if is_new else '', ' is-wait' if pending else '', esc(start), esc(end), polyline(points), x, y + tip * 6, tip * -8)
    for ident, part in parts.items():
        x, y, w, h = drawn['boxes'][ident]
        out += ('<g class="component c-%s%s" id="component-%s" data-component="%s" tabindex="0" role="button" aria-pressed="false" aria-label="%s. %s">'
                '<rect x="%g" y="%g" width="%d" height="%d"/><foreignObject x="%g" y="%g" width="%d" height="%d"><p>%s</p></foreignObject></g>') % (
            part['state'], ' is-added' if part['added'] else '', esc(ident), esc(ident), esc(part['title']), esc(ui['c_' + part['state']]), x, y, w, h, x, y, w, h, esc(part['title']))
    shown = {part['state'] for part in parts.values()}
    legend = ''.join('<li><i class="c-%s" aria-hidden="true"></i>%s</li>' % (state, esc(ui['c_' + state])) for state in ('new', 'change', 'partly', 'wait', 'same') if state in shown)
    legend += ''.join('<li><i class="%s" aria-hidden="true"></i>%s</li>' % (name.replace('_', '-'), esc(ui[name])) for name, waits in (('c_link', False), ('c_link_wait', True)) if any(relation[3] and relation[4] == waits for relation in relations))
    changed = [item for state in ('new', 'change', 'partly', 'wait') for item in parts.items() if item[1]['state'] == state]
    rows = ''.join('<li><h4><a href="#component-%s">%s</a><span class="c-%s">%s</span></h4><p>%s</p></li>' % (esc(ident), esc(part['title']), part['state'], esc(ui['c_' + part['state']]), esc(part['after'])) for ident, part in changed)
    table = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % (esc(parts[start]['title']), esc(' · '.join(filter(None, (words, ui['c_link_wait'] if pending else '')))), esc(parts[end]['title'])) for start, end, words, _, pending in relations)
    gone = ', '.join(part['title'] for part in parts.values() if part['stale'])
    notes = ''.join('<p class="note">%s</p>' % esc(text) for text in (model['mismatch'], ui['c_stale'].format(names=gone) if gone else '') if text)
    switch = ('<div class="switch" role="group" hidden><button type="button" data-when="before" aria-pressed="false">%s</button>'
              '<button type="button" data-when="after" aria-pressed="true">%s</button></div>') % (esc(ui['today']), esc(ui['after']))
    content = (
        '%s<div class="map"><div class="map-bar">%s<span class="map-count" aria-live="polite">%s</span><ul class="legend">%s</ul></div>'
        '<div class="map-sheet"><svg viewBox="0 0 %d %d" role="group" aria-label="%s">%s</svg></div><aside class="map-card" aria-live="polite"><p>%s</p></aside></div>') % (
        notes, switch if changed else '', esc(counts[1]), legend, width, height, esc(ui['arch_h']), out, esc(ui['c_hint']))
    content += '<h3 class="map-changes-title">%s</h3><ul class="map-changes">%s</ul>' % (esc(ui['c_changes']), rows) if rows else '<p class="note">%s</p>' % esc(ui['c_none_changed'])
    if table:
        content += '<details class="map-all"><summary>%s</summary><div class="tw" tabindex="0"><table><tbody>%s</tbody></table></div></details>' % (esc(ui['c_all']), table)
    data = dict(components=collections.OrderedDict((ident, {key: part[key] for key in ('title', 'before', 'after', 'state', 'added', 'tasks', 'sources')}) for ident, part in parts.items()),
                relations=relations, counts=counts, words={key: value for key, value in ui.items() if key.startswith('c_')})
    return section('architecture', ui['arch_h'], ui['arch_lede' if model['whole'] else 'arch_lede_changed'], content), data


def data_island(value):
    """JSON that no text can close or leave."""
    return json.dumps(value, ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
