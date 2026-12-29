import argparse
import contextlib
import datetime
import functools
import hashlib
import html
import io
import itertools
import json
import os
import re
import stat
import sys
from pathlib import Path


# The scripts beside this one come first, also when Python runs isolated.
sys.path.insert(0, str(Path(__file__).resolve().parent))


def beside(name):
    """plan_page, plan_costs or architecture_map, each imported by its written name, with no bytecode written."""
    before = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        if name == 'plan_page':
            import plan_page
            return plan_page
        if name == 'plan_costs':
            import plan_costs
            return plan_costs
        import architecture_map
        return architecture_map
    finally:
        sys.dont_write_bytecode = before


plan_page = beside('plan_page')

REPO_URL = 'https://github.com/alph0x/Tackle'
DEFAULT_STATES = ['Draft', 'Ready to run', 'In progress', 'Checking', 'Complete', 'Blocked', 'Interrupted',
                  'Skipped', 'Unverifiable', 'Waiting on owner']
STATE_CLASS = {'Complete': 'done', 'In progress': 'prog', 'Checking': 'prog', 'Ready to run': 'ready',
               'Blocked': 'block', 'Interrupted': 'block', 'Unverifiable': 'block', 'Waiting on owner': 'wait'}
UI = {
    'en': dict(
        journey='Journey',
        journey_states={'done': 'Complete', 'now': 'Now', 'waiting': 'Waiting on you', 'blocked': 'Blocked', 'later': 'Later'},
        journey_more='Steps not listed here: {count}.',
        cost='Cost', cost_role='Role cost', cost_session='Session cost', cost_estimate='API-equivalent estimate', cost_total='total',
        cost_partial='observed sum, {n} of {count} runs; not a total', cost_partial_one='observed sum, {n} of 1 run; not a total',
        cost_basis='basis', cost_no_basis='basis not declared', cost_note='Incomplete record',
        cost_unreadable='{count} unreadable lines were skipped', cost_unreadable_one='1 unreadable line was skipped',
        technical='Technical detail',
        technical_tasks_note='Original task states, brief paths and verification records from the board.',
        technical_sessions_note='A session with a start and no finish; its current activity is unconfirmed.',
        technical_team_note='Open obligations of anyone but the owner.', technical_waiting_note='Questions, reasons and obligations, as written.', technical_snapshot_note='The newest recorded snapshot, as written.',
        decisions_intro='Every decision record with its original text; a later decision can supersede an earlier one.',
        lang_fallback='This page is in English because the declared language ({code}) has no page text yet.',
        skip='Skip to content', theme='Switch between light and dark', progress='Progress', kicker='Plan',
        q_recommendation='Recommendation', q_cost='Cost',
        rep_recommendation='Recommendation',
        decimal='.',
        working='Open sessions (current activity unconfirmed)', plan_scope='The plan',
        run_scope='The run', live='Open session', graph='How the work flows',
        mission_raw_snapshot='Raw recorded snapshot', stale_prose='The written status summary describes an earlier board ({as_of}); the task states have changed since, so the recorded facts below replace it until it is updated.',
        bundle='{count} tasks',
        states={},
        tasks='Tasks', all='All', needs='Needs', nothing='nothing', requirements='Requirements',
        brief='Brief',
        check='What you can observe', check_lite='How it is checked',
        no_task='No task yet', validation='Validation',
        task='Task',
        mermaid='Mermaid', mermaid_note='The text of each diagram, to paste in another tool.', mermaid_copy='Copy Mermaid', mermaid_download='Download .mmd',
        mermaid_copied='Copied to the clipboard.', mermaid_select='Select the text and copy it.', mermaid_downloaded='Downloaded {file}.',
        status='Status', verification='Verification', decisions='Decision log', state='State',
        date='Date', made_with='Made with Tackle', built='Built',
        unknown='Unknown',
        outcomes='What this plan makes possible', now='Now', next='Next', owner='You',
        waiting='Waiting on you',
        waiting_questions='Open questions', waiting_tasks='Tasks waiting or blocked',
        waiting_obligations='Open obligations', determines='Determines', obligation_owner='Owner', obligation_trigger='Trigger',
        waiting_team='Waiting on the team', waiting_reason_missing='No reason recorded', see_technical='See Technical detail', untitled='Untitled',
        requirements_intro='Each requirement keeps its exact behavior, observable output, boundary cases and valid alternatives from the plan, with the tasks that cover it.',
        behavior='Required behavior', output='Observable output/effect', boundary='Boundary cases', alternative='Valid alternatives',
        no_requirements='No canonical requirement rows were recorded.',
        legend='Legend',
        siblings='Sibling plans', sibling_progress='{done} of {total} tasks complete',
        sibling_no_board='no board to show', sibling_missing='folder not found', delivery_partial='partial progress',
        undrawn='Agreement with a part that has no board, from {source} to {target}. {reason}.',
        sibling_progress_one='{done} of 1 task complete', delivery='Plans in this delivery',
        tasks_lede='Every task on the board, with what it needs and what it unblocks. Filter by state or open a task for its details.',
        outcomes_lede='The outcomes the plan is built to deliver, in plain words.',
        freshness='Snapshot generated: {built}',
        show_all='Show all {count}',
        roles={'executor': 'Doing the work', 'adversary': 'Independent review', 'adversary reviewer': 'Independent review',
               'semantic reviewer': 'Independent review', 'readiness reviewer': 'Checking the plan is ready',
               'brief compiler': 'Preparing the task briefs', 'auditor': 'Independent audit', 'variant reader': 'Reviewing test traps',
               'trap author': 'Writing test traps', 'diagnosis reader': 'Reading the results', 'coordinator': 'Coordinating the work',
               'designer': 'Designing the page'}),
    'es': dict(
        journey='Recorrido',
        journey_states={'done': 'Completo', 'now': 'Ahora', 'waiting': 'Espera por ti', 'blocked': 'Bloqueado', 'later': 'Después'},
        journey_more='Pasos no listados aquí: {count}.',
        cost='Coste', cost_role='Coste por rol', cost_session='Coste por sesión', cost_estimate='estimación equivalente a API', cost_total='total',
        cost_partial='suma observada, {n} de {count} ejecuciones; no es un total', cost_partial_one='suma observada, {n} de 1 ejecución; no es un total',
        cost_basis='base', cost_no_basis='base no declarada', cost_note='Registro incompleto',
        cost_unreadable='se omitieron {count} líneas ilegibles', cost_unreadable_one='se omitió 1 línea ilegible',
        technical='Detalle técnico',
        technical_tasks_note='Estados originales, rutas de briefs y verificaciones del tablero.',
        technical_sessions_note='Una sesión con inicio y sin fin; su actividad actual no está confirmada.',
        technical_team_note='Obligaciones abiertas de cualquiera que no sea el dueño.', technical_waiting_note='Preguntas, motivos y obligaciones, tal como se escribieron.', technical_snapshot_note='La última instantánea registrada, tal como se escribió.',
        decisions_intro='Cada decisión con su texto original; una decisión posterior puede reemplazar a una anterior.',
        lang_fallback='Esta página está en inglés porque el idioma declarado ({code}) aún no tiene texto de página.',
        skip='Ir al contenido', theme='Cambiar entre claro y oscuro', progress='Avance', kicker='Plan',
        q_recommendation='Recomendación', q_cost='Coste',
        rep_recommendation='Recomendación',
        decimal=',',
        working='Sesiones abiertas (actividad actual sin confirmar)', plan_scope='El plan',
        run_scope='La ejecución', live='Sesión abierta', graph='Cómo fluye el trabajo',
        mission_raw_snapshot='Instantánea registrada en bruto', stale_prose='El resumen escrito del estado describe un tablero anterior ({as_of}); los estados de las tareas cambiaron desde entonces, así que los hechos registrados de abajo lo reemplazan hasta que se actualice.',
        bundle='{count} tareas',
        states={'Draft': 'Borrador', 'Ready to run': 'Lista para ejecutar', 'In progress': 'En curso', 'Checking': 'En verificación',
                'Complete': 'Completa', 'Blocked': 'Bloqueada', 'Interrupted': 'Interrumpida', 'Skipped': 'Omitida',
                'Unverifiable': 'No verificable', 'Waiting on owner': 'Esperando al responsable'},
        tasks='Tareas', all='Todas', needs='Necesita', nothing='nada', requirements='Requisitos',
        brief='Brief',
        check='Qué se puede observar', check_lite='Cómo se comprueba',
        no_task='Sin tarea todavía', validation='Validación',
        task='Tarea',
        mermaid='Mermaid', mermaid_note='El texto de cada diagrama, para pegarlo en otra herramienta.', mermaid_copy='Copiar Mermaid', mermaid_download='Descargar .mmd',
        mermaid_copied='Copiado al portapapeles.', mermaid_select='Selecciona el texto y cópialo.', mermaid_downloaded='Descargado {file}.',
        status='Estado', verification='Verificación', decisions='Registro de decisiones', state='Estado',
        date='Fecha', made_with='Hecho con Tackle', built='Generado',
        unknown='Desconocido',
        outcomes='Lo que este plan hace posible', now='Ahora', next='Siguiente', owner='Tú',
        waiting='Esperando por ti',
        waiting_questions='Preguntas abiertas', waiting_tasks='Tareas en espera o bloqueadas',
        waiting_obligations='Obligaciones abiertas', determines='Determina', obligation_owner='Responsable', obligation_trigger='Disparador',
        waiting_team='Esperando al equipo', waiting_reason_missing='Sin motivo registrado', see_technical='Consulta el Detalle técnico', untitled='Sin título',
        requirements_intro='Cada requisito conserva el comportamiento exacto, el resultado observable, los límites y las alternativas válidas del plan, con las tareas que lo cubren.',
        behavior='Comportamiento requerido', output='Resultado/efecto observable', boundary='Casos límite', alternative='Alternativas válidas',
        no_requirements='No hay filas canónicas de requisitos registradas.',
        legend='Leyenda',
        siblings='Planes hermanos', sibling_progress='{done} de {total} tareas completas',
        sibling_no_board='sin tablero que mostrar', sibling_missing='carpeta no encontrada', delivery_partial='avance parcial',
        undrawn='Acuerdo con una parte sin tablero, de {source} a {target}. {reason}.',
        sibling_progress_one='{done} de 1 tarea completa', delivery='Planes de esta entrega',
        tasks_lede='Cada tarea del tablero, con lo que necesita y lo que habilita. Filtra por estado o abre una tarea para ver su detalle.',
        outcomes_lede='Los resultados que el plan busca entregar, en palabras claras.',
        freshness='Instantánea generada: {built}',
        show_all='Mostrar las {count}',
        roles={'executor': 'Haciendo el trabajo', 'adversary': 'Revisión independiente', 'adversary reviewer': 'Revisión independiente',
               'semantic reviewer': 'Revisión independiente', 'readiness reviewer': 'Revisando que el plan esté listo',
               'brief compiler': 'Preparando los briefs', 'auditor': 'Auditoría independiente', 'variant reader': 'Revisando trampas de prueba',
               'trap author': 'Escribiendo trampas de prueba', 'diagnosis reader': 'Leyendo los resultados',
               'coordinator': 'Coordinando el trabajo', 'designer': 'Diseñando la página'}),
}
EXPORT_UI = {
    'en': dict(report_completed_summary_one='{done} of 1 recorded task is complete.', report_remaining_summary_one='1 recorded task remains open or unfinished.',
               report_pending_status_one='1 recorded task is {status}.', export='Export PDF', scope='Printable report', plan='Plan', progress='Progress', both='Plan and progress',
               print='Export PDF', save_pdf='In the print dialog, choose Save as PDF. Turn off “Headers and footers”: the page does not control that text.', print_error='Unable to open the print dialog.',
               report_plan='Plan report', report_progress='Progress report', report_scope='Scope', report_built='Built',
               report_method='Planned with',
               report_no_tasks='No task board is available.',
               report_state='State',
               report_both='Plan and progress', report_context='Context', report_context_fallback='This export presents the recorded plan for {title} in plain language.', report_validation_recorded='A validation check is recorded for this plan.', report_pending_status='{count} recorded tasks are {status}.', report_continue_open='Continue the remaining recorded work before release.', report_state_counts='Current task states', report_purpose='Purpose', report_outcomes='Expected outcomes',
               report_scope_included='Included in this release', report_scope_deferred='Deferred or separate', report_roadmap='Road map',
               report_key_choices='Key choices', report_current_state='Current state', report_completed_summary='{done} of {total} recorded tasks are complete.',
               report_remaining_summary='{count} recorded tasks remain open or unfinished.', report_achievements='What is complete',
               report_open_work='Open work', report_next_steps='Next steps', report_evidence='Evidence and limits',
               report_dependency='Current dependency', ),
    'es': dict(report_completed_summary_one='{done} de 1 tarea registrada está completa.', report_remaining_summary_one='1 tarea registrada sigue abierta o incompleta.',
               report_pending_status_one='1 tarea registrada está en estado {status}.', export='Exportar PDF', scope='Informe imprimible', plan='Plan', progress='Avance', both='Plan y avance',
               print='Exportar PDF', save_pdf='En el diálogo de impresión, elige Guardar como PDF. Desactiva «Encabezados y pies de página»: la página no controla ese texto.', print_error='No se pudo abrir el diálogo de impresión.',
               report_plan='Informe del plan', report_progress='Informe de avance', report_scope='Alcance', report_built='Generado',
               report_method='Planificado con',
               report_no_tasks='No hay un tablero de tareas.',
               report_state='Estado',
               report_both='Plan y avance', report_context='Contexto', report_context_fallback='Este informe presenta en lenguaje claro el plan registrado para {title}.', report_validation_recorded='Hay una comprobación de validación registrada para este plan.', report_pending_status='{count} tareas registradas están {status}.', report_continue_open='Continúa el trabajo registrado que queda antes de la publicación.', report_state_counts='Estados actuales de las tareas', report_purpose='Propósito', report_outcomes='Resultados esperados',
               report_scope_included='Incluido en esta versión', report_scope_deferred='Aplazado o separado', report_roadmap='Hoja de ruta',
               report_key_choices='Decisiones clave', report_current_state='Estado actual', report_completed_summary='{done} de {total} tareas registradas están completas.',
               report_remaining_summary='{count} tareas registradas siguen abiertas o incompletas.', report_achievements='Lo que está completo',
               report_open_work='Trabajo abierto', report_next_steps='Siguientes pasos', report_evidence='Evidencia y límites',
               report_dependency='Dependencia actual', )
}
STOP = {
    'en': 'the and of to is are in for with that on each it as by be this from or an at which not have has will its their'.split(),
    'es': 'el los las del una unos unas para con por que como cada sus se lo es al y en de la un no más pero también'.split(),
    'fr': 'le les des du une est et pour que qui dans pas sur avec chaque sont ce cette au aux ou mais plus la de en un'.split(),
    'pt': 'os as dos das uma um para com por que como cada seu sua são não mas também mais está do da no na em de o a e'.split(),
    'de': 'der die das und ist sind nicht ein eine einen mit für auf von zu den dem des jede jeder wird werden nach bei auch'.split(),
}
CHARS = {'es': 'ñ¿¡', 'pt': 'ãõ', 'fr': 'èêàùâîôûœ', 'de': 'ßä'}


def esc(value):
    return html.escape(str(value), quote=True)


def read(ws, name):
    path = ws / name
    return path.read_text(encoding='utf-8') if path.is_file() else ''


def language(plan):
    """English unless Spanish shows positive, clearly leading evidence."""
    words = re.findall(r'[^\W\d_]+', plan.lower())
    homes = {}
    for code, listed in STOP.items():
        for word in listed:
            homes.setdefault(word, set()).add(code)
    score = {code: 0.0 for code in STOP}
    for word in words:
        for code in homes.get(word, ()):
            score[code] += 1.0 / len(homes[word])
    for code, chars in CHARS.items():
        score[code] += 2 * sum(plan.lower().count(c) for c in chars)
    ranked = sorted(score, key=lambda c: -score[c])
    best, second = ranked[0], ranked[1]
    return 'es' if best == 'es' and score['es'] >= 2 and score['es'] > score[second] else 'en'


def cells(line):
    body = line.strip()
    if body.startswith('|'):
        body = body[1:]
    if body.endswith('|') and not body.endswith('\\|'):
        body = body[:-1]
    return [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', body)]


def brief_path(cell):
    link = re.search(r'\]\(([^)]*)\)', cell)
    return (link.group(1) if link else cell).strip('`').strip()


def parse_board(text, problems):
    flat = ' '.join(text.split())
    found = re.search(r'States:\s*([^.]*)\.', flat)
    states = [s.strip() for s in found.group(1).split(',') if s.strip()] if found else list(DEFAULT_STATES)
    rows, columns = [], None
    for line in text.splitlines():
        if not line.startswith('|'):
            columns = None
            continue
        parts = cells(line)
        names = [p.lower() for p in parts]
        if names and names[0] == 'task' and 'status' in names:
            columns = {n: i for i, n in enumerate(names)}
            continue
        if columns is None or not re.fullmatch(r'T-\d+', parts[0]):
            continue
        pick = lambda name, default: columns.get(name, default)
        need = max(pick('what', 1), pick('brief', 2), pick('depends on', 3), pick('status', 4), pick('verification', 5))
        if len(parts) <= need:
            problems.append('task %s has fewer cells than the task table header' % parts[0])
            continue
        dep_cell = parts[pick('depends on', 3)]
        rows.append(dict(id=parts[0], title=parts[pick('what', 1)], brief=brief_path(parts[pick('brief', 2)]),
                         deps=re.findall(r'T-\d+(?!\d)(?! \[%s\])' % SIBLING_SLUG, dep_cell),
                         sib_deps=list(dict.fromkeys((slug, 'T-' + digits) for digits, slug in re.findall(r'T-(\d+) \[(%s)\]' % SIBLING_SLUG, dep_cell))),
                         status=parts[pick('status', 4)], verification=parts[pick('verification', 5)]))
    return states, rows


def board_bytes(ws):
    """Read a regular board of a folder that is not itself a link, or return None when absent. The folders above the
    workspace resolve as the system resolves them; the workspace folder and the board are opened without following links."""
    try:
        directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        leaf_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        parent, name = os.path.split(os.path.abspath(ws))
        if name:
            parent_directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                directory = os.open(name, directory_flags, dir_fd=parent_directory)
            finally:
                os.close(parent_directory)
        else:
            directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fd = os.open('task-board.md', leaf_flags, dir_fd=directory)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise OSError('unsafe task board')
                chunks = []
                while True:
                    chunk = os.read(fd, 1024 * 1024)
                    if not chunk:
                        break
                    chunks.append(chunk)
                return b''.join(chunks)
            finally:
                os.close(fd)
        finally:
            os.close(directory)
    except FileNotFoundError:
        return None


def board_digest(ws):
    """Digest a confined board, preserving missing and unreadable states."""
    import hashlib
    try:
        data = board_bytes(ws)
    except OSError:
        return 'unreadable'
    return 'absent' if data is None else hashlib.sha256(data).hexdigest()


def read_board(ws, problems, lenient=False):
    """The board text, its states and its task rows; a lenient read never fails and gives empty text when unreadable."""
    try:
        data = board_bytes(ws)
        text = '' if data is None else data.decode('utf-8', 'replace' if lenient else 'strict')
        if not lenient:
            text = text.replace('\r\n', '\n').replace('\r', '\n')
    except OSError:
        if not lenient:
            raise
        text = ''
    states, rows = parse_board(text, problems)
    for row in rows:
        if row['status'] in WAITING_STATES:
            row['reason'] = waiting_reason(ws, row['id'], row['verification'])
    return text, states, rows


SIBLING_SLUG = r'[a-z0-9][a-z0-9.-]*'
LOCAL_ROOTS = frozenset('Users home private var tmp etc opt usr root Volumes mnt media srv Applications'.split())
IGNORED_INITIATIVES = set()


def repo_root(ws):
    """The repository root of a workspace at docs/plans/<name>: the third folder above it."""
    above = Path(os.path.abspath(ws)).parents
    return above[2] if len(above) > 2 else above[-1]


def sibling_lines(text):
    """The AGENTS.md lines with HTML comments removed (a one-line span, or a run to the line holding its close) and fenced blocks skipped."""
    kept, comment, fenced = [], False, False
    for line in text.splitlines():
        if comment:
            if '-->' not in line:
                continue
            line, comment = line.split('-->', 1)[1], False
        while '<!--' in line:
            head, rest = line.split('<!--', 1)
            if '-->' in rest:
                line = head + rest.split('-->', 1)[1]
            else:
                line, comment = head, True
                break
        if line.strip().startswith('```'):
            fenced = not fenced
            continue
        if not fenced and not comment:
            kept.append(line)
    return kept


def read_siblings(ws):
    """The declared sibling workspaces by slug, each as its docs/plans/<name> folder under the repository root."""
    return {slug: folder for slug, (folder, _) in declared_siblings(ws).items()}


def declared_siblings(ws):
    """The declared siblings of AGENTS.md, then the children of initiative.json not among them, each as (folder, relation)."""
    found = {slug: (repo_root(ws) / path, relation) for slug, (path, relation) in sibling_table(read(ws, 'AGENTS.md')).items()}
    seen = {os.path.realpath(str(folder)) for folder, _ in found.values()}
    for folder in json_children(ws):
        if os.path.realpath(str(folder)) not in seen and folder.name not in found:
            found[folder.name] = (folder, '')
    return found


def sibling_table(text):
    """The `## Sibling workspaces` rows of an AGENTS.md text by slug, in declaration order, each as (its `docs/plans/<name>` path, its Relation cell)."""
    lines = sibling_lines(text)
    start = next((i for i, line in enumerate(lines) if line.strip() == '## Sibling workspaces'), None)
    if start is None:
        return {}
    found, header = {}, False
    for line in lines[start + 1:]:
        if line.startswith('## '):
            break
        stripped = line.strip()
        if not (stripped.startswith('|') and stripped.endswith('|')):
            continue
        parts = cells(line)
        if not header:
            header = parts == ['Sibling', 'Path', 'Relation']
            continue
        if len(parts) != 3:
            continue
        slug, path = parts[0], parts[1].strip('`').strip()
        if re.fullmatch(SIBLING_SLUG, slug) and re.fullmatch(r'docs/plans/%s' % SIBLING_SLUG, path) and slug not in found:
            found[slug] = (path, parts[2])
    return found if header else {}


LANGUAGE_LINE = re.compile(r'(Plan|View) language:(.*)')
LANGUAGE_CODE = re.compile(r'[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*')


def declared_languages(ws):
    """The (Plan language, View language) codes of the workspace AGENTS.md, lowercased, None for an absent key.

    A declaration starts at column 0 of a line that sibling_lines keeps, so a comment or a fence declares nothing.
    A repeated key, an empty value or a value that is not a language code raises ValueError with the reason."""
    found = {}
    for line in sibling_lines(read(ws, 'AGENTS.md')):
        match = LANGUAGE_LINE.fullmatch(line.rstrip())
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if key in found:
            raise ValueError('%s language is declared more than once' % key)
        if not LANGUAGE_CODE.fullmatch(value):
            raise ValueError('%s language needs a language code such as en or es-AR, not %r' % (key, value))
        found[key] = value.lower()
    return found.get('Plan'), found.get('View')


def choose_language(ws, plan, focused):
    """The page language and the declared code it could not use (None when it used the declaration or none was made).

    The primary subtag of View language, else of Plan language, else the inference from the plan text. A Focused plan
    reads no declaration. A subtag without page text gives English. Raises ValueError for a malformed declaration."""
    if focused:
        return language(plan), None
    plan_code, view_code = declared_languages(ws)
    declared = view_code or plan_code
    if declared is None:
        return language(plan), None
    primary = declared.split('-', 1)[0]
    return (primary, None) if primary in UI else ('en', declared)


def language_note(ui, unsupported):
    """The visible note for a declared code without page text; empty when the declaration was usable."""
    if unsupported is None:
        return ''
    return '<p class="lang-note" role="note">%s</p>' % esc(ui['lang_fallback'].format(code=unsupported))


def sibling_view(folder):
    """The relative link from a workspace's view to a sibling's plan-view.html, or None when the sibling has no view."""
    return '../%s/plan-view.html' % folder.name if (folder / 'plan-view.html').is_file() else None


def sibling_board(folder):
    """The rows of a sibling's board when it declares tackle-workspace/5, else None; its own problems never reach the view."""
    try:
        data = board_bytes(folder)
    except OSError:
        return None
    text = '' if data is None else data.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    if not re.search(r'^Schema: tackle-workspace/5[ \t]*$', text, re.M):
        return None
    return parse_board(text, [])[1]


def resolve_brief(ws, cell, siblings=None):
    """The brief's path under the workspace, its input-digest key and whether the path leaves the workspace."""
    for slug, folder in (siblings or {}).items():
        found = re.fullmatch(r'\.\./%s/tasks/(.+)' % re.escape(folder.name), cell)
        if found:
            path = folder / 'tasks' / found.group(1)
            try:
                path.resolve().relative_to((folder / 'tasks').resolve())
            except ValueError:
                break
            return path, '%s:tasks/%s' % (slug, found.group(1)), False
    path = ws / cell
    try:
        path.resolve().relative_to(ws.resolve())
    except ValueError:
        return path, cell, True
    return path, cell, False


def validate_tasks(ws, tasks, states, problems, siblings=None):
    """Record the board's task problems and each task's traces, which stay empty when its brief cannot be read; return the external nodes of resolved sibling references."""
    siblings = siblings or {}
    boards, reported, externals = {}, set(), []
    seen = set()
    for t in tasks:
        if t['id'] in seen:
            problems.append('duplicate task id %s' % t['id'])
        seen.add(t['id'])
    for t in tasks:
        for dep in t['deps']:
            if dep not in seen:
                problems.append('task %s depends on unknown task %s' % (t['id'], dep))
        if t['status'] not in states:
            problems.append('task %s has status %s, outside the board states' % (t['id'], t['status']))
        traces = ''
        if not t['brief']:
            problems.append('task %s names no brief' % t['id'])
        else:
            path, _, outside = resolve_brief(ws, t['brief'], siblings)
            if outside:
                problems.append('brief %s for task %s is outside the workspace' % (t['brief'], t['id']))
            elif not path.is_file():
                problems.append('missing brief %s for task %s' % (t['brief'], t['id']))
            else:
                found = re.search(r'^- \*\*Traces to\*\*: (.+)$', path.read_text(encoding='utf-8'), re.M)
                traces = found.group(1) if found else ''
        t['traces'] = traces
        for slug, ref in t['sib_deps']:
            if slug not in siblings:
                problems.append('task %s depends on %s [%s], but no sibling named %s is declared' % (t['id'], ref, slug, slug))
                continue
            if slug not in boards:
                boards[slug] = sibling_board(siblings[slug])
            if boards[slug] is None:
                if slug not in reported:
                    reported.add(slug)
                    problems.append('sibling %s has no tackle-workspace/5 task-board.md at docs/plans/%s' % (slug, siblings[slug].name))
                continue
            row = next((r for r in boards[slug] if r['id'] == ref), None)
            if row is None:
                problems.append("task %s depends on %s [%s], which is not on the sibling's board" % (t['id'], ref, slug))
                continue
            if not any(e['id'] == external_id(slug, ref) for e in externals):
                view = sibling_view(siblings[slug])
                externals.append(dict(id=external_id(slug, ref), slug=slug, task_id=ref, title=row['title'],
                                      status=row['status'], deps=[], external=True,
                                      href='%s#task-%s' % (view, ref) if view else None))
    return externals


def covers(req, traces):
    number = int(req[1:])
    if re.search(r'\b%s\b' % re.escape(req), traces):
        return True
    return any(int(a) <= number <= int(b) for a, b in re.findall(r'R(\d+)\s*[–-]\s*R?(\d+)', traces))


def by_id(text):
    marks = [(m.start(), m.end(), m.group(0)) for m in re.finditer(r'\bR\d+\b', text)]
    found = {}
    for k, (_, end, rid) in enumerate(marks):
        stop = marks[k + 1][0] if k + 1 < len(marks) else len(text)
        found.setdefault(rid, text[end:stop].replace('`', '').strip(' \t;,.:—–-→'))
    return found


def lite_fields(text):
    fields = {}
    for m in re.finditer(r'^- ([^:\n]+): (.*(?:\n[ \t]+\S.*)*)', text, re.M):
        fields.setdefault(m.group(1).strip().lower(), ' '.join(m.group(2).split()))
    return fields


def parse_requirements(plan):
    found = {}
    for line in plan.splitlines():
        match = re.match(r'^\|\s*`?(R\d+)`?\s*\|', line)
        if match and match.group(1) not in found:
            parts = cells(line)
            found[match.group(1)] = (parts[1] if len(parts) > 1 else '', parts[2] if len(parts) > 2 else '')
    fields = lite_fields(plan)
    purpose = next((v for k, v in fields.items() if k.startswith('purpose')), '')
    checks = by_id(fields.get('cases → checks', fields.get('cases -> checks', '')))
    for rid, text in by_id(purpose).items():
        found.setdefault(rid, (text, checks.get(rid, '')))
    return found, fields


def parse_requirement_rows(plan, reqs):
    """Extract the complete canonical criteria table without changing parse_requirements' tuple API."""
    lines = plan.splitlines()
    for index, line in enumerate(lines):
        if not line.lstrip().startswith('|') or index + 1 >= len(lines) or not table_rule(lines[index + 1]):
            continue
        header = [re.sub(r'\s+', ' ', value.strip().lower()) for value in cells(line)]
        required = ('criterion', 'required behavior', 'observable output/effect', 'boundary cases', 'valid alternatives')
        if not all(name in header for name in required):
            continue
        columns = {name: header.index(name) for name in required}
        rows = []
        cursor = index + 2
        while cursor < len(lines) and lines[cursor].lstrip().startswith('|'):
            parts = cells(lines[cursor])
            cursor += 1
            if len(parts) <= columns['criterion']:
                continue
            match = re.fullmatch(r'`?(R\d+)`?', parts[columns['criterion']].strip())
            if not match:
                continue
            value = lambda name: parts[columns[name]] if columns[name] < len(parts) else ''
            rows.append(dict(id=match.group(1), behavior=value('required behavior'), output=value('observable output/effect'),
                             boundary=value('boundary cases'), alternative=value('valid alternatives')))
        if rows:
            return rows
    return [dict(id=rid, behavior=values[0], output=values[1], boundary='', alternative='')
            for rid, values in sorted(reqs.items(), key=lambda item: int(item[0][1:]))]


def parse_decisions(text):
    found = []
    boundaries = list(re.finditer(r'^#{1,2}\s+.+$', text, re.M))
    headings = []
    for boundary in boundaries:
        match = re.match(r'^##\s+(D-?\d+)(?:\s+(?:·|—|--)\s*(.*?))?\s*$', boundary.group(0))
        if match:
            headings.append((boundary, match))
    for _index, (boundary, match) in enumerate(headings):
        heading = (match.group(2) or '').strip()
        next_boundary = next((candidate.start() for candidate in boundaries if candidate.start() > boundary.start()), len(text))
        body = text[boundary.end():next_boundary].strip()
        parts = [part.strip() for part in heading.split(' · ')] if heading else []
        date = ''
        state = ''
        title_parts = list(parts)
        iso = re.compile(r'\d{4}-\d{2}-\d{2}(?:T\S+|, session \d+)?')
        date_was_last = bool(title_parts and iso.fullmatch(title_parts[-1]))
        if title_parts and iso.fullmatch(title_parts[-1]):
            date = title_parts.pop()
        if date_was_last and len(title_parts) >= 2:
            state = title_parts.pop()
        # Older records put state before date; newer numeric headings often put the timestamp before the title.
        if not date and title_parts and iso.fullmatch(title_parts[0]):
            date = title_parts.pop(0)
        title = ' · '.join(title_parts).strip()
        found.append(dict(id=match.group(1), title=title, state=state, date=date, body=body))
    return found


def newest_snapshot(history):
    marks = [m.end() for m in re.finditer(r'^### State snapshot[^\n]*\n', history, re.M)]
    if not marks:
        return ''
    tail = history[marks[-1]:]
    stop = re.search(r'^#{1,6} ', tail, re.M)
    return (tail[:stop.start()] if stop else tail).strip()


def objective_of(plan):
    match = re.search(r'^## (?:\d+\.\s*)?(?:Objective|Objetivo)[^\n]*\n+(.*?)(?=^#{1,6} |\Z)', plan, re.M | re.S)
    if not match:
        return ''
    paragraph = ' '.join(match.group(1).strip().split('\n\n')[0].split())
    paragraph = re.sub(r'[`*]', '', paragraph)
    return paragraph if len(paragraph) <= 420 else paragraph[:420].rsplit(' ', 1)[0] + '…'


def render_inline(text):
    """Render a small safe subset of inline Markdown after escaping workspace text."""
    value = esc(text)
    marker = 'TACKLEPLANVIEWCODETOKEN'
    while marker in value:
        marker += 'X'
    protected = {}

    def protect_code(match):
        token = '%s%d%s' % (marker, len(protected), marker)
        protected[token] = '<code>%s</code>' % match.group(1)
        return token

    value = re.sub(r'`([^`]+)`', protect_code, value)
    value = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', value)
    value = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', value)
    for token, code in protected.items():
        value = value.replace(token, code)
    return value


def table_rule(line):
    parts = cells(line)
    return bool(parts) and all(re.fullmatch(r':?-{3,}:?', part) for part in parts)


def render_markdown(source):
    """Render headings, lists, fenced code, tables, quotes, and paragraphs safely."""
    lines = source.splitlines()
    out, at = [], 0

    def starts_block(index):
        line = lines[index]
        return (bool(re.match(r'^\s*```', line)) or bool(re.match(r'^#{1,6}\s+', line))
                or bool(re.match(r'^\s*(?:[-+*]\s+|\d+[.)]\s+|>\s?)', line))
                or (line.lstrip().startswith('|') and index + 1 < len(lines) and table_rule(lines[index + 1])))

    def list_marker(source_line):
        return re.match(r'^([ \t]*)(?:([-+*])|(\d+)[.)])[ \t]+(.*)$', source_line)

    def render_list(index, indent):
        first = list_marker(lines[index])
        tag = 'ol' if first.group(3) is not None else 'ul'
        start = first.group(3) or '1'
        items = []
        while index < len(lines):
            match = list_marker(lines[index])
            if not match:
                break
            current_indent = len(match.group(1).expandtabs(4))
            if current_indent < indent:
                break
            if current_indent > indent:
                if not items:
                    break
                nested, index = render_list(index, current_indent)
                items[-1] = items[-1][:-5] + nested + '</li>'
                continue
            match_tag = 'ol' if match.group(3) is not None else 'ul'
            if match_tag != tag:
                break
            items.append('<li>%s</li>' % render_inline(match.group(4)))
            index += 1
        start_attr = ' start="%s"' % start if tag == 'ol' and start != '1' else ''
        return '<%s%s>%s</%s>' % (tag, start_attr, ''.join(items), tag), index

    while at < len(lines):
        line = lines[at]
        if not line.strip():
            at += 1
            continue
        fence = re.match(r'^\s*(`{3,}|~{3,})(.*)$', line)
        if fence:
            marker = fence.group(1)
            at += 1
            code = []
            while at < len(lines):
                closing = re.match(r'^\s*([`~]+)\s*$', lines[at])
                if (closing and all(char == marker[0] for char in closing.group(1))
                        and len(closing.group(1)) >= len(marker)):
                    break
                code.append(lines[at])
                at += 1
            if at < len(lines):
                at += 1
            language = fence.group(2).strip()
            klass = ' class="language-%s"' % esc(language) if re.fullmatch(r'[A-Za-z0-9_-]+', language) else ''
            out.append('<pre><code%s>%s</code></pre>' % (klass, esc('\n'.join(code))))
            continue
        heading = re.match(r'^(#{1,6})\s+(.+?)\s*$', line)
        if heading:
            level = len(heading.group(1))
            heading_text = re.sub(r'\s+#+\s*$', '', heading.group(2))
            out.append('<h%d>%s</h%d>' % (level, render_inline(heading_text), level))
            at += 1
            continue
        if line.lstrip().startswith('|') and at + 1 < len(lines) and table_rule(lines[at + 1]):
            header = cells(line)
            at += 2
            rows = []
            while at < len(lines) and lines[at].lstrip().startswith('|'):
                rows.append(cells(lines[at]))
                at += 1
            th = ''.join('<th scope="col">%s</th>' % render_inline(value) for value in header)
            body = ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % render_inline(value) for value in row)
                           for row in rows)
            out.append('<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (th, body))
            continue
        list_start = list_marker(line)
        if list_start:
            list_html, at = render_list(at, len(list_start.group(1).expandtabs(4)))
            out.append(list_html)
            continue
        if re.match(r'^\s*>', line):
            quotes = []
            while at < len(lines) and re.match(r'^\s*>', lines[at]):
                quotes.append(re.sub(r'^\s*>\s?', '', lines[at]))
                at += 1
            out.append('<blockquote><p>%s</p></blockquote>' % '<br>'.join(render_inline(value) for value in quotes))
            continue
        paragraph = [line]
        at += 1
        while at < len(lines) and lines[at].strip() and not starts_block(at):
            paragraph.append(lines[at])
            at += 1
        out.append('<p>%s</p>' % '<br>'.join(render_inline(value) for value in paragraph))
    return ''.join(out)


def open_obligations(board):
    found, in_section, columns = [], False, None
    for line in board.splitlines():
        heading = re.match(r'^#{1,6}\s+(.+)$', line)
        if heading:
            in_section = heading.group(1).strip().lower() == 'obligations'
            columns = None
            continue
        if not in_section or not line.lstrip().startswith('|'):
            continue
        parts = cells(line)
        if columns is None:
            lowered = [value.lower() for value in parts]
            if 'obligation' in lowered and 'state' in lowered and 'what' in lowered:
                columns = {name: index for index, name in enumerate(lowered)}
            continue
        if table_rule(line) or len(parts) <= max(columns.values()):
            continue
        if parts[columns['state']].strip().lower() != 'open':
            continue
        found.append({name: parts[index] if index < len(parts) else '' for name, index in columns.items()})
    return found


RESOLVED_MARKS = ('\U0001F7E2', '✅')
WAITING_STATES = ('Waiting on owner', 'Blocked')
QUESTION_HEADING = re.compile(r'^##\s+(Q-\d+(?:\s+(?:to|a)\s+Q-\d+|\s*–\s*Q-\d+)?)\b(.*)$')


def open_questions(text):
    """Open questions of questions.md. A heading is `## Q-NN · title · state`, or `## Q-NN to Q-MM · title · state`
    for a range (`a` in Spanish, or an en dash); the state is the last `·` segment. A question is open unless its
    state carries a resolved mark, so an unknown state counts as open, and a heading with no state segment also
    prints a build note. The Determines field runs to a blank line, the next bold field, a comment or a heading,
    and its lines are joined. A Recommendation and a Cost line are read when present."""
    found, current = [], None
    for line in text.splitlines():
        heading = QUESTION_HEADING.match(line)
        if heading or re.match(r'^#{1,2}\s', line):
            current, field = None, False
            if heading:
                parts = [part.strip() for part in heading.group(2).split('·')]
                if parts and parts[0] == '':
                    parts = parts[1:]
                state = parts[-1] if len(parts) > 1 else ''
                title = ' · '.join(parts[:-1]) if len(parts) > 1 else ''.join(parts)
                if len(parts) < 2:
                    print('note: questions.md heading %s has no state, so it counts as open' % heading.group(1), file=sys.stderr)
                if not any(mark in state for mark in RESOLVED_MARKS):
                    current = dict(id=heading.group(1), title=title, state=state, determines='', recommendation='', cost='')
                    found.append(current)
            continue
        if current is None:
            continue
        stripped = line.strip()
        advice = re.match(r'^(?:[-*]\s+)?(?:\*\*)?(Recommendation|Recomendación|Cost|Coste)(?:\*\*)?\s*:(?:\*\*)?\s*(.*)$', stripped)
        if advice:
            field = False
            name = 'cost' if advice.group(1) in ('Cost', 'Coste') else 'recommendation'
            current[name] = current[name] or advice.group(2).strip()
            continue
        if field:
            if not stripped or stripped.startswith(('**', '<!--', '#')):
                field = False
            else:
                current['determines'] += ' ' + stripped
                continue
        named = re.match(r'^\*\*Determines\*\*:\s*(.*)$', stripped)
        if named and not current['determines']:
            current['determines'], field = named.group(1).strip(), True
    return found


PATH_TOKEN = re.compile(r'[\w.-]*/[\w./-]*[\w-]')


def owner_owned(cell):
    """An obligation is the owner's when its Owner cell, after one leading article (the, el, la) and up to the first
    space, slash or comma, is Owner or Responsable."""
    words = re.sub(r'^(?:the|el|la)\s+', '', cell.strip(), flags=re.I)
    return re.split(r'[\s/,]', words, maxsplit=1)[0].lower() in ('owner', 'responsable')


def own_report(ws, task, cell):
    """The task's own report, reports/<task>-report.md, and its bytes, when that path is one of the Verification
    cell's path tokens (backticks ignored) and the report reads as a regular file with no link followed: `reports` is
    opened as a directory with O_NOFOLLOW relative to a descriptor of the workspace, the report with
    O_NOFOLLOW|O_NONBLOCK relative to that directory, and fstat must show a regular file before any read. Otherwise
    ('', None): no reason and no stamp key. No other path a cell names is ever opened."""
    name = '%s-report.md' % task
    if 'reports/' + name not in PATH_TOKEN.findall(cell.replace('`', ' ')):
        return '', None
    try:
        top = os.open(ws, os.O_DIRECTORY)
        try:
            folder = os.open('reports', os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=top)
        finally:
            os.close(top)
        try:
            handle = os.open(name, os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        finally:
            os.close(folder)
        with os.fdopen(handle, 'rb') as stream:
            if stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return 'reports/' + name, stream.read()
    except OSError:
        pass
    return '', None


def waiting_reason(ws, task, cell):
    """The one-line reason a waiting or blocked task shows. A cell with no path token is the reason itself. A cell with
    one is never shown: its reason is the first sentence under the first `## Blocked` or `## Waiting` heading of the
    task's own report (own_report), or '' when there is no such report or heading."""
    if not PATH_TOKEN.search(cell.replace('`', ' ')):
        return cell.strip()
    data = own_report(ws, task, cell)[1]
    try:
        text = data.decode('utf-8') if data else ''
    except UnicodeDecodeError:
        text = ''
    inside = False
    for line in text.splitlines():
        if re.match(r'^#{1,6}\s', line):
            inside = bool(re.match(r'^##\s+(?:Blocked|Waiting)\b', line))
            continue
        if inside and line.strip():
            reason = re.split(r'(?<=[.!?])\s', re.sub(r'\s+', ' ', line.replace('`', '')).strip(), maxsplit=1)[0]
            return reason if len(reason) <= 240 else reason[:239].rsplit(' ', 1)[0] + '…'
    return ''


def with_titles(item, fields, titles, plan=''):
    """The item with each task code in its text fields read as the title of that task. A code without a plan is a task
    of `plan`, the plan that wrote the text. A code inside a path or of an unknown task stays."""
    def title(found):
        slug, ref, cited = found.groups()
        name = ':'.join(filter(None, (slug or cited or plan, ref)))
        return '“%s”' % titles[name] if name in titles else found.group(0)
    code = r'(?<![\w/.:-])`?(?:(%s):)?(T-\d+)`?(?: \[(%s)\])?(?![\w/-]|\.\w)' % (SIBLING_SLUG, SIBLING_SLUG)
    return dict(item, **{name: re.sub(code, title, item[name]) for name in fields if item.get(name)})


def waiting_rows(questions, tasks, obligations, ui):
    """(heading, items) of what waits on the owner: open questions, waiting or blocked tasks with their reason, and the
    owner's open obligations. An item is (id, title, [(label with its separator, text)])."""
    asked = [(q['id'], q['title'], [(label + ': ', text) for label, text in (
        (ui['determines'], q['determines']), (ui['q_recommendation'], q.get('recommendation')), (ui['q_cost'], q.get('cost'))) if text]) for q in questions]
    stopped = [(t['id'], t['title'], [(ui['states'].get(t['status'], t['status']) + ' · ', t['reason'] or ui['waiting_reason_missing'])])
               for t in tasks if t['status'] in WAITING_STATES]
    owed = [(o.get('obligation', ''), o.get('what', ''), [(ui['obligation_trigger'] + ': ', o['trigger'])] if o.get('trigger') else []) for o in obligations if owner_owned(o.get('owner', ''))]
    return [(ui[name], rows) for name, rows in (('waiting_questions', asked), ('waiting_tasks', stopped), ('waiting_obligations', owed)) if rows]


WORKSPACE_INPUTS = ('task-board.md', 'plan.md', 'decisions.md', 'questions.md', 'history.md', 'resource-usage.md',
                    'AGENTS.md', 'readiness.md', 'map-delta.json', 'view/summary.json', 'summary.json',
                    'view/export-summary.json', 'export-summary.json')


def file_digest(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else 'absent'
    except OSError:
        return 'unreadable'


def external_id(slug, ref):
    """The graph id of a reference to a sibling workspace's task."""
    return 'x:%s:%s' % (slug, ref)


def report_digests(folder, rows, prefix=''):
    """One digest for each own report that gives a task its line or its reason."""
    found = {}
    for row in rows:
        if row['status'] in WAITING_STATES or row['status'] == 'Complete':
            report, data = own_report(folder, row['id'], row['verification'])
            if report:
                found[prefix + report] = hashlib.sha256(data).hexdigest()
    return found


def input_digests(ws, template_path, map_base, map_scope):
    """One sha256 per page input, as stored, named by workspace-relative path or by role, plus an overall digest."""
    siblings = read_siblings(ws)
    inputs = {name: board_digest(ws) if name == 'task-board.md' else file_digest(ws / name)
              for name in WORKSPACE_INPUTS}
    inputs.update(telemetry_digests(ws))
    for name in ('initiative.json', 'accepted-inputs.json'):
        inputs[name] = file_digest(ws / name)
    rows = read_board(ws, [], lenient=True)[2]
    inputs.update(report_digests(ws, rows))
    for row in rows:
        if not row['brief']:
            continue
        path, key, outside = resolve_brief(ws, row['brief'], siblings)
        inputs[key] = 'outside the workspace' if outside else file_digest(path)
    related = dict(siblings)
    parent = parent_folder(ws)
    if parent:
        related.update({folder.name: folder for folder in delivery_folders(parent) if folder != Path(os.path.abspath(ws))})
        for reference in itertools.chain(*handoff_references(ws)):
            name = reference.split(':')[0]
            related.setdefault(name, parent.parent / name)
        inputs['%s:initiative.json' % parent.name] = file_digest(parent / 'initiative.json')
        for folder in delivery_folders(parent):
            if folder != Path(os.path.abspath(ws)):
                for name in ('decisions.md', 'map-delta.json', 'view/summary.json', 'summary.json'):
                    inputs['%s:%s' % (folder.name, name)] = file_digest(folder / name)
                inputs.update(report_digests(folder, read_board(folder, [], lenient=True)[2], folder.name + ':'))
    for slug, folder in related.items():
        inputs['%s:task-board.md' % slug] = board_digest(folder)
        inputs['%s:plan-view.html' % slug] = 'present' if sibling_view(folder) else 'absent'
        inputs['%s:plan.md' % slug] = file_digest(folder / 'plan.md')
    return finish_record(inputs, ws, template_path, map_base, map_scope)


def roadmap_link(ws):
    """The href of the version this plan covers in the roadmap view, or None when no view marks the plan or a member's parent."""
    folder = Path(os.path.abspath(ws))
    slugs = [folder.name]
    try:
        slugs.append(json.loads((folder / 'initiative.json').read_text(encoding='utf-8')).get('parent'))
    except (OSError, ValueError, AttributeError):
        pass
    try:
        page = (folder.parent.parent / 'roadmap-view' / 'index.html').read_text(encoding='utf-8')
    except (OSError, ValueError):
        page = ''
    panels = re.findall(r'data-release="([^"]*)" data-plans="([^"]*)"', page)
    return next(('../../roadmap-view/index.html#version-' + html.unescape(version)
                 for slug in slugs for version, plans in panels if slug in plans.split()), None)


def public_key(name, root):
    """The published name of an input; one that hides a local path keeps a short hash, so two files never share a name."""
    shown = public_text(name, root)
    return shown if shown == name else '%s %s' % (shown, hashlib.sha256(name.encode('utf-8')).hexdigest()[:8])


def finish_record(inputs, ws, template_path, map_base, map_scope):
    """The digest record of a page: the roadmap link, the template, the scripts and the map base join the page's inputs, then the overall digest."""
    link = roadmap_link(ws)
    if link:
        inputs['roadmap link'] = link
    inputs['template'] = file_digest(template_path)
    inputs['plan-view script'] = file_digest(Path(__file__).resolve())
    inputs['plan-costs script'] = file_digest(Path(__file__).resolve().parent / 'plan_costs.py')
    for name in ('plan_page', 'plan_diagram'):
        inputs['%s script' % name.replace('_', '-')] = file_digest(Path(__file__).resolve().parent / (name + '.py'))
    inputs['architecture-map script'] = file_digest(Path(__file__).resolve().parent / 'architecture_map.py')
    if map_base:
        inputs['map base'] = file_digest(map_base)
    else:
        inputs['map base'] = file_digest(repo_root(ws) / '.tackle' / 'map' / 'architecture.json')
    root = repo_root(ws)
    inputs = dict(sorted((public_key(name, root), value) for name, value in inputs.items()))
    mode = 'given' if map_base else 'default'
    overall = hashlib.sha256()
    for name, value in list(inputs.items()) + [('--map', mode), ('--map-scope', map_scope)]:
        overall.update(name.encode('utf-8') + b'\0' + value.encode('utf-8') + b'\0')
    return dict(schema='tackle-input-digest/1', digest=overall.hexdigest(), inputs=inputs, map=mode, map_scope=map_scope)


def qualify_summaries(tasks, root_key, *summaries):
    """Give the task names of the curated summaries the ids of a page with several members."""
    aliases = task_aliases(tasks, root_key)
    for data in filter(None, summaries):
        data['board_states'] = qualify(data['board_states'], aliases)
        if 'tasks' in data:
            data['tasks'] = qualify(data['tasks'], aliases)
            data['notes'] = qualify(data['notes'], aliases)


def check_divergence_notes(ws, members=()):
    """The divergence notes for --check: read-only, nothing for a Focused plan or a board with no task rows."""
    try:
        if re.search(r'^Gate:\s*Lite\b', read(ws, 'plan.md'), re.M):
            return []
        summary, export_summary = load_summary(ws), load_export_summary(ws)
        if members:
            with contextlib.redirect_stderr(io.StringIO()):
                tasks = initiative_gather(members, [], False)[2]
            qualify_summaries(tasks, members[0][0], summary, export_summary)
        else:
            tasks = read_board(ws, [])[2]
        return state_divergence_notes(summary, export_summary, tasks)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


HEADER_END = re.compile(rb'(?i)</head>|<body')
HEADER_CHUNK = 16384
STAMP_ASSIGNMENT = re.compile(r'window\.TacklePlanViewStamp\s*\[\s*("(?:[^"\\]|\\.)*")\s*\]\s*=\s*("(?:[^"\\]|\\.)*")\s*;')


def read_page_header(path):
    """The page text before the first </head> or <body (any case), read in chunks with no fixed size limit. The end
    marker is searched in the bytes, joined across chunk edges; a short read is never taken for the end of the file."""
    found = bytearray()
    with open(path, 'rb') as handle:
        while True:
            chunk = handle.read(HEADER_CHUNK)
            if not chunk:
                return found.decode('utf-8')
            start = max(0, len(found) - 6)
            found += chunk
            end = HEADER_END.search(found, start)
            if end:
                return bytes(found[:end.start()]).decode('utf-8')


def stamp_reason(output, revision):
    """None when the sibling stamp names this page at this revision, else why it does not. The stamp is parsed as text,
    never run. A stamp that exists but cannot be read raises OSError."""
    output = Path(output)
    try:
        text = output.with_name(output.stem + '.stamp.js').read_text(encoding='utf-8')
    except FileNotFoundError:
        return 'stamp missing'
    except UnicodeDecodeError:
        return 'stamp malformed'
    named = {}
    for name, value in STAMP_ASSIGNMENT.findall(text):
        try:
            named[json.loads(name)] = json.loads(value)
        except ValueError:
            continue
    if not named:
        return 'stamp malformed'
    if output.name not in named:
        return 'stamp names another page'
    if named[output.name] != revision:
        return 'stamp behind the page revision'
    return None


def check_view(record, output, stamped=True):
    """Compare the digests a page recorded with the inputs now and, unless stamped is false, the page's revision with its
    sibling stamp. Reads only the page header. Writes nothing."""
    try:
        header = read_page_header(output)
    except (OSError, ValueError) as problem:
        print('usage: cannot read the page: %s' % problem, file=sys.stderr)
        return 2
    found = re.search(r'<meta name="tackle-input-digest" content="([^"]*)">', header)
    built = None
    if found:
        try:
            built = json.loads(html.unescape(found.group(1)))
        except ValueError:
            built = None
    if not isinstance(built, dict) or not isinstance(built.get('inputs'), dict):
        print('view stale: no input digest (built before input digests)')
        return 1
    now, then = record['inputs'], built['inputs']
    changed = sorted(name for name in set(now) | set(then) if now.get(name) != then.get(name))
    changed += [name for name, key in (('--map', 'map'), ('--map-scope', 'map_scope')) if built.get(key) != record[key]]
    if not changed and built.get('digest') != record['digest']:
        changed.append('overall digest')
    if stamped:
        revision = re.search(r'<meta name="tackle-file-revision" content="([^"]*)"', header)
        if revision is None:
            changed.append('no file revision (built before stamps)')
        else:
            try:
                reason = stamp_reason(output, html.unescape(revision.group(1)))
            except OSError as problem:
                print('usage: cannot read the stamp: %s' % problem, file=sys.stderr)
                return 2
            if reason:
                changed.append(reason)
    if changed:
        print('view stale: ' + ', '.join(changed))
        return 1
    print('view current')
    return 0


def report_section(ident, heading, title, scope, stamp, method, content, attrs=''):
    metadata = '<dl class="report-meta">%s</dl>' % ''.join(
        '<dt>%s</dt><dd>%s</dd>' % (esc(name), esc(value)) for name, value in (scope, stamp, method) if value)
    return ('<section class="print-report" id="%s"%s><header class="report-head"><p class="report-kicker">%s</p>'
            '<h1>%s</h1>%s</header><div class="report-body">%s</div></section>') % (
        ident, attrs, esc(heading), esc(title), metadata, content)


def run_collections(working, waiting, team, snapshot, scope_label, ui):
    """The run records of the technical part: open sessions, what waits on the owner, the team's obligations and the newest snapshot."""
    listed = lambda rows: '<ul class="status-list">%s</ul>' % ''.join('<li>%s</li>' % row for row in rows)
    found = []
    if working:
        found.append((ui['working'], ui['technical_sessions_note'], len(working), listed(
            '%s · %s' % (esc(scope_label(w['scope'])), esc(ui['roles'].get(w['role'], w['role']))) for w in working)))
    if waiting:
        rows = [row for _, items in waiting for row in items]
        found.append((ui['waiting'], ui['technical_waiting_note'], len(rows), listed('<b>%s · %s</b>%s' % (
            esc(ident), esc(title), ''.join('<span>%s</span>' % esc(label + text) for label, text in lines)) for ident, title, lines in rows)))
    if team:
        found.append((ui['waiting_team'], ui['technical_team_note'], len(team), listed(
            '<b>%s · %s</b><span>%s: %s · %s: %s</span>' % tuple(esc(text) for text in (
                o.get('obligation', ''), o.get('what', ''), ui['obligation_owner'], o.get('owner', ''), ui['obligation_trigger'], o.get('trigger', ''))) for o in team)))
    if snapshot:
        found.append((ui['mission_raw_snapshot'], ui['technical_snapshot_note'], 1, '<pre class="snap">%s</pre>' % esc(snapshot)))
    return found

def executive_section(label, content):
    return '<section class="report-section"><h2>%s</h2>%s</section>' % (esc(label), content)


def executive_pairs(items):
    if not items:
        return ''
    return '<div class="executive-grid">%s</div>' % ''.join(
        '<article class="executive-item"><h3>%s</h3>%s</article>' %
        (esc(item['title']), '<p>%s</p>' % esc(item['text']) if item['text'] else '') for item in items)


def executive_bullets(items):
    return '<ul>%s</ul>' % ''.join('<li>%s</li>' % esc(item) for item in items)


def executive_shared(export_summary, summary, title, objective, ui, export_ui):
    source = export_summary or {}
    report_title = source.get('title') or (summary.get('title') if summary else '') or title
    context = source.get('context') or export_ui['report_context_fallback'].format(title=report_title)
    purpose = source.get('purpose') or (summary.get('objective') if summary else '') or objective
    body = '<p>%s</p>' % esc(context)
    if purpose:
        body += '<p><strong>%s:</strong> %s</p>' % (esc(export_ui['report_purpose']), esc(purpose))
    return report_title, executive_section(export_ui['report_context'], body)


def executive_plan_story(export_summary, summary, steps, export_ui):
    source = export_summary or {}
    plan = source.get('plan', {})
    parts = []
    themes = plan.get('themes') or ([dict(title=item['title'], text=item['text']) for item in summary['outcomes']] if summary else [])
    if themes:
        parts.append(executive_section(export_ui['report_outcomes'], executive_pairs(themes)))
    included, deferred = plan.get('included', []), plan.get('deferred', [])
    if included:
        parts.append(executive_section(export_ui['report_scope_included'], executive_bullets(included)))
    if deferred:
        parts.append(executive_section(export_ui['report_scope_deferred'], executive_bullets(deferred)))
    roadmap = plan.get('roadmap') or steps
    if roadmap:
        parts.append(executive_section(export_ui['report_roadmap'], executive_pairs(roadmap)))
    choices = plan.get('key_choices', [])
    if choices:
        parts.append(executive_section(export_ui['report_key_choices'], executive_pairs(choices)))
    return ''.join(parts)


def executive_task_state_counts(tasks):
    """Task counts per state, in the order of the default states and then the others by name, as the hero orders them."""
    counts = {}
    for task in tasks:
        state = task.get('status', '')
        counts[state] = counts.get(state, 0) + 1
    return {state: counts[state] for state in DEFAULT_STATES + sorted(set(counts) - set(DEFAULT_STATES)) if state in counts}


def executive_progress_story(export_summary, summary, fields, tasks, focused, ui, export_ui, stale_as_of='', journey=''):
    source = export_summary or {}
    progress = source.get('progress', {})
    parts = []
    if stale_as_of:
        parts.append('<p class="executive-note" role="note">%s</p>' % esc(ui['stale_prose'].format(as_of=stale_as_of)))
    current = []
    if tasks:
        done = sum(1 for task in tasks if task['status'] == 'Complete')
        remaining = len(tasks) - done
        current.append(counted(export_ui, 'report_completed_summary', len(tasks), done=done, total=len(tasks)))
        if remaining:
            current.append(counted(export_ui, 'report_remaining_summary', remaining))
    elif focused:
        state = fields.get('state', '')
        if state:
            current.append('%s: %s' % (export_ui['report_state'], state))
        current.append(export_ui['report_no_tasks'])
    else:
        current.append(export_ui['report_no_tasks'])
    figure = ''
    if tasks:
        done = sum(1 for task in tasks if task['status'] == 'Complete')
        figure = '<div class="report-figure" aria-hidden="true"><p class="report-count"><b>%d</b><span>/%d</span></p><p class="report-strip">%s</p></div>' % (
            done, len(tasks), ''.join('<i class="s-%s"></i>' % STATE_CLASS.get(task['status'], 'draft') for task in tasks))
    current_body = '<div class="executive-progress">%s%s' % (figure, executive_bullets(current))
    if tasks:
        state_labels = ['%s: %d' % (ui['states'].get(state, state), count)
                       for state, count in executive_task_state_counts(tasks).items()]
        current_body += '<p class="executive-note"><strong>%s:</strong> %s</p>' % (
            esc(export_ui['report_state_counts']), esc(' · '.join(state_labels)))
    current_body += '</div>'
    parts.append(executive_section(export_ui['report_current_state'], current_body))
    parts.append(journey)
    achievements = progress.get('achievements', [])
    if achievements:
        parts.append(executive_section(export_ui['report_achievements'], executive_pairs(achievements)))
    open_work = progress.get('open_work', [])
    open_tasks = [task for task in tasks if task['status'] != 'Complete']
    if not open_work and open_tasks:
        status_counts = {}
        for task in open_tasks:
            status = ui['states'].get(task['status'], task['status'])
            status_counts[status] = status_counts.get(status, 0) + 1
        open_work = [dict(title=status, text=counted(export_ui, 'report_pending_status', count, status=status))
                     for status, count in status_counts.items()]
    if open_work:
        parts.append(executive_section(export_ui['report_open_work'], executive_pairs(open_work)))
    dependency = progress.get('dependency')
    if dependency:
        parts.append(executive_section(export_ui['report_dependency'], '<p>%s</p>' % esc(dependency)))
    next_steps = progress.get('next', [])
    if not next_steps and summary and summary.get('next'):
        next_steps = summary['next'][:3]
    if not next_steps and open_tasks:
        next_steps = [export_ui['report_continue_open']]
    if next_steps:
        parts.append(executive_section(export_ui['report_next_steps'], executive_bullets(next_steps)))
    evidence = progress.get('evidence', '')
    if not evidence and fields.get('validation'):
        evidence = export_ui['report_validation_recorded']
    meaning = progress.get('meaning')
    if evidence or meaning:
        evidence_body = ''
        if meaning:
            evidence_body += '<p>%s</p>' % esc(meaning)
        if evidence:
            evidence_body += '<p>%s</p>' % esc(evidence)
        parts.append(executive_section(export_ui['report_evidence'], evidence_body))
    return ''.join(parts)


def printable_reports(plan, focused, fields, summary, export_summary, tasks, stamp, method, title, ui, export_ui, stale_as_of, lead, steps, journey, members):
    """The three reports. `lead` opens each one, `journey` follows the current state and `members` tells of each child."""
    plan_scope = (export_ui['report_scope'], export_ui['plan'])
    progress_scope = (export_ui['report_scope'], export_ui['progress'])
    built = (export_ui['report_built'], stamp)
    methodology = (export_ui['report_method'], method)
    report_title, shared = executive_shared(export_summary, summary, title, objective_of(plan), ui, export_ui)
    plan_story = executive_plan_story(export_summary, summary, steps, export_ui) + members
    progress_story = executive_progress_story(export_summary, summary, fields, tasks, focused, ui, export_ui, stale_as_of, journey)
    compact_source = export_summary or {}
    compact_context_text = compact_source.get('context') or export_ui['report_context_fallback'].format(title=report_title)
    compact_purpose = compact_source.get('purpose') or (summary.get('objective') if summary else '') or objective_of(plan)
    compact_context = '<p>%s%s</p>' % (esc(compact_context_text), (' <strong>%s:</strong> %s' % (esc(export_ui['report_purpose']), esc(compact_purpose))) if compact_purpose else '')
    total = len(tasks)
    completed = sum(1 for task in tasks if task['status'] == 'Complete')
    state_counts_json = esc(json.dumps(executive_task_state_counts(tasks), ensure_ascii=False, separators=(',', ':')))
    progress_attrs = ' data-total="%d" data-completed="%d" data-state-counts="%s"' % (total, completed, state_counts_json)
    plan_html = report_section('print-report-plan', export_ui['report_plan'], report_title, plan_scope, built, methodology, lead + shared + plan_story)
    progress_html = report_section('print-report-progress', export_ui['report_progress'], report_title, progress_scope, built, methodology,
                                   lead + executive_section(export_ui['report_context'], compact_context) + progress_story + members, progress_attrs)
    part = '<p class="report-part">%s</p>' % esc(export_ui['progress'])
    both_html = report_section('print-report-both', export_ui['report_both'], report_title, (export_ui['report_scope'], export_ui['both']), built, methodology,
                               lead + shared + plan_story + part + progress_story, progress_attrs)
    return plan_html + progress_html + both_html


LOCAL_PATH = re.compile(
    r'(?P<url>https?://[^\s"\'<>`]+)'
    r'|(?<![\w.\-/])(?!(?<=<)/[A-Za-z][\w-]*>)(?P<path>[A-Za-z]:\\[^\s|`"\'<>]+'
    r'|(?:file://(?:localhost)?|~)?(?:/(?:Users|home)/[^/\n|`"\'<>]+(?=/))?(?:/[^\s/|`"\'<>;,()\[\]]*)+)')


def public_text(value, root):
    """A record's text with each local path made relative to the repository, or replaced when outside it."""
    bases = {os.path.abspath(str(root)), os.path.realpath(str(root))}
    top = lambda path: path.lstrip('/').split('/')[0]
    roots = LOCAL_ROOTS | {top(base) for base in bases}

    def convert(found):
        raw = found.group('path')
        if raw is None:
            return found.group('url')
        path = raw.rstrip('.:')
        tail = raw[len(path):]
        if path.startswith('file://'):
            path = re.sub(r'^file://(?:localhost)?', '', path).replace('%20', ' ')
            local = True
        else:
            local = not path.startswith('/')
        if path.startswith('/'):
            normal = os.path.normpath(path)
            for base in sorted(bases):
                inside = os.path.relpath(normal, base)
                if inside.split(os.sep)[0] != os.pardir:
                    return inside + tail
            local = local or top(normal) in roots
        return '[local]' + tail if local else raw

    return LOCAL_PATH.sub(convert, str(value))


def read_record(folder, name):
    path = folder / name
    return path.read_text(encoding='utf-8', errors='replace') if path.is_file() else ''


def telemetry_name(folder):
    first = 'resource-usage.telemetry.jsonl'
    return first if (folder / first).is_file() else 'usage.telemetry.jsonl'


def telemetry_digests(folder, prefix=''):
    """The digest of the telemetry in use; the preferred file is recorded even when absent, so its arrival shows."""
    wanted = dict.fromkeys(('resource-usage.telemetry.jsonl', telemetry_name(folder)))
    return {prefix + name: file_digest(folder / name) for name in wanted}


def counted(texts, key, count, **values):
    return texts[key + '_one' if count == 1 else key].format(count=count, **values)


MILESTONE_REF = r'(?:%s:)?\bT-\d+\b' % SIBLING_SLUG
HANDOFF_REF = r'(%s):(T-\d+)' % SIBLING_SLUG
MONTHS = (r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|(?-i:May)|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?'
          r'|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|ene|abr|ago|dic)')
WORK_LOG = re.compile(
    r'\b(?:session|sesi[oó]n)\s+(?:\d|del?\s+\d)|\b\d{4}-\d\d-\d\d|\b\d{1,2}\s+(?:de\s+)?%s\b|\b%s\s+\d'
    r'|\b\d+(?:[.,]\d+)?\s*(?:h(?:\s*\d+)?|min|s|hours?|minutes?|seconds?|days?|weeks?|months?|horas?|minutos?|segundos?|d[ií]as?|semanas?|mes(?:es)?)'
    r'(?:min)?\b' % (MONTHS, MONTHS), re.IGNORECASE)
STOPPED_STATES = {'Blocked', 'Interrupted', 'Unverifiable'}
MOVING_STATES = {'Complete', 'In progress', 'Checking'}
JOURNEY_STATES = {'Complete': 'done', 'Waiting on owner': 'waiting', 'Blocked': 'blocked', 'In progress': 'now', '': 'later'}


def milestone_rows(plan):
    """(key, observable result, task references) of each row of the first milestone table of plan.md."""
    lines = plan.splitlines()
    for first, (line, rule) in enumerate(zip(lines, lines[1:]), 2):
        head = [cell.lower() for cell in cells(line)]
        if not ({'milestone', 'requirement owners'} <= set(head) and table_rule(rule)):
            continue
        found = []
        for line in lines[first:]:
            if not line.startswith('|'):
                break
            row = dict(zip(head, cells(line)))
            found.append((row.get('milestone', ''), row.get('observable result', ''),
                          re.findall(MILESTONE_REF, row.get('requirement owners', ''))))
        return found
    return []


def ruling_state(statuses):
    """The board state that rules a non-empty set of statuses, or '' when none of them has started."""
    if statuses == {'Complete'}:
        return 'Complete'
    if 'Waiting on owner' in statuses:
        return 'Waiting on owner'
    if statuses & STOPPED_STATES:
        return 'Blocked'
    return 'In progress' if statuses & MOVING_STATES else ''


def journey_step(title, text, tasks):
    return dict(title=title, text=text, state=JOURNEY_STATES[ruling_state({t['status'] for t in tasks})], tasks=[t['id'] for t in tasks])


def journey_steps(tasks, rows, curated, lines, names, stage, children=None, plans=()):
    """The plan as steps: one per milestone, then one per task that no milestone includes. The tasks of a member in children share one step.
    A milestone whose own words name a code or a path reads as the titles of its tasks. `plans` are the workspace names.
    Returns the steps and how many of them, the first ones, are milestones."""
    tasks = [task for task in tasks if task['status'] != 'Skipped']
    by_id = {task['id']: task for task in tasks}
    steps, included = [], set()
    for key, result, refs in rows:
        own = [by_id[ident] for ident in dict.fromkeys(names.get(ref) for ref in refs) if ident in by_id]
        if not own:
            print('note: the milestone %s names no task on the board' % key, file=sys.stderr)
            continue
        included.update(task['id'] for task in own)
        words = curated.get(key, {})
        joined = ' '.join(filter(None, (lines.get(task['id']) for task in own)))
        plain = (clean_text(text.replace('`', ''), plans) for text in (result, key) if not re.fullmatch(r'[A-Z]{1,4}-?\d+', text))
        title = words.get('title') or next(filter(None, plain), '') or ', '.join(task['title'] for task in own)
        steps.append(journey_step(title, words.get('text') or joined, own))
    milestones, loose = len(steps), {}
    for task in sorted((t for t in tasks if t['id'] not in included), key=lambda t: stage[t['id']]):
        plan = (children or {}).get(task.get('member'))
        loose.setdefault(plan or task['id'], (plan or task['title'], '' if plan else lines.get(task['id'], ''), []))[2].append(task)
    steps.extend(journey_step(*step) for step in loose.values())
    later = next((step for step in steps if step['state'] == 'later'), None)
    if later and not any(step['state'] in ('now', 'waiting', 'blocked') for step in steps):
        later['state'] = 'now'
    return steps, milestones


def plan_state(tasks):
    """The state of a whole plan drawn as one box, in the words of the board."""
    statuses = {task['status'] for task in tasks} - {'Skipped'}
    if not statuses:
        return 'Unverifiable'
    return ruling_state(statuses) or ('Ready to run' if 'Ready to run' in statuses else 'Draft')


def group_members(tasks, externals, members, titles, views):
    """The root's tasks and one node per other member; None when the grouping makes a cycle."""
    keys = [key for key, _ in members]
    owner = {task['id']: keys[task['member']] for task in tasks if task['member']}

    def box(slug, ref):
        return slug, '' if slug in keys[1:] else ref

    def needs(task):
        for dep in task['deps']:
            yield external_id(owner[dep], '') if dep in owner else dep
        for slug, ref in task['sib_deps']:
            yield external_id(*box(slug, ref))

    own, graph = [], {}
    for task in tasks:
        if task['member']:
            continue
        waits = [box(slug, ref) for slug, ref in task['sib_deps']]
        waits += [(owner[dep], '') for dep in task['deps'] if dep in owner]
        own.append(dict(task, deps=[dep for dep in task['deps'] if dep not in owner],
                        sib_deps=list(dict.fromkeys(waits))))
        graph[task['id']] = list(needs(task))
    nodes = []
    for index, key in enumerate(keys[1:], 1):
        mine = [task for task in tasks if task['member'] == index]
        ident = external_id(key, '')
        deps = dict.fromkeys(need for task in mine for need in needs(task))
        deps.pop(ident, None)
        graph[ident] = list(deps)
        nodes.append(dict(id=ident, slug=key, task_id='', title=titles[key], status=plan_state(mine),
                          done=sum(task['status'] == 'Complete' for task in mine), total=len(mine),
                          deps=graph[ident], external=True, href=views[key]))
    if find_cycle(graph, graph):
        return None
    needed = {need for needs_of_one in graph.values() for need in needs_of_one}
    return own, nodes + [node for node in externals if node['id'] in needed]


def accepted_tasks(folder):
    """The task references in a plan's accepted-inputs.json; an invalid file gives none, with one note."""
    path = folder / 'accepted-inputs.json'
    if not path.is_file():
        return []
    data, _ = read_json(path)
    if isinstance(data, list) and all(isinstance(item, dict) and isinstance(item.get('task'), str) for item in data):
        return [item['task'] for item in data]
    print('note: ignored the invalid accepted-inputs.json of %s' % folder.name, file=sys.stderr)
    return []


def handoff_references(ws):
    """(receives, delivers) of a child plan: each far task of its handoffs, with its own tasks that hold the near end."""
    base = Path(os.path.abspath(ws))
    parent = parent_folder(base)
    receives, delivers = {}, {}
    if parent is None:
        return receives, delivers
    for contract in related_initiative(parent)['contracts']:
        for far, near, found in ((contract['from'], contract['to'], receives), (contract['to'], contract['from'], delivers)):
            name, _, ref = near.rpartition(':')
            if name == base.name:
                found.setdefault(far, []).append(ref)
    for reference in accepted_tasks(base):
        receives.setdefault(reference, [])
    return tuple({far: own for far, own in found.items() if re.fullmatch(HANDOFF_REF, far)} for found in (receives, delivers))


def handoffs(ws):
    """The far tasks of handoff_references as items: plan, title, state, link and own tasks."""
    plans = Path(os.path.abspath(ws)).parent
    slugs = {os.path.realpath(folder): slug for slug, folder in read_siblings(ws).items()}

    def items(references):
        found = []
        for reference, own in references.items():
            name, ref = reference.split(':')
            folder = plans / name
            row = next((r for r in sibling_board(folder) or [] if r['id'] == ref), dict(title=ref, status='Unverifiable'))
            view = sibling_view(folder)
            found.append(dict(id=external_id(slugs.get(os.path.realpath(folder), name), ref), plan=plan_name(folder) or name, title=row['title'], status=row['status'], own=own,
                              href='%s#task-%s' % (view, ref) if view else None))
        return found
    return tuple(items(references) for references in handoff_references(ws))


def read_costs(ws, members):
    """The recorded costs of a plan, or of every member once."""
    found = beside('plan_costs').costs([dict(key=key, usage=read_record(folder, 'resource-usage.md'),
                                     telemetry=read_record(folder, telemetry_name(folder))) for key, folder in members or [('', ws)]])
    return publish(found, repo_root(ws))


def cost_figures(costs, ui):
    """(label, value, note) for each recorded subtotal; empty when no cost is recorded."""
    found = []
    for group in costs['groups']:
        label = ui['cost_' + group['scope']]
        if group['estimate']:
            label += ' · ' + ui['cost_estimate']
        coverage = ui['cost_total'] if group['total'] else counted(ui, 'cost_partial', group['m'], n=group['n'])
        basis = '%s: %s' % (ui['cost_basis'], group['basis']) if group['basis'] else ui['cost_no_basis']
        found.append((label, '%s %s' % (group['amount'].replace('.', ui['decimal']), group['currency']),
                      '%s · %s' % (coverage, basis)))
    if found and costs['unreadable']:
        found.append((ui['cost_note'], counted(ui, 'cost_unreadable', costs['unreadable']), ''))
    return found


def cost_list(figures):
    """The cost figures of the page, or '' without any."""
    return '<dl class="cost-figures">%s</dl>' % ''.join('<div><dt>%s</dt><dd><b>%s</b>%s</dd></div>' % (
        esc(label), esc(value), '<span>%s</span>' % esc(note) if note else '') for label, value, note in figures) if figures else ''


def journey_state(step, ui):
    return ui['journey_states'][step['state']]


def journey_report(steps, more, figures, ui):
    """The journey in one line per step and how many steps it leaves out, then the recorded costs."""
    lines = ''.join('<li class="is-%s"><b>%s</b><span>%s</span></li>' % (step['state'], esc(step['title']), esc(journey_state(step, ui)))
                    for step in steps)
    return (executive_section(ui['journey'], '%s%s' % (
        '<ol class="report-journey">%s</ol>' % lines if lines else '', '<p class="executive-note">%s</p>' % esc(ui['journey_more'].format(count=more)) if more else '')) if lines or more else '') + (
        executive_section(ui['cost'], executive_bullets([' · '.join(filter(None, figure)) for figure in figures])) if figures else '')


def clean_text(text, names):
    """The text when a reader needs nothing else to follow it; '' when it names an id, a path, hidden or not, a
    workspace or a run."""
    return '' if re.search(r'\[local\]|\bRUN-\w', text) or _prose_kinds(text, names) else text


def work_text(text, names):
    """clean_text for a text taken from a work record, which must not tell of a numbered session, a date or a duration either."""
    return '' if WORK_LOG.search(text) else clean_text(text, names)


def task_lines(ws, members, tasks, summary):
    """What each task leaves, in one line: the curated one, else the result paragraph of a Complete task's own report."""
    names, lines = _sibling_names(ws), {}
    for task in tasks:
        line = summary['tasks'].get(task['id'], '') if summary else ''
        if not line and task['status'] == 'Complete':
            folder = members[task['member']][1] if members else ws
            data = own_report(folder, task.get('ref', task['id']), task['verification'])[1]
            line = work_text(publish(result_paragraph((data or b'').decode('utf-8', 'replace')), repo_root(ws)), names)
        lines[task['id']] = line
    return lines


def member_story(members, progress, ui):
    """The printed paragraph of each child plan: what it is for and how far it is."""
    story = []
    for (key, folder), (_, _, done, total, note) in list(zip(members, progress))[1:]:
        purpose = (load_summary(folder) or {}).get('objective') or objective_of(read(folder, 'plan.md'))
        state = ui[note] if note else counted(ui, 'sibling_progress', total, done=done, total=total)
        purpose = clean_text(publish(purpose, repo_root(folder)), _sibling_names(folder))
        story.append(dict(title=plan_name(folder) or key, text=' '.join(filter(None, (purpose, sentence(state))))))
    return executive_section(ui['delivery'], executive_pairs(story)) if story else ''


def sentence(text):
    return text[:1].upper() + text[1:].rstrip('.') + '.'


def member_waiting(members):
    """Open questions and obligations of every member, each once, with the plan that wrote it. The id of an obligation is qualified only when members repeat it."""
    questions, obligations = {}, {}
    for key, folder in members:
        for question in open_questions(read(folder, 'questions.md')):
            questions.setdefault((key, question['id']), dict(question, plan=key))
        for item in open_obligations(read_board(folder, [], lenient=True)[0]):
            obligations.setdefault((key, item.get('obligation', '')), dict(item, plan=key))
    idents = [ident for _, ident in obligations]
    return list(questions.values()), [dict(item, obligation=ident if idents.count(ident) == 1 else '%s:%s' % (key, ident))
                                      for (key, ident), item in obligations.items()]


def read_initiative(folder):
    """The parent, child folder names and contracts in a plan's initiative.json; ValueError when the file is invalid."""
    path = Path(folder) / 'initiative.json'
    if not path.is_file():
        return dict(parent=None, children=[], contracts=[])
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('it is not an object')
    parent, children = data.get('parent'), data.get('children', {})
    names = ([] if parent is None else [parent]) + (list(children) if isinstance(children, dict) else [None])
    if not all(isinstance(name, str) and re.fullmatch(SIBLING_SLUG, name) for name in names):
        raise ValueError('parent or children is invalid')
    contracts = data.get('contracts', [])
    if not isinstance(contracts, list) or not all(
            isinstance(item, dict) and isinstance(item.get('from'), str) and isinstance(item.get('to'), str)
            for item in contracts):
        raise ValueError('contracts is invalid')
    return dict(parent=parent, children=list(children), contracts=contracts)


def json_children(ws):
    base = Path(os.path.abspath(ws))
    return [base.parent / name for name in related_initiative(base)['children']]


def parent_folder(ws):
    """The folder of the parent that a member names, or None."""
    base = Path(os.path.abspath(ws))
    name = related_initiative(base)['parent']
    return base.parent / name if name and (base.parent / name).is_dir() else None


def plan_name(folder):
    """The public name of a plan: its title, or '' without one."""
    heading = re.search(r'^# (.+)$', read(folder, 'plan.md'), re.M)
    if not heading:
        return ''
    return public_text(heading.group(1).split('—', 1)[-1].strip(), repo_root(folder))


def delivery_folders(parent):
    """A parent and its children, whose boards make up the delivery's progress."""
    return [parent] + json_children(parent)


def publish(value, root):
    """A record structure with every text made public."""
    if isinstance(value, str):
        return public_text(value, root)
    if isinstance(value, dict):
        return {key: publish(item, root) for key, item in value.items()}
    if isinstance(value, list):
        return [publish(item, root) for item in value]
    if isinstance(value, tuple):
        return tuple(publish(item, root) for item in value)
    return value


def qualify(mapping, aliases):
    return None if mapping is None else {aliases.get(name, name): value for name, value in mapping.items()}


def result_paragraph(text):
    """The first paragraph under the first heading that starts with Result."""
    found, inside = [], False
    for line in text.splitlines():
        if re.match(r'^#{1,6}\s', line):
            if inside:
                break
            inside = re.match(r'^#{1,6}\s+result', line, re.I) is not None
        elif inside and line.strip():
            found.append(line.strip())
        elif found:
            break
    return re.sub(r'[`*]', '', ' '.join(found))


def recommendation_html(questions, summary, export_summary, tasks, externals, names, ui):
    """The first open question's recommendation, else the next step, else the first task that can start."""
    text = clean_text(questions[0].get('recommendation', '').replace('`', ''), names) if questions else ''
    steps = (summary or {}).get('next') or (export_summary or {}).get('progress', {}).get('next')
    if not text and steps:
        text = steps[0]
    if not text:
        opened = {t['id'] for t in tasks if t['status'] != 'Complete'}
        blocking = opened | {e['id'] for e in externals if e['status'] != 'Complete'}
        text = next((t['title'] for t in tasks if t['id'] in opened and not blocking.intersection(
            list(t['deps']) + [external_id(*dep) for dep in t.get('sib_deps', [])])), '')
    return executive_section(ui['rep_recommendation'], '<p>%s</p>' % esc(text)) if text else ''


def longest_word(text):
    return max([len(word) for word in re.split(r'\s+|(?<=-)', text) if word] or [1])


def task_aliases(tasks, root_key):
    """Every name a summary may give a task, mapped to its id; a bare repeated number means the root's task."""
    found = {t['ref']: t['id'] for t in tasks if t['member'] == 0}
    for t in tasks:
        found[t['alias']] = t['id']
        if t['id'] == t['ref']:
            found.setdefault('%s:%s' % (root_key, t['ref']), t['id'])
    return found


def related_initiative(folder):
    """read_initiative for navigation: an invalid file is ignored with one note. main refuses the own file before this."""
    try:
        return read_initiative(folder)
    except (OSError, ValueError, RecursionError):
        real = os.path.realpath(str(folder))
        if real not in IGNORED_INITIATIVES:
            IGNORED_INITIATIVES.add(real)
            print('note: ignored the invalid initiative.json of %s' % Path(folder).name, file=sys.stderr)
        return dict(parent=None, children=[], contracts=[])


def member_runs(members, tasks):
    """The open sessions of every member, each task scope given the id the page uses."""
    aliases = {task['alias']: task['id'] for task in tasks if 'alias' in task}
    found = []
    for index, (key, folder) in enumerate(members):
        for run in open_runs(read(folder, 'resource-usage.md')):
            scope = run['scope']
            alias = '%s:%s' % (key, scope)
            fallback = scope if index == 0 or scope in ('PLAN', 'RUN') else alias
            found.append(dict(run, scope=aliases.get(alias, fallback)))
    return found


def open_runs(usage):
    starts, ended, columns = {}, set(), None
    needed = ('Run ID', 'Event', 'Task', 'Role')
    for line in usage.splitlines():
        if not line.startswith('|'):
            continue
        parts = cells(line)
        if parts and parts[0] == 'Run ID':
            columns = {name: i for i, name in enumerate(parts)}
            continue
        if columns is None or not all(k in columns for k in needed) or len(parts) <= max(columns[k] for k in needed):
            continue
        run, event = parts[columns['Run ID']], parts[columns['Event']]
        if event == 'start':
            starts.setdefault(run, dict(scope=parts[columns['Task']], role=parts[columns['Role']]))
        elif event in ('finish', 'observe-incomplete'):
            ended.add(run)
    return [run for key, run in starts.items() if key not in ended]


def stages_of(ids, deps):
    stage, left = {}, set(ids)
    while left:
        ready = sorted(t for t in left if all(d in stage for d in deps[t]))
        if not ready:
            return None
        for t in ready:
            stage[t] = 1 + max([stage[d] for d in deps[t]] or [-1])
            left.discard(t)
    return stage






def graph_nodes(tasks, externals=()):
    """The graph's nodes and their dependencies: the external nodes, then each local task with its local and sibling dependencies."""
    nodes = list(externals)
    for t in tasks:
        refs = [external_id(slug, ref) for slug, ref in t.get('sib_deps', [])]
        nodes.append(dict(t, deps=list(dict.fromkeys(list(t['deps']) + refs))))
    return nodes, {n['id']: n['deps'] for n in nodes}


MERMAID_LABEL_ESCAPES = (('#', '#35;'), ('"', '#quot;'), ('<', '#lt;'), ('>', '#gt;'), ('|', '#124;'), ('`', '#96;'))
MERMAID_CLASSES = {
    'done': '  classDef done fill:#111315,stroke:#111315,color:#eff0ed',
    'prog': '  classDef prog fill:#fbdccd,stroke:#f24a00,color:#111315',
    'ready': '  classDef ready fill:#fafaf8,stroke:#111315,color:#111315',
    'draft': '  classDef draft fill:#fafaf8,stroke:#62686f,stroke-dasharray:4 3,color:#111315',
    'block': '  classDef block fill:#fbdccd,stroke:#f24a00,stroke-width:2px,color:#111315',
    'wait': '  classDef wait fill:#fafaf8,stroke:#f24a00,color:#111315',
    'external': '  classDef external fill:#fafaf8,stroke:#62686f,stroke-dasharray:5 3,color:#3b4046',
}
MERMAID_ADDED = '  classDef added fill:#fbdccd,stroke:#f24a00,color:#111315'
MERMAID_CHANGED = '  classDef changed fill:#fafaf8,stroke:#f24a00,stroke-width:2px,color:#111315'


def mermaid_label(text):
    """A Mermaid label: whitespace runs become one space, and the grammar's characters become Mermaid entities."""
    label = ' '.join(str(text).split())
    for char, entity in MERMAID_LABEL_ESCAPES:
        label = label.replace(char, entity)
    return label


def mermaid_ids(prefix, ids):
    """Sanitized Mermaid node ids keyed by source id; a collision takes the first free _2, _3 suffix."""
    taken, found = set(), {}
    for ident in ids:
        base = prefix + re.sub(r'[^A-Za-z0-9]', '_', ident)
        candidate, number = base, 2
        while candidate in taken:
            candidate, number = '%s_%d' % (base, number), number + 1
        taken.add(candidate)
        found[ident] = candidate
    return found


def mermaid_tasks(tasks, externals=()):
    """The Mermaid text of the task graph: external sibling nodes, one node per task, one edge per dependency, then the classes used."""
    nodes = mermaid_ids('t_', [t['id'] for t in tasks])
    keys = ['%s:%s' % (e['slug'], e['task_id']) for e in externals]
    xnodes = mermaid_ids('x_', keys)
    external_nid = {e['id']: xnodes[k] for e, k in zip(externals, keys)}
    lines, used = ['flowchart LR'], (['external'] if externals else [])
    for e, k in zip(externals, keys):
        lines.append('  %s["%s"]:::external' % (xnodes[k], mermaid_label('%s · %s' % (e['slug'], ('%s %s' % (e['task_id'], e['title'])).strip()))))
    for task in tasks:
        klass = STATE_CLASS.get(task['status'], 'draft')
        if klass not in used:
            used.append(klass)
        label = mermaid_label(' · '.join(part for part in (task['id'], task['title']) if part.strip()))
        lines.append('  %s["%s"]:::%s' % (nodes[task['id']], label, klass))
    for task in tasks:
        for dep in task['deps']:
            lines.append('  %s --> %s' % (nodes[dep], nodes[task['id']]))
        for slug, ref in task.get('sib_deps', []):
            lines.append('  %s --> %s' % (external_nid[external_id(slug, ref)], nodes[task['id']]))
    return '\n'.join(lines + [MERMAID_CLASSES[klass] for klass in used])


def mermaid_architecture(groups, comps, shown, rels, added, changed):
    """The Mermaid text of one architecture picture: groups as subgraphs, components, then the drawn relations."""
    group_nodes = mermaid_ids('g_', [g['id'] for g in groups])
    comp_nodes = mermaid_ids('c_', shown)
    used = []

    def node(ident):
        if ident in added:
            used.append('added')
            marker = ':::added'
        elif ident in changed:
            used.append('changed')
            marker = ':::changed'
        else:
            marker = ''
        return '%s["%s"]%s' % (comp_nodes[ident], mermaid_label(comps[ident]['title']), marker)

    lines, placed = ['flowchart LR'], set()
    for group in groups:
        members = [ident for ident in shown if comps[ident]['group'] == group['id']]
        if not members:
            continue
        lines.append('  subgraph %s["%s"]' % (group_nodes[group['id']], mermaid_label(group['title'])))
        lines += ['    ' + node(ident) for ident in members]
        lines.append('  end')
        placed.update(members)
    lines += ['  ' + node(ident) for ident in shown if ident not in placed]
    for source, target, label in rels:
        text = mermaid_label(label)
        if text:
            lines.append('  %s -->|"%s"| %s' % (comp_nodes[source], text, comp_nodes[target]))
        else:
            lines.append('  %s --> %s' % (comp_nodes[source], comp_nodes[target]))
    classes = {'added': MERMAID_ADDED, 'changed': MERMAID_CHANGED}
    return '\n'.join(lines + [classes[klass] for klass in ('added', 'changed') if klass in used])


def mermaid_element(element, text):
    """The text element that holds one diagram's Mermaid text for the copy and download controls."""
    return '<script type="text/plain" id="%s">%s</script>' % (element, text)




URL_PATH_SAFE = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~/')


def quote_path(text):
    """Percent-encode a relative URL path: UTF-8 bytes outside letters, digits, `_.-~` and `/` become %XX."""
    return ''.join(chr(byte) if chr(byte) in URL_PATH_SAFE else '%%%02X' % byte for byte in text.encode('utf-8'))


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8')), None
    except (OSError, ValueError) as problem:
        return None, '%s: %s' % (path, problem)


def _summary_text(value):
    return value.strip() if isinstance(value, str) else ''


def load_summary(ws):
    """Load only optional narrative fields; canonical plan, board and map data remain authoritative."""
    candidates = (ws / 'view' / 'summary.json', ws / 'summary.json')
    for path in candidates:
        if not path.is_file():
            continue
        data, problem = read_json(path)
        if problem or not isinstance(data, dict):
            return None
        outcomes = []
        raw_outcomes = data.get('outcomes', [])
        if isinstance(raw_outcomes, list):
            for item in raw_outcomes:
                if isinstance(item, dict):
                    title, text = _summary_text(item.get('title')), _summary_text(item.get('text'))
                    if title and text:
                        outcomes.append(dict(title=title, text=text))
        tasks, notes = {}, {}
        raw_tasks = data.get('tasks', {})
        if isinstance(raw_tasks, dict):
            for ident, text in raw_tasks.items():
                said = text if isinstance(text, dict) else dict(text=text)
                if re.fullmatch(r'(?:[^:\s]+:)?T-\d+', ident):
                    if _summary_text(said.get('text')):
                        tasks[ident] = _summary_text(said.get('text'))
                    notes[ident] = dict(changed=_summary_text(said.get('changed')), limit=_summary_text(said.get('limit')))
        milestones = {}
        raw_milestones = data.get('milestones', {})
        if isinstance(raw_milestones, dict):
            for ident, value in raw_milestones.items():
                value = value if isinstance(value, dict) else dict(title=value)
                title = _summary_text(value.get('title'))
                if title:
                    milestones[ident] = dict(title=title, text=_summary_text(value.get('text')))
        next_items = [item.strip() for item in data.get('next', []) if isinstance(item, str) and item.strip()] \
            if isinstance(data.get('next', []), list) else []
        owner_items = [item.strip() for item in data.get('you', []) if isinstance(item, str) and item.strip()] \
            if isinstance(data.get('you', []), list) else []
        curated = []
        raw_decisions = data.get('decisions', [])
        if isinstance(raw_decisions, list):
            for item in raw_decisions:
                if not isinstance(item, dict):
                    continue
                text, date = _summary_text(item.get('text')), _summary_text(item.get('date'))
                if text:
                    curated.append(dict(text=text, date=date, why=_summary_text(item.get('why')), group=_summary_text(item.get('group'))))
        return dict(title=_summary_text(data.get('title')),
                    objective=_summary_text(data.get('objective')), outcomes=outcomes, tasks=tasks, milestones=milestones,
                    now=_summary_text(data.get('now')), next=next_items, owner=owner_items, decisions=curated, notes=notes,
                    findings=_summary_findings(data.get('findings')), limits=_export_pairs(data.get('limits')), map=_summary_map(data.get('map')),
                    as_of=_summary_text(data.get('as_of')), board_states=_board_states(data.get('board_states')))
    return None


def _summary_findings(value):
    """What went wrong: title, text and what changed because of it."""
    items = [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []
    found = [dict(title=_summary_text(item.get('title')), text=_summary_text(item.get('text')), changed=_summary_text(item.get('changed'))) for item in items]
    return [item for item in found if item['title'] and item['text']]


def _summary_map(value):
    """The words of the architecture map in the page's language: areas, components and relation words."""
    value = value if isinstance(value, dict) else {}
    words = {name: value.get(name) if isinstance(value.get(name), dict) else {} for name in ('areas', 'components', 'relations')}
    plain = lambda found: {key: _summary_text(text) for key, text in found.items() if _summary_text(text)}
    return dict(areas=plain(words['areas']), relations=plain(words['relations']),
                components={key: plain(item) for key, item in words['components'].items() if isinstance(item, dict)})


def _board_states(value):
    """The task states a curated summary was written for, or None when it declares none."""
    if not isinstance(value, dict):
        return None
    return {ident: state for ident, state in value.items() if isinstance(ident, str) and isinstance(state, str)}


def set_aside_stale_prose(summary, export_summary, tasks):
    """Curated status prose describes one board. When it declares that board's task states and the current states
    differ, its time-bound fields are dropped so the canonical counts and records speak alone; prose that declares
    no board is kept as before. Returns (page, report): the as-of text of the first stale summary for the page
    notice, and for the Progress and Both reports the as-of of the executive summary when its progress prose was
    set aside, else of the curated summary when its next steps were set aside and the executive summary has none
    of its own. Each is '' when nothing the report reads was set aside."""
    current = {task['id']: task['status'] for task in tasks}
    stale, report, summary_next_set_aside = '', '', False
    if summary is not None and (summary.get('now') or summary.get('next') or summary.get('owner')) \
            and summary.get('board_states') is not None and summary.get('board_states') != current:
        summary_next_set_aside = bool(summary.get('next'))
        summary.update(now='', next=[], owner=[])
        stale = summary.get('as_of') or '?'
    progress = export_summary.get('progress') if export_summary else None
    if progress and any(progress.get(key) for key in ('achievements', 'open_work', 'dependency', 'next', 'evidence')) \
            and export_summary.get('board_states') is not None and export_summary.get('board_states') != current:
        progress.update(achievements=[], open_work=[], dependency='', next=[], evidence='')
        stale = stale or export_summary.get('as_of') or '?'
        report = export_summary.get('as_of') or '?'
    elif summary_next_set_aside and not (progress and progress.get('next')):
        report = summary.get('as_of') or '?'
    return stale, report


def _task_order(ident):
    found = re.fullmatch(r'T-(\d+)', ident)
    return (0, int(found.group(1)), ident) if found else (1, 0, ident)


def state_divergence_notes(summary, export_summary, tasks):
    """One line per summary whose declared task states differ from the board's current states."""
    if not tasks:
        return []
    current = {task['id']: task['status'] for task in tasks}
    order = lambda ident: (ident.rpartition(':')[0], _task_order(ident.rpartition(':')[2]))
    lines = []
    for name, data in (('the curated summary', summary), ('the executive summary', export_summary)):
        declared = data.get('board_states') if data else None
        if declared is None or declared == current:
            continue
        segments = []
        for ident in sorted(set(declared) | set(current), key=order):
            if ident in declared and ident in current:
                if declared[ident] != current[ident]:
                    segments.append('%s: %s → %s' % (ident, declared[ident], current[ident]))
            elif ident in declared:
                segments.append('%s: %s → not on the board' % (ident, declared[ident]))
            else:
                segments.append('%s: not in the summary → %s' % (ident, current[ident]))
        if segments:
            lines.append('note: %s (as of %s) describes an earlier board: %s' % (name, data.get('as_of') or '?', '; '.join(segments)))
    return lines


def _export_pairs(value):
    found = []
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            title, text = _summary_text(item.get('title')), _summary_text(item.get('text'))
            if title and text:
                found.append(dict(title=title, text=text))
    return found


def _export_strings(value):
    return [item.strip() for item in value if isinstance(item, str) and item.strip()] if isinstance(value, list) else []


def load_export_summary(ws):
    """Load optional reader-facing export prose; canonical board facts stay outside this file."""
    candidates = (ws / 'view' / 'export-summary.json', ws / 'export-summary.json')
    for path in candidates:
        if not path.is_file():
            continue
        data, problem = read_json(path)
        if problem or not isinstance(data, dict):
            return None
        schema = data.get('schema')
        if schema is not None and (not isinstance(schema, str) or not schema.startswith('executive-presentation')):
            return None
        plan = data.get('plan') if isinstance(data.get('plan'), dict) else {}
        scope = plan.get('scope') if isinstance(plan.get('scope'), dict) else {}
        progress = data.get('progress') if isinstance(data.get('progress'), dict) else {}
        authority = data.get('authority') if isinstance(data.get('authority'), dict) else {}
        return dict(
            title=_summary_text(data.get('title')), kicker=_summary_text(data.get('kicker')),
            context=_summary_text(data.get('context')), purpose=_summary_text(data.get('purpose')),
            combined=_summary_text(data.get('combined')),
            plan=dict(themes=_export_pairs(plan.get('themes')), included=_export_strings(scope.get('included')),
                      deferred=_export_strings(scope.get('deferred')), roadmap=_export_pairs(plan.get('roadmap')),
                      key_choices=_export_pairs(plan.get('key_choices'))),
            progress=dict(meaning=_summary_text(progress.get('meaning')), achievements=_export_pairs(progress.get('achievements')),
                          open_work=_export_pairs(progress.get('open_work')), dependency=_summary_text(progress.get('current_dependency')),
                          next=_export_strings(progress.get('next')),
                          evidence='' if progress.get('evidence') == progress.get('meaning') else _summary_text(progress.get('evidence'))),
            as_of=_summary_text(authority.get('as_of')), board_states=_board_states(authority.get('canonical_states')))
    return None


EXPORT_PROSE_ID_PATTERNS = (re.compile(r'\b[TPDOQCRG]-\d+\b'), re.compile(r'\bREQ-[A-Z0-9]+(?:-[A-Z0-9]+)*\b'),
                   re.compile(r'\bR-[A-Z]+-\d+\b'))
EXPORT_PROSE_EXTENSIONS = frozenset(('md swift json py kt kts ts tsx js jsx java rb go rs sh yml yaml toml txt html css xml '
                            'plist storyboard xib gradle sql csv lock').split())
EXPORT_PROSE_TRAILING = '.,;:!?)]'


def _export_prose(value, path=''):
    """Every string of the executive summary as (field path, text), in document order; keys are never scanned."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            if not path and key in ('schema', 'authority'):
                continue
            yield from _export_prose(item, '%s.%s' % (path, key) if path else key)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _export_prose(item, '%s[%d]' % (path, index))


def _sibling_names(ws):
    """Hyphenated directory names beside the workspace, the workspace itself included."""
    try:
        return [child.name for child in Path(ws).resolve().parent.iterdir() if child.is_dir() and '-' in child.name]
    except OSError:
        return []


def _prose_kinds(text, names):
    """The kinds of reader-facing prose the rule flags, each with its first match, in kind order."""
    kinds = []
    ids = [found for pattern in EXPORT_PROSE_ID_PATTERNS for found in pattern.finditer(text)]
    if ids:
        kinds.append(('Tackle id', min(ids, key=lambda found: found.start()).group(0)))
    for token in text.split():
        stripped = token.rstrip(EXPORT_PROSE_TRAILING)
        if not stripped or stripped.lstrip('([\'"').startswith(('http://', 'https://')):
            continue
        if ('/' in stripped and re.search(r'\.[A-Za-z]{1,10}$', stripped)) or (
                '.' in stripped and stripped.rsplit('.', 1)[1].lower() in EXPORT_PROSE_EXTENSIONS):
            kinds.append(('file path', stripped))
            break
    if '`' in text:
        kinds.append(('backtick', '`'))
    places = [(text.index('docs/plans/'), 0, 'docs/plans/')] if 'docs/plans/' in text else []
    for name in names:
        found = re.search(r'(?<![\w-])%s(?![\w-])' % re.escape(name), text)
        if found:
            places.append((found.start(), -len(name), found.group(0)))
    if places:
        kinds.append(('workspace name', min(places)[2]))
    return kinds


def export_prose_notes(ws):
    """One stderr line per field and kind of export prose that names an id, a path, a backtick or a workspace, then the
    notes on the summaries' unknown keys and state counts."""
    path = next((candidate for candidate in (ws / 'view' / 'export-summary.json', ws / 'export-summary.json')
                 if candidate.is_file()), None)
    data = read_json(path)[0] if path else None
    names = _sibling_names(ws)
    found = ['note: the executive summary field %s contains a %s: %s' % (field, kind, match)
             for field, text in _export_prose(data) for kind, match in _prose_kinds(text, names)] if isinstance(data, dict) else []
    return found + summary_key_notes(ws) + prose_count_notes(ws)


SUMMARY_KEYS = {'': frozenset('schema title kicker objective outcomes tasks milestones now next you decisions findings limits map as_of board_states'.split())}
EXPORT_SUMMARY_KEYS = {'': frozenset('schema title kicker context purpose combined plan progress authority'.split()),
                       'plan': frozenset('themes scope roadmap key_choices'.split()), 'plan.scope': frozenset(('included', 'deferred')),
                       'progress': frozenset('meaning achievements open_work current_dependency next evidence'.split()),
                       'authority': frozenset(('as_of', 'canonical_states'))}


def summary_key_notes(ws):
    """One stderr line per key of a curated summary that the loader never reads, so ignored prose is never silent."""
    lines = []
    for name, files, known in (('the curated summary', ('view/summary.json', 'summary.json'), SUMMARY_KEYS),
                               ('the executive summary', ('view/export-summary.json', 'export-summary.json'), EXPORT_SUMMARY_KEYS)):
        path = next((ws / file for file in files if (ws / file).is_file()), None)
        data = read_json(path)[0] if path else None
        for where, keys in known.items():
            node = data
            for part in where.split('.') if where else ():
                node = node.get(part) if isinstance(node, dict) else None
            if isinstance(node, dict):
                lines += ['note: %s ignores the unknown key %s' % (name, '%s.%s' % (where, key) if where else key)
                          for key in node if key not in keys]
    return lines


EN_COUNTS = dict({word: number for number, word in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen '
    'eighteen nineteen twenty'.split())})
ES_COUNTS = dict({word: number for number, word in enumerate(
    'cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete '
    'dieciocho diecinueve veinte'.split())}, una=1)
CLAIM_FORMS = ((EN_COUNTS, r'(?<!of )(?<!of the )', r'of', r'tasks?', r'is|are', r'now'),
               (ES_COUNTS, r'(?<!de )(?<!de las )(?<!de los )', r'de', r'tareas?', r'está|están', r'ya'))


def prose_count_notes(ws):
    """One stderr line per status-prose claim '<count> … tasks … <state>' in either summary whose count differs from
    the board's; the claim is read in English or Spanish, with the board's states or their page labels."""
    _, states, tasks = read_board(ws, [], lenient=True)
    summary, export_summary = load_summary(ws), load_export_summary(ws)
    if not tasks:
        return []
    counts = {}
    for task in tasks:
        counts[task['status']] = counts.get(task['status'], 0) + 1
    names = {}
    for state in states:
        names[state.lower()] = state
        for ui in UI.values():
            names[ui['states'].get(state, state).lower()] = state
    states_pattern = '|'.join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    patterns = [(words, re.compile(r'(?<![\w-])%s(\d+|%s)\s+(?:(?!%s\b)[\w-]+\s+){0,3}?(?:%s)\s+(?:%s)\s+(?:(?:%s)\s+)?(%s)(?=\s*(?:[.,;:!?)]|$))' % (
        behind, '|'.join(sorted(words, key=len, reverse=True)), stop, noun, verb, adverb, states_pattern), re.I))
        for words, behind, stop, noun, verb, adverb in CLAIM_FORMS]
    fields = []
    if summary:
        fields.append(('the curated summary', 'now', summary.get('now', '')))
        fields += [('the curated summary', '%s[%d]' % (key, index), text)
                   for key, field in (('next', 'next'), ('you', 'owner')) for index, text in enumerate(summary.get(field, []))]
    progress = export_summary.get('progress', {}) if export_summary else {}
    if progress:
        fields += [('the executive summary', 'progress.meaning', progress.get('meaning', '')),
                   ('the executive summary', 'progress.current_dependency', progress.get('dependency', '')),
                   ('the executive summary', 'progress.evidence', progress.get('evidence', ''))]
        fields += [('the executive summary', 'progress.%s[%d]' % (key, index), '%s %s' % (pair['title'], pair['text']))
                   for key in ('achievements', 'open_work') for index, pair in enumerate(progress.get(key, []))]
        fields += [('the executive summary', 'progress.next[%d]' % index, text) for index, text in enumerate(progress.get('next', []))]
    lines = []
    for name, field, text in fields:
        for words, found in sorted(((words, found) for words, pattern in patterns for found in pattern.finditer(text or '')),
                                   key=lambda pair: pair[1].start()):
            word, state = found.group(1).lower(), names[found.group(2).lower()]
            said = int(word) if word.isdigit() else words[word]
            if said != counts.get(state, 0):
                lines.append('note: %s field %s says "%s", but the board has %d %s' % (name, field, found.group(0), counts.get(state, 0), state))
    return lines


def first_descriptions(later, changes):
    """Give each component that several delta entries touch the title and the text of the first entry that sets each
    field, so a later task never replaces its description, and return one build note per component whose entries
    give it different titles."""
    entries = {}
    for change in changes:
        entries.setdefault(change['id'], []).append(change)
    comps = {comp['id']: comp for comp in later['components']}
    notes = []
    for cid, found in entries.items():
        if len(found) < 2:
            continue
        for field in ('title', 'text'):
            first = next((entry[field] for entry in found if field in entry), None)
            if first is not None:
                comps[cid][field] = first
        titles = [(entry['title'], entry['task']) for entry in found if 'title' in entry]
        if len({title for title, _ in titles}) > 1:
            notes.append('note: the map delta gives component %s different titles, and the page shows the first: %s' % (
                cid, ', '.join('"%s" (%s)' % pair for pair in titles)))
    return notes


def fill(template, values):
    missing = sorted(set(re.findall(r'\{\{(\w+)\}\}', template)) - set(values))
    if missing:
        raise KeyError(', '.join(missing))
    return re.sub(r'\{\{(\w+)\}\}', lambda m: values[m.group(1)], template)


def marked_text(lines, start, end):
    """The text of each start-to-end range of marker lines, in order. A missing, reversed or duplicated marker raises."""
    found, opened = [], None
    for number, line in enumerate(lines):
        if line.strip() == start:
            if opened is not None:
                raise ValueError('%s appears twice before its end' % start)
            opened = number
        elif line.strip() == end:
            if opened is None:
                raise ValueError('%s appears before its start' % end)
            found.append('\n'.join(lines[opened + 1:number]))
            opened = None
    if opened is not None:
        raise ValueError('%s has no end' % end)
    return found


def base_parts(block):
    """The head metas, the base CSS, the theme script and the top-bar pieces of the template's marked base."""
    lines = block.split('\n')
    css = marked_text(lines, '/* tackle-base:start */', '/* tackle-base:end */')
    theme = marked_text(lines, '/* tackle-base-theme:start */', '/* tackle-base-theme:end */')
    if not css or len(theme) != 1:
        raise ValueError('expected one or more base ranges and exactly one theme range')
    pieces = {}
    for name, pattern in (('charset', r'<meta charset="[^"]*">'), ('viewport', r'<meta name="viewport"[^>]*>'),
                          ('color', r'<meta name="color-scheme"[^>]*>'),
                          ('brand', r'<a class="brand" href="#main">.*?</a>'),
                          ('button', r'<button type="button" class="theme-toggle" id="theme".*?</button>'),
                          ('skip', r'<a class="skip" href="#main">\{\{ui_skip\}\}</a>')):
        found = re.search(pattern, block, re.S)
        if not found:
            raise ValueError('the template has no %s markup' % name)
        pieces[name] = found.group(0)
    pieces['css'] = '\n'.join(css)
    pieces['theme'] = theme[0]
    return pieces


def fill_some(text, values):
    """Fill the named double-brace slots only; any other slot stays as written."""
    return re.sub(r'\{\{(\w+)\}\}', lambda found: values.get(found.group(1), found.group(0)), text)


def page_record(template_path, fragment_path):
    """The input digest of an auxiliary page: the template, the plan-view script and the fragment, in the shape check_view reads."""
    inputs = dict(template=file_digest(template_path), fragment=file_digest(fragment_path),
                  **{'plan-view script': file_digest(Path(__file__).resolve())})
    inputs = dict(sorted(inputs.items()))
    overall = hashlib.sha256()
    for name, value in list(inputs.items()) + [('--map', 'none'), ('--map-scope', 'none')]:
        overall.update(name.encode('utf-8') + b'\0' + value.encode('utf-8') + b'\0')
    return dict(schema='tackle-input-digest/1', digest=overall.hexdigest(), inputs=inputs, map='none', map_scope='none')


def page_mode(args, block):
    """Write one auxiliary page that carries the plan view's marked base around a fragment, or check it read-only."""
    def refuse(text):
        print('usage: ' + text, file=sys.stderr)
        return 2
    ws, output = Path(args.workspace), Path(args.output)
    view = ws / 'plan-view.html'
    if args.map_base:
        return refuse('page mode takes no map')
    if not view.is_file():
        return refuse('page mode needs a built plan-view.html in the workspace')
    if output.resolve() == view.resolve():
        return refuse('the output must not be the plan view')
    try:
        fragment = Path(args.page).read_bytes().decode('utf-8')
    except (OSError, UnicodeDecodeError) as problem:
        return refuse('cannot read the fragment: %s' % problem)
    try:
        parts = base_parts(block)
    except ValueError as problem:
        return refuse('the template base: %s' % problem)
    record = page_record(args.template, args.page)
    if args.check:
        return check_view(record, output, stamped=False)
    plan = read(ws, 'plan.md')
    try:
        lang, unsupported = choose_language(ws, plan, bool(re.search(r'^Gate:\s*Lite\b', plan, re.M)))
    except ValueError as problem:
        print('language declaration: %s' % problem, file=sys.stderr)
        return 2
    ui = UI[lang]
    summary = load_summary(ws)
    heading = re.search(r'^# (.+)$', plan, re.M)
    title_line = heading.group(1).strip() if heading else ''
    plan_title = title_line.split('\u2014', 1)[-1].strip() if '\u2014' in title_line else title_line
    presentation = (summary.get('title') if summary else '') or plan_title
    found = re.search(r'<h1\b[^>]*>(.*?)</h1>', fragment, re.S | re.I)
    heading_text = html.unescape(re.sub(r'<[^>]*>', '', found.group(1))).strip() if found else ''
    brand = presentation if len(presentation) <= 40 else presentation[:39] + '\u2026'
    link = quote_path(os.path.relpath(view.resolve(), output.resolve().parent).replace(os.sep, '/'))
    digest_meta = '<meta name="tackle-input-digest" content="%s">' % esc(json.dumps(record, ensure_ascii=True, separators=(',', ':')))
    head = '\n'.join((parts['charset'], parts['viewport'], parts['color'], digest_meta))
    brand_html = fill_some(parts['brand'].replace('href="#main"', 'href="%s"' % esc(link), 1), {'brand': esc(brand)})
    button_html = fill_some(parts['button'], {'ui_theme': esc(ui['theme'])})
    skip_html = fill_some(parts['skip'], {'ui_skip': esc(ui['skip'])})
    script = "<script>\n(function () {\n  'use strict';\n" + parts['theme'] + "\n})();\n</script>"
    page = ('<!doctype html>\n<html lang="%s">\n<head>\n%s\n<title>%s</title>\n<style>\n%s\n</style>\n</head>\n<body>\n'
            '%s\n<header class="topbar" id="top"><div class="topbar-inner">%s<div class="top-actions">%s</div></div></header>\n'
            '<main id="main"><div class="sec">') % (
        lang, head, esc(heading_text or presentation), parts['css'], skip_html, brand_html, button_html)
    page += language_note(ui, unsupported) + fragment + '</div></main>\n' + script + '\n</body>\n</html>\n'
    try:
        partial = output.with_name('.' + output.name + '.partial')
        partial.write_bytes(page.encode('utf-8'))
        os.replace(partial, output)
    except OSError as problem:
        return refuse('cannot write the output: %s' % problem)
    return 0


def build_stamp():
    """The build time as the page shows it: the local time with its zone name."""
    now = datetime.datetime.now().astimezone()
    return now.strftime('%Y-%m-%d %H:%M ') + (now.tzname() or now.strftime('%z'))


def task_order(task):
    """Unique ids by number, then each member's qualified ids in declaration order."""
    return 1 + task['member'] if ':' in task['id'] else 0, int(task['id'].rsplit('-', 1)[1])


def find_cycle(ids, deps):
    """One dependency cycle as a chain of ids that starts and ends at the same id, or [] when there is none."""
    state, stack = {}, []

    def visit(node):
        state[node] = 'open'
        stack.append(node)
        for dep in deps.get(node, []):
            if state.get(dep) == 'open':
                return stack[stack.index(dep):] + [dep]
            if dep not in state:
                found = visit(dep)
                if found:
                    return found
        stack.pop()
        state[node] = 'done'
        return []

    for ident in ids:
        if ident not in state:
            found = visit(ident)
            if found:
                return found
    return []


def cycle_problem(ids, deps):
    """The refusal for a dependency cycle: the single-workspace line when one workspace holds it, else the chain across workspaces."""
    chain = find_cycle(ids, deps)
    owners = {ident.rsplit(':', 1)[0] if ':' in ident else '' for ident in chain}
    if len(owners) > 1:
        return 'cycle across workspaces: ' + ' -> '.join(chain)
    return 'the dependencies form a cycle'


def initiative_members(ws):
    """The root, keyed by its folder name, then its declared siblings keyed by the slug the root declares: one hop, in declaration order."""
    root = Path(os.path.abspath(ws))
    members = [(root.name, root)]
    for slug, (folder, _) in declared_siblings(ws).items():
        if all(folder != seen for _, seen in members):
            members.append((slug, folder))
    return members


def member_digests(members):
    """The digests of each member's records, reports, briefs and outside boards, keyed <key>:<name>."""
    keys = {folder: key for key, folder in members}
    found = {}
    for key, folder in members:
        found['%s:folder' % key] = 'present' if folder.is_dir() else 'absent'
        for name in ('task-board.md', 'plan.md', 'decisions.md', 'map-delta.json', 'AGENTS.md', 'resource-usage.md', 'questions.md', 'initiative.json', 'view/summary.json', 'summary.json'):
            found['%s:%s' % (key, name)] = board_digest(folder) if name == 'task-board.md' else file_digest(folder / name)
        found.update(telemetry_digests(folder, key + ':'))
        if folder != members[0][1]:
            found['%s:plan-view.html' % key] = 'present' if sibling_view(folder) else 'absent'
        declared = declared_siblings(folder)
        for slug, (target, _) in declared.items():
            if target not in keys:
                found['%s:task-board.md' % slug] = board_digest(target)
        siblings = {slug: target for slug, (target, _) in declared.items()}
        rows = read_board(folder, [], lenient=True)[2]
        found.update(report_digests(folder, rows, key + ':'))
        for row in rows:
            if not row['brief']:
                continue
            path, name, outside = resolve_brief(folder, row['brief'], siblings)
            found[name if ':' in name else '%s:%s' % (key, name)] = 'outside the workspace' if outside else file_digest(path)
    return found


def initiative_digests(members, template_path, map_base, map_scope):
    """The digest record of an initiative page: the root's workspace inputs, then every member's inputs."""
    root_key, root = members[0]
    inputs = {'%s:%s' % (root_key, name): file_digest(root / name) for name in WORKSPACE_INPUTS}
    inputs.update(member_digests(members))
    parent = parent_folder(root)
    if parent:
        inputs['%s:initiative.json' % parent.name] = file_digest(parent / 'initiative.json')
    return finish_record(inputs, root, template_path, map_base, map_scope)


def initiative_gather(members, problems, strict, undrawn=None):
    """Each member's board rows with the edges that cross members. An id is <key>:T-NN only when members repeat T-NN.
    A strict gather refuses a member without a board; otherwise that member only gets a note.
    `undrawn` receives each contract with an end in such a member, as two (key, ref, task or None, board note) ends; a
    wait that only such a contract declares is listed in the task's `held`.
    Returns the root's board text, the root's states, the tasks, the outside external nodes and each member's
    (key, relation, done, total, note) for the page."""
    keys = {folder: key for key, folder in members}
    boards, refused, absent, outside, externals = {}, set(), {}, {}, []
    for index, (key, folder) in enumerate(members):
        declared = declared_siblings(folder)
        for slug, (target, _) in declared.items():
            if target not in keys:
                outside.setdefault(slug, target)
        if strict and sibling_board(folder) is None:
            problems.append('sibling %s has no tackle-workspace/5 task-board.md at docs/plans/%s' % (key, folder.name))
            refused.add(key)
            continue
        if not strict and index and (sibling_board(folder) is None
                                     or re.search(r'^Gate:\s*Lite\b', read(folder, 'plan.md'), re.M)):
            absent[key] = 'sibling_no_board' if folder.is_dir() else 'sibling_missing'
            print('note: %s has no board to show' % key if folder.is_dir() else 'note: the folder of %s was not found' % key,
                  file=sys.stderr)
            continue
        found = []
        text, states, rows = read_board(folder, found)
        if not text and index:
            raise OSError('the task board of %s changed after it was checked' % key)
        problems.extend('%s: %s' % (key, line) for line in found)
        boards[key] = dict(text=text, states=states, rows=rows, siblings={slug: target for slug, (target, _) in declared.items()})
    for slug in outside:
        print('outside the initiative: %s' % slug, file=sys.stderr)
    counts = {}
    for info in boards.values():
        for row in info['rows']:
            counts[row['id']] = counts.get(row['id'], 0) + 1
    name = lambda key, ref: ref if counts.get(ref) == 1 else '%s:%s' % (key, ref)
    tasks, seen = [], set()

    def wait_outside(task, slug, ref, title, status, view=None):
        """Record once that a task waits for one outside the page, drawn once as an external node."""
        if (slug, ref) not in task['sib_deps']:
            task['sib_deps'].append((slug, ref))
        if not any(e['id'] == external_id(slug, ref) for e in externals):
            externals.append(dict(id=external_id(slug, ref), slug=slug, task_id=ref, title=title, status=status, deps=[],
                                  external=True, href='%s#task-%s' % (view, ref) if view else None))

    for index, (key, folder) in enumerate(members):
        if key not in boards:
            continue
        info = boards[key]
        for row in info['rows']:
            ident = '%s:%s' % (key, row['id'])
            task = dict(row, id=name(key, row['id']), ref=row['id'], alias=ident, member=index,
                        deps=[name(key, dep) for dep in row['deps']], sib_deps=[], traces='')
            if len(members) > 1:
                task['plan'] = plan_name(folder) or key
            if ident in seen:
                problems.append('%s: duplicate task id %s' % (key, row['id']))
            seen.add(ident)
            if row['status'] not in info['states']:
                problems.append('%s: task %s has status %s, outside the board states' % (key, row['id'], row['status']))
            if not row['brief']:
                problems.append('%s: task %s names no brief' % (key, row['id']))
            else:
                path, _, brief_outside = resolve_brief(folder, row['brief'], info['siblings'])
                if brief_outside:
                    problems.append('%s: brief %s for task %s is outside the workspace' % (key, row['brief'], row['id']))
                elif not path.is_file():
                    problems.append('%s: missing brief %s for task %s' % (key, row['brief'], row['id']))
                else:
                    found = re.search(r'^- \*\*Traces to\*\*: (.+)$', path.read_text(encoding='utf-8'), re.M)
                    task['traces'] = found.group(1) if found else ''
            for slug, ref in row['sib_deps']:
                if slug not in info['siblings']:
                    problems.append('task %s depends on %s [%s], but no sibling named %s is declared' % (ident, ref, slug, slug))
                    continue
                target = info['siblings'][slug]
                owner = keys.get(target)
                if owner in boards:
                    if ref not in [r['id'] for r in boards[owner]['rows']]:
                        problems.append("task %s depends on %s [%s], which is not on the sibling's board" % (ident, ref, slug))
                    else:
                        task['deps'].append(name(owner, ref))
                    continue
                if owner in refused:
                    continue
                if owner in absent:
                    wait_outside(task, slug, ref, ref, 'Unverifiable')
                    continue
                rows = sibling_board(target)
                if rows is None:
                    problems.append('sibling %s has no tackle-workspace/5 task-board.md at docs/plans/%s' % (slug, target.name))
                    continue
                match = next((r for r in rows if r['id'] == ref), None)
                if match is None:
                    problems.append("task %s depends on %s [%s], which is not on the sibling's board" % (ident, ref, slug))
                    continue
                wait_outside(task, slug, ref, match['title'], match['status'], sibling_view(target))
            for dep in row['deps']:
                if dep not in [r['id'] for r in info['rows']]:
                    problems.append('%s: task %s depends on unknown task %s' % (key, row['id'], dep))
            tasks.append(task)
    ends = {'%s:%s' % (members[t['member']][1].name, t['ref']): t for t in tasks}
    ends.update({t['alias']: t for t in tasks})
    skipped = refused | set(absent)
    skipped = {name: key for key, folder in members if key in skipped for name in (key, folder.name)}
    for contract in read_initiative(members[0][1])['contracts']:
        source, target = ends.get(contract['from']), ends.get(contract['to'])
        if source and target:
            if source['id'] not in target['deps']:
                target['deps'].append(source['id'])
            continue
        sides = []
        for task, end in ((source, contract['from']), (target, contract['to'])):
            owner, _, ref = end.rpartition(':')
            key = keys[members[task['member']][1]] if task else skipped.get(owner)
            sides.append((key, ref, task, None if task else absent.get(key)))
        if any(side[0] is None for side in sides):
            problems.append('contract %s -> %s names an unknown task' % (contract['from'], contract['to']))
        elif any(side[3] for side in sides):
            if undrawn is not None:
                undrawn.append(tuple(sides))
            key, ref, _, note = sides[0]
            if target and note:
                # The row may name the same folder by another sibling name.
                declared = boards[sides[1][0]]['siblings']
                if not any(waited == ref and (slug == key or keys.get(declared.get(slug)) == key) for slug, waited in target['sib_deps']):
                    target.setdefault('held', []).append((key, ref))
                    wait_outside(target, key, ref, ref, 'Unverifiable')
    problems[:] = list(dict.fromkeys(problems))
    root_key = members[0][0]
    root = boards.get(root_key, dict(text='', states=DEFAULT_STATES))
    relations = {folder: relation for _, (folder, relation) in declared_siblings(members[0][1]).items()}
    progress = []
    for key, folder in members:
        relation = relations.get(folder, '')
        if key in boards:
            rows = boards[key]['rows']
            progress.append((key, relation, sum(1 for r in rows if r['status'] == 'Complete'), len(rows), ''))
        elif key in absent:
            progress.append((key, relation, 0, 0, absent[key]))
    return root['text'], root['states'], tasks, externals, progress


KINDS = {'Complete': 'done', 'In progress': 'now', 'Checking': 'now', 'Waiting on owner': 'you', 'Blocked': 'blocked', 'Interrupted': 'blocked',
         'Unverifiable': 'blocked', 'Skipped': 'skip'}


def kind_of(status):
    return KINDS.get(status, 'later')


def progress_of(rows):
    """How many tasks are done, of how many, and whether nothing is left: a skipped task is not left, but it is not done."""
    done = sum(row['status'] == 'Complete' for row in rows)
    return dict(done=done, total=len(rows), finished=done > 0 and all(row['status'] in ('Complete', 'Skipped') for row in rows))


def plan_entry(folders, ui, relation='', **facts):
    """One line of the index: the first folder's plan, with the progress of every folder given."""
    boards = [sibling_board(folder) for folder in folders]
    rows = [row for board in boards for row in board or []]
    href = sibling_view(folders[0])
    if not folders[0].is_dir():
        note = ui['sibling_missing']
    elif boards[0] is None and not facts.get('current'):
        note = ui['sibling_no_board']
    elif None in boards[1:]:
        note = ui['delivery_partial']
    else:
        note = '' if href or facts.get('current') else ui['no_view']
    return dict(dict(title=plan_name(folders[0]) or folders[0].name, href=href, relation=relation, note=note, folder=folders[0],
                     **progress_of(rows), current=False), **facts)


def plan_frame(ws, explicit, ui, output=None):
    """(plan, parts, related) of the index. A child shows its parent as the plan and itself as the current part, so
    every page of a delivery has the same index."""
    base = Path(os.path.abspath(ws))
    declared, parent = declared_siblings(ws), parent_folder(ws)
    root = base if explicit or not parent else parent
    children = [folder for folder, _ in declared.values()] if explicit else json_children(root)
    own = [root] + children
    plan = plan_entry(own, ui, current=root == base)
    parts = [plan_entry([folder], ui, current=folder == base) for folder in children]
    real = {os.path.realpath(str(folder)) for folder in own}
    related = [plan_entry([folder], ui, relation) for folder, relation in declared.values() if os.path.realpath(str(folder)) not in real]
    if explicit and output is not None and sibling_view(base) and os.path.realpath(str(base / 'plan-view.html')) != os.path.realpath(str(output)):
        related.append(plan_entry([base], ui))
    return plan, parts, related


def process_nodes(tasks, externals, ui):
    """The boxes and the arrows of the process: the page's own tasks, one box per part and the tasks of other plans."""
    nodes = []
    for item in externals:
        state = ui['states'].get(item['status'], item['status'])
        node = dict(id=item['id'], title=item['title'], kind='outside', href=item['href'], met=item['status'] == 'Complete', note='%s · %s' % (item['slug'], state))
        if 'total' in item:
            node.update(kind=kind_of(item['status']), note=state, share=plan_page.share(item['done'], item['total']))
        nodes.append(node)
    nodes += [dict(id=t['id'], title=t['title'], kind=kind_of(t['status']), note=ui['states'].get(t['status'], t['status']), go='task-' + t['id']) for t in tasks]
    drawn, deps = graph_nodes(tasks, externals)
    known = {node['id'] for node in nodes}
    return nodes, [(need, item['id']) for item in drawn for need in deps[item['id']] if need in known]


def drawable(tasks, externals):
    """The tasks and outside boxes of a diagram with one box per task: a held wait has no arrow and no box of its own."""
    shown = [dict(task, sib_deps=[dep for dep in task.get('sib_deps', []) if dep not in task.get('held', ())]) for task in tasks]
    used = {external_id(*dep) for task in shown for dep in task['sib_deps']}
    return shown, [node for node in externals if node['id'] in used]


def agreement_notes(undrawn, titles, ui):
    """One sentence for each agreement with a part that has no board: both ends and why the board is missing."""
    def named(key, ref, task, _):
        if not task:
            return '%s (%s)' % (ref, titles[key])
        title = task['title'].replace('`', '')
        return '“%s”' % title if title == titles[key] else '“%s” (%s)' % (title, titles[key])

    found = []
    for sides in undrawn:
        source, target = [named(*side) for side in sides]
        reason = '; '.join(dict.fromkeys('%s: %s' % (titles[key], ui[note]) for key, _, _, note in sides if note))
        found.append(ui['undrawn'].format(source=source, target=target, reason=reason))
    return list(dict.fromkeys(found))


def whole_plan(parent, here, ui, notes):
    """(tasks, grouped, members, titles, lines) of the plan that holds a part; None when its records cannot be read or drawn.
    `notes` receives the agreements where the part at `here` is one end, also when the plan cannot be drawn."""
    members = initiative_members(parent)
    undrawn = []
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            _, _, tasks, externals, _ = initiative_gather(members, [], False, undrawn)
        except (OSError, ValueError):
            return None
    root = repo_root(parent)
    tasks.sort(key=task_order)
    for task in tasks:
        task['title'] = task['title'].replace('`', '')
    titles = {key: publish(plan_name(folder), root) or key for key, folder in members}
    own = next((key for key, folder in members if folder == here), None)
    notes.extend(publish(agreement_notes([sides for sides in undrawn if own in (sides[0][0], sides[1][0])], titles, ui), root))
    if any(dep not in {t['id'] for t in tasks} for task in tasks for dep in task['deps']) or find_cycle([t['id'] for t in tasks], {t['id']: t['deps'] for t in tasks}):
        return None
    summary = load_summary(parent)
    if summary:
        summary['tasks'] = qualify(summary['tasks'], task_aliases(tasks, members[0][0]))
    lines = task_lines(parent, members, tasks, publish(summary, root))
    return publish(tasks, root), publish(group_members(tasks, externals, members, titles, {key: sibling_view(folder) for key, folder in members}), root), members, titles, lines


def search_tasks(tasks, members, own, lines, titles, here, ui):
    """(folder, search entry) of each task of the plan. `own` holds the ids detailed on this page and `here` is this
    plan's folder. A task whose part has no view opens its card on the page of the plan."""
    found = []
    home = members[0][1] if members else here
    for task in tasks:
        folder = members[task['member']][1] if members else here
        if task['id'] in own:
            href = '#task-' + task['id']
        elif folder == here:
            href = '#task-' + task['ref']
        elif sibling_view(folder):
            href = '%s#task-%s' % (sibling_view(folder), task['ref'])
        elif home == here:
            href = '#task-' + task['id']
        elif sibling_view(home):
            href = '%s#task-%s' % (sibling_view(home), task['alias'])
        else:
            continue
        state = ui['states'].get(task['status'], task['status'])
        where = ui['task_in'].format(state=state, plan=titles[members[task['member']][0]]) if members else state
        found.append((folder, [task['title'], href, where, lines.get(task['id'], '')]))
    return found


def search_decisions(folders, here, ui):
    """One search entry for each decision of the plan and of its parts, where a page holds its record."""
    found = []
    for folder in folders:
        view = '' if folder == here else sibling_view(folder)
        if view is None:
            continue
        where = ui['task_in'].format(state=ui['decision_kind'], plan=plan_name(folder) or folder.name) if len(folders) > 1 else ui['decision_kind']
        found += [[item['title'] or item['id'], '%s#decision-record-%s' % (view, item['id']), where, ''] for item in parse_decisions(read(folder, 'decisions.md'))]
    return found


def search_map(folders, here, drawn, arch, scope, root, ui):
    """The components of the whole map, wherever a page draws them: this page first, then the page of the plan, then the
    parts that change the map themselves. Each component has one entry with the words of every page that describes it."""
    if not arch:
        return []
    found = {}

    def add(components, view):
        for ident, part in components.items():
            words = found.setdefault(ident, (part['title'], '%s#component-%s' % (view, ident), {}))[2]
            words.update(dict.fromkeys(filter(None, (part['before'], part['after']))))

    add(drawn or {}, '')
    boards = {folder: {row['id']: row['status'] for row in sibling_board(folder) or []} for folder in folders}
    known = {'%s:%s' % (folder.name, ident): status for folder, rows in boards.items() for ident, status in rows.items()}
    for folder in folders:
        view, (delta, _) = sibling_view(folder), read_json(folder / 'map-delta.json')
        if not isinstance(delta, dict) or arch[2]['validate'](arch[0], delta):
            delta = dict(changes=[])
        if folder == here or not view or folder != folders[0] and not delta['changes']:
            continue
        words = (load_summary(folder) or dict(map=_summary_map(None)))['map']
        with contextlib.redirect_stderr(io.StringIO()):
            add(map_model(arch[2], arch[0], delta, scope, dict(known, **boards[folder]), words, {}, root, ui)['components'], view)
    return [[title, href, ui['c_kind'], ' '.join(words)] for title, href, words in found.values()]


def search_lines(tasks, members, lines):
    """The words a task is found by: its line on the page of the plan and its line on the page of its part."""
    if not members:
        return lines
    said = {place: (load_summary(folder) or {}).get('tasks', {}) for place, (_, folder) in enumerate(members)}
    reported = task_lines(members[0][1], members, tasks, None)
    own = {task['id']: task['member'] and said[task['member']].get(task['ref']) or reported[task['id']] for task in tasks}
    return {ident: ' '.join(filter(None, dict.fromkeys((lines[ident], own[ident])))) for ident in own}


def map_model(mapm, base, delta, scope, statuses, words, lines, root, ui):
    """The architecture for plan_page: each component before and after the plan, and whether its change is done.

    A change counts as done when its task is Complete on the board, or when the map says so for a task that this board
    does not have. `words` are the summary's translations of the map."""
    later, changes = mapm['after'](base, delta), delta.get('changes', [])
    for line in first_descriptions(later, changes):
        print(line, file=sys.stderr)
    old = {comp['id']: comp for comp in base['components']}
    shown = {comp['id'] for comp in later['components']}
    if scope == 'changed':
        shown &= set(mapm['neighbors'](later, sorted({change['id'] for change in changes})))
    stale = set(mapm['stale'](base, root))
    done = lambda change: statuses.get(change['task'], 'Complete' if change['state'] != 'planned' else '') == 'Complete'
    built = {tuple(relation[:2]) for change in changes if done(change) for relation in change.get('relations', [])}
    parts = {}
    for comp in later['components']:
        ident = comp['id']
        if ident not in shown:
            continue
        mine = [change for change in changes if change['id'] == ident]
        ready = [change for change in mine if done(change)]
        said = words['components'].get(ident, {})
        state = 'same' if not mine else 'wait' if not ready else 'partly' if len(ready) < len(mine) else 'change' if ident in old else 'new'
        after = next((change['text'] for change in ready or mine if change.get('text')), old.get(ident, comp).get('text', ''))
        by = dict.fromkeys(change['task'] for change in mine)
        parts[ident] = dict(area=comp['group'], title=said.get('title') or comp['title'], before=said.get('before') or old.get(ident, {}).get('text', ''),
                            after=said.get('after') or after, state=state, added=ident not in old, tasks=[lines[task] for task in by if task in lines],
                            sources=list(comp.get('sources', [])), stale=ident in stale)
    known = {tuple(relation[:2]) for relation in base.get('relations', [])}
    relations = [(one[0], one[1], words['relations'].get(one[2], one[2]) if len(one) > 2 else '', tuple(one[:2]) not in known, tuple(one[:2]) not in known | built)
                 for one in later.get('relations', []) if one[0] in parts and one[1] in parts]
    want, have = delta.get('base_revision'), base.get('verified_at', {}).get('revision')
    return dict(areas=[(group['id'], words['areas'].get(group['id'], group['title'])) for group in base['groups']], components=parts, relations=relations,
                whole=scope == 'all', mismatch=ui['c_mismatch'].format(have=have, want=want) if want and have and want != have else '')


def map_mermaid(base, later, changes):
    """The Mermaid text of the map before and after the plan."""
    added = {change['id'] for change in changes if change['op'] == 'add'}
    edited = {change['id'] for change in changes} - added
    pictures = [('today', base, set(), set())] + ([('after', later, added, edited)] if changes else [])
    return [('architecture-%s.mmd' % name, mermaid_architecture(base['groups'], {comp['id']: comp for comp in source['components']}, sorted(comp['id'] for comp in source['components']),
                                                               [tuple(relation) if len(relation) > 2 else tuple(relation) + ('',) for relation in source.get('relations', [])], new, edited_))
            for name, source, new, edited_ in pictures]


def open_items(rows, names, ui):
    """waiting_rows for a reader: a text that still names a code or a path points to the technical part, which holds it whole."""
    found = []
    for heading, items in rows:
        stopped = heading == ui['waiting_tasks']
        shown = lambda text: (work_text if stopped else clean_text)(text.replace('`', ''), names) or ui['see_technical']
        found += [((title if stopped else shown(title)) if title else ui['untitled'], [label + shown(text) for label, text in lines]) for _, title, lines in items]
    return found


def requirement_records(rows, reqs, cover, focused, ui):
    """The records of the requirements: the plan's own columns, the check and the tasks that cover each one."""
    known = {row['id']: row for row in rows}
    found = []
    for ident, (behavior, check) in reqs.items():
        row = known.get(ident, {})
        facts = [(ui[name], row.get(key, '')) for name, key in (('behavior', 'behavior'), ('output', 'output'), ('boundary', 'boundary'), ('alternative', 'alternative'))]
        facts = [(ui['behavior'], behavior)] if not row else facts
        facts.append((ui['check_lite'] if focused else ui['check'], check))
        body = ''.join('<dt>%s</dt><dd>%s</dd>' % (esc(name), render_inline(text) if text else '–') for name, text in facts)
        owners = '' if focused else ', '.join(cover.get(ident, [])) or ui['no_task']
        found.append(plan_page.record('requirement-' + ident, ident, re.sub(r'[`*]', '', behavior), owners, '<dl>%s</dl>' % body))
    return ''.join(found)


def decision_records(decisions, ui):
    return ''.join(plan_page.record('decision-record-' + item['id'], item['id'], item.get('title') or ui['unknown'],
                                    ' · '.join((item.get('state') or ui['unknown'], item.get('date') or ui['unknown'])),
                                    render_markdown(item['body']) if item.get('body', '').strip() else '<p>–</p>') for item in decisions)


def task_records(tasks, ui):
    return ''.join(plan_page.record('record-' + task['id'], task['id'], task['title'], task['status'], '<dl><dt>%s</dt><dd><code>%s</code></dd><dt>%s</dt><dd>%s</dd></dl>' % (
        esc(ui['brief']), esc(task['brief']), esc(ui['verification']), render_inline(task['verification']) if task['verification'] else '–')) for task in tasks)


def mermaid_records(texts, ui):
    """The text of each diagram, to copy or to save as a file."""
    return ''.join(
        '<div class="mermaid" role="group" aria-label="%s" data-copied="%s" data-select="%s" data-downloaded="%s"><b>%s</b><button type="button" class="action" data-mermaid-copy="mermaid-%d">%s</button>'
        '<button type="button" class="action" data-mermaid-download="mermaid-%d" data-file="%s">%s</button><p class="mermaid-status" role="status"></p>%s</div>' % (
            esc(name), esc(ui['mermaid_copied']), esc(ui['mermaid_select']), esc(ui['mermaid_downloaded']), esc(name), at, esc(ui['mermaid_copy']), at, esc(name), esc(ui['mermaid_download']),
            mermaid_element('mermaid-%d' % at, text)) for at, (name, text) in enumerate(texts))


def export_controls(ui, export_ui):
    """The PDF menu of the bar."""
    options = ''.join('<option value="%s"%s>%s</option>' % (value, ' selected' if value == 'both' else '', esc(export_ui[value])) for value in ('plan', 'progress', 'both'))
    return ('<details class="export" id="export"><summary>%s</summary><div><label for="plan-export-scope">%s</label><select id="plan-export-scope">%s</select>'
            '<button type="button" class="action" id="plan-export-button">%s</button><p>%s</p><p id="plan-export-status" role="status" aria-live="polite" data-error="%s"></p></div></details>') % (
        esc(ui['export']), esc(export_ui['scope']), options, esc(export_ui['print']), esc(export_ui['save_pdf']), esc(export_ui['print_error']))


def main():
    parser = argparse.ArgumentParser(description='Write the plan view of a workspace.')
    parser.add_argument('--template', required=True)
    parser.add_argument('--map', dest='map_base', help='the project map (tackle-map/1) to draw before and after the plan')
    parser.add_argument('--map-scope', choices=('all', 'changed'),
                        help='draw the whole map, or only the changed components with their neighbors (default all)')
    parser.add_argument('--check', action='store_true',
                        help='compare the input digests recorded in the page with the inputs now, and write nothing')
    parser.add_argument('--page', metavar='FRAGMENT',
                        help='write an auxiliary page: the plan view base around this HTML body fragment')
    parser.add_argument('--initiative', action='store_true',
                        help='write one page over the workspace and its declared siblings (one hop), or check it with --check')
    parser.add_argument('workspace')
    parser.add_argument('output')
    args = parser.parse_args()
    if args.initiative and args.page:
        parser.error('--initiative takes no --page')
    args.map_scope = args.map_scope or 'all'
    ws = Path(args.workspace)
    try:
        template_text = Path(args.template).read_text(encoding='utf-8')
    except OSError as problem:
        print('cannot read the template: %s' % problem, file=sys.stderr)
        return 2
    blocks = re.findall(r'```html\n(.*?)\n```', template_text, re.S)
    if len(blocks) != 1 or not ws.is_dir():
        print('usage: the template needs one html block and the workspace must be a directory', file=sys.stderr)
        return 2
    template = blocks[0]
    if args.page:
        return page_mode(args, template)
    explicit = args.initiative
    try:
        args.initiative = bool(read_initiative(ws)['children']) or args.initiative
    except (OSError, ValueError, RecursionError) as problem:
        print('refused: initiative.json is invalid (%s)' % problem)
        return 1
    plan = read(ws, 'plan.md')
    focused = bool(re.search(r'^Gate:\s*Lite\b', plan, re.M))
    if not args.initiative and not focused:
        missing = [name for name in ('view/summary.json', 'view/export-summary.json') if not (ws / name).is_file()]
        if missing:
            print('view incomplete: missing curated summary ' + ', '.join(missing), file=sys.stderr)
            return 1
    members = initiative_members(ws) if args.initiative else []
    if args.initiative:
        record = initiative_digests(members, args.template, args.map_base, args.map_scope)
    else:
        record = input_digests(ws, args.template, args.map_base, args.map_scope)
    if args.check:
        for line in check_divergence_notes(ws, members):
            print(line, file=sys.stderr)
        return check_view(record, args.output)
    problems = []
    if not plan:
        problems.append('plan.md is missing or empty')
    try:
        lang, unsupported = choose_language(ws, plan, focused)
    except ValueError as problem:
        print('language declaration: %s' % problem, file=sys.stderr)
        return 2
    ui = UI[lang]
    export_ui = EXPORT_UI[lang]
    root = repo_root(ws)
    plan = publish(plan, root)
    reqs, fields = parse_requirements(plan)
    requirement_rows = parse_requirement_rows(plan, reqs)
    summary = publish(load_summary(ws), root)
    export_summary = publish(load_export_summary(ws), root)
    if focused and not reqs:
        problems.append('the Focused plan names no requirement id in its Purpose / requirements line or its criteria table')
    tasks, states, board = [], DEFAULT_STATES, ''
    stale_prose, report_stale = '', ''
    externals, members_progress, undrawn = [], [], []
    if not focused:
        if args.initiative:
            try:
                board, states, tasks, externals, members_progress = initiative_gather(members, problems, explicit, undrawn)
            except (OSError, UnicodeDecodeError) as problem:
                print('cannot read the task board: %s' % problem, file=sys.stderr)
                return 2
        else:
            try:
                board, states, tasks = read_board(ws, problems)
            except OSError as problem:
                print('cannot read the task board: %s' % problem, file=sys.stderr)
                return 2
        root_refused = explicit and sibling_board(ws) is None
        if not board and not root_refused:
            problems.append('task-board.md is missing or empty')
        if board and not tasks:
            problems.append('the board has no task rows')
        if args.initiative:
            qualify_summaries(tasks, members[0][0], summary, export_summary)
        stale_prose, report_stale = set_aside_stale_prose(summary, export_summary, tasks)
        progress = export_summary.get('progress', {}) if export_summary else {}
        for name, data, prose in (
                ('the curated summary', summary, summary and (summary.get('now') or summary.get('next') or summary.get('owner'))),
                ('the executive summary', export_summary,
                 any(progress.get(key) for key in ('achievements', 'open_work', 'dependency', 'next', 'evidence')))):
            if data is not None and prose and data.get('board_states') is None:
                print('note: %s declares no board states, so its status prose cannot be checked for staleness'
                      % name, file=sys.stderr)
        for line in state_divergence_notes(summary, export_summary, tasks):
            print(line, file=sys.stderr)
        if not args.initiative:
            externals = validate_tasks(ws, tasks, states, problems, read_siblings(ws))
    arch, missing_base = None, False
    if args.map_base:
        try:
            mapm = vars(beside('architecture_map'))
        except (OSError, ValueError, SyntaxError, ImportError) as problem:
            print('cannot load the architecture map script: %s' % problem, file=sys.stderr)
            return 2
        base, trouble = (None, None) if not Path(args.map_base).exists() else read_json(args.map_base)
        if not Path(args.map_base).exists():
            missing_base = True
        elif trouble:
            problems.append('cannot read the base map %s' % trouble)
        elif not isinstance(base, dict) or base.get('schema') != 'tackle-map/1':
            problems.append('the base map is not schema tackle-map/1')
            base = None
        delta = dict(changes=[])
        if (ws / 'map-delta.json').is_file() and not missing_base:
            delta, trouble = read_json(ws / 'map-delta.json')
            if trouble:
                problems.append('cannot read the map delta %s' % trouble)
        if base is not None and not any(p.startswith('cannot read the map delta') for p in problems):
            problems += ['map: ' + line for line in mapm['validate'](base, delta)]
        arch = (base, delta, mapm) if base is not None else None
    stage = None
    if tasks and not problems:
        nodes, deps = graph_nodes(tasks, externals)
        stage = stages_of([n['id'] for n in nodes], deps)
        if stage is None:
            full = {n['id']: n.get('alias', n['id']) for n in nodes}
            problems.append(cycle_problem([full[n['id']] for n in nodes],
                                          {full[i]: [full[d] for d in found] for i, found in deps.items()}))
    if export_summary is not None:
        for line in export_prose_notes(ws):
            print(line, file=sys.stderr)
    if problems:
        for line in problems:
            print('refused: %s' % line)
        return 1
    tasks, externals = publish(tasks, root), publish(externals, root)
    tasks.sort(key=task_order)
    for t in tasks:
        t.update(deps=sorted(set(t['deps'])), title=t['title'].replace('`', ''))
    aliases = dict(task_aliases(tasks, members[0][0]) if members else {}, **{t['id']: t['id'] for t in tasks})
    lines = task_lines(ws, members, tasks, summary)
    rows = milestone_rows(plan)
    # A single step would only repeat the plan's own title and state.
    titles = {key: publish(plan_name(folder), root) or key for key, folder in members}
    children = {} if explicit else {place: titles[key] for place, (key, _) in enumerate(members) if place}
    steps, milestones = journey_steps(tasks, rows, summary['milestones'] if summary else {}, lines, aliases, stage or {}, children, _sibling_names(ws))
    steps = steps if len(steps) > 1 else []
    # A plan with children shows one box for each; only an explicit --initiative details every member's tasks.
    own, nodes = drawable(tasks, externals)
    if members and not explicit:
        grouped = group_members(tasks, externals, members, titles,
                                {key: sibling_view(folder) for key, folder in members})
        if grouped:
            own, nodes = grouped
            drawn, deps = graph_nodes(own, nodes)
            stage = stages_of([n['id'] for n in drawn], deps)
    ids = [t['id'] for t in own]
    cover = {r: [t['id'] for t in tasks if covers(r, t['traces'])] for r in sorted(reqs, key=lambda r: int(r[1:]))}
    decisions = publish(parse_decisions(read(ws, 'decisions.md')), root)
    snapshot = publish(newest_snapshot(read(ws, 'history.md')) or fields.get('state', ''), root)
    working = publish(member_runs(members, tasks) if members else open_runs(read(ws, 'resource-usage.md')), root)
    live = {w['scope'] for w in working}
    version = re.search(r'Methodology:\s*Tackle\s+(\d+\.\d+\.\d+)', read(ws, 'AGENTS.md'))
    stamp = build_stamp()
    heading = re.search(r'^# (.+)$', plan, re.M)
    title_line = heading.group(1).strip() if heading else ''
    title = title_line.partition('—')[2].strip() or title_line
    said = summary or dict(notes={}, findings=[], limits=[], decisions=[], outcomes=[], owner=[], next=[], map=_summary_map(None))
    presentation_title = said.get('title') or title
    objective = said.get('objective') or objective_of(plan)
    method = 'Tackle ' + version.group(1) if version else ''
    page_ui = dict(ui, **plan_page.UI[lang])
    frame, parts, related = publish(plan_frame(ws, explicit, page_ui, args.output), root)
    here = Path(os.path.abspath(ws))
    current = next((part for part in parts if part['current']), None)
    (current or frame)['title'] = presentation_title
    if frame['current'] and tasks:
        frame.update(progress_of(tasks))
    # The words of the page: every text here is already public, and a derived one also reads without codes.
    names = _sibling_names(ws)
    if args.initiative:
        questions, obligations = member_waiting(members)
    else:
        questions, obligations = open_questions(read(ws, 'questions.md')), open_obligations(board)
    questions, obligations = publish(questions, root), publish(obligations, root)
    keys = [key for key, _ in members] or ['']
    task_titles = {':'.join(filter(None, (keys[t.get('member', 0)], t.get('ref', t['id'])))): t['title'] for t in tasks}
    waiting = waiting_rows(questions, tasks, obligations, ui)
    questions = [with_titles(q, ('title', 'determines', 'recommendation', 'cost'), task_titles, q.get('plan', keys[0])) for q in questions]
    asked = [(text, []) for text in said['owner']] + open_items(waiting_rows(
        questions, [with_titles(t, ('reason',), task_titles, keys[t.get('member', 0)]) for t in tasks],
        [with_titles(o, ('what', 'trigger'), task_titles, o.get('plan', keys[0])) for o in obligations], ui), names, ui)
    progress = (export_summary or {}).get('progress', {})
    left = [(item['title'], [item['text']]) for item in progress.get('open_work', [])] or [(text, []) for text in progress.get('next') or said['next']]
    received, delivered = publish(handoffs(ws), root)
    places = {t['id']: (t['title'], '#task-' + t['id']) for t in own}
    places.update({t['id']: (t['title'], '%s#task-%s' % (sibling_view(members[t['member']][1]), t['ref']) if sibling_view(members[t['member']][1]) else None)
                   for t in tasks if t['id'] not in places})
    places.update({node['id']: (node['title'], node['href']) for node in externals})
    alone = len(own) == 1
    far = lambda task, items, near: [(item['title'], item['href']) for item in items if (alone or task['id'] in item['own']) and item['id'] not in near]
    opens = {ident: [t['id'] for t in tasks if ident in t['deps']] for ident in places}
    cards = {}
    for task in tasks:
        ident, note = task['id'], said['notes'].get(task['id'], {})
        needs = task['deps'] + [external_id(*dep) for dep in task.get('sib_deps', [])]
        # A link from a part names the bare number; it means this plan's task even when a part repeats the number.
        alias = task['ref'] if task.get('member') == 0 and task['ref'] != ident else task.get('alias', '')
        cards[ident] = dict(id=ident, alias=alias, title=task['title'], line=lines[ident], kind=kind_of(task['status']),
                            state=' · '.join([ui['states'].get(task['status'], task['status'])] + ([ui['live']] if ident in live else [])))
        if ident in ids and current and alone:
            cards[ident].update(changed=note.get('changed', ''), limit=note.get('limit', ''))
        elif ident in ids:
            cards[ident].update(changed=note.get('changed', ''), limit=note.get('limit', ''), needs=[places[need] for need in needs] + far(task, received, needs),
                                opens=[places[one] for one in opens[ident]] + far(task, delivered, opens[ident]))
        else:
            cards[ident]['href'] = places[ident][1]
    road_steps = [dict(step, state={'waiting': 'you'}.get(step['state'], step['state'])) for step in steps]
    nodes_drawn, edges = process_nodes(own, nodes, page_ui)
    process_html = plan_page.process(nodes_drawn, edges, page_ui) if len(nodes_drawn) > 1 else ''
    # Architecture
    map_html, map_data, map_island, diagrams = '', None, None, [('tasks.mmd', mermaid_tasks(own, nodes))] if own else []
    # A part without a change of its own leaves the map to its plan.
    if arch and (arch[1].get('changes') or not current):
        base, delta, mapm = arch
        shown = {t['id']: t['status'] for t in tasks}
        status_of = {name: shown[ident] for name, ident in aliases.items()}
        lines_of = {name: places[ident] for name, ident in aliases.items()}
        model = publish(map_model(mapm, base, delta, args.map_scope, status_of, said['map'], lines_of, root, page_ui), root)
        map_html, map_data = plan_page.architecture(model, page_ui) if model['components'] else (
            plan_page.section('architecture', page_ui['arch_h'], page_ui['c_none_changed'], ''), None)
        changes = delta.get('changes', [])
        map_island = dict(today=sorted(i for i, part in model['components'].items() if not part['added']), after=sorted(model['components']), changed=sorted({c['id'] for c in changes}),
                          stale=sorted(i for i, part in model['components'].items() if part['stale']))
        if model['components']:
            later = mapm['after'](base, delta)
            first_descriptions(later, changes)
            diagrams += map_mermaid(base, later, changes)
    elif missing_base or not arch and (ws / 'map-delta.json').is_file():
        map_html = plan_page.section('architecture', page_ui['arch_h'], page_ui['c_no_map'], '')
    # Technical records
    titles_of = {t['id']: t['title'] for t in tasks}
    scope_label = lambda scope: ui['plan_scope'] if scope == 'PLAN' else ui['run_scope'] if scope == 'RUN' else titles_of.get(scope, scope)
    team = [o for o in obligations if not owner_owned(o.get('owner', ''))]
    tabs = [('requirements', ui['requirements'], len(reqs), ui['requirements_intro'], requirement_records(requirement_rows, reqs, cover, focused, ui) or '<p>%s</p>' % esc(ui['no_requirements']))]
    if fields.get('validation'):
        tabs[0] = tabs[0][:4] + (tabs[0][4] + '<p><b>%s</b>: %s</p>' % (esc(ui['validation']), esc(fields['validation'])),)
    tabs.append(('decisions', ui['decisions'], len(decisions), ui['decisions_intro'], decision_records(decisions, ui)))
    if own:
        tabs.append(('tasks', ui['tasks'], len(own), ui['technical_tasks_note'], task_records(own, ui)))
    tabs += [('run-%d' % at, name, count, note, content) for at, (name, note, count, content) in enumerate(run_collections(working, waiting, team, snapshot, scope_label, ui))]
    if diagrams:
        tabs.append(('mermaid', ui['mermaid'], len(diagrams), ui['mermaid_note'], mermaid_records(diagrams, ui)))
    figures = cost_figures(read_costs(ws, members), ui)
    focused_html = plan_page.section('journey', ui['requirements'], page_ui['focused'].format(count=len(reqs)), '<ul class="tiles">%s</ul>' % ''.join(
        '<li><h3>%s</h3>%s</li>' % (render_inline(behavior), '<p>%s</p>' % render_inline(check) if check else '') for behavior, check in reqs.values())) if focused else ''
    notes_html = '<p class="note" role="note">%s</p>' % esc(ui['stale_prose'].format(as_of=stale_prose)) if stale_prose else ''
    sections = [
        ('journey', ui['requirements'] if focused else page_ui['road'] if road_steps else ui['tasks'], focused_html or plan_page.road(road_steps, cards, page_ui)),
        ('graph', page_ui['process'], process_html), ('links', page_ui['links'], plan_page.connections(*[[(item['title'], '%s · %s' % (item['plan'], ui['states'].get(item['status'], item['status'])), item['href']) for item in side] for side in (received, delivered)], ui=page_ui) if current else ''),
        ('architecture', page_ui['arch'], map_html), ('overview', page_ui['outcomes'], plan_page.outcomes(said['outcomes'], page_ui)),
        ('choices', page_ui['choices'], plan_page.choices(said['decisions'], len(decisions), page_ui)), ('findings', page_ui['findings'], plan_page.findings(said['findings'], page_ui)),
        ('waiting', page_ui['open'], plan_page.still_open(said.get('now', ''), asked, left, [(item['title'], [item['text']]) for item in said['limits']], notes_html, page_ui)),
        ('cost', ui['cost'], plan_page.section('cost', ui['cost'], '', cost_list(figures)) if figures else ''), ('technical', page_ui['tech'], plan_page.technical(tabs, page_ui))]
    sections = [item for item in sections if item[2]]
    # Heading
    now = [step['title'] for step in road_steps if step['state'] in ('now', 'you', 'blocked')] if road_steps else [t['title'] for t in tasks if kind_of(t['status']) in ('now', 'you', 'blocked')]
    notes = publish(agreement_notes(undrawn, titles, ui), root)
    found = whole_plan(parent_folder(ws), here, ui, notes) if current else None
    page_notes = language_note(ui, unsupported) + ''.join('<p class="note" role="note">%s</p>' % esc(text) for text in dict.fromkeys(notes))
    plan_tasks, minimap_html = (tasks, own, members, titles, lines), ''
    if current:
        if found:
            plan_tasks = found
            if found[1]:
                key = next(key for key, folder in found[2] if folder == here)
                minimap_html = plan_page.minimap(*process_nodes(*found[1], ui=page_ui), current=external_id(key, ''), href=frame['href'] and frame['href'] + '#graph', ui=page_ui)
        heading_html = plan_page.part_head(current, parts.index(current) + 1, len(parts), objective, minimap_html, page_notes, page_ui)
    else:
        facts = [(page_ui['status_now'], now[0])] if now else [(page_ui['status_word'], page_ui['finished'])] if frame['finished'] else []
        if focused:
            facts = [(ui['state'], fields['state'])] if fields.get('state') else []
        facts += [(page_ui['parts'], plan_page.plural(page_ui, 'parts_count', len(parts)))] if parts else []
        heading_html = plan_page.hero(dict(frame), objective, [(kind_of(t['status']), t['title']) for t in tasks], facts, asked[0][0] if asked else '', page_notes, page_ui)
    folders = [frame['folder']] + [part['folder'] for part in parts]
    entries = search_tasks(plan_tasks[0], plan_tasks[2], set(ids), publish(search_lines(plan_tasks[0], plan_tasks[2], plan_tasks[4]), root), plan_tasks[3], here, page_ui)
    # A part without a view opens its first card on the page of the plan, or its box there.
    process = '#graph' if not current else frame['href'] and frame['href'] + '#graph'
    first = {folder: entry[1] for folder, entry in reversed(entries)}
    places_of = [(part, '#top' if part['current'] else part['href'] or first.get(part['folder'], process)) for part in parts]
    search = [[part['title'], href, '. '.join(filter(None, (page_ui['part_kind'], plan_page.progress(part, page_ui)))), ''] for part, href in places_of if href]
    search += [entry for _, entry in entries]
    search += publish(search_decisions(folders, here, page_ui), root)
    search += publish(search_map(folders, here, map_data and map_data['components'], arch, args.map_scope, root, page_ui), root)
    footer = '<p>%s%s · <a href="%s" target="_blank" rel="noopener noreferrer">%s</a></p><p>%s %s</p>' % (
        esc(ui['made_with']), ' ' + version.group(1) if version else '', REPO_URL, REPO_URL.partition('//')[2], esc(ui['built']), esc(stamp))
    island = plan_page.data_island(dict(
        schema='tackle-plan-view/2', focused=focused, language=lang, built=stamp,
        tasks=[dict(id=t['id'], status=t['status'], deps=t['deps'], title=t['title'], brief=t['brief'], traces=t['traces']) for t in own],
        requirements={r: [i for i in cover[r] if i in ids] for r in cover}, decisions=[d['id'] for d in decisions], snapshot=snapshot, working=working,
        map=map_island, architecture=map_data, search=search, search_none=page_ui['find_none']))
    # A report lists every milestone and every open step; the other steps only while the whole journey stays short.
    printed = [step for at, step in enumerate(steps) if len(steps) <= plan_page.ROAD_STEPS or at < milestones or step['state'] in ('now', 'waiting', 'blocked')]
    print_reports = printable_reports(
        plan, focused, fields, summary, export_summary, tasks, stamp, method, title, ui, export_ui, report_stale,
        recommendation_html(questions, summary, export_summary, tasks, externals, names, ui), printed if milestones else [], journey_report(printed, len(steps) - len(printed), figures, ui),
        member_story(members, members_progress, ui))
    values = dict(
        lang=lang, title=esc(presentation_title if not current else '%s · %s' % (presentation_title, frame['title'])), brand=esc(presentation_title if len(presentation_title) <= 40 else presentation_title[:39] + '…'),
        path=plan_page.path(frame, current, roadmap_link(ws), page_ui), rail=plan_page.rail(frame, parts, related, [(ident, name) for ident, name, _ in sections], page_ui),
        heading=heading_html, sections='\n'.join(content for _, _, content in sections), pager=plan_page.pager(frame, parts, page_ui) if current else '',
        export=export_controls(page_ui, export_ui), footer=footer, print_reports=print_reports, island=island,
        ui_skip=esc(ui['skip']), ui_theme=esc(ui['theme']), ui_index=esc(page_ui['index']), ui_menu=esc(page_ui['menu']), ui_find=esc(page_ui['find']), ui_freshness=esc(ui['freshness'].format(built=stamp)))
    try:
        page = fill(template, values)
    except KeyError as missing:
        print('the template names unknown slots: %s' % missing, file=sys.stderr)
        return 2
    digest_meta = '<meta name="tackle-input-digest" content="%s">' % esc(json.dumps(record, ensure_ascii=True, separators=(',', ':')))
    page = re.sub(r'(?i)(<head\b[^>]*>)', lambda found: found.group(1) + digest_meta, page)
    word = longest_word('%s %s' % (presentation_title, (export_summary or {}).get('title', '')))
    page = re.sub(r'(?i)</head>', lambda found: '<style>.hero,.report-head{--title-word:%d}</style>' % word + found.group(0), page)
    # An open file view reloads itself when this revision changes: the page names a sibling stamp script, and
    # the stamp is written after the page so a reader never reloads into a half-written file.
    output = Path(args.output)
    stamp_name = output.stem + '.stamp.js'
    revision = hashlib.sha256(page.encode('utf-8')).hexdigest()[:16]
    meta = '<meta name="tackle-file-revision" content="%s" data-stamp="%s" data-page="%s">' % (
        revision, esc(stamp_name), esc(output.name))
    page = re.sub(r'(?i)(<head\b[^>]*>)', lambda found: found.group(1) + meta, page)
    stamp = 'window.TacklePlanViewStamp=window.TacklePlanViewStamp||{};window.TacklePlanViewStamp[%s]=%s;\n' % (
        json.dumps(output.name), json.dumps(revision))
    try:
        for target, text in ((output, page + '\n'), (output.with_name(stamp_name), stamp)):
            partial = target.with_name('.' + target.name + '.partial')
            partial.write_text(text, encoding='utf-8')
            os.replace(partial, target)
    except OSError as problem:
        print('cannot write the output: %s' % problem, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
