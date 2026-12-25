import argparse
import contextlib
import datetime
import functools
import hashlib
import html
import io
import json
import os
import re
import stat
import sys
from pathlib import Path

REPO_URL = 'https://github.com/alph0x/Tackle'
DEFAULT_STATES = ['Draft', 'Ready to run', 'In progress', 'Checking', 'Complete', 'Blocked', 'Interrupted',
                  'Skipped', 'Unverifiable', 'Waiting on owner']
STATE_CLASS = {'Complete': 'done', 'In progress': 'prog', 'Checking': 'prog', 'Ready to run': 'ready',
               'Blocked': 'block', 'Interrupted': 'block', 'Unverifiable': 'block', 'Waiting on owner': 'wait'}
UI = {
    'en': dict(
        lang_fallback='This page is in English because the declared language ({code}) has no page text yet.',
        skip='Skip to content', theme='Switch between light and dark', progress='Progress', kicker='Plan',
        mission_complete_one='{done} of 1 recorded task is complete.', mission_remaining_one='1 recorded task remains open or unfinished.',
        q_recommendation='Recommendation', q_no_recommendation='no recommendation recorded', q_cost='Cost', q_no_cost='no cost recorded',
        tl_months='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec', tl_work='Execution and review', tl_all='All roles',
        tl_partial_note='partial time', tl_row_coverage='{n} of {count} with an interval', tl_row_coverage_one='{n} of 1 with an interval',
        tl_causes='caused by {count} sessions', tl_causes_one='caused by 1 session', tl_who='Who',
        tl_stage_name='Stage', rel_parent='Parent plan',
        tl_results={'success': 'succeeded', 'failed': 'failed', 'failure': 'failed', 'error': 'error', 'complete': 'completed',
                    'pass': 'passed', 'fail': 'failed', 'blocked': 'blocked', 'interrupted': 'interrupted',
                    'cancelled': 'cancelled', 'incomplete': 'incomplete'},
        rep_recommendation='Recommendation', rep_tasks='Completed task reports', rep_result='Result',
        rep_no_result='no result recorded', rep_check='Check', rep_no_check='no check recorded', rep_report='Report',
        rep_no_report='no own report recorded',
        decimal='.', tl_title='Timeline', tl_link='See the timeline', tl_lede='Recorded sessions on a shared UTC axis. Open a row to see each session and its source.',
        tl_observed_partial='Partial observed time', tl_period='Period',
        tl_coverage='{n} of {count} sessions with an interval', tl_coverage_one='{n} of 1 session with an interval',
        tl_sessions='{count} sessions', tl_sessions_one='1 session', tl_session_column='Sessions',
        tl_no_time='no valid time', tl_no_chart='No record has a valid time, so there is no chart.',
        tl_no_interval='No session has a valid start and end, so there is no chart.',
        tl_unkeyed='{count} tables without Run ID are not in the timeline.', tl_unkeyed_one='1 table without Run ID is not in the timeline.',
        tl_idle='No recorded activity', tl_unknown='Activity not determinable', tl_compressed='Compressed on the axis',
        tl_other='Coordination and other', tl_none_recorded='No recorded sessions', tl_stage_waits='Waiting by stage',
        tl_kind_exec='Execution', tl_kind_review='Review', tl_kind_other='Coordination and other roles',
        tl_type='Type', tl_model='Model', tl_start='Start', tl_end='End', tl_duration='Duration', tl_no_duration='No duration',
        tl_result='Result', tl_source='Source', tl_first='First event', tl_last='Last event',
        tl_reasons={'duplicate': 'duplicate events', 'orphan': 'finish without a start', 'no_start': 'no start recorded',
                    'no_finish': 'no finish recorded', 'incomplete': 'observed as incomplete', 'mismatch': 'start and finish disagree on task or role',
                    'start_time': 'start lacks date, time or zone', 'finish_time': 'finish lacks date, time or zone',
                    'end_before_start': 'finish is earlier than start'},
        tl_cost='Cost', tl_cost_role='Role cost', tl_cost_session='Session cost', tl_estimate='API-equivalent estimate',
        tl_total='total', tl_partial_sum='observed sum, {n} of {count} runs; not a total', tl_partial_sum_one='observed sum, {n} of 1 run; not a total',
        tl_basis='basis', tl_no_basis='basis not declared', tl_no_cost='No cost recorded',
        tl_unreadable='{count} unreadable telemetry lines were skipped.', tl_unreadable_one='1 unreadable telemetry line was skipped.',
        tl_blocker='Dependency holding delivery', tl_no_blocker='No open task has open tasks behind it.',
        tl_behind='{count} open tasks depend on it', tl_behind_one='1 open task depends on it',
        n_overview='Outcomes', n_requirements='Requirements', n_decisions='Decisions', n_export='Export',
        n_graph='Flow', n_tasks='Tasks', n_now='Status', n_tech='Details', n_arch='Architecture',
        working='Open sessions (current activity unconfirmed)', working_none='No open sessions recorded.', plan_scope='The plan',
        run_scope='The run', live='Open session', graph='How the work flows',
        graph_note='Each arrow points from a task to the work that needs it. Select a task to trace it.', mission_purpose='Purpose', mission_complete='{done} of {total} recorded tasks are complete.', mission_remaining='{count} recorded tasks remain open or unfinished.', mission_achievements='Recorded achievements', mission_open_work='Open work', mission_next='Next recorded steps', mission_raw_snapshot='Raw recorded snapshot', mission_no_board='No task board is available; this view remains a focused snapshot.', stale_prose='The written status summary describes an earlier board ({as_of}); the task states have changed since, so the recorded facts below replace it until it is updated.',
        graph_reduced='An arrow that a longer path already implies is left out. Each task lists everything it needs.',
        graph_none='This plan has no task board, so the view shows no graph.', clear='Clear the trace',
        stage='Stage {n}', stage_count='{done} of {total} complete', stage_note='A stage is a column of the graph, not an order of work.',
        a_title='Before and after', a_note='How the project is put together today, and what this plan adds or changes. Select a component to see what it connects to.',
        a_views='Which view to show', a_cards='Components', a_diagram='Diagram', a_pics='Which picture to show', a_today='Today',
        a_after='After this plan', a_whole='Showing: the whole project', a_changed_only='Showing: only what changes, with its neighbors',
        a_new='New', a_change='Changed', a_stale='Source missing', a_planned='Planned', a_done='Done', a_uses='Uses', a_used='Used by',
        a_sources='Sources', a_count='Components', a_changes='Affected components', a_group_count='{count} components', a_nochange='This plan changes nothing in the map.',
        a_change_lines='Changes by task',
        critical='Critical path', critical_mark='On the critical path', bundle='{count} tasks',
        critical_line='Next on the critical path: {next} · {title}. {count} unfinished tasks lead to the end: {chain}.',
        graph_large='This plan has {count} tasks, so the stage list shows first. Open the diagram to see the arrows.',
        a_none='No base map yet. Ask for one and this section shows the project before and after the plan.',
        a_mismatch='The map was verified at {have}, and the delta expects {want}.', a_pick='Select a component to see what it connects to.',
        states={},
        tasks='Tasks', all='All', needs='Needs', unblocks='Unblocks', nothing='nothing', requirements='Requirements',
        brief='Brief', trace_up='Trace what it needs', trace_down='Trace what it unblocks',
        coverage='Requirement coverage', req='Requirement', check='What you can observe', check_lite='How it is checked',
        covered_by='Tasks', no_task='No task yet', validation='Validation', snapshot='Where we are',
        snapshot_none='No snapshot is recorded.', technical='Technical details',
        technical_note='Open one collection to inspect its complete recorded values. Nothing is removed by the current selection or task filter.', task='Task',
        criteria_kicker='Acceptance criteria', technical_coverage_note='Each requirement, its recorded check and its task ownership.',
        technical_tasks_note='Original task states, brief paths and verification records from the board.',
        technical_decisions_note='The complete decision index. Open the decision archive above for each original body.',
        record_title='Title', technical_count='{count} records',
        a_role='Role in the project', mermaid='Mermaid', mermaid_copy='Copy Mermaid', mermaid_download='Download .mmd',
        mermaid_copied='Copied to the clipboard.', mermaid_select='Select the text and copy it.', mermaid_downloaded='Downloaded {file}.',
        a_diagram_help='Columns are the project groups. Each arrow runs from a component to the one it connects to; its words sit where it starts.',
        a_in='Incoming', a_out='Outgoing', a_detail='Connections and source files', a_types={'guide': 'Guide', 'template': 'Templates', 'document': 'Markdown documents', 'tool': 'Python tools',
                 'data': 'Records and configuration', 'mixed': 'Files and records', 'workflow': 'Automation workflow',
                 'package': 'Installable files', 'page': 'Page', 'capability': 'Capability', 'component': 'Component'},
        status='Status', verification='Verification', decisions='Decision log', decision='Decision', state='State',
        date='Date', made_with='Made with Tackle', built='Built',
        st_done='Tasks complete', st_cov='Requirements with a task', st_dec='Decisions', st_open='Open sessions',
        st_reqs='Requirements', st_checks='Checks',
        complete='complete', bar_caption='{done} of {total} tasks are complete.', unknown='Unknown',
        outcomes='What this plan makes possible', now='Now', next='Next', owner='You',
        n_waiting='Waiting', waiting='Waiting on you', waiting_lede='Open questions, tasks that wait on you or are blocked, and open obligations, read from the workspace files.',
        waiting_none='Nothing waits on you.', waiting_questions='Open questions', waiting_tasks='Tasks waiting or blocked',
        waiting_obligations='Open obligations', determines='Determines', obligation_owner='Owner', obligation_trigger='Trigger',
        waiting_team='Waiting on the team', waiting_reason_missing='No reason recorded',
        milestones='Milestones', source_note='Outcomes and milestones come from the plan summary. States, counts and coverage come from the board and the plan.',
        task_purpose='Purpose', requirements_intro='Each requirement keeps its exact behavior, observable output, boundary cases and valid alternatives from the plan, with the tasks that cover it.',
        behavior='Required behavior', output='Observable output/effect', boundary='Boundary cases', alternative='Valid alternatives', source_details='Exact source details',
        no_requirements='No canonical requirement rows were recorded.',
        decisions_intro='The curated story comes first. The archive keeps every decision record and its original text; a later decision can supersede an earlier one.',
        decision_story='Why the choices matter', canonical_archive='Canonical decision archive', decision_count='{count} records', search_decisions='Search decisions', clear_search='Clear search',
        search_results='Decision search results', decision_record='Decision record', raw_record='Original record',
        architecture_legend='Map legend',
        a_rel_heading='Connections in this map', a_rel_hint='Read each row as source → recorded relation → destination. Select a component to show its connections; select it again to show all.',
        a_rel_all='Recorded connections: {count}.', a_rel_focus='Connections involving {title}: {count}.',
        a_rel_list='Recorded component connections', a_rel_empty='No connections are recorded between the components shown in this map.',
        summary_focused='This plan has no task board. It lists {reqs} requirements.',
        tb_tasks='tasks complete', tb_method='Planned with',
        tb_strip='One cell per task, in task order',
        legend='Legend',
        legend_met='Prerequisite complete',
        legend_open='Waits on unfinished work',
        zoom='Zoom',
        zoom_in='Zoom in',
        zoom_out='Zoom out',
        fit='Fit',
        inspector_empty='Select a task to see what it needs and what it unblocks.',
        stage_list='Tasks by stage',
        siblings='Sibling plans', sibling_progress='{done} of {total} tasks complete', sibling_no_view='no plan view yet', roadmap_back='Back to the roadmap',
        sibling_no_board='no board to show', sibling_missing='folder not found', delivery_partial='partial progress',
        sibling_progress_one='{done} of 1 task complete', delivery='Plans in this delivery', task_plan='Plan',
        tl_rows_without='{count} tasks without recorded sessions', tl_rows_without_one='1 task without recorded sessions',
        sibling_open='Open {ref} in its plan',
        tasks_lede='Every task on the board, with what it needs and what it unblocks. Filter by state or open a task for its details.',
        filter='Filter by state',
        filter_empty='No task has this state.',
        outcomes_lede='The outcomes the plan is built to deliver, in plain words.',
        search_placeholder='Search by id, word or date',
        nav='Sections',
        freshness='Snapshot generated: {built}',
        a_changes_title='What this plan changes',
        show_all='Show all {count}',
        show_less='Show fewer',
        show_diagram='Show the diagram',
        hide_diagram='Hide the diagram',
        inspector_open='Open in the task list',
        technical_title='Source records',
        a_clear='Clear the selection',
        req_toggle='Show the tasks that cover {id}',
        a_lens='Connections',
        close='Close',
        a_lens_none='None recorded.',
        a_lens_hint='Select a connected component to walk the map. Escape closes.',
        roles={'executor': 'Doing the work', 'adversary': 'Independent review', 'adversary reviewer': 'Independent review',
               'semantic reviewer': 'Independent review', 'readiness reviewer': 'Checking the plan is ready',
               'brief compiler': 'Preparing the task briefs', 'auditor': 'Independent audit', 'variant reader': 'Reviewing test traps',
               'trap author': 'Writing test traps', 'diagnosis reader': 'Reading the results', 'coordinator': 'Coordinating the work',
               'designer': 'Designing the page'}),
    'es': dict(
        lang_fallback='Esta página está en inglés porque el idioma declarado ({code}) aún no tiene texto de página.',
        skip='Ir al contenido', theme='Cambiar entre claro y oscuro', progress='Avance', kicker='Plan',
        mission_complete_one='{done} de 1 tarea registrada está completa.', mission_remaining_one='1 tarea registrada sigue abierta o incompleta.',
        q_recommendation='Recomendación', q_no_recommendation='sin recomendación registrada', q_cost='Coste', q_no_cost='sin coste registrado',
        tl_months='ene feb mar abr may jun jul ago sep oct nov dic', tl_work='Ejecución y revisión', tl_all='Todos los roles',
        tl_partial_note='tiempo parcial', tl_row_coverage='{n} de {count} con intervalo', tl_row_coverage_one='{n} de 1 con intervalo',
        tl_causes='por {count} sesiones', tl_causes_one='por 1 sesión', tl_who='Quién',
        tl_stage_name='Etapa', rel_parent='Plan padre',
        tl_results={'success': 'con éxito', 'failed': 'fallida', 'failure': 'fallida', 'error': 'error', 'complete': 'completada',
                    'pass': 'superada', 'fail': 'fallida', 'blocked': 'bloqueada', 'interrupted': 'interrumpida',
                    'cancelled': 'cancelada', 'incomplete': 'incompleta'},
        rep_recommendation='Recomendación', rep_tasks='Informes de tareas completas', rep_result='Resultado',
        rep_no_result='sin resultado registrado', rep_check='Comprobación', rep_no_check='sin comprobación registrada', rep_report='Informe',
        rep_no_report='sin informe propio registrado',
        decimal=',', tl_title='Cronología', tl_link='Ver la cronología', tl_lede='Sesiones registradas sobre un eje común en UTC. Abre una fila para ver cada sesión y su fuente.',
        tl_observed_partial='Tiempo observado parcial', tl_period='Periodo',
        tl_coverage='{n} de {count} sesiones con intervalo', tl_coverage_one='{n} de 1 sesión con intervalo',
        tl_sessions='{count} sesiones', tl_sessions_one='1 sesión', tl_session_column='Sesiones',
        tl_no_time='sin hora válida', tl_no_chart='Ningún registro tiene una hora válida, así que no hay gráfico.',
        tl_no_interval='Ninguna sesión tiene inicio y fin válidos, así que no hay gráfico.',
        tl_unkeyed='{count} tablas sin Run ID no entran en la cronología.', tl_unkeyed_one='1 tabla sin Run ID no entra en la cronología.',
        tl_idle='Sin actividad registrada', tl_unknown='Actividad no determinable', tl_compressed='Comprimido en el eje',
        tl_other='Coordinación y otros', tl_none_recorded='Sin sesiones registradas', tl_stage_waits='Espera por etapa',
        tl_kind_exec='Ejecución', tl_kind_review='Revisión', tl_kind_other='Coordinación y otros roles',
        tl_type='Tipo', tl_model='Modelo', tl_start='Inicio', tl_end='Fin', tl_duration='Duración', tl_no_duration='Sin duración',
        tl_result='Resultado', tl_source='Fuente', tl_first='Primer evento', tl_last='Último evento',
        tl_reasons={'duplicate': 'eventos duplicados', 'orphan': 'fin sin inicio', 'no_start': 'sin inicio registrado',
                    'no_finish': 'sin fin registrado', 'incomplete': 'observada como incompleta', 'mismatch': 'inicio y fin discrepan en tarea o rol',
                    'start_time': 'al inicio le falta fecha, hora o zona', 'finish_time': 'al fin le falta fecha, hora o zona',
                    'end_before_start': 'el fin es anterior al inicio'},
        tl_cost='Coste', tl_cost_role='Coste por rol', tl_cost_session='Coste por sesión', tl_estimate='estimación equivalente a API',
        tl_total='total', tl_partial_sum='suma observada, {n} de {count} ejecuciones; no es un total', tl_partial_sum_one='suma observada, {n} de 1 ejecución; no es un total',
        tl_basis='base', tl_no_basis='base no declarada', tl_no_cost='Sin coste registrado',
        tl_unreadable='Se omitieron {count} líneas ilegibles de telemetría.', tl_unreadable_one='Se omitió 1 línea ilegible de telemetría.',
        tl_blocker='Dependencia que frena la entrega', tl_no_blocker='Ninguna tarea abierta tiene tareas abiertas detrás.',
        tl_behind='{count} tareas abiertas dependen de ella', tl_behind_one='1 tarea abierta depende de ella',
        n_overview='Resultados', n_requirements='Requisitos', n_decisions='Decisiones', n_export='Exportar',
        n_graph='Flujo', n_tasks='Tareas', n_now='Estado', n_tech='Detalle', n_arch='Arquitectura',
        working='Sesiones abiertas (actividad actual sin confirmar)', working_none='No hay sesiones abiertas registradas.', plan_scope='El plan',
        run_scope='La ejecución', live='Sesión abierta', graph='Cómo fluye el trabajo',
        graph_note='Cada flecha va de una tarea al trabajo que la necesita. Elige una tarea para seguir su traza.', mission_purpose='Propósito', mission_complete='{done} de {total} tareas registradas están completas.', mission_remaining='{count} tareas registradas siguen abiertas o incompletas.', mission_achievements='Logros registrados', mission_open_work='Trabajo abierto', mission_next='Siguientes pasos registrados', mission_raw_snapshot='Instantánea registrada en bruto', mission_no_board='No hay un tablero de tareas; esta vista conserva una instantánea enfocada.', stale_prose='El resumen escrito del estado describe un tablero anterior ({as_of}); los estados de las tareas cambiaron desde entonces, así que los hechos registrados de abajo lo reemplazan hasta que se actualice.',
        graph_reduced='Se omite la flecha que un camino más largo ya implica. Cada tarea lista todo lo que necesita.',
        graph_none='Este plan no tiene tablero de tareas, así que la vista no muestra grafo.', clear='Quitar la traza',
        stage='Etapa {n}', stage_count='{done} de {total} completas', stage_note='Una etapa es una columna del grafo, no un orden de trabajo.',
        a_title='Antes y después', a_note='Cómo está armado el proyecto hoy y qué agrega o cambia este plan. Elige un componente para ver con qué se conecta.',
        a_views='Qué vista mostrar', a_cards='Componentes', a_diagram='Diagrama', a_pics='Qué imagen mostrar', a_today='Hoy',
        a_after='Después de este plan', a_whole='Se muestra: todo el proyecto', a_changed_only='Se muestra: solo lo que cambia, con sus vecinos',
        a_new='Nuevo', a_change='Cambiado', a_stale='Falta la fuente', a_planned='Planificado', a_done='Hecho', a_uses='Usa', a_used='Lo usa',
        a_sources='Fuentes', a_count='Componentes', a_changes='Componentes afectados', a_group_count='{count} componentes', a_nochange='Este plan no cambia nada del mapa.',
        a_change_lines='Cambios por tarea',
        critical='Ruta crítica', critical_mark='En la ruta crítica', bundle='{count} tareas',
        critical_line='Lo siguiente en la ruta crítica: {next} · {title}. {count} tareas sin terminar llevan al final: {chain}.',
        graph_large='Este plan tiene {count} tareas, así que primero se muestra la lista por etapas. Abre el diagrama para ver las flechas.',
        a_none='Todavía no hay un mapa base. Pídelo y esta sección muestra el proyecto antes y después del plan.',
        a_mismatch='El mapa se verificó en {have}, y el delta espera {want}.', a_pick='Elige un componente para ver con qué se conecta.',
        states={'Draft': 'Borrador', 'Ready to run': 'Lista para ejecutar', 'In progress': 'En curso', 'Checking': 'En verificación',
                'Complete': 'Completa', 'Blocked': 'Bloqueada', 'Interrupted': 'Interrumpida', 'Skipped': 'Omitida',
                'Unverifiable': 'No verificable', 'Waiting on owner': 'Esperando al responsable'},
        tasks='Tareas', all='Todas', needs='Necesita', unblocks='Habilita', nothing='nada', requirements='Requisitos',
        brief='Brief', trace_up='Seguir lo que necesita', trace_down='Seguir lo que habilita',
        coverage='Cobertura de requisitos', req='Requisito', check='Qué se puede observar', check_lite='Cómo se comprueba',
        covered_by='Tareas', no_task='Sin tarea todavía', validation='Validación', snapshot='Dónde estamos',
        snapshot_none='No hay instantánea registrada.', technical='Detalle técnico',
        technical_note='Abre una colección para consultar sus valores registrados completos. La selección y el filtro de tareas conservan todos los registros.', task='Tarea',
        criteria_kicker='Criterios de aceptación', technical_coverage_note='Cada requisito, su comprobación registrada y las tareas que lo cubren.',
        technical_tasks_note='Estados originales, rutas de briefs y verificaciones del tablero.',
        technical_decisions_note='El índice completo de decisiones. El archivo de arriba conserva cada cuerpo original.',
        record_title='Título', technical_count='{count} registros',
        a_role='Función en el proyecto', mermaid='Mermaid', mermaid_copy='Copiar Mermaid', mermaid_download='Descargar .mmd',
        mermaid_copied='Copiado al portapapeles.', mermaid_select='Selecciona el texto y cópialo.', mermaid_downloaded='Descargado {file}.',
        a_diagram_help='Las columnas son los grupos del proyecto. Cada flecha va de un componente al que conecta; sus palabras están donde empieza.',
        a_in='Entrantes', a_out='Salientes', a_detail='Conexiones y archivos fuente', a_types={'guide': 'Guía', 'template': 'Plantillas', 'document': 'Documentos Markdown', 'tool': 'Herramientas Python',
                 'data': 'Registros y configuración', 'mixed': 'Archivos y registros', 'workflow': 'Flujo automatizado',
                 'package': 'Archivos instalables', 'page': 'Página', 'capability': 'Capacidad', 'component': 'Componente'},
        status='Estado', verification='Verificación', decisions='Registro de decisiones', decision='Decisión', state='Estado',
        date='Fecha', made_with='Hecho con Tackle', built='Generado',
        st_done='Tareas completas', st_cov='Requisitos con tarea', st_dec='Decisiones', st_open='Sesiones abiertas',
        st_reqs='Requisitos', st_checks='Comprobaciones',
        complete='completo', bar_caption='{done} de {total} tareas están completas.', unknown='Desconocido',
        outcomes='Lo que este plan hace posible', now='Ahora', next='Siguiente', owner='Tú',
        n_waiting='Pendiente', waiting='Esperando por ti', waiting_lede='Preguntas abiertas, tareas que esperan por ti o están bloqueadas, y obligaciones abiertas, leídas de los archivos del espacio de trabajo.',
        waiting_none='Nada espera por ti.', waiting_questions='Preguntas abiertas', waiting_tasks='Tareas en espera o bloqueadas',
        waiting_obligations='Obligaciones abiertas', determines='Determina', obligation_owner='Responsable', obligation_trigger='Disparador',
        waiting_team='Esperando al equipo', waiting_reason_missing='Sin motivo registrado',
        milestones='Hitos', source_note='Los resultados y los hitos vienen del resumen del plan. Los estados, las cifras y la cobertura vienen del tablero y del plan.',
        task_purpose='Propósito', requirements_intro='Cada requisito conserva el comportamiento exacto, el resultado observable, los límites y las alternativas válidas del plan, con las tareas que lo cubren.',
        behavior='Comportamiento requerido', output='Resultado/efecto observable', boundary='Casos límite', alternative='Alternativas válidas', source_details='Detalles exactos de la fuente',
        no_requirements='No hay filas canónicas de requisitos registradas.',
        decisions_intro='Primero la historia curada. El archivo conserva cada decisión y su texto original; una decisión posterior puede reemplazar a una anterior.',
        decision_story='Por qué importan las decisiones', canonical_archive='Archivo canónico de decisiones', decision_count='{count} registros', search_decisions='Buscar decisiones', clear_search='Limpiar búsqueda',
        search_results='Resultados de búsqueda de decisiones', decision_record='Registro de decisión', raw_record='Registro original',
        architecture_legend='Leyenda del mapa',
        a_rel_heading='Conexiones de este mapa', a_rel_hint='Lee cada fila como origen → relación registrada → destino. Elige un componente para ver sus conexiones; elígelo otra vez para verlas todas.',
        a_rel_all='Conexiones registradas: {count}.', a_rel_focus='Conexiones que incluyen {title}: {count}.',
        a_rel_list='Conexiones registradas entre componentes', a_rel_empty='No hay conexiones registradas entre los componentes que muestra este mapa.',
        summary_focused='Este plan no tiene tablero de tareas. Lista {reqs} requisitos.',
        tb_tasks='tareas completas', tb_method='Planificado con',
        tb_strip='Una celda por tarea, en orden',
        legend='Leyenda',
        legend_met='Requisito previo completo',
        legend_open='Espera trabajo sin terminar',
        zoom='Zoom',
        zoom_in='Acercar',
        zoom_out='Alejar',
        fit='Ajustar',
        inspector_empty='Elige una tarea para ver qué necesita y qué habilita.',
        stage_list='Tareas por etapa',
        siblings='Planes hermanos', sibling_progress='{done} de {total} tareas completas', sibling_no_view='todavía sin vista del plan', roadmap_back='Volver al roadmap',
        sibling_no_board='sin tablero que mostrar', sibling_missing='carpeta no encontrada', delivery_partial='avance parcial',
        sibling_progress_one='{done} de 1 tarea completa', delivery='Planes de esta entrega', task_plan='Plan',
        tl_rows_without='{count} tareas sin sesiones registradas', tl_rows_without_one='1 tarea sin sesiones registradas',
        sibling_open='Abrir {ref} en su plan',
        tasks_lede='Cada tarea del tablero, con lo que necesita y lo que habilita. Filtra por estado o abre una tarea para ver su detalle.',
        filter='Filtrar por estado',
        filter_empty='Ninguna tarea tiene este estado.',
        outcomes_lede='Los resultados que el plan busca entregar, en palabras claras.',
        search_placeholder='Busca por id, palabra o fecha',
        nav='Secciones',
        freshness='Instantánea generada: {built}',
        a_changes_title='Qué cambia este plan',
        show_all='Mostrar las {count}',
        show_less='Mostrar menos',
        show_diagram='Mostrar el diagrama',
        hide_diagram='Ocultar el diagrama',
        inspector_open='Abrir en la lista de tareas',
        technical_title='Registros fuente',
        a_clear='Quitar la selección',
        req_toggle='Mostrar las tareas que cubren {id}',
        a_lens='Conexiones',
        close='Cerrar',
        a_lens_none='Ninguna registrada.',
        a_lens_hint='Elige un componente conectado para recorrer el mapa. Escape cierra.',
        roles={'executor': 'Haciendo el trabajo', 'adversary': 'Revisión independiente', 'adversary reviewer': 'Revisión independiente',
               'semantic reviewer': 'Revisión independiente', 'readiness reviewer': 'Revisando que el plan esté listo',
               'brief compiler': 'Preparando los briefs', 'auditor': 'Auditoría independiente', 'variant reader': 'Revisando trampas de prueba',
               'trap author': 'Escribiendo trampas de prueba', 'diagnosis reader': 'Leyendo los resultados',
               'coordinator': 'Coordinando el trabajo', 'designer': 'Diseñando la página'}),
}
EXPORT_UI = {
    'en': dict(report_completed_summary_one='{done} of 1 recorded task is complete.', report_remaining_summary_one='1 recorded task remains open or unfinished.',
               report_pending_status_one='1 recorded task is {status}.', export_lede='A self-contained document for readers who do not know the project: why the plan matters, where the work stands and what comes next.', plan_desc='Purpose, outcomes, scope, road map and key choices.', progress_desc='Where the work stands: what is done, what is open and the next steps.', both_desc='The plan and its progress in one document.', export_title='Share the plan', export='Export PDF', scope='Printable report', plan='Plan', progress='Progress', both='Plan and progress',
               print='Export PDF', save_pdf='In the print dialog, choose Save as PDF. Turn off “Headers and footers”: the page does not control that text.', print_error='Unable to open the print dialog.',
               methodology_unavailable='Not registered (n/a)', report_planned_tasks='Planned tasks and dependencies',
               report_plan='Plan report', report_progress='Progress report', report_scope='Scope', report_built='Built',
               report_method='Planned with', report_printable='Printable report', report_tasks='Task progress',
               report_task='Task', report_what='What', report_status='Status', report_brief='Brief',
               report_dependencies='Depends on', report_verification='Verification', report_snapshot='Latest recorded state',
               report_roles='Open sessions (current activity unconfirmed)', report_obligations='Open obligations', report_obligation='Obligation', report_owner='Owner', report_trigger='Trigger',
               report_discharge='Discharge check', report_reference='Reference', report_no_tasks='No task board is available.',
               report_no_snapshot='No state snapshot is recorded.', report_no_roles='No open sessions recorded.',
               report_no_obligations='No open obligations are recorded.', report_lite='State and validation',
               report_state='State', report_validation='Validation', report_requirements='Requirements',
               report_requirement='Requirement', report_check='Check', report_no_validation='No validation command is recorded.',
               report_both='Plan and progress', report_context='Context', report_context_fallback='This export presents the recorded plan for {title} in plain language.', report_validation_recorded='A validation check is recorded for this plan.', report_pending_status='{count} recorded tasks are {status}.', report_continue_open='Continue the remaining recorded work before release.', report_choices_unavailable='No executive key choices are recorded.', report_state_counts='Current task states', report_purpose='Purpose', report_outcomes='Expected outcomes',
               report_scope_included='Included in this release', report_scope_deferred='Deferred or separate', report_roadmap='Road map',
               report_key_choices='Key choices', report_current_state='Current state', report_completed_summary='{done} of {total} recorded tasks are complete.',
               report_remaining_summary='{count} recorded tasks remain open or unfinished.', report_achievements='What is complete',
               report_open_work='Open work', report_next_steps='Next steps', report_evidence='Evidence and limits',
               report_dependency='Current dependency', report_not_recorded='Not recorded in the available summary.'),
    'es': dict(report_completed_summary_one='{done} de 1 tarea registrada está completa.', report_remaining_summary_one='1 tarea registrada sigue abierta o incompleta.',
               report_pending_status_one='1 tarea registrada está en estado {status}.', export_lede='Un documento autónomo para quien no conoce el proyecto: por qué importa el plan, dónde está el trabajo y qué sigue.', plan_desc='Propósito, resultados, alcance, hoja de ruta y decisiones clave.', progress_desc='Dónde está el trabajo: lo hecho, lo abierto y los siguientes pasos.', both_desc='El plan y su avance en un solo documento.', export_title='Comparte el plan', export='Exportar PDF', scope='Informe imprimible', plan='Plan', progress='Avance', both='Plan y avance',
               print='Exportar PDF', save_pdf='En el diálogo de impresión, elige Guardar como PDF. Desactiva «Encabezados y pies de página»: la página no controla ese texto.', print_error='No se pudo abrir el diálogo de impresión.',
               methodology_unavailable='Sin versión registrada (n/a)', report_planned_tasks='Tareas planificadas y dependencias',
               report_plan='Informe del plan', report_progress='Informe de avance', report_scope='Alcance', report_built='Generado',
               report_method='Planificado con', report_printable='Informe imprimible', report_tasks='Avance de tareas',
               report_task='Tarea', report_what='Qué', report_status='Estado', report_brief='Brief',
               report_dependencies='Depende de', report_verification='Verificación', report_snapshot='Último estado registrado',
               report_roles='Sesiones abiertas (actividad actual sin confirmar)', report_obligations='Obligaciones abiertas', report_obligation='Obligación', report_owner='Responsable', report_trigger='Disparador',
               report_discharge='Comprobación de cierre', report_reference='Referencia', report_no_tasks='No hay un tablero de tareas.',
               report_no_snapshot='No hay una instantánea de estado registrada.', report_no_roles='No hay sesiones abiertas registradas.',
               report_no_obligations='No hay obligaciones abiertas registradas.', report_lite='Estado y validación',
               report_state='Estado', report_validation='Validación', report_requirements='Requisitos',
               report_requirement='Requisito', report_check='Comprobación', report_no_validation='No se registró un comando de validación.',
               report_both='Plan y avance', report_context='Contexto', report_context_fallback='Este informe presenta en lenguaje claro el plan registrado para {title}.', report_validation_recorded='Hay una comprobación de validación registrada para este plan.', report_pending_status='{count} tareas registradas están {status}.', report_continue_open='Continúa el trabajo registrado que queda antes de la publicación.', report_choices_unavailable='No hay decisiones ejecutivas clave registradas.', report_state_counts='Estados actuales de las tareas', report_purpose='Propósito', report_outcomes='Resultados esperados',
               report_scope_included='Incluido en esta versión', report_scope_deferred='Aplazado o separado', report_roadmap='Hoja de ruta',
               report_key_choices='Decisiones clave', report_current_state='Estado actual', report_completed_summary='{done} de {total} tareas registradas están completas.',
               report_remaining_summary='{count} tareas registradas siguen abiertas o incompletas.', report_achievements='Lo que está completo',
               report_open_work='Trabajo abierto', report_next_steps='Siguientes pasos', report_evidence='Evidencia y límites',
               report_dependency='Dependencia actual', report_not_recorded='No está registrado en el resumen disponible.')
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


def sibling_plans(ws, ui):
    """The header blocks that list the parent and the declared siblings."""
    parent, declared = parent_folder(ws), declared_siblings(ws)
    if parent and any(os.path.realpath(str(folder)) == os.path.realpath(str(parent)) for folder, _ in declared.values()):
        parent = None
    return (plan_boxes(ui['rel_parent'], [sibling_entry(parent.name, delivery_folders(parent), '', ui)] if parent else [])
            + plan_boxes(ui['siblings'], [sibling_entry(slug, [folder], relation, ui) for slug, (folder, relation) in declared.items()]))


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
        iso = re.compile(r'^\d{4}-\d{2}-\d{2}(?:T[^ ]+)?$')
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


def waiting_section(questions, tasks, obligations, ui):
    """What waits on the owner, read from the files: open questions, waiting or blocked tasks with their reason, and
    the owner's open obligations; open obligations of anyone else wait on the team, in their own block."""
    def block(heading, items):
        return '<div class="status-block is-open"><h3>%s</h3><ul class="status-list">%s</ul></div>' % (esc(heading), ''.join(
            '<li><b>%s</b>%s</li>' % (esc(head), ''.join('<span>%s</span>' % esc(line) for line in
                                                         (text if isinstance(text, list) else [text]) if line))
            for head, text in items))

    def obligation_items(found):
        return [('%s · %s' % (o.get('obligation', ''), o.get('what', '')), '%s: %s · %s: %s' % (
            ui['obligation_owner'], o.get('owner', ''), ui['obligation_trigger'], o.get('trigger', ''))) for o in found]

    def question_lines(q):
        advice = '%s: %s' % (ui['q_recommendation'], q['recommendation']) if q.get('recommendation') else ui['q_no_recommendation']
        cost = '%s: %s' % (ui['q_cost'], q['cost']) if q.get('cost') else ui['q_no_cost']
        return ['%s: %s' % (ui['determines'], q['determines']) if q['determines'] else '', advice, cost]
    blocks = []
    if questions:
        blocks.append(block(ui['waiting_questions'], [('%s · %s' % (q['id'], q['title']) if q['title'] else q['id'],
                                                       question_lines(q)) for q in questions]))
    waiting = [t for t in tasks if t['status'] in WAITING_STATES]
    if waiting:
        blocks.append(block(ui['waiting_tasks'], [('%s · %s' % (t['id'], t['title']), '%s · %s' % (
            ui['states'].get(t['status'], t['status']), (t['reason'] if 'reason' in t else ''
                                                          if PATH_TOKEN.search(t['verification']) else t['verification'].strip()) or ui['waiting_reason_missing']))
            for t in waiting]))
    mine = [o for o in obligations if owner_owned(o.get('owner', ''))]
    if mine:
        blocks.append(block(ui['waiting_obligations'], obligation_items(mine)))
    body = '<div class="status-blocks">%s</div>' % ''.join(blocks) if blocks else '<p class="status-now">%s</p>' % esc(ui['waiting_none'])
    team = [o for o in obligations if not owner_owned(o.get('owner', ''))]
    if team:
        body += '<div class="status-blocks waiting-team">%s</div>' % block(ui['waiting_team'], obligation_items(team))
    return ('<section class="sec waiting" id="waiting"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header>%s</section>') % (
        esc(ui['waiting']), esc(ui['waiting_lede']), body)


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


def input_digests(ws, template_path, map_base, map_scope):
    """One sha256 per page input, as stored, named by workspace-relative path or by role, plus an overall digest."""
    siblings = read_siblings(ws)
    inputs = {name: board_digest(ws) if name == 'task-board.md' else file_digest(ws / name)
              for name in WORKSPACE_INPUTS}
    inputs.update(telemetry_digests(ws))
    inputs['initiative.json'] = file_digest(ws / 'initiative.json')
    rows = read_board(ws, [], lenient=True)[2]
    for row in rows:
        wanted = row['status'] in WAITING_STATES or row['status'] == 'Complete'
        report, data = own_report(ws, row['id'], row['verification']) if wanted else ('', None)
        if report:
            inputs[report] = hashlib.sha256(data).hexdigest()
        if not row['brief']:
            continue
        path, key, outside = resolve_brief(ws, row['brief'], siblings)
        inputs[key] = 'outside the workspace' if outside else file_digest(path)
    related = dict(siblings)
    parent = parent_folder(ws)
    if parent:
        related.update({folder.name: folder for folder in delivery_folders(parent) if folder != Path(os.path.abspath(ws))})
        inputs['%s:initiative.json' % parent.name] = file_digest(parent / 'initiative.json')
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
    inputs['plan-timeline script'] = file_digest(Path(__file__).resolve().parent / 'plan_timeline.py')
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
    metadata = '<dl class="report-meta"><dt>%s</dt><dd>%s</dd><dt>%s</dt><dd>%s</dd><dt>%s</dt><dd>%s</dd></dl>' % (
        esc(scope[0]), esc(scope[1]), esc(stamp[0]), esc(stamp[1]), esc(method[0]), esc(method[1]))
    return ('<section class="print-report" id="%s"%s><header class="report-head"><p class="report-kicker">%s</p>'
            '<h1>%s</h1>%s</header><div class="report-body">%s</div></section>') % (
        ident, attrs, esc(heading), esc(title), metadata, content)


def presentation_overview(summary, objective, ui):
    """The curated outcomes and milestones; a reading aid that never becomes a source of facts or progress."""
    if not summary or not (summary['outcomes'] or summary['milestones']):
        return ''
    cards = ''.join('<article class="outcome-card"><span class="outcome-index">%02d</span><h3 class="outcome-title">%s</h3>'
                    '<p class="outcome-text">%s</p></article>' % (index, esc(item['title']), esc(item['text']))
                    for index, item in enumerate(summary['outcomes'], 1))
    outcome_html = '<div class="outcome-grid">%s</div>' % cards if cards else ''
    timeline = ''.join('<li class="milestone-item"><span class="milestone-key">%s</span><span class="milestone-text">%s</span></li>' %
                       (esc(key), esc(text)) for key, text in summary['milestones'].items())
    milestone_html = ('<div class="milestones"><h3>%s</h3><ol class="milestone-track">%s</ol></div>' %
                      (esc(ui['milestones']), timeline)) if timeline else ''
    return ('<section class="sec" id="overview"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header>%s%s'
            '<p class="source-note">%s</p></section>' %
            (esc(ui['outcomes']), esc(ui['outcomes_lede']), outcome_html, milestone_html, esc(ui['source_note'])))


def requirements_section(rows, cover, focused, ui):
    cards = []
    for row in rows:
        ident = row['id']
        ownership = cover.get(ident, [])
        owners = ''.join('<a class="ref" href="#task-%s">%s</a>' % (esc(task), esc(task)) for task in ownership) or \
            '<span class="none">%s</span>' % esc(ui['no_task'])
        fields = (
            ('behavior', ui['behavior'], row.get('behavior', '')),
            ('output', ui['output'], row.get('output', '')),
            ('boundary', ui['boundary'], row.get('boundary', '')),
            ('alternative', ui['alternative'], row.get('alternative', '')))
        details = ''.join('<div class="req-field req-%s"><dt>%s</dt><dd>%s</dd></div>' %
                          (name, esc(label), render_inline(value) if value else '–') for name, label, value in fields)
        cards.append('<article class="requirement-card%s" id="requirement-%s" data-requirement="%s" data-tasks="%s">'
                     '<button type="button" class="requirement-id req-toggle" aria-pressed="false" aria-label="%s">%s</button>'
                     '<p class="req-purpose">%s</p><p class="req-owner"><span class="req-k">%s</span>%s</p>'
                     '<details class="req-evidence"><summary>%s</summary><dl>%s</dl></details></article>' %
                     ('' if ownership or focused else ' is-uncovered', esc(ident), esc(ident), esc(' '.join(ownership)),
                      esc(ui['req_toggle'].format(id=ident)), esc(ident), render_inline(row.get('behavior', '')),
                      esc(ui['covered_by']), owners, esc(ui['source_details']), details))
    body = ''.join(cards) if cards else '<p class="empty">%s</p>' % esc(ui['no_requirements'])
    return ('<section class="sec" id="requirements"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header>'
            '<div class="requirement-list">%s</div></section>' % (esc(ui['requirements']), esc(ui['requirements_intro']), body))


def technical_details(reqs, cover, fields, tasks, decisions, focused, ui):
    """Complete source collections in native disclosures, independent of view filters."""
    coverage = []
    for ident, (behavior, check) in reqs.items():
        owners = ', '.join('<a href="#task-%s">%s</a>' % (esc(task), esc(task)) for task in cover.get(ident, []))
        ownership = '' if focused else '<div><dt>%s</dt><dd>%s</dd></div>' % (esc(ui['covered_by']), owners or esc(ui['no_task']))
        coverage.append('<article class="technical-record"><h4 class="mono">%s</h4><dl>'
                        '<div><dt>%s</dt><dd>%s</dd></div><div><dt>%s</dt><dd>%s</dd></div>%s</dl></article>' % (
                            esc(ident), esc(ui['behavior']), render_inline(behavior),
                            esc(ui['check_lite'] if focused else ui['check']), render_inline(check) if check else '—', ownership))
    validation = '<p class="technical-validation"><b>%s</b>: %s</p>' % (esc(ui['validation']), esc(fields['validation'])) if focused and fields.get('validation') else ''
    collections = [(ui['coverage'], ui['technical_coverage_note'], len(reqs),
                    '<div class="technical-record-grid">%s</div>%s' % (''.join(coverage), validation))]
    if tasks:
        records = []
        for task in tasks:
            records.append('<article class="technical-record" data-record-task="%s"><h4><a href="#task-%s"><span class="mono">%s</span> · %s</a></h4><dl>'
                           '<div><dt>%s</dt><dd>%s</dd></div><div><dt>%s</dt><dd><code>%s</code></dd></div>'
                           '<div><dt>%s</dt><dd>%s</dd></div></dl></article>' % (
                               esc(task['id']), esc(task['id']), esc(task['id']), esc(task['title']),
                               esc(ui['status']), esc(task['status']), esc(ui['brief']), esc(task['brief']),
                               esc(ui['verification']), render_inline(task['verification']) if task['verification'] else '—'))
        collections.append((ui['tasks'], ui['technical_tasks_note'], len(tasks), '<div class="technical-record-grid">%s</div>' % ''.join(records)))
    decision_rows = ''.join('<tr><th scope="row"><a href="#decision-record-%s">%s</a></th><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        esc(item['id']), esc(item['id']), esc(item['title']), esc(item['state'] or ui['unknown']), esc(item['date'] or ui['unknown'])) for item in decisions)
    decision_table = ('<div class="tw" tabindex="0" role="region" aria-label="%s"><table><thead><tr><th scope="col">%s</th>'
                      '<th scope="col">%s</th><th scope="col">%s</th><th scope="col">%s</th></tr></thead><tbody>%s</tbody></table></div>') % (
                          esc(ui['decisions']), esc(ui['decision']), esc(ui['record_title']), esc(ui['state']), esc(ui['date']), decision_rows)
    collections.append((ui['decisions'], ui['technical_decisions_note'], len(decisions), decision_table))
    body = ''.join('<details class="technical-collection"><summary><span>%s</span><span class="technical-count">%s</span></summary>'
                   '<div class="technical-collection-body"><p class="technical-collection-note">%s</p>%s</div></details>' % (
                       esc(title), esc(ui['technical_count'].format(count=count)), esc(note), content)
                   for title, note, count, content in collections)
    return '<details class="technical-details"><summary>%s</summary><div class="technical-content"><p>%s</p>%s</div></details>' % (
        esc(ui['technical']), esc(ui['technical_note']), body)


def decisions_section(summary, decisions, ui):
    story = []
    if summary:
        for item in summary['decisions']:
            date = '<time class="decision-date">%s</time>' % esc(item['date']) if item['date'] else ''
            story.append('<li class="decision-card">%s<p class="decision-text">%s</p></li>' % (date, esc(item['text'])))
    more = ('<button type="button" class="tool story-more" data-more="%s" data-less="%s" aria-expanded="false" hidden>%s</button>' % (
        esc(ui['show_all'].format(count=len(story))), esc(ui['show_less']), esc(ui['show_all'].format(count=len(story))))) if len(story) > 6 else ''
    story_html = ('<div class="decision-story-wrap"><h3 class="decision-story-heading">%s</h3><ol class="decision-story">%s</ol>%s</div>' %
                  (esc(ui['decision_story']), ''.join(story), more)) if story else ''
    records = []
    for item in decisions:
        state = item.get('state') or ui['unknown']
        date = item.get('date') or ui['unknown']
        body_text = item.get('body', '')
        raw = render_markdown(body_text) if body_text.strip() else '<p>–</p>'
        source = ('<details class="decision-source"><summary>%s</summary><pre>%s</pre></details>' %
                  (esc(ui['raw_record']), esc(body_text))) if body_text.strip() else ''
        search = esc(' '.join((item.get('id', ''), item.get('title', ''), item.get('state', ''), item.get('date', ''), item.get('body', ''))))
        records.append('<article class="decision-record" id="decision-record-%s" data-decision-id="%s" data-search="%s">'
                       '<div class="decision-record-head"><span class="requirement-id">%s</span><time class="decision-date">%s</time>'
                       '<span class="decision-state">%s</span></div><h4 class="decision-title">%s</h4>'
                       '<details class="decision-raw"><summary>%s</summary><div>%s</div></details></article>' %
                       (esc(item['id']), esc(item['id']), search, esc(item['id']), esc(date), esc(state), esc(item.get('title', '') or ui['unknown']),
                        esc(ui['decision_record']), '<div class="decision-text">%s</div>%s' % (raw, source)))
    controls = ('<div class="decision-search" hidden><label for="plan-decision-search">%s</label><input type="search" id="plan-decision-search" '
                'placeholder="%s" autocomplete="off"><button type="button" class="tool" id="plan-decision-clear">%s</button>'
                '<p id="plan-decision-results" role="status" aria-live="polite">%s</p></div>') % (
                    esc(ui['search_decisions']), esc(ui['search_placeholder']), esc(ui['clear_search']), esc(ui['search_results']))
    archive_label = '%s · %s' % (ui['canonical_archive'], ui['decision_count'].format(count=len(decisions)))
    archive = '<details class="decision-archive"><summary>%s</summary>%s<div class="decision-records" data-empty="%s">%s</div></details>' % (
        esc(archive_label), controls, esc(ui['unknown']), ''.join(records))
    return ('<section class="sec" id="decisions"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header>%s%s</section>' %
            (esc(ui['decisions']), esc(ui['decisions_intro']), story_html, archive))


def executive_section(label, content):
    return '<section class="report-section"><h2>%s</h2>%s</section>' % (esc(label), content)


def executive_pairs(items):
    if not items:
        return ''
    return '<div class="executive-grid">%s</div>' % ''.join(
        '<article class="executive-item"><h3>%s</h3><p>%s</p></article>' %
        (esc(item['title']), esc(item['text'])) for item in items)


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


def executive_plan_story(export_summary, summary, decisions, title, objective, ui, export_ui):
    source = export_summary or {}
    plan = source.get('plan', {})
    parts = []
    themes = plan.get('themes') or ([dict(title=item['title'], text=item['text']) for item in summary['outcomes']] if summary else [])
    if themes:
        parts.append(executive_section(export_ui['report_outcomes'], executive_pairs(themes)))
    elif objective:
        parts.append(executive_section(export_ui['report_outcomes'], '<p>%s</p>' % esc(objective)))
    included, deferred = plan.get('included', []), plan.get('deferred', [])
    if included:
        parts.append(executive_section(export_ui['report_scope_included'], executive_bullets(included)))
    if deferred:
        parts.append(executive_section(export_ui['report_scope_deferred'], executive_bullets(deferred)))
    roadmap = plan.get('roadmap', [])
    if not roadmap and summary:
        roadmap = [dict(title=key, text=text) for key, text in summary['milestones'].items()]
    if roadmap:
        parts.append(executive_section(export_ui['report_roadmap'], executive_pairs(roadmap)))
    choices = plan.get('key_choices', [])
    if choices:
        parts.append(executive_section(export_ui['report_key_choices'], executive_pairs(choices)))
    else:
        parts.append(executive_section(export_ui['report_key_choices'], '<p>%s</p>' % esc(export_ui['report_choices_unavailable'])))
    if not parts:
        parts.append(executive_section(export_ui['report_outcomes'], '<p>%s</p>' % esc(export_ui['report_not_recorded'])))
    return ''.join(parts)


def executive_task_state_counts(tasks):
    """Task counts per state, in the order of the default states and then the others by name, as the hero orders them."""
    counts = {}
    for task in tasks:
        state = task.get('status', '')
        counts[state] = counts.get(state, 0) + 1
    return {state: counts[state] for state in DEFAULT_STATES + sorted(set(counts) - set(DEFAULT_STATES)) if state in counts}


def executive_progress_story(export_summary, summary, fields, tasks, focused, ui, export_ui, stale_as_of=''):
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
    achievements = progress.get('achievements', [])
    if not achievements and tasks:
        done = sum(1 for task in tasks if task['status'] == 'Complete')
        if done:
            achievements = [dict(title=export_ui['report_achievements'], text=counted(
                export_ui, 'report_completed_summary', len(tasks), done=done, total=len(tasks)))]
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


def printable_reports(plan, focused, fields, reqs, requirement_rows, decisions, summary, export_summary, tasks, working, board, snapshot, stamp, method, title, ui, export_ui, stale_as_of='', timeline_html=''):
    plan_scope = (export_ui['report_scope'], export_ui['plan'])
    progress_scope = (export_ui['report_scope'], export_ui['progress'])
    built = (export_ui['report_built'], stamp)
    methodology = (export_ui['report_method'], method)
    report_title, shared = executive_shared(export_summary, summary, title, objective_of(plan), ui, export_ui)
    plan_story = executive_plan_story(export_summary, summary, decisions, title, objective_of(plan), ui, export_ui)
    progress_story = executive_progress_story(export_summary, summary, fields, tasks, focused, ui, export_ui, stale_as_of) + timeline_html
    compact_source = export_summary or {}
    compact_context_text = compact_source.get('context') or export_ui['report_context_fallback'].format(title=report_title)
    compact_purpose = compact_source.get('purpose') or (summary.get('objective') if summary else '') or objective_of(plan)
    compact_context = '<p>%s%s</p>' % (esc(compact_context_text), (' <strong>%s:</strong> %s' % (esc(export_ui['report_purpose']), esc(compact_purpose))) if compact_purpose else '')
    total = len(tasks)
    completed = sum(1 for task in tasks if task['status'] == 'Complete')
    state_counts_json = esc(json.dumps(executive_task_state_counts(tasks), ensure_ascii=False, separators=(',', ':')))
    progress_attrs = ' data-total="%d" data-completed="%d" data-state-counts="%s"' % (total, completed, state_counts_json)
    plan_html = report_section('print-report-plan', export_ui['report_plan'], report_title, plan_scope, built, methodology, shared + plan_story)
    progress_html = report_section('print-report-progress', export_ui['report_progress'], report_title, progress_scope, built, methodology,
                                   executive_section(export_ui['report_context'], compact_context) + progress_story, progress_attrs)
    part = '<p class="report-part">%s</p>' % esc(export_ui['progress'])
    both_html = report_section('print-report-both', export_ui['report_both'], report_title, (export_ui['report_scope'], export_ui['both']), built, methodology,
                               shared + plan_story + part + progress_story, progress_attrs)
    return plan_html + progress_html + both_html


@functools.lru_cache()
def load_timeline():
    """Import the timeline module that sits beside this script, writing no bytecode there."""
    sys.path.append(str(Path(__file__).resolve().parent))
    before = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        import plan_timeline
    finally:
        sys.dont_write_bytecode = before
    return plan_timeline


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


def build_timeline(ws, members, tasks, stage):
    recipe = load_timeline()
    data = [dict(key=key, usage=read_record(folder, 'resource-usage.md'),
                 telemetry=read_record(folder, telemetry_name(folder))) for key, folder in members or [('', ws)]]
    listed = [dict(id=t['id'], name=t.get('alias', t['id']), status=t['status'],
                   stage=stage[t['id']] + 1 if stage and t['id'] in stage else None) for t in tasks]
    model = recipe.timeline(data, listed)
    costs = recipe.costs(data, model['sessions'])
    root = repo_root(ws)
    for session in model['sessions']:
        for name in ('run', 'task', 'role', 'model', 'start', 'finish', 'result', 'source', 'verification'):
            session[name] = public_text(session[name], root)
        session.pop('finish_source')
        session.pop('tasks')
    for row in model['rows']:
        row['id'] = public_text(row['id'], root)
    for group in costs['groups']:
        group['basis'] = public_text(group['basis'], root)
        group['currency'] = public_text(group['currency'], root)
    return dict(timeline=model, costs=costs, blocker=recipe.blocker(tasks),
                titles={t['id']: public_text(t['title'], root) for t in tasks})


def counted(texts, key, count, **values):
    return texts[key + '_one' if count == 1 else key].format(count=count, **values)


def duration_text(value, ui):
    """At most two units: the largest one and the next."""
    if 0 < value < 1:
        return '< 1 s'
    total = int(value)
    if total < 60:
        return '%d s' % total
    units = ((86400, 'd'), (3600, 'h'), (60, 'min'), (1, 's'))
    # At least a minute here, so a smaller unit always follows.
    at = next(index for index, (size, _) in enumerate(units) if total >= size)
    size, unit = units[at]
    parts = ['%d %s' % (total // size, unit)]
    rest = total % size // units[at + 1][0]
    if rest:
        parts.append('%d %s' % (rest, units[at + 1][1]))
    return ' '.join(parts)


def period_text(found, ui):
    if found['first'] is None:
        return ui['tl_no_time']
    recipe = load_timeline()
    first, last = recipe.utc_text(found['first'])[:10], recipe.utc_text(found['last'])[:10]
    end = date_text(found['last'], ui)
    if first == last:
        return end
    if first[:7] == last[:7]:
        return '%d–%s' % (int(first[8:]), end)
    start = day_month(first, ui) if first[:4] == last[:4] else date_text(found['first'], ui)
    return '%s – %s' % (start, end)


def figure_html(label, value, note=''):
    return '<div class="tl-figure"><dt>%s</dt><dd><b>%s</b>%s</dd></div>' % (
        esc(label), esc(value), '<span>%s</span>' % esc(note) if note else '')


def session_html(session, ui, show_task, day=''):
    """The cells of one session."""
    who = esc(session['role'] or ui['unknown'])
    if show_task:
        who += '<small>%s</small>' % esc(load_timeline().keyed(session['member'], session['task']))
    if session['reason']:
        length = ui['tl_reasons'].get(session['reason'], '')
    else:
        length = duration_text(session['seconds'], ui)
    result = session['result']
    result = '—' if result in ('', 'n/a') else ui['tl_results'].get(result.lower(), result)
    shown = lambda value: value if value and value != 'n/a' else ''
    exact = ' – '.join(filter(None, (session['start'], session['finish'])))
    source = esc(' · '.join(filter(None, (shown(session['source']), shown(session['verification'])))))
    source += '<small>%s</small>' % esc(' · '.join(filter(None, ('Run ID ' + session['run'], exact))))
    return [who, esc(ui['tl_kind_' + session['kind']]), esc(session['model'] or '—'),
            esc(clock_text(session['start'], day, ui)), esc(clock_text(session['finish'], day, ui)),
            esc(length), esc(result), source]


def session_list(sessions, ui, show_task):
    """One compact table per UTC day."""
    recipe, days = load_timeline(), {}
    for session in sorted(sessions, key=lambda s: float('inf') if s['first_ms'] is None else s['first_ms']):
        day = '' if session['first_ms'] is None else recipe.utc_text(session['first_ms'])[:10]
        days.setdefault(day, []).append(session)
    labels = [ui['tl_who'], ui['tl_type'], ui['tl_model'], ui['tl_start'] + ' (UTC)', ui['tl_end'] + ' (UTC)',
              ui['tl_duration'], ui['tl_result'], ui['tl_source']]
    tables = []
    for day, found in days.items():
        title = date_text(found[0]['first_ms'], ui) if day else ui['tl_no_time']
        tables.append(data_table('%s · %s' % (title, counted(ui, 'tl_sessions', len(found))), labels,
                                 [session_html(s, ui, show_task, day) for s in found]))
    return ''.join(tables)


def track_html(row, sessions, axis):
    if not axis:
        return ''
    recipe = load_timeline()
    marks = ['<i class="tl-grid%s" style="left:%.3f%%"></i>' % (' tl-newday' if fresh else '', left)
             for left, _, fresh in tick_marks(axis, dict(tl_months=UI['en']['tl_months']))]
    marks += ['<i class="tl-cut" style="left:%.3f%%;width:%.3f%%"></i>' % (span['left'], span['width'])
              for span in axis if span['kind'] == 'compressed']
    for session in sorted((sessions[at] for at in row['sessions']), key=lambda s: s['kind'] != 'other'):
        if session['reason']:
            continue
        left = recipe.axis_position(axis, session['start_ms'])
        width = recipe.axis_position(axis, session['end_ms']) - left
        zero = ' tl-zero' if session['end_ms'] == session['start_ms'] else ''
        marks.append('<i class="tl-bar tl-%s%s" style="left:min(%.3f%%,calc(100%% - 4px));width:%.3f%%"></i>' % (
            session['kind'], zero, left, width))
    return '<span class="tl-track" aria-hidden="true">%s</span>' % ''.join(marks)


def waits_text(found, ui):
    parts = []
    if found['idle']:
        parts.append('%s: %s' % (ui['tl_idle'], duration_text(found['idle'], ui)))
    if found['unknown']:
        parts.append('%s: %s' % (ui['tl_unknown'], unknown_text(found, ui)))
    return ' · '.join(parts)


def row_brief(row, ui):
    if not row['m']:
        return ui['tl_none_recorded']
    parts = []
    for label, value, n, m in time_figures(row, ui):
        part = '%s: %s' % (label, value)
        if n < m:
            part += ' (%s, %s)' % (ui['tl_partial_note'], counted(ui, 'tl_row_coverage', m, n=n))
        parts.append(part)
    parts.append(counted(ui, 'tl_sessions', row['m']))
    return ' · '.join(parts)


def row_html(row, ident, title, model, ui, show_task=False):
    data = model['timeline']
    sessions = [data['sessions'][at] for at in row['sessions']]
    if sessions:
        waiting = waits_text(row, ui)
        body = '<p class="tl-waits">%s: %s</p>%s%s' % (
            esc(ui['tl_period']), esc(period_text(row, ui)),
            '<p class="tl-waits">%s</p>' % esc(waiting) if waiting else '',
            session_list(sessions, ui, show_task))
    else:
        body = '<p class="tl-waits">%s</p>' % esc(ui['tl_none_recorded'])
    return ('<li class="tl-row"><details><summary><span class="tl-name">%s<span>%s</span>'
            '<small>%s</small></span>%s</summary><div class="tl-body">%s</div></details></li>') % (
        '<b>%s</b> ' % esc(ident) if ident else '', esc(title), esc(row_brief(row, ui)),
        track_html(row, data['sessions'], data['axis']), body)


def axis_html(axis, ui):
    marks = ['<span class="tl-date%s%s" style="left:%.3f%%">%s</span>' % (
        ' tl-newday' if fresh else '', ' tl-last' if left > 90 else '', left, esc(label))
        for left, label, fresh in tick_marks(axis, ui)]
    notes = []
    for span in axis:
        if span['kind'] == 'active':
            continue
        marks.append('<span class="tl-date tl-cut" style="left:%.3f%%;width:%.3f%%"></span>' % (span['left'], span['width']))
        label = ui['tl_idle' if span['gap'] == 'idle' else 'tl_unknown']
        notes.append('<li>%s</li>' % esc('%s – %s UTC · %s · %s' % (
            moment_text(span['start'], ui), moment_text(span['end'], ui), duration_text(span['seconds'], ui), label)))
    compressed = '<div class="tl-compressed"><p>%s</p><ul>%s</ul></div>' % (
        esc(ui['tl_compressed']), ''.join(notes)) if notes else ''
    legend = ''.join('<li><i class="tl-key tl-%s" aria-hidden="true"></i>%s</li>' % (kind, esc(ui['tl_kind_' + kind]))
                     for kind in ('exec', 'review', 'other'))
    return ('<ul class="legend tl-legend">%s</ul>%s<div class="tl-axis" aria-hidden="true"><span>UTC</span>'
            '<div>%s</div></div>') % (legend, compressed, ''.join(marks))


def cost_figures(costs, ui):
    """(label, value, note) for each subtotal, or one sentence saying that no cost is recorded."""
    found = []
    for group in costs['groups']:
        label = ui['tl_cost_' + group['scope']]
        if group['estimate']:
            label += ' · ' + ui['tl_estimate']
        coverage = ui['tl_total'] if group['total'] else counted(ui, 'tl_partial_sum', group['m'], n=group['n'])
        basis = '%s: %s' % (ui['tl_basis'], group['basis']) if group['basis'] else ui['tl_no_basis']
        found.append((label, '%s %s' % (group['amount'].replace('.', ui['decimal']), group['currency']),
                      '%s · %s' % (coverage, basis)))
    return found or [(ui['tl_cost'], ui['tl_no_cost'] + '.', '')]


def blocker_figure(model, ui):
    found = model['blocker']
    if not found:
        return (ui['tl_blocker'], ui['tl_no_blocker'], '')
    return (ui['tl_blocker'], '%s · %s' % (found['id'], model['titles'].get(found['id'], '')),
            counted(ui, 'tl_behind', found['count']))


def timeline_section(model, ui):
    data = model['timeline']
    parts = ['<dl class="tl-figures">%s</dl>' % header_figures(data, ui)]
    if data['first'] is None:
        parts.append('<p class="tl-empty">%s</p>' % esc(ui['tl_no_chart']))
    elif not data['axis']:
        parts.append('<p class="tl-empty">%s</p>' % esc(ui['tl_no_interval']))
    if data['unkeyed']:
        parts.append('<p class="tl-empty">%s</p>' % esc(counted(ui, 'tl_unkeyed', data['unkeyed'])))
    if waits_text(data, ui):
        parts.append('<p class="tl-waits">%s</p>' % esc(waits_text(data, ui)))
    if data['axis']:
        parts.append(axis_html(data['axis'], ui))
    rows = [row_html(row, row['id'], model['titles'].get(row['id'], ''), model, ui) for row in data['rows']]
    if data['other']:
        rows.append(row_html(data['other'], '', ui['tl_other'], model, ui, True))
    parts.append('<ol class="tl-rows">%s</ol>' % ''.join(rows))
    parts.append(stage_table(data['stages'], ui))
    facts = cost_figures(model['costs'], ui) + [blocker_figure(model, ui)]
    parts.append('<dl class="tl-figures tl-facts">%s</dl>' % ''.join(figure_html(*fact) for fact in facts))
    if model['costs']['unreadable']:
        parts.append('<p class="tl-empty" role="note">%s</p>' % esc(
            counted(ui, 'tl_unreadable', model['costs']['unreadable'])))
    return ('<section class="sec timeline" id="timeline"><header class="sec-head"><h2>%s</h2>'
            '<p class="sec-lede">%s</p></header>%s</section>') % (
        esc(ui['tl_title']), esc(ui['tl_lede']), ''.join(parts))


def timeline_report(model, ui):
    data = model['timeline']
    rows = [(' · '.join(filter(None, (row['id'], model['titles'].get(row['id'], '')))), row) for row in data['rows']]
    if data['other']:
        rows.append((ui['tl_other'], data['other']))
    omitted = 0
    if len(rows) > 16:
        # A large board prints the tasks with sessions and counts the rest.
        shown = [item for item in rows if item[1]['m']]
        omitted, rows = len(rows) - len(shown), shown
    moment = lambda value: '—' if value is None else moment_text(value, ui) + ' UTC'
    length = lambda row, key, n: duration_text(row[key], ui) if row[n] else ui['tl_no_duration'] if row['m'] else '—'
    sessions = lambda row: str(row['m']) if row['n'] == row['m'] else '%d · %s' % (
        row['m'], counted(ui, 'tl_row_coverage', row['m'], n=row['n']))
    body = ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % esc(value) for value in (
        name, moment(row['first']), moment(row['last']), length(row, 'work', 'work_n'), length(row, 'observed', 'n'),
        sessions(row))) for name, row in rows)
    head = ''.join('<th scope="col">%s</th>' % esc(ui[key]) for key in
                   ('task', 'tl_first', 'tl_last', 'tl_work', 'tl_all', 'tl_session_column'))
    table = '<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (head, body) if rows else ''
    times = []
    for label, value, n, m in time_figures(data, ui):
        times += ['%s: %s' % (label, value), counted(ui, 'tl_coverage', m, n=n)]
        if n < m:
            times.append(ui['tl_observed_partial'])
    facts = ''.join('<li>%s</li>' % esc(' · '.join(filter(None, fact))) for fact in
                    cost_figures(model['costs'], ui) + [blocker_figure(model, ui)])
    if omitted:
        facts += '<li>%s</li>' % esc(counted(ui, 'tl_rows_without', omitted))
    if model['costs']['unreadable']:
        facts += '<li>%s</li>' % esc(counted(ui, 'tl_unreadable', model['costs']['unreadable']))
    return executive_section(ui['tl_title'], '<p>%s</p>%s<ul>%s</ul>' % (esc(' · '.join(times)), table, facts))


def member_waiting(members):
    """Open questions and obligations of every member, each once; an id is qualified only when members repeat it."""
    questions, obligations = {}, {}
    for key, folder in members:
        for question in open_questions(read(folder, 'questions.md')):
            questions.setdefault((key, question['id']), question)
        for item in open_obligations(read_board(folder, [], lenient=True)[0]):
            obligations.setdefault((key, item.get('obligation', '')), item)

    def named(found, field):
        counts = {}
        for _, ident in found:
            counts[ident] = counts.get(ident, 0) + 1
        return [dict(item, **{field: ident if counts[ident] == 1 else '%s:%s' % (key, ident)})
                for (key, ident), item in found.items()]

    return named(questions, 'id'), named(obligations, 'obligation')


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


def plan_box(key, folder, relation, done, total, ui, note=''):
    """The box of one related plan: a link to its view, or a plain box. `note` names a UI text to show in it."""
    name, href = plan_name(folder), sibling_view(folder)
    inner = '<span class="sibling-slug">%s</span>%s%s%s%s' % (
        esc(name or key), '<span class="sibling-relation">%s</span>' % esc(relation) if relation else '',
        '<span class="sibling-progress">%s</span>' % esc(counted(ui, 'sibling_progress', total, done=done, total=total)) if total else '',
        '<span class="sibling-folder">%s</span>' % esc(folder.name) if name else '',
        '<span class="sibling-note">%s</span>' % esc(ui[note]) if note else '')
    if href:
        return '<li><a class="sibling-plan" data-sibling="%s" href="%s">%s</a></li>' % (esc(key), esc(href), inner)
    if not note:
        inner += '<span class="sibling-note">%s</span>' % esc(ui['sibling_no_view'])
    return '<li><span class="sibling-plan" data-sibling="%s">%s</span></li>' % (esc(key), inner)


def plan_boxes(label, boxes):
    if not boxes:
        return ''
    return '<nav class="sibling-plans" aria-label="%s"><p class="sibling-plans-label">%s</p><ul>%s</ul></nav>' % (
        esc(label), esc(label), ''.join(boxes))


def delivery_folders(parent):
    """A parent and its children, whose boards make up the delivery's progress."""
    return [parent] + json_children(parent)


def sibling_entry(slug, folders, relation, ui):
    boards = [sibling_board(folder) for folder in folders]
    rows = [row for board in boards for row in board or []]
    note = 'delivery_partial' if len(folders) > 1 and None in boards else ''
    return plan_box(slug, folders[0], relation, sum(1 for row in rows if row['status'] == 'Complete'), len(rows), ui, note)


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


def day_month(text, ui):
    _, month, day = text.split()[0].split('-')
    return '%d %s' % (int(day), ui['tl_months'].split()[int(month) - 1])


def date_text(ms, ui):
    text = load_timeline().utc_text(ms)
    return '%s %s' % (day_month(text, ui), text[:4])


def moment_text(ms, ui):
    return '%s, %s' % (date_text(ms, ui), load_timeline().utc_text(ms)[11:16])


def unknown_text(found, ui):
    text = duration_text(found['unknown'], ui)
    if found.get('causes'):
        text += ' (%s)' % counted(ui, 'tl_causes', found['causes'])
    return text


def data_table(caption, labels, rows):
    """A table with headers; each row is a list of ready HTML cells, labelled for the narrow list."""
    head = ''.join('<th scope="col">%s</th>' % esc(label) for label in labels)
    body = ''.join('<tr>%s</tr>' % ''.join('<td data-label="%s"><div>%s</div></td>' % (esc(label), cell)
                                          for label, cell in zip(labels, row)) for row in rows)
    return '<table class="tl-table">%s<thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        '<caption>%s</caption>' % esc(caption) if caption else '', head, body)


def clock_text(value, day, ui):
    recipe = load_timeline()
    ms = recipe.parse_time(value)
    if ms is None:
        return '—'
    text = recipe.utc_text(ms)
    return text[11:16] if text[:10] == day else moment_text(ms, ui)


def tick_marks(axis, ui):
    """(position, label, starts a day) for each mark of the axis."""
    recipe = load_timeline()
    found = recipe.axis_ticks(axis)
    marks, previous = [], ''
    for mark in found['marks']:
        text = recipe.utc_text(mark['ms'])
        fresh, previous = text[:10] != previous, text[:10]
        label = day_month(text, ui)
        clock = text[11:] if found['step'] < 60 else text[11:16]
        if not fresh:
            label = clock
        elif clock.strip('0:'):
            label += ' ' + clock
        marks.append((mark['left'], label, fresh))
    return marks


def stage_table(stages, ui):
    found = [s for s in stages if s['m']]
    if not found:
        return ''
    rows = [['%s<br><small>%s</small>' % (esc(ui['stage'].format(n=s['stage'])),
                                          esc(counted(ui, 'tl_row_coverage', s['m'], n=s['n']))),
             esc(duration_text(s['idle'], ui) if s['n'] else '—'), esc(unknown_text(s, ui) if s['n'] else '—')]
            for s in found]
    return '<div class="tl-stages"><h3>%s</h3>%s</div>' % (
        esc(ui['tl_stage_waits']), data_table('', [ui['tl_stage_name'], ui['tl_idle'], ui['tl_unknown']], rows))


def header_figures(data, ui):
    found = ''
    for label, value, n, m in time_figures(data, ui):
        note = counted(ui, 'tl_coverage', m, n=n)
        if n < m:
            note += ' · ' + ui['tl_observed_partial']
        found += figure_html(label, value, note)
    return found + figure_html(ui['tl_period'], period_text(data, ui)) + figure_html(ui['tl_session_column'], str(data['m']))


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


def task_reports(ws, members, tasks, summary, root):
    """Give each Complete task its brief report: result, check and own report."""
    states = summary.get('board_states') if summary else None
    for task in tasks:
        if task['status'] != 'Complete':
            continue
        folder = Path(members[task.get('member', 0)][1] if members else ws)
        name, data = own_report(folder, task.get('ref', task['id']), task['verification'])
        current = summary and (states is None or states.get(task['id']) == 'Complete')
        line = summary['tasks'].get(task['id'], '') if current else ''
        result = line or result_paragraph((data or b'').decode('utf-8', 'replace'))
        check = task['verification'].strip()
        task['report'] = dict(result=publish(result, root), check='' if check in ('-', 'n/a') else check,
                              path=Path(os.path.relpath(folder / name, ws)).as_posix() if name else '',
                              local=Path(name).as_posix() if name else '')


def task_report_html(report, ui, link):
    path = esc(report['path'] or ui['rep_no_report'])
    if link and report['path']:
        path = '<a href="%s">%s</a>' % (path, path)
    return '<p><b>%s:</b> %s</p><p><b>%s:</b> %s</p><p><b>%s:</b> %s</p>' % (
        esc(ui['rep_result']), esc(report['result'] or ui['rep_no_result']),
        esc(ui['rep_check']), esc(report['check'] or ui['rep_no_check']), esc(ui['rep_report']), path)


def attach_reports(tasks_html, tasks, ui):
    for task in tasks:
        if 'report' in task:
            opening = '<div class="detail" id="detail-%s">' % task['id']
            tasks_html = tasks_html.replace(opening, opening + '<div class="task-report">%s</div>' %
                                            task_report_html(task['report'], ui, True))
    return tasks_html


def task_reports_section(tasks, ui):
    rows = []
    for task in tasks:
        if 'report' not in task:
            continue
        report = task['report']
        local = report.get('local', report['path'])
        check = esc(report['check'] or ui['rep_no_check'])
        if not local:
            check += '<br><small>%s</small>' % esc(ui['rep_no_report'])
        elif local not in report['check']:
            check += '<br><small>%s: %s</small>' % (esc(ui['rep_report']), esc(local))
        rows.append('<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            esc('%s · %s' % (task['id'], task['title'])), esc(report['result'] or ui['rep_no_result']), check))
    if not rows:
        return ''
    head = ''.join('<th scope="col">%s</th>' % esc(ui[key]) for key in ('task', 'rep_result', 'rep_check'))
    return executive_section(ui['rep_tasks'], '<table class="report-tasks"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        head, ''.join(rows)))


def recommendation_html(questions, summary, export_summary, tasks, externals, ui):
    """The first open question's recommendation, else the next step, else the first task that can start."""
    text = questions[0].get('recommendation', '') if questions else ''
    steps = (summary or {}).get('next') or (export_summary or {}).get('progress', {}).get('next')
    if not text and steps:
        text = steps[0]
    if not text:
        opened = {t['id'] for t in tasks if t['status'] != 'Complete'}
        blocking = opened | {e['id'] for e in externals if e['status'] != 'Complete'}
        text = next(('%s · %s' % (t['id'], t['title']) for t in tasks if t['id'] in opened and not blocking.intersection(
            list(t['deps']) + [external_id(*dep) for dep in t.get('sib_deps', [])])), '')
    return executive_section(ui['rep_recommendation'], '<p>%s</p>' % esc(text)) if text else ''


def print_safe(siblings_html):
    """The plan list of a printed report: names only, without links."""
    return re.sub(r'<a class="sibling-plan"([^>]*?) href="[^"]*">(.*?)</a>', r'<span class="sibling-plan"\1>\2</span>',
                  siblings_html, flags=re.S)


def hero_links(ws, ui):
    href = roadmap_link(ws)
    back = '<a class="sibling-plan" href="%s">%s</a>' % (esc(href), esc(ui['roadmap_back'])) if href else ''
    return '<p class="hero-link"><a href="#timeline">%s</a>%s</p>' % (esc(ui['tl_link']), back)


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


def time_figures(data, ui):
    """(label, value, n, m) for execution and review, then for all roles when that says something else."""
    length = lambda value, n: duration_text(value, ui) if n else ui['tl_no_duration']
    found = [(ui['tl_work'], length(data['work'], data['work_n']), data['work_n'], data['work_m'])]
    if (data['observed'], data['n'], data['m']) != (data['work'], data['work_n'], data['work_m']):
        found.append((ui['tl_all'], length(data['observed'], data['n']), data['n'], data['m']))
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


def reduce_edges(ids, deps):
    above = {}

    def ancestors(i):
        if i not in above:
            found = set()
            for d in deps[i]:
                found |= {d} | ancestors(d)
            above[i] = found
        return above[i]

    return [(d, i) for i in ids for d in sorted(deps[i]) if not any(d in ancestors(o) for o in deps[i] if o != d)]


WORK_LIMIT = 600000


def crossings(order, by_column, spent=None):
    total = 0
    for column in range(len(order) - 1):
        pos = {n: k for k, n in enumerate(order[column + 1])}
        left = {n: k for k, n in enumerate(order[column])}
        pairs = [(left[a], pos[b]) for a, b in by_column[column]]
        if spent is not None:
            spent[0] += len(pairs) * len(pairs) // 2 + len(pairs)
        for i in range(len(pairs)):
            for j in range(i + 1, len(pairs)):
                if (pairs[i][0] - pairs[j][0]) * (pairs[i][1] - pairs[j][1]) < 0:
                    total += 1
    return total


def layered(ids, stage, edges):
    """Split long edges with waypoints so every link joins adjacent stages, then order each stage to cut crossings."""
    last = max(stage.values())
    order = [[] for _ in range(last + 1)]
    for i in ids:
        order[stage[i]].append(i)
    links, chains = [], {}
    for a, b in edges:
        chain = [a] + ['%s>%s@%d' % (a, b, s) for s in range(stage[a] + 1, stage[b])] + [b]
        chains[(a, b)] = chain
        for s in range(stage[a] + 1, stage[b]):
            order[s].append(chain[s - stage[a]])
        links += list(zip(chain, chain[1:]))
    column_of = {n: c for c, col in enumerate(order) for n in col}
    by_column = [[] for _ in order]
    for a, b in links:
        by_column[column_of[a]].append((a, b))
    up, down = {}, {}
    for a, b in links:
        down.setdefault(a, []).append(b)
        up.setdefault(b, []).append(a)
    spent = [0]

    def improve(start):
        order = [list(c) for c in start]
        best, best_score = [list(c) for c in order], crossings(order, by_column, spent)
        for sweep in range(24):
            if spent[0] > WORK_LIMIT:
                break
            columns = range(1, len(order)) if sweep % 2 == 0 else range(len(order) - 2, -1, -1)
            for c in columns:
                ref = order[c - 1 if sweep % 2 == 0 else c + 1]
                where = {n: k for k, n in enumerate(ref)}
                near = up if sweep % 2 == 0 else down
                keep = {n: k for k, n in enumerate(order[c])}
                order[c].sort(key=lambda n: (sum(where[m] for m in near.get(n, []) if m in where) / len(near[n])
                                            if any(m in where for m in near.get(n, [])) else keep[n], keep[n]))
            score = crossings(order, by_column, spent)
            if score < best_score:
                best, best_score = [list(c) for c in order], score
        order, better = best, True
        while better and best_score and spent[0] <= WORK_LIMIT:
            better = False
            for c in range(len(order)):
                for k in range(len(order[c]) - 1):
                    if spent[0] > WORK_LIMIT:
                        break
                    order[c][k], order[c][k + 1] = order[c][k + 1], order[c][k]
                    score = crossings(order, by_column, spent)
                    if score < best_score:
                        best_score, better = score, True
                    else:
                        order[c][k], order[c][k + 1] = order[c][k + 1], order[c][k]
        return order, best_score

    results = [improve(order), improve([list(reversed(c)) for c in order])]
    best, score = min(results, key=lambda r: r[1])
    return best, chains, score


def wrap(text, width=27, lines=2):
    words, out, line = text.split(), [], ''
    for word in words:
        while len(word) > width:
            if line:
                out.append(line)
                line = ''
            out.append(word[:width])
            word = word[width:]
        if len(line) + len(word) + (1 if line else 0) <= width:
            line = (line + ' ' + word).strip()
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][:width - 1].rstrip() + '…'
    return out or ['']


def isotonic(values):
    """The non-decreasing sequence closest to values in squared distance (pool adjacent violators)."""
    blocks = []
    for value in values:
        blocks.append([value, 1])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            total, count = blocks.pop()
            blocks[-1][0] += total
            blocks[-1][1] += count
    out = []
    for total, count in blocks:
        out += [total / count] * count
    return out


def rounded_path(points, radius=7):
    """An orthogonal polyline as a path whose corners turn on short quadratic curves."""
    pts = [points[0]]
    for p in points[1:]:
        if abs(p[0] - pts[-1][0]) > 0.01 or abs(p[1] - pts[-1][1]) > 0.01:
            pts.append(p)
    clean = [pts[0]]
    for k in range(1, len(pts) - 1):
        a, b, c = clean[-1], pts[k], pts[k + 1]
        if (abs(a[0] - b[0]) < 0.01 and abs(b[0] - c[0]) < 0.01) or (abs(a[1] - b[1]) < 0.01 and abs(b[1] - c[1]) < 0.01):
            continue
        clean.append(b)
    if len(pts) > 1:
        clean.append(pts[-1])

    def toward(p, q, dist):
        length = abs(q[0] - p[0]) + abs(q[1] - p[1])
        return (p[0] + (q[0] - p[0]) * dist / length, p[1] + (q[1] - p[1]) * dist / length) if length else p

    d = 'M%.1f %.1f' % clean[0]
    for k in range(1, len(clean) - 1):
        a, b, c = clean[k - 1], clean[k], clean[k + 1]
        r = min(radius, (abs(b[0] - a[0]) + abs(b[1] - a[1])) / 2, (abs(c[0] - b[0]) + abs(c[1] - b[1])) / 2)
        enter, leave = toward(b, a, r), toward(b, c, r)
        d += ' L%.1f %.1f Q%.1f %.1f %.1f %.1f' % (enter[0], enter[1], b[0], b[1], leave[0], leave[1])
    if len(clean) > 1:
        d += ' L%.1f %.1f' % clean[-1]
    return d


def status_glyph(klass, x, y, size=10):
    """The state mark used across the page: filled when complete, half filled when active, open otherwise."""
    frame = '<rect class="glyph-frame" x="%.1f" y="%.1f" width="%d" height="%d"/>' % (x, y, size, size)
    if klass == 'done':
        return frame + '<rect class="glyph-fill" x="%.1f" y="%.1f" width="%d" height="%d"/>' % (x, y, size, size)
    if klass == 'prog':
        return frame + '<rect class="glyph-fill" x="%.1f" y="%.1f" width="%.1f" height="%d"/>' % (x, y, size / 2, size)
    if klass in ('block', 'wait'):
        return frame + '<rect class="glyph-fill" x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>' % (x + size * .3, y + size * .3, size * .4, size * .4)
    return frame


def choose_layout(ids, stage, edges):
    """Keep the earliest stages, or pull sources toward the work that needs them, whichever crosses fewer arrows."""
    kids = {i: [b for a, b in edges if a == i] for i in ids}
    late = {}

    def latest(i):
        if i not in late:
            late[i] = min(latest(k) for k in kids[i]) - 1 if kids[i] else (max(stage.values()) if stage[i] else 0)
        return late[i]

    options = []
    for columns in (stage, {i: latest(i) for i in ids}):
        kept, bundles = fan_in(ids, columns, edges)
        options.append((columns, layered(ids, columns, kept), bundles))
    chosen, (order, chains, _), bundles = min(options, key=lambda o: o[1][2])
    return chosen, order, chains, bundles


BUNDLE_MIN = 4


def fan_in(ids, columns, edges):
    """Bundle the arrows into one task from one column when there are at least BUNDLE_MIN of them and they come from at
    least half of that column's boxes: one representative arrow, the middle source in task order, stays for the layout.
    Returns the kept edges and the bundles, each with its target, its sources in task order and that representative."""
    rank = {i: k for k, i in enumerate(ids)}
    size = {}
    for i in ids:
        size[columns[i]] = size.get(columns[i], 0) + 1
    groups = {}
    for a, b in edges:
        groups.setdefault((b, columns[a]), []).append(a)
    bundles, dropped = [], set()
    for (b, column), sources in groups.items():
        if len(sources) >= BUNDLE_MIN and 2 * len(sources) >= size[column]:
            sources = sorted(sources, key=rank.get)
            rep = sources[len(sources) // 2]
            bundles.append(dict(to=b, sources=sources, rep=rep))
            dropped |= {(a, b) for a in sources if a != rep}
    return [e for e in edges if e not in dropped], bundles


def graph_svg(tasks, layout, live, ui):
    """Stage columns read left to right. Boxes settle beside the work they connect to, an arrow that skips a stage
    passes through the stages between its ends, and each arrow turns in the gutter after its source on a rail
    shared only by arrows of that source, so the picture keeps few bends and few crossings."""
    title = {t['id']: t['title'] for t in tasks}
    state = {t['id']: t['status'] for t in tasks}
    local = {t['id'] for t in tasks if not t.get('external')}
    _, order, chains = layout
    node_w, dummy_h, gap_node, gap_dummy, head, pad = 192, 8, 18, 8, 64, 24
    lines_of = {t['id']: wrap(t['title'], 23, 3) for t in tasks}
    node_h = 40 + 17 * max([len(lines) for lines in lines_of.values()] or [1])
    size = lambda n: node_h if n in title else dummy_h
    gap = lambda a, b: gap_node if (a in title or b in title) else gap_dummy
    left, right = {}, {}
    for chain in chains.values():
        for u, v in zip(chain, chain[1:]):
            right.setdefault(u, []).append(v)
            left.setdefault(v, []).append(u)
    top = {}
    for col in order:
        y = 0
        for k, n in enumerate(col):
            top[n] = y
            y += size(n) + (gap(n, col[k + 1]) if k + 1 < len(col) else 0)
    center = lambda n: top[n] + size(n) / 2

    def settle(col, wants):
        offsets, y = [], 0
        for k, n in enumerate(col):
            offsets.append(y)
            y += size(n) + (gap(n, col[k + 1]) if k + 1 < len(col) else 0)
        fitted = isotonic([wants.get(n, center(n)) - size(n) / 2 - offsets[k] for k, n in enumerate(col)])
        for k, n in enumerate(col):
            top[n] = fitted[k] + offsets[k]

    def wants_from(col, sides):
        found = {}
        for n in col:
            near = sorted(center(m) for side in sides for m in side.get(n, []))
            if near:
                mid = len(near) // 2
                found[n] = near[mid] if len(near) % 2 else (near[mid - 1] + near[mid]) / 2
        return found

    rounds = 6 if len(top) <= 400 else 2
    for _ in range(rounds):
        for col in order[1:]:
            settle(col, wants_from(col, (left,)))
        for col in reversed(order[:-1]):
            settle(col, wants_from(col, (right,)))
    for col in order:
        settle(col, wants_from(col, (left, right)))
    position = {n: (c, k) for c, col in enumerate(order) for k, n in enumerate(col)}

    def fits(n, y):
        c, k = position[n]
        col = order[c]
        if k > 0 and y < top[col[k - 1]] + size(col[k - 1]) + gap(col[k - 1], n):
            return False
        return not (k + 1 < len(col) and y + size(n) + gap(n, col[k + 1]) > top[col[k + 1]])

    for chain in sorted(chains.values(), key=len, reverse=True):
        inner = chain[1:-1]
        for anchor in ((center(chain[0]), center(chain[-1]), center(inner[0])) if inner else ()):
            if all(fits(n, anchor - dummy_h / 2) for n in inner):
                for n in inner:
                    top[n] = anchor - dummy_h / 2
                break
    low = min(top.values())
    for n in top:
        top[n] += head + pad - low
    height = max(top[n] + size(n) for n in top) + pad
    column_of = {n: c for c, col in enumerate(order) for n in col}
    outgoing, incoming = {}, {}
    for chain in chains.values():
        for u, v in zip(chain, chain[1:]):
            outgoing.setdefault(u, []).append(v)
            incoming.setdefault(v, []).append(u)

    def port(n, other, leaving):
        """A single-link side meets the other end level when the box allows it; shared sides use the middle."""
        own = outgoing.get(n, []) if leaving else incoming.get(n, [])
        if n in title and len(own) == 1 and len((incoming if leaving else outgoing).get(other, [])) <= 1:
            wanted = center(other) if other not in title else top[other] + node_h / 2
            if top[n] + 14 <= wanted <= top[n] + node_h - 14:
                return wanted
        return center(n)

    ends = {}
    for chain in chains.values():
        for u, v in zip(chain, chain[1:]):
            y1 = port(u, v, True)
            y2 = port(v, u, False)
            if u in title and v in title and abs(y1 - center(v)) < 0.5:
                y2 = y1
            if v in title and u in title and abs(y2 - center(u)) < 0.5:
                y1 = y2
            ends[(u, v)] = (y1, y2)
    gutters = {}
    for (u, v), (y1, y2) in ends.items():
        if abs(y1 - y2) >= 0.5:
            key = (u, y1, 'down' if y2 > y1 else 'up')
            gutters.setdefault(column_of[u], {}).setdefault(key, []).append(y2)
    widths = []
    for c in range(len(order)):
        rails = len(gutters.get(c, {}))
        step = 11 if rails <= 24 else max(3, 264 / rails)
        widths.append(max(62, (rails + 1) * step) if c < len(order) - 1 else 0)
    xs, x = [], pad
    for c in range(len(order)):
        xs.append(x)
        x += node_w + widths[c]
    width = x - (widths[-1] if widths else 0) + pad
    rail_x = {}
    for c, groups in gutters.items():
        ups = sorted((key for key in groups if key[2] == 'up'), key=lambda key: (key[1], min(groups[key])))
        downs = sorted((key for key in groups if key[2] == 'down'), key=lambda key: (-key[1], -max(groups[key])))
        ordered = ups + downs
        for k, key in enumerate(ordered):
            rail_x[(c, key)] = xs[c] + node_w + (k + 1) * widths[c] / (len(ordered) + 1)
    out = ['<svg class="flow-svg" viewBox="0 0 %d %d" width="%d" height="%d" role="group" aria-label="%s">'
           '<defs><marker id="arrow" viewBox="0 0 8 8" refX="7.4" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
           '<path class="arrowhead" d="M 0 0.6 L 8 4 L 0 7.4 z"/></marker><marker id="arrow-up" viewBox="0 0 8 8" refX="7.4" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
           '<path class="arrowhead-up" d="M 0 0.6 L 8 4 L 0 7.4 z"/></marker><marker id="arrow-down" viewBox="0 0 8 8" refX="7.4" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
           '<path class="arrowhead-down" d="M 0 0.6 L 8 4 L 0 7.4 z"/></marker></defs>' % (width, height, width, height, esc(ui['graph']))]
    for c, col in enumerate(order):
        done = sum(1 for n in col if n in local and state[n] == 'Complete')
        count = sum(1 for n in col if n in local)
        out.append('<g class="stage" data-stage="%d"><rect class="band" x="%.1f" y="0" width="%d" height="%d"/>'
                   '<text class="band-h" x="%.1f" y="27">%s</text><text class="band-c" x="%.1f" y="45">%s</text></g>' % (
                       c + 1, xs[c] - 12, node_w + 24, height, xs[c], esc(ui['stage'].format(n=c + 1)), xs[c],
                       esc(ui['stage_count'].format(done=done, total=count))))
    for (a, b), chain in chains.items():
        y_start = ends[(chain[0], chain[1])][0]
        points = [(xs[column_of[a]] + node_w, y_start)]
        for u, v in zip(chain, chain[1:]):
            y1, y2 = ends[(u, v)]
            c = column_of[u]
            if abs(y1 - y2) >= 0.5:
                rx = rail_x[(c, (u, y1, 'down' if y2 > y1 else 'up'))]
                points += [(rx, y1), (rx, y2)]
            if v in title:
                points.append((xs[column_of[v]], y2))
            else:
                points += [(xs[column_of[v]], y2), (xs[column_of[v]] + node_w, y2)]
        out.append('<path class="edge %s" data-from="%s" data-to="%s" d="%s" marker-end="url(#arrow)"/>' % (
            'met' if state[a] == 'Complete' else 'open', a, b, rounded_path(points)))
    for t in tasks:
        n = t['id']
        x, y = xs[column_of[n]], top[n]
        klass = STATE_CLASS.get(t['status'], 'draft')
        lines = lines_of[n]
        text = ''.join('<tspan x="%.1f" dy="%d">%s</tspan>' % (x + 14, 0 if k == 0 else 17, esc(line)) for k, line in enumerate(lines))
        if t.get('external'):
            label = '%s · %s · %s · %s' % (t['slug'], t['task_id'], t['title'], ui['states'].get(t['status'], t['status']))
            node = ('<g class="xnode s-%s" role="img" aria-label="%s"><title>%s</title><rect class="node-box" x="%.1f" y="%.1f" width="%d" height="%d"/>'
                    '<text class="nid" x="%.1f" y="%.1f">%s · %s</text><text class="nt" x="%.1f" y="%.1f">%s</text></g>' % (
                        klass, esc(label), esc(label), x, y, node_w, node_h, x + 14, y + 24, esc(t['slug']), esc(t['task_id']),
                        x + 14, y + 45, text))
            if t.get('href'):
                node = '<a class="xnode-link" href="%s" data-sibling="%s">%s</a>' % (esc(t['href']), esc(t['slug']), node)
            out.append(node)
            continue
        label = '%s · %s · %s' % (n, t['title'], ui['states'].get(t['status'], t['status']))
        out.append('<g class="node s-%s" data-task="%s" data-status="%s"%s tabindex="0" role="button" aria-label="%s"><title>%s</title>'
                   '<rect class="node-box" x="%.1f" y="%.1f" width="%d" height="%d"/><g class="glyph">%s</g>'
                   '<text class="nid" x="%.1f" y="%.1f">%s</text><text class="nt" x="%.1f" y="%.1f">%s</text></g>' % (
                       klass, n, esc(t['status']), ' data-live="true"' if n in live else '', esc(label), esc(label),
                       x, y, node_w, node_h, status_glyph(klass, x + node_w - 24, y + 14) +
                       ('<circle class="live-dot" cx="%.1f" cy="%.1f" r="4"/>' % (x + node_w - 40, y + 19) if n in live else ''),
                       x + 14, y + 24, n, x + 14, y + 45, text))
    out.append('</svg>')
    return ''.join(out)


def graph_nodes(tasks, externals=()):
    """The graph's nodes and their dependencies: the external nodes, then each local task with its local and sibling dependencies."""
    nodes = list(externals)
    for t in tasks:
        refs = [external_id(slug, ref) for slug, ref in t.get('sib_deps', [])]
        nodes.append(dict(t, deps=list(dict.fromkeys(list(t['deps']) + refs))))
    return nodes, {n['id']: n['deps'] for n in nodes}


def stage_list(tasks, stage, edges, ui, externals=(), critical=()):
    """The same stages as a reading list: each task with what it needs, for narrow screens and readers without the picture."""
    by_stage = {}
    for t in tasks:
        by_stage.setdefault(stage[t['id']], []).append(t)
    needs = {t['id']: sorted(set(t['deps']), key=lambda i: int(i.rsplit('-', 1)[1]))
             + ['%s · %s' % (slug, ref) for slug, ref in t.get('sib_deps', [])] for t in tasks}
    links = {e['id']: e['href'] for e in externals if e.get('href')}
    groups = []
    for number in sorted(by_stage):
        listed = by_stage[number]
        done = sum(1 for t in listed if t['status'] == 'Complete')
        rows = []
        for t in listed:
            klass = STATE_CLASS.get(t['status'], 'draft')
            need = ', '.join('<span class="nb">%s</span>' % i for i in needs[t['id']]) or esc(ui['nothing'])
            mark = '<span class="stage-task-crit">%s</span>' % esc(ui['critical_mark']) if t['id'] in critical else ''
            rows.append('<li><a class="stage-task s-%s" href="#task-%s" data-task="%s"%s><span class="glyph g-%s" aria-hidden="true"></span>'
                        '<span class="stage-task-id">%s</span><span class="stage-task-title">%s</span>'
                        '<span class="stage-task-state">%s</span>%s<span class="stage-task-needs">%s: %s</span></a></li>' % (
                            klass, t['id'], t['id'], ' data-critical="true"' if t['id'] in critical else '', klass, t['id'], esc(t['title']),
                            esc(ui['states'].get(t['status'], t['status'])), mark, esc(ui['needs']), need))
            for slug, ref in t.get('sib_deps', []):
                href = links.get(external_id(slug, ref))
                if href:
                    rows[-1] = rows[-1][:-len('</li>')] + '<a class="stage-sibling" href="%s" data-sibling="%s">%s</a></li>' % (
                        esc(href), esc(slug), esc(ui['sibling_open'].format(ref='%s · %s' % (slug, ref))))
        groups.append('<li class="stage-group"><p class="stage-head"><span>%s</span><span>%s</span></p><ol>%s</ol></li>' % (
            esc(ui['stage'].format(n=number + 1)), esc(ui['stage_count'].format(done=done, total=len(listed))), ''.join(rows)))
    return '<ol class="stage-list" aria-label="%s">%s</ol>' % (esc(ui['stage_list']), ''.join(groups))


def graph_none_section(ui):
    """The graph section of a Focused plan, which has no task board."""
    return ('<section class="sec flow" id="graph"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header></section>' % (
        esc(ui['graph']), esc(ui['graph_none'])))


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
        lines.append('  %s["%s"]:::external' % (xnodes[k], mermaid_label('%s · %s %s' % (e['slug'], e['task_id'], e['title']))))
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


def mermaid_tools(element, file_name, ui):
    """The Mermaid group beside a diagram's zoom tools: copy and download its text element."""
    return ('<div class="mermaid-tools" role="group" aria-label="%s" data-copied="%s" data-select="%s" data-downloaded="%s">'
            '<button type="button" class="tool" data-mermaid-copy="%s">%s</button>'
            '<button type="button" class="tool" data-mermaid-download="%s" data-file="%s">%s</button>'
            '<p class="mermaid-status" role="status"></p></div>') % (
        esc(ui['mermaid']), esc(ui['mermaid_copied']), esc(ui['mermaid_select']), esc(ui['mermaid_downloaded']),
        element, esc(ui['mermaid_copy']), element, file_name, esc(ui['mermaid_download']))


def mermaid_element(element, text):
    """The text element that holds one diagram's Mermaid text for the copy and download controls."""
    return '<script type="text/plain" id="%s">%s</script>' % (element, text)


LARGE_PLAN = 40
READABLE_SCALE = 0.91


def graph_section(tasks, present, stage, live, ui, externals=()):
    """The graph section of a Full plan: legend, canvas, inspector, flow toggle and the stage list. Above LARGE_PLAN tasks
    the stage list shows first and the diagram opens on request. The canvas carries the critical path and the fan-in
    bundles, which the page's script draws on the picture; without script the stage list and the task cards still list
    every dependency."""
    nodes, deps = graph_nodes(tasks, externals)
    ids = [n['id'] for n in nodes]
    edges = reduce_edges(ids, deps)
    layout = choose_layout(ids, stage, edges)
    critical = critical_path(tasks)
    large = len(tasks) > LARGE_PLAN
    legend = ''.join('<li><span class="glyph g-%s" aria-hidden="true"></span>%s</li>' % (
        STATE_CLASS.get(s, 'draft'), esc(ui['states'].get(s, s))) for s in present)
    legend += '<li><span class="line-mark met" aria-hidden="true"></span>%s</li><li><span class="line-mark open" aria-hidden="true"></span>%s</li>' % (
        esc(ui['legend_met']), esc(ui['legend_open']))
    return (
        '<section class="sec flow" id="graph"%s><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p>%s</header>'
        '<div class="canvas-bar"><ul class="legend" aria-label="%s">%s</ul><div class="canvas-tools">'
        '<button type="button" class="tool" id="clear-trace" hidden>%s</button><div class="zoom" role="group" aria-label="%s">'
        '<button type="button" class="tool" data-zoom="out" aria-label="%s">−</button><output class="zoom-level">100%%</output>'
        '<button type="button" class="tool" data-zoom="in" aria-label="%s">+</button><button type="button" class="tool" data-zoom="fit">%s</button></div>%s</div></div>%s'
        '<div class="flow-stage"><div class="map"><div class="gscroll canvas" tabindex="-1" data-readable="%s" data-critical="%s" data-bundles="%s" '
        'data-bundle-label="%s" role="region" aria-label="%s">%s</div></div>'
        '<aside class="inspector" id="flow-inspector" aria-live="polite" data-open="%s"><p class="inspector-empty">%s</p><div class="inspector-body" hidden></div></aside></div>'
        '<button type="button" class="tool flow-toggle" aria-expanded="false" data-show="%s" data-hide="%s"%s>%s</button>'
        '%s<p class="flow-note">%s %s</p></section>') % (
        ' data-large="true"' if large else '', esc(ui['graph']), esc(ui['graph_note']),
        '<p class="flow-large">%s</p>' % esc(ui['graph_large'].format(count=len(tasks))) if large else '',
        esc(ui['legend']), legend, esc(ui['clear']), esc(ui['zoom']), esc(ui['zoom_out']),
        esc(ui['zoom_in']), esc(ui['fit']), mermaid_tools('plan-view-mermaid-tasks', 'tasks.mmd', ui), mermaid_element('plan-view-mermaid-tasks', mermaid_tasks(tasks, externals)),
        READABLE_SCALE, ' '.join(critical), esc(json.dumps(layout[3], separators=(',', ':'))), esc(ui['bundle']), esc(ui['graph']),
        graph_svg(nodes, layout[:3], live, ui), esc(ui['inspector_open']), esc(ui['inspector_empty']),
        esc(ui['show_diagram']), esc(ui['hide_diagram']), '' if large else ' hidden', esc(ui['show_diagram']),
        stage_list(tasks, layout[0], edges, ui, externals, critical), esc(ui['graph_reduced']), esc(ui['stage_note']))


def critical_path(tasks):
    """The longest chain of unfinished tasks, each needing the one before, that ends at an unfinished task no unfinished
    task needs; a tie goes to the earlier task in task order, at the end and at each step back. Empty when every task
    is complete."""
    open_ids = [t['id'] for t in sorted(tasks, key=task_order) if t['status'] != 'Complete']
    rank = {i: k for k, i in enumerate(open_ids)}
    needs = {t['id']: sorted((d for d in t['deps'] if d in rank), key=rank.get) for t in tasks if t['id'] in rank}
    longest = {}

    def chain(i):
        if i not in longest:
            longest[i] = max((chain(d) for d in needs[i]), key=len, default=[]) + [i]
        return longest[i]

    needed = {d for i in open_ids for d in needs[i]}
    return max((chain(i) for i in open_ids if i not in needed), key=len, default=[])


def load_map_recipe(template_path):
    """Import the architecture-map script that sits beside this script; return its namespace."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import architecture_map
    return vars(architecture_map)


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
        tasks = {}
        raw_tasks = data.get('tasks', {})
        if isinstance(raw_tasks, dict):
            for ident, text in raw_tasks.items():
                if re.fullmatch(r'(?:[^:\s]+:)?T-\d+', ident) and _summary_text(text):
                    tasks[ident] = _summary_text(text)
        milestones = {}
        raw_milestones = data.get('milestones', {})
        if isinstance(raw_milestones, dict):
            for ident, text in raw_milestones.items():
                if _summary_text(text):
                    milestones[ident] = _summary_text(text)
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
                    curated.append(dict(text=text, date=date))
        return dict(title=_summary_text(data.get('title')), kicker=_summary_text(data.get('kicker')),
                    objective=_summary_text(data.get('objective')), outcomes=outcomes, tasks=tasks, milestones=milestones,
                    now=_summary_text(data.get('now')), next=next_items, owner=owner_items, decisions=curated,
                    as_of=_summary_text(data.get('as_of')), board_states=_board_states(data.get('board_states')))
    return None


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


SUMMARY_KEYS = {'': frozenset('schema title kicker objective outcomes tasks milestones now next you decisions as_of board_states'.split())}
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


def rel3(rel):
    return (rel[0], rel[1], rel[2] if len(rel) > 2 else '')


def arch_marks(changes):
    marks = {}
    for change in changes:
        mark = marks.setdefault(change['id'], dict(op='change', tasks=[], states=[], lines=[]))
        if change['op'] == 'add':
            mark['op'] = 'add'
        mark['tasks'].append(change['task'])
        mark['states'].append(change['state'])
        if change.get('text'):
            mark['lines'].append((change['task'], change['text']))
    return marks


def task_refs(ids):
    """Task ids joined by commas, each in its own span that never breaks inside the id."""
    return ', '.join('<span class="tid">%s</span>' % esc(ident) for ident in ids)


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


def arch_badges(cid, marks, stale_ids, ui):
    out = []
    if cid in marks:
        out.append('<span class="abadge %s">%s</span>' % (marks[cid]['op'], esc(ui['a_new'] if marks[cid]['op'] == 'add' else ui['a_change'])))
        out.append('<span class="abadge plain">%s</span>' % task_refs(sorted(set(marks[cid]['tasks']))))
        out.append('<span class="abadge plain">%s</span>' % esc(ui['a_planned'] if 'planned' in marks[cid]['states'] else ui['a_done']))
    if cid in stale_ids:
        out.append('<span class="abadge old">%s</span>' % esc(ui['a_stale']))
    return ''.join(out)


def arch_attrs(cid, rels, marks, stale_ids):
    related = sorted({b if a == cid else a for a, b, _ in rels if cid in (a, b)})
    relation_types = [dict(**{'from': a, 'to': b, 'label': label}) for a, b, label in rels if cid in (a, b)]
    return 'data-cid="%s" data-rel="%s" data-rel-types="%s"%s%s' % (
        esc(cid), esc(json.dumps(related)), esc(json.dumps(relation_types, ensure_ascii=False, separators=(',', ':'))),
        ' data-change="%s"' % marks[cid]['op'] if cid in marks else '',
        ' data-stale="true"' if cid in stale_ids else '')


def arch_component_kind(comp):
    """Describe the recorded artifact format; do not infer an unrecorded runtime role."""
    sources = comp.get('sources', [])
    title = comp.get('title', '').lower()
    if sources and all('/guides/' in source and source.endswith('.md') for source in sources):
        return 'guide'
    if sources and all('.tmpl.md' in source for source in sources):
        return 'template'
    if sources and all(source.endswith('.md') for source in sources):
        return 'document'
    if sources and all(source.endswith('.py') for source in sources):
        return 'tool'
    if sources and all(source.endswith('.json') for source in sources):
        return 'data'
    if sources and all(source.endswith(('.yml', '.yaml')) for source in sources):
        return 'workflow'
    if sources and all(source.endswith('/') for source in sources):
        return 'package'
    if sources:
        return 'mixed'
    if 'capability' in title or 'capacidad' in title:
        return 'capability'
    if 'page' in title or 'view' in title or 'página' in title or 'vista' in title:
        return 'page'
    return 'component'


def change_lines(mark, ui):
    """The list of each task's change line for a component that more than one delta entry touches, else ''."""
    if not mark or len(mark['tasks']) < 2:
        return ''
    return '<ul class="component-changes" aria-label="%s">%s</ul>' % (esc(ui['a_change_lines']), ''.join(
        '<li>%s %s</li>' % (task_refs([task]), esc(text)) for task, text in mark['lines']))


def arch_cards(shown, groups, comps, rels, marks, stale_ids, pic, ui):
    out = []
    for index, group in enumerate(groups, 1):
        here = [cid for cid in shown if comps[cid]['group'] == group['id']]
        if not here:
            continue
        cards = []
        for cid in here:
            comp = comps[cid]
            kind = arch_component_kind(comp)
            uses = ['%s → %s' % (esc(label), esc(comps[to]['title'])) for a, to, label in rels if a == cid]
            used = ['%s ← %s' % (esc(label), esc(comps[a]['title'])) for a, to, label in rels if to == cid]
            cards.append(
                '<article class="acard" data-pic="%s" %s data-kind="%s" data-group="%s" tabindex="0" role="button" aria-label="%s">'
                '<p class="component-kicker">%s</p><h5>%s</h5><div class="abadges">%s</div>'
                '<p class="component-role"><span class="visually-hidden">%s: </span>%s</p>%s'
                '<p class="component-counts"><span>%s <b>%d</b></span><span>%s <b>%d</b></span></p>'
                '<details class="component-source"><summary>%s</summary>%s%s<p class="asrc"><b>%s</b>: %s</p></details></article>' % (
                    pic, arch_attrs(cid, rels, marks if pic == 'after' else {}, stale_ids), kind, esc(group['title']), esc(comp['title']),
                    esc(ui['a_types'][kind]), esc(comp['title']), arch_badges(cid, marks if pic == 'after' else {}, stale_ids, ui),
                    esc(ui['a_role']), esc(comp.get('text', '')), change_lines(marks.get(cid) if pic == 'after' else None, ui),
                    esc(ui['a_in']), len(used), esc(ui['a_out']), len(uses), esc(ui['a_detail']),
                    '<p class="arel"><b>%s</b>: %s</p>' % (esc(ui['a_uses']), '; '.join(uses)) if uses else '',
                    '<p class="arel"><b>%s</b>: %s</p>' % (esc(ui['a_used']), '; '.join(used)) if used else '',
                    esc(ui['a_sources']), ', '.join('<code>%s</code>' % esc(src) for src in comp.get('sources', [])) or '–'))
        out.append('<div class="agroup"><div class="agroup-meta"><span class="agroup-index">%02d</span><h4>%s</h4><span>%s</span></div>'
                   '<div class="acards">%s</div></div>' % (
                       index, esc(group['title']), esc(ui['a_group_count'].format(count=len(here))), ''.join(cards)))
    return ''.join(out)


def label_width(text):
    return 10 + 5.9 * len(text)


def short_label(text, limit=30):
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def arch_svg(shown, groups, comps, rels, marks, stale_ids, fresh, pic, ui):
    """Boxes in group columns. Every arrow leaves its source from a port of its own, turns on a rail of its own in a
    gutter between columns, or on a lane of its own above the columns when it skips a column, and ends at a port of
    its own: no two arrows share a point or a line, and none passes behind a box. Its words sit beside its source,
    in a lane of the gutter kept free of rails."""
    group_list = [g for g in groups if any(comps[cid]['group'] == g['id'] for cid in shown)]
    columns = [[cid for cid in shown if comps[cid]['group'] == g['id']] for g in group_list]
    count = len(columns)
    node_w, min_h, port_gap, gap_y, head, pad, step = 212, 64, 15, 18, 76, 14, 12
    if not count:
        return '<svg viewBox="0 0 12 12" width="12" height="12" role="group" aria-label="%s"></svg>' % esc(ui['a_diagram'])
    col_of = {cid: k for k, column in enumerate(columns) for cid in column}
    near = {cid: [] for cid in col_of}
    for a, b, _ in rels:
        near[a].append(b)
        near[b].append(a)
    where_rank = {cid: (j + .5) / len(column) for column in columns for j, cid in enumerate(column)}
    for _ in range(4):
        for k, column in enumerate(columns):
            keep = {cid: j for j, cid in enumerate(column)}

            def pull(cid, k=k, keep=keep):
                others = [where_rank[o] for o in near[cid] if col_of[o] != k]
                return (sum(others) / len(others) if others else where_rank[cid], keep[cid])
            column.sort(key=pull)
            for j, cid in enumerate(column):
                where_rank[cid] = (j + .5) / len(column)
    plan = []
    load = [0] * (count + 1)
    for k, (a, b, label) in enumerate(rels):
        ca, cb = col_of[a], col_of[b]
        if ca < cb:
            item = dict(out='R', into='L', ge=ca + 1, gt=cb)
        elif ca > cb:
            item = dict(out='L', into='R', ge=ca, gt=cb + 1)
        else:
            item = dict(out='R', into='R', ge=ca + 1, gt=ca + 1)
        item.update(a=a, b=b, label=label, k=k)
        plan.append(item)
        if item['ge'] == item['gt']:
            load[item['ge']] += 1
        else:
            load[item['ge']] += 1
            load[item['gt']] += 1
    for item in plan:
        if col_of[item['a']] == col_of[item['b']]:
            c = col_of[item['a']]
            side, gutter = ('L', c) if load[c] < load[c + 1] else ('R', c + 1)
            load[item['ge']] -= 1
            load[gutter] += 1
            item.update(out=side, into=side, ge=gutter, gt=gutter)
    for item in plan:
        item['far'] = item['ge'] != item['gt']
    sides = {}
    for item in plan:
        sides.setdefault((item['a'], item['out']), []).append((item['k'], 'from'))
        sides.setdefault((item['b'], item['into']), []).append((item['k'], 'to'))
    height = {cid: max(min_h, (max(len(sides.get((cid, 'L'), [])), len(sides.get((cid, 'R'), []))) + 1) * port_gap) for cid in col_of}
    tall = max(sum(height[cid] for cid in column) + gap_y * (len(column) - 1) for column in columns)
    far = sorted((item for item in plan if item['far']), key=lambda i: (i['ge'], i['gt'], i['k']))
    channel = (len(far) + 1) * step + 6 if far else 0
    top = {}
    for column in columns:
        y = channel + head + pad
        for cid in column:
            top[cid] = y
            y += height[cid] + gap_y
    by_k = {item['k']: item for item in plan}

    def other_end(k, role):
        item = by_k[k]
        if item['far']:
            return -1e6
        cid = item['b'] if role == 'from' else item['a']
        return top[cid] + height[cid] / 2

    slot = {}
    for (cid, side), listed in sides.items():
        ordered = sorted(listed, key=lambda u: (other_end(*u), u[0], u[1]))
        for n, key in enumerate(ordered):
            slot[key] = top[cid] + (n + 1) * height[cid] / (len(ordered) + 1)
    stubs = {}
    for item in plan:
        stubs.setdefault(item['ge'], []).append((item['k'], 'from', item['a']))
        stubs.setdefault(item['gt'], []).append((item['k'], 'to', item['b']))
    for listed in stubs.values():
        previous = None
        for k, role, cid in sorted(listed, key=lambda u: (slot[(u[0], u[1])], u[0], u[1])):
            if previous is not None and slot[(k, role)] < previous + 3:
                slot[(k, role)] = min(previous + 3, top[cid] + height[cid] - 2)
            previous = slot[(k, role)]
    lane_left, lane_right = [0] * (count + 1), [0] * (count + 1)
    for item in plan:
        words = label_width(short_label(item['label']))
        if item['out'] == 'R':
            lane_left[item['ge']] = max(lane_left[item['ge']], words)
        else:
            lane_right[item['ge']] = max(lane_right[item['ge']], words)
    rails = {}
    for item in plan:
        rails.setdefault(item['ge'], []).append((item['k'], 'ge'))
        if item['far']:
            rails.setdefault(item['gt'], []).append((item['k'], 'gt'))
    rail_w = [max(28 if 0 < g < count else 12, (len(rails.get(g, [])) + 1) * step) for g in range(count + 1)]
    gutter_w = [lane_left[g] + rail_w[g] + lane_right[g] for g in range(count + 1)]
    gutter_x = []
    x = 6
    for g in range(count + 1):
        gutter_x.append(x)
        x += gutter_w[g] + (node_w + 2 * pad if g < count else 0)
    total_w = x + 6
    total_h = channel + head + pad + tall + pad
    left_x = {cid: gutter_x[col_of[cid]] + gutter_w[col_of[cid]] + pad for cid in col_of}

    def stub_side(item, which):
        """Which side of the gutter a rail's horizontal part touches, and at what height."""
        if which == 'ge':
            return ('left' if item['out'] == 'R' else 'right'), slot[(item['k'], 'from')]
        return ('left' if item['into'] == 'R' else 'right'), slot[(item['k'], 'to')]

    rail_x = {}
    for g, listed in rails.items():
        loops_left, loops_right, ups, downs = [], [], [], []
        for k, which in listed:
            item = by_k[k]
            if not item['far']:
                y1, y2 = slot[(k, 'from')], slot[(k, 'to')]
                if item['out'] == item['into']:
                    (loops_left if item['out'] == 'R' else loops_right).append((abs(y2 - y1), k, which))
                    continue
                y_left, y_right = (y1, y2) if item['out'] == 'R' else (y2, y1)
            else:
                side, y = stub_side(item, which)
                y_left, y_right = (y, -1e6) if side == 'left' else (-1e6, y)
            (downs if y_right > y_left else ups).append(((y_left, y_right), k, which))
        ordered = [(k, w) for _, k, w in sorted(loops_left)]
        ordered += [(k, w) for _, k, w in sorted(ups, key=lambda u: (u[0][0], u[0][1], u[1]))]
        ordered += [(k, w) for _, k, w in sorted(downs, key=lambda u: (-u[0][0], -u[0][1], u[1]))]
        ordered += [(k, w) for _, k, w in sorted(loops_right, reverse=True)]
        start = gutter_x[g] + lane_left[g]
        for n, key in enumerate(ordered):
            rail_x[key] = start + (n + 1) * rail_w[g] / (len(ordered) + 1)
    lane = {item['k']: channel - (n + 1) * step for n, item in enumerate(far)}
    out = ['<svg viewBox="0 0 %d %d" width="%d" height="%d" role="group" aria-label="%s"><defs><marker id="arrow-%s" viewBox="0 0 8 8" refX="7.4" refY="4" '
           'markerWidth="7" markerHeight="7" orient="auto"><path class="arrowhead" d="M 0 0.6 L 8 4 L 0 7.4 z"/></marker>'
           '<marker id="arrow-on-%s" viewBox="0 0 8 8" refX="7.4" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path class="arrowhead-on" d="M 0 0.6 L 8 4 L 0 7.4 z"/></marker></defs>' % (
               total_w, total_h, total_w, total_h, esc(ui['a_diagram']), pic, pic)]
    for k, column in enumerate(columns):
        group = group_list[k]
        band_x = gutter_x[k] + gutter_w[k]
        out.append('<rect class="band" data-band="%d" x="%.1f" y="%d" width="%d" height="%d"><title>%s</title></rect>' % (
            k % 4, band_x, channel, node_w + 2 * pad, total_h - channel, esc(group['title'])))
        group_title = ''.join('<tspan x="%.1f" dy="%d">%s</tspan>' % (band_x + pad, 0 if index == 0 else 18, esc(line))
                              for index, line in enumerate(wrap(group['title'], 26, 2)))
        out.append('<text class="agroup-head" x="%.1f" y="%d">%s</text><text class="agroup-count" x="%.1f" y="%d">%s</text>' % (
            band_x + pad, channel + 28, group_title, band_x + pad, channel + 66, esc(ui['a_group_count'].format(count=len(column)))))
    labels = []
    for item in plan:
        a, b, k = item['a'], item['b'], item['k']
        start = (left_x[a] + (node_w if item['out'] == 'R' else 0), slot[(k, 'from')])
        end = (left_x[b] + (node_w if item['into'] == 'R' else 0), slot[(k, 'to')])
        if item['far']:
            points = [start, (rail_x[(k, 'ge')], start[1]), (rail_x[(k, 'ge')], lane[k]), (rail_x[(k, 'gt')], lane[k]),
                      (rail_x[(k, 'gt')], end[1]), end]
        else:
            points = [start, (rail_x[(k, 'ge')], start[1]), (rail_x[(k, 'ge')], end[1]), end]
        path = 'M%.1f %.1f' % points[0] + ''.join(' L%.1f %.1f' % p for p, q in zip(points[1:], points) if p != q)
        out.append('<path class="aedge%s" data-from="%s" data-to="%s" d="%s" marker-end="url(#arrow-%s)"><title>%s</title></path>' % (
            ' new' if (a, b, item['label']) in fresh else '', esc(a), esc(b), path, pic,
            esc('%s → %s: %s' % (comps[a]['title'], comps[b]['title'], item['label']))))
        if item['out'] == 'R':
            spot = (start[0] + 7, start[1] - 4, 'start')
        else:
            spot = (start[0] - 7, start[1] - 4, 'end')
        labels.append('<text class="aelabel" data-from="%s" data-to="%s" x="%.1f" y="%.1f" text-anchor="%s">%s</text>' % (
            esc(a), esc(b), spot[0], spot[1], spot[2], esc(short_label(item['label']))))
    for cid in shown:
        x, y, h = left_x[cid], top[cid], height[cid]
        comp = comps[cid]
        kind = arch_component_kind(comp)
        lines = wrap(comp['title'], 24, 2)
        text = ''.join('<tspan x="%.1f" dy="%d">%s</tspan>' % (x + 14, 0 if k == 0 else 17, esc(line)) for k, line in enumerate(lines))
        tag = ''
        if cid in stale_ids:
            tag = ui['a_stale']
        elif pic == 'after' and cid in marks:
            tag = ui['a_new'] if marks[cid]['op'] == 'add' else ui['a_change']
        caption = '%s. %s. %s' % (comp['title'], ui['a_types'][kind], comp.get('text', ''))
        badge = ''
        if tag:
            tag_w = 12 + 6.4 * len(tag)
            badge = '<g class="anode-tag"><rect x="%.1f" y="%.1f" width="%.1f" height="16"/><text x="%.1f" y="%.1f">%s</text></g>' % (
                x + node_w - tag_w, y, tag_w, x + node_w - tag_w / 2, y + 11.5, esc(tag.upper()))
        out.append('<g class="anode" %s data-kind="%s" tabindex="0" role="button" aria-label="%s"><title>%s</title>'
                   '<rect x="%.1f" y="%.1f" width="%d" height="%d"/>%s'
                   '<text class="component-kicker" x="%.1f" y="%.1f">%s</text><text class="component-note ant" x="%.1f" y="%.1f">%s</text></g>' % (
                       arch_attrs(cid, rels, marks if pic == 'after' else {}, stale_ids), kind, esc(caption), esc(caption),
                       x, y, node_w, h, badge, x + 14, y + 22, esc(ui['a_types'][kind].upper()), x + 14, y + 42, text))
    out += labels
    out.append('</svg>')
    return ''.join(out)


def arch_relation_guide(rels, comps, ui):
    rows = []
    for source, target, label in rels:
        rows.append('<li class="arel-row" data-from="%s" data-to="%s"><span class="arel-from">%s</span> '
                    '<span class="arel-label">%s</span> <span class="arel-arrow" aria-hidden="true">→</span> '
                    '<span class="arel-to">%s</span></li>' % (
                        esc(source), esc(target), esc(comps[source].get('title') or source), esc(label),
                        esc(comps[target].get('title') or target)))
    summary = ui['a_rel_all'].format(count=len(rels))
    return ('<div class="arel-guide"><h4 class="arel-heading">%s</h4><p class="arel-hint">%s</p>'
            '<p class="arel-summary" data-all="%s" data-focus="%s" aria-live="polite">%s</p>'
            '<ul class="arel-list" tabindex="0" aria-label="%s">%s</ul>%s</div>') % (
                esc(ui['a_rel_heading']), esc(ui['a_rel_hint']), esc(summary), esc(ui['a_rel_focus']),
                esc(summary), esc(ui['a_rel_list']), ''.join(rows),
                '<p class="arel-empty">%s</p>' % esc(ui['a_rel_empty']) if not rows else '')


def arch_section(mapm, base, delta, scope, root, ui):
    """The Before and after section, and the island's map object. Assumes the delta passed validate."""
    later = mapm['after'](base, delta)
    changes = delta.get('changes', [])
    for line in first_descriptions(later, changes):
        print(line, file=sys.stderr)
    changed = sorted({c['id'] for c in changes})
    base_ids = sorted(c['id'] for c in base['components'])
    after_ids = sorted(c['id'] for c in later['components'])
    if scope == 'changed':
        after_ids = [i for i in mapm['neighbors'](later, changed) if i in set(after_ids)]
        today_ids = [i for i in after_ids if i in set(base_ids)]
    else:
        today_ids = base_ids
    stale_ids = set(mapm['stale'](base, root)) & set(today_ids)
    island = dict(today=today_ids, after=after_ids, changed=changed, stale=sorted(stale_ids))
    head = '<header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header>' % (esc(ui['a_title']), esc(ui['a_note']))
    if scope == 'changed' and not changes:
        return '<section class="sec" id="architecture" data-map="shown">%s<p class="anote">%s</p></section>' % (head, esc(ui['a_nochange'])), island
    marks = arch_marks(changes)
    fresh = {rel3(r) for c in changes for r in c.get('relations', [])}
    added = sorted({c['id'] for c in changes if c['op'] == 'add'})
    edited = sorted({c['id'] for c in changes if c['op'] != 'add'} - set(added))
    groups = base['groups']
    pictures = [('today', base, today_ids)] + ([('after', later, after_ids)] if changes else [])
    parts = []
    for pic, source, shown in pictures:
        comps = {c['id']: c for c in source['components']}
        shown_set = set(shown)
        rels = [rel3(r) for r in source.get('relations', []) if r[0] in shown_set and r[1] in shown_set]
        picture_added, picture_edited = (added, edited) if pic == 'after' else ([], [])
        mermaid_text = mermaid_architecture(groups, comps, shown, rels, picture_added, picture_edited)
        parts.append(
            '<div class="arch-pic" data-pic="%s"><div class="arch-pic-head"><h3>%s</h3><span>%s</span></div>'
            '<div class="apanel" data-view="cards">%s</div>'
            '<div class="apanel" data-view="diagram"><div class="canvas-bar"><p>%s</p><div class="zoom" role="group" aria-label="%s">'
            '<button type="button" class="tool" data-zoom="out" aria-label="%s">−</button><output class="zoom-level">100%%</output>'
            '<button type="button" class="tool" data-zoom="in" aria-label="%s">+</button><button type="button" class="tool" data-zoom="fit">%s</button></div>%s</div>%s'
            '<div class="ascroll canvas" tabindex="0" role="region" aria-label="%s">%s</div></div>%s</div>' % (
                pic, esc(ui['a_today'] if pic == 'today' else ui['a_after']), esc(ui['a_rel_all'].format(count=len(rels))),
                arch_cards(shown, groups, comps, rels, marks, stale_ids, pic, ui),
                esc(ui['a_diagram_help']), esc(ui['zoom']), esc(ui['zoom_out']), esc(ui['zoom_in']), esc(ui['fit']),
                mermaid_tools('plan-view-mermaid-' + pic, 'architecture-%s.mmd' % pic, ui), mermaid_element('plan-view-mermaid-' + pic, mermaid_text),
                esc(ui['a_diagram']), arch_svg(shown, groups, comps, rels, marks, stale_ids, fresh, pic, ui),
                arch_relation_guide(rels, comps, ui)))
    tabs = ('<div class="atabs segmented" role="tablist" aria-label="%s"><button type="button" role="tab" class="seg" data-view="cards" aria-selected="true">%s</button>'
            '<button type="button" role="tab" class="seg" data-view="diagram" aria-selected="false">%s</button></div>') % (
               esc(ui['a_views']), esc(ui['a_cards']), esc(ui['a_diagram']))
    switch = ''
    if changes:
        switch = ('<div class="apics segmented" role="radiogroup" aria-label="%s"><button type="button" role="radio" class="seg" data-pic="today" aria-checked="false">%s</button>'
                  '<button type="button" role="radio" class="seg" data-pic="after" aria-checked="true">%s</button></div>') % (
                     esc(ui['a_pics']), esc(ui['a_today']), esc(ui['a_after']))
    later_comps = {c['id']: c for c in later['components']}
    change_rows = ''.join(
        '<li><span class="abadge %s">%s</span><span class="change-title">%s</span><span class="change-tasks">%s</span></li>' % (
            'add' if cid in added else 'change', esc(ui['a_new'] if cid in added else ui['a_change']), esc(later_comps[cid]['title']),
            task_refs(sorted({c['task'] for c in changes if c['id'] == cid})))
        for cid in added + edited if cid in later_comps)
    figures = ('<dl class="arch-figures"><div><dt>%s</dt><dd>%d</dd></div><div><dt>%s</dt><dd>%d</dd></div>'
               '<div><dt>%s</dt><dd>%d</dd></div><div><dt>%s</dt><dd>%d</dd></div></dl>') % (
                   esc(ui['a_count']), len(after_ids), esc(ui['a_changes']), len(added) + len(edited), esc(ui['a_new']), len(added),
                   esc(ui['a_change']), len(edited))
    notes = [ui['a_whole'] if scope == 'all' else ui['a_changed_only']]
    if not changes:
        notes.append(ui['a_nochange'])
    want, have = delta.get('base_revision'), base.get('verified_at', {}).get('revision')
    if want and have and want != have:
        notes.append(ui['a_mismatch'].format(have=have, want=want))
    project = '<div class="arch-project"><h3>%s</h3><p>%s</p></div>' % (esc(base.get('project', '')), esc(base.get('summary', '')))
    changes_html = ('<div class="arch-changes"><h3>%s</h3><ul>%s</ul></div>' % (esc(ui['a_changes_title']), change_rows)) if change_rows else ''
    legend = ('<ul class="arch-legend" aria-label="%s"><li><i class="legend-mark new" aria-hidden="true"></i>%s</li>'
              '<li><i class="legend-mark change" aria-hidden="true"></i>%s</li><li><i class="legend-mark old" aria-hidden="true"></i>%s</li></ul>') % (
                  esc(ui['architecture_legend']), esc(ui['a_new']), esc(ui['a_change']), esc(ui['a_stale']))
    html_out = ('<section class="sec" id="architecture" data-map="shown">%s<div class="arch-intro">%s%s%s</div>'
                '<div class="arch-bar">%s%s%s</div><p class="anote">%s</p>%s'
                '<aside class="lens" id="architecture-lens" aria-label="%s" data-in="%s" data-out="%s" data-none="%s" hidden>'
                '<header class="lens-head"><p class="lens-kicker">%s</p><button type="button" class="tool lens-close">%s</button></header>'
                '<div class="lens-body" aria-live="polite"></div><p class="lens-hint">%s</p></aside></section>') % (
        head, project, figures, changes_html, switch, tabs, legend, esc(' '.join(notes)), ''.join(parts),
        esc(ui['a_lens']), esc(ui['a_in']), esc(ui['a_out']), esc(ui['a_lens_none']), esc(ui['a_lens']), esc(ui['close']), esc(ui['a_lens_hint']))
    return html_out, island


def arch_none(ui):
    return '<section class="sec" id="architecture" data-map="none"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header></section>' % (
        esc(ui['a_title']), esc(ui['a_none']))


def title_block(tasks, reqs, cover, decisions, working, fields, focused, stamp, method, ui):
    """The hero's title block: the progress figure, a strip with one cell per task and the plan's vital counts."""
    cells = []
    if focused:
        figure = '<p class="tb-figure"><b>%d</b><span>%s</span></p>' % (len(reqs), esc(ui['st_reqs']))
        state = fields.get('state', '')
        strip = '<p class="tb-note">%s</p>' % esc(ui['summary_focused'].format(reqs=len(reqs)))
        if state:
            strip += '<p class="tb-state"><span class="tb-k">%s</span> %s</p>' % (esc(ui['state']), esc(state))
        cells = [(ui['st_checks'], str(sum(1 for v in reqs.values() if v[1]))), (ui['st_dec'], str(len(decisions))),
                 (ui['st_open'], str(len(working)))]
    else:
        done = sum(1 for t in tasks if t['status'] == 'Complete')
        figure = '<p class="tb-figure"><b>%d</b><span class="tb-of">/%d</span><span>%s</span></p>' % (done, len(tasks), esc(ui['tb_tasks']))
        marks = ''.join('<a class="tb-cell s-%s" href="#task-%s" data-task="%s" title="%s" tabindex="-1"><span class="visually-hidden">%s</span></a>' % (
            STATE_CLASS.get(t['status'], 'draft'), t['id'], t['id'],
            esc('%s · %s · %s' % (t['id'], t['title'], ui['states'].get(t['status'], t['status']))),
            esc('%s %s' % (t['id'], ui['states'].get(t['status'], t['status'])))) for t in tasks)
        counts = {}
        for t in tasks:
            counts[t['status']] = counts.get(t['status'], 0) + 1
        states = ''.join('<li><span class="glyph g-%s" aria-hidden="true"></span>%s <b>%d</b></li>' % (
            STATE_CLASS.get(s, 'draft'), esc(ui['states'].get(s, s)), counts[s]) for s in DEFAULT_STATES + sorted(set(counts) - set(DEFAULT_STATES)) if s in counts)
        strip = '<div class="tb-strip" role="list" aria-label="%s" style="--cells:%d">%s</div><ul class="tb-states">%s</ul>' % (
            esc(ui['tb_strip']), max(1, min(len(tasks), 24)), marks.replace('<a class="tb-cell', '<a role="listitem" class="tb-cell'), states)
        covered = sum(1 for r in cover if cover[r])
        cells = ([(ui['st_cov'], '%d / %d' % (covered, len(reqs)))] if reqs else []) + [(ui['st_dec'], str(len(decisions))), (ui['st_open'], str(len(working)))]
    cells.append((ui['built'], stamp))
    grid = ''.join('<div class="tb-cell-k"><dt>%s</dt><dd>%s</dd></div>' % (esc(k), esc(v)) for k, v in cells)
    return ('<aside class="title-block" aria-label="%s"><p class="tb-label">%s</p>%s%s<dl class="tb-grid">%s</dl>'
            '<p class="tb-method">%s</p></aside>') % (esc(ui['progress']), esc(ui['progress']), figure, strip, grid,
                                                      esc('%s %s' % (ui['tb_method'], method) if method.startswith('Tackle ') else method))


def status_section(summary, export_summary, fields, tasks, focused, snapshot, working_html, title, plan, ui, stale_prose=''):
    """Where the plan stands: the current narrative, what needs the owner, what is done and open, and the raw snapshot."""
    counts = {}
    for task in tasks:
        counts[task['status']] = counts.get(task['status'], 0) + 1
    done, total = counts.get('Complete', 0), len(tasks)
    if tasks:
        headline = counted(ui, 'mission_complete', total, done=done, total=total)
        if total - done:
            headline += ' ' + counted(ui, 'mission_remaining', total - done)
    else:
        headline = ui['mission_no_board']
    progress = export_summary.get('progress', {}) if export_summary else {}
    achievements, open_work = progress.get('achievements', []), progress.get('open_work', [])
    next_steps = progress.get('next', []) or (summary['next'] if summary and summary.get('next') else [])
    lead = []
    if stale_prose:
        lead.append('<p class="status-stale" role="note">%s</p>' % esc(ui['stale_prose'].format(as_of=stale_prose)))
    if summary and summary.get('now'):
        lead.append('<p class="status-now"><span class="status-k">%s</span>%s</p>' % (esc(ui['now']), esc(summary['now'])))
    chain = critical_path(tasks)
    if chain:
        titles = {t['id']: t['title'] for t in tasks}
        lead.append('<p class="status-critical"><span class="status-k">%s</span>%s</p>' % (esc(ui['critical']), esc(ui['critical_line'].format(
            next=chain[0], title=titles[chain[0]], count=len(chain), chain=' → '.join(chain)))))
    if summary and summary.get('owner'):
        lead.append('<div class="status-you"><h3>%s</h3><ul>%s</ul></div>' % (
            esc(ui['owner']), ''.join('<li>%s</li>' % esc(item) for item in summary['owner'])))
    blocks = []
    if achievements:
        blocks.append('<div class="status-block"><h3>%s</h3><ul class="status-list">%s</ul></div>' % (
            esc(ui['mission_achievements']), ''.join('<li><b>%s</b><span>%s</span></li>' % (esc(i['title']), esc(i['text'])) for i in achievements)))
    if open_work:
        blocks.append('<div class="status-block is-open"><h3>%s</h3><ul class="status-list">%s</ul></div>' % (
            esc(ui['mission_open_work']), ''.join('<li><b>%s</b><span>%s</span></li>' % (esc(i['title']), esc(i['text'])) for i in open_work)))
    if next_steps:
        blocks.append('<div class="status-block"><h3>%s</h3><ol class="status-steps">%s</ol></div>' % (
            esc(ui['mission_next']), ''.join('<li>%s</li>' % esc(item) for item in next_steps)))
    raw = snapshot or fields.get('state', '') or ui['snapshot_none']
    purpose = (summary.get('objective') if summary else '') or objective_of(plan)
    raw_details = ('<details class="snapshot-source"><summary>%s</summary><p class="mission-purpose"><b>%s</b>: %s</p>'
                   '<pre class="snap">%s</pre></details>') % (esc(ui['mission_raw_snapshot']), esc(ui['mission_purpose']), esc(purpose), esc(raw))
    return ('<section class="sec status" id="snapshot"><header class="sec-head"><h2>%s</h2><p class="status-headline">%s</p></header>'
            '<div class="status-grid"><div class="status-lead">%s%s</div><div class="status-blocks">%s</div></div>%s</section>') % (
        esc(ui['snapshot']), esc(headline), ''.join(lead), working_html, ''.join(blocks), raw_details)


def task_list(tasks, cover, down, live, summary, ui, counts, present):
    bar = '<button type="button" class="chip" data-filter="all" aria-pressed="true">%s <b>%d</b></button>' % (esc(ui['all']), len(tasks))
    bar += ''.join('<button type="button" class="chip" data-filter="%s" aria-pressed="false"><span class="glyph g-%s" aria-hidden="true"></span>%s <b>%d</b></button>' % (
        esc(s), STATE_CLASS.get(s, 'draft'), esc(ui['states'].get(s, s)), counts[s]) for s in present)
    cards = []
    for t in tasks:
        klass = STATE_CLASS.get(t['status'], 'draft')
        traced = [r for r in cover if t['id'] in cover[r]]
        chips = lambda ids, prefix: ''.join('<a class="ref" href="#%s%s">%s</a>' % (prefix, esc(i), esc(i)) for i in ids) or '<span class="none">%s</span>' % esc(ui['nothing'])
        purpose = summary['tasks'].get(t['id'], '') if summary else ''
        marks = ' data-live="true"' if t['id'] in live else ''
        if t.get('alias', t['id']) != t['id']:
            marks += ' data-alias="%s"' % esc(t['alias'])
        plan_fact = '<div><dt>%s</dt><dd>%s</dd></div>' % (esc(ui['task_plan']), esc(t['plan'])) if t.get('plan') else ''
        cards.append(
            '<article class="task s-%s" id="task-%s" data-status="%s" data-upstream="%s" data-downstream="%s"%s>'
            '<button type="button" class="task-head" aria-expanded="false" aria-controls="detail-%s">'
            '<span class="task-id">%s</span><span class="pill"><span class="glyph g-%s" aria-hidden="true"></span>%s</span>%s'
            '<span class="task-title">%s</span>%s<span class="task-links">%s %d · %s %d</span></button>'
            '<div class="detail" id="detail-%s"><dl class="task-facts"><div><dt>%s</dt><dd>%s</dd></div><div><dt>%s</dt><dd>%s</dd></div>'
            '<div><dt>%s</dt><dd>%s</dd></div>%s</dl>'
            '<p class="task-actions"><button type="button" class="tool" data-trace="up">%s</button><button type="button" class="tool" data-trace="down">%s</button></p></div></article>' % (
                klass, t['id'], esc(t['status']), ' '.join(sorted(t['deps'])), ' '.join(sorted(down[t['id']])),
                marks, t['id'], t['id'], klass,
                esc(ui['states'].get(t['status'], t['status'])), ' <span class="live">%s</span>' % esc(ui['live']) if t['id'] in live else '',
                esc(t['title']), '<span class="task-purpose">%s</span>' % esc(purpose) if purpose else '',
                esc(ui['needs']), len(t['deps']), esc(ui['unblocks']), len(down[t['id']]), t['id'],
                esc(ui['needs']), chips(sorted(t['deps']), 'task-'), esc(ui['unblocks']), chips(sorted(down[t['id']]), 'task-'),
                esc(ui['requirements']), chips(traced, 'requirement-'), plan_fact,
                esc(ui['trace_up']), esc(ui['trace_down'])))
    return ('<section class="sec" id="tasks"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header>'
            '<div class="bar" role="toolbar" aria-label="%s">%s</div><div class="tasks">%s</div>'
            '<p class="empty-filter" hidden>%s</p></section>') % (
        esc(ui['tasks']), esc(ui['tasks_lede']), esc(ui['filter']), bar, ''.join(cards), esc(ui['filter_empty']))


def export_section(export_ui):
    cards = ''.join('<button type="button" class="scope-card" data-scope="%s" aria-pressed="%s" tabindex="-1"><span class="scope-sheet" aria-hidden="true"><i></i><i></i><i></i></span>'
                    '<span class="scope-name">%s</span><span class="scope-text">%s</span></button>' % (
                        value, 'true' if value == 'both' else 'false', esc(export_ui[name]), esc(export_ui[name + '_desc']))
                    for value, name in (('plan', 'plan'), ('progress', 'progress'), ('both', 'both')))
    return ('<section class="sec export" id="export"><header class="sec-head"><h2>%s</h2><p class="sec-lede">%s</p></header>'
            '<div class="scope-cards" aria-hidden="true">%s</div>'
            '<div class="export-controls"><label for="plan-export-scope">%s</label>'
            '<select id="plan-export-scope" aria-label="%s"><option value="plan">%s</option>'
            '<option value="progress">%s</option><option value="both" selected>%s</option></select>'
            '<button type="button" class="action" id="plan-export-button">%s</button><p class="export-hint">%s</p>'
            '<p id="plan-export-status" role="status" aria-live="polite" data-error="%s"></p></div></section>') % (
        esc(export_ui['export_title']), esc(export_ui['export_lede']), cards, esc(export_ui['scope']), esc(export_ui['scope']),
        esc(export_ui['plan']), esc(export_ui['progress']), esc(export_ui['both']), esc(export_ui['print']), esc(export_ui['save_pdf']),
        esc(export_ui['print_error']))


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
        for name in ('task-board.md', 'plan.md', 'AGENTS.md', 'resource-usage.md', 'questions.md', 'initiative.json'):
            found['%s:%s' % (key, name)] = board_digest(folder) if name == 'task-board.md' else file_digest(folder / name)
        found.update(telemetry_digests(folder, key + ':'))
        if folder != members[0][1]:
            found['%s:plan-view.html' % key] = 'present' if sibling_view(folder) else 'absent'
        declared = declared_siblings(folder)
        for slug, (target, _) in declared.items():
            if target not in keys:
                found['%s:task-board.md' % slug] = board_digest(target)
        siblings = {slug: target for slug, (target, _) in declared.items()}
        for row in read_board(folder, [], lenient=True)[2]:
            if row['status'] in WAITING_STATES or row['status'] == 'Complete':
                report, data = own_report(folder, row['id'], row['verification'])
                if report:
                    found['%s:%s' % (key, report)] = hashlib.sha256(data).hexdigest()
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


def initiative_gather(members, problems, strict):
    """Each member's board rows with the edges that cross members. An id is <key>:T-NN only when members repeat T-NN.
    A strict gather refuses a member without a board; otherwise that member only gets a note.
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
        owner, _, ref = contract['from'].rpartition(':')
        if source and target:
            if source['id'] not in target['deps']:
                target['deps'].append(source['id'])
        elif target and skipped.get(owner) in absent:
            wait_outside(target, skipped[owner], ref, ref, 'Unverifiable')
        elif not any(contract[end].rpartition(':')[0] in skipped for end in ('from', 'to')):
            problems.append('contract %s -> %s names an unknown task' % (contract['from'], contract['to']))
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


def initiative_progress(progress, ui, members=(), output=None):
    """The plans of an initiative page. The root has a box only when its own view is another file."""
    folders, boxes = dict(members), []
    for key, relation, done, total, note in progress:
        folder = folders[key]
        if folder == members[0][1] and (sibling_view(folder) is None or output is None
                                        or os.path.realpath(str(folder / 'plan-view.html')) == os.path.realpath(str(output))):
            continue
        boxes.append(plan_box(key, folder, relation, done, total, ui, note))
    label = ui['delivery']
    if any(item[4] for item in progress):
        label += ' · ' + ui['delivery_partial']
    return plan_boxes(label, boxes)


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
    externals, members_progress = [], []
    if not focused:
        if args.initiative:
            try:
                board, states, tasks, externals, members_progress = initiative_gather(members, problems, explicit)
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
            mapm = load_map_recipe(args.template)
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
        delta = dict(schema='tackle-map-delta/1', changes=[])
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
        t['deps'] = sorted(set(t['deps']))
    ids = [t['id'] for t in tasks]
    down = {i: sorted(t['id'] for t in tasks if i in t['deps']) for i in ids}
    cover = {r: [t['id'] for t in tasks if covers(r, t['traces'])] for r in sorted(reqs, key=lambda r: int(r[1:]))}
    decisions = publish(parse_decisions(read(ws, 'decisions.md')), root)
    map_html, map_island = '', None
    if arch:
        map_html, map_island = arch_section(arch[2], arch[0], arch[1], args.map_scope, root, ui)
    elif missing_base or (ws / 'map-delta.json').is_file():
        map_html = arch_none(ui)
    snapshot = publish(newest_snapshot(read(ws, 'history.md')) or fields.get('state', ''), root)
    working = publish(member_runs(members, tasks) if members else open_runs(read(ws, 'resource-usage.md')), root)
    live = {w['scope'] for w in working}
    version = re.search(r'Methodology:\s*Tackle\s+(\d+\.\d+\.\d+)', read(ws, 'AGENTS.md'))
    stamp = build_stamp()
    heading = re.search(r'^# (.+)$', plan, re.M)
    title_line = heading.group(1).strip() if heading else ''
    before, dash, after = title_line.partition('—')
    title, kicker = (after.strip(), before.strip()) if dash else (title_line, ui['kicker'])
    presentation_title = (summary.get('title') if summary else '') or title
    presentation_kicker = (summary.get('kicker') if summary else '') or kicker
    presentation_objective = (summary.get('objective') if summary else '') or objective_of(plan)
    method = 'Tackle ' + version.group(1) if version else export_ui['methodology_unavailable']

    def scope_label(scope):
        return ui['plan_scope'] if scope == 'PLAN' else ui['run_scope'] if scope == 'RUN' else scope

    if working:
        items = ''.join('<li data-working-scope="%s"><span class="pulse" aria-hidden="true"></span>%s · %s</li>' % (
            esc(w['scope']), esc(scope_label(w['scope'])), esc(ui['roles'].get(w['role'], w['role']))) for w in working)
        working_html = '<div id="working-now" class="working"><h3>%s</h3><ul>%s</ul></div>' % (esc(ui['working']), items)
    else:
        working_html = '<div id="working-now" class="working is-idle"><h3>%s</h3><p data-working="none">%s</p></div>' % (
            esc(ui['working']), esc(ui['working_none']))

    if focused:
        graph_html = graph_none_section(ui)
        tasks_html = ''
    else:
        counts = executive_task_state_counts(tasks)
        present = [s for s in states if s in counts]
        graph_html = graph_section(tasks, present, stage, live, ui, externals)
        tasks_html = task_list(tasks, cover, down, live, summary, ui, counts, present)
    overview_html = presentation_overview(summary, objective_of(plan), ui)
    status_html = status_section(summary, export_summary, fields, tasks, focused, snapshot, working_html, title, plan, ui, stale_prose)
    if args.initiative:
        questions, obligations = member_waiting(members)
    else:
        questions, obligations = open_questions(read(ws, 'questions.md')), open_obligations(board)
    questions, obligations = publish(questions, root), publish(obligations, root)
    task_reports(ws, members, tasks, summary, root)
    tasks_html = attach_reports(tasks_html, tasks, ui)
    waiting_html = waiting_section(questions, tasks, obligations, ui)
    model = build_timeline(ws, members, tasks, stage)
    nav = [('snapshot', ui['n_now']), ('timeline', ui['tl_title']), ('waiting', ui['n_waiting'])]
    if overview_html:
        nav.append(('overview', ui['n_overview']))
    if not focused:
        nav += [('graph', ui['n_graph']), ('tasks', ui['n_tasks'])]
    if map_html:
        nav.append(('architecture', ui['n_arch']))
    nav += [('requirements', ui['n_requirements']), ('decisions', ui['n_decisions']), ('export', ui['n_export'])]
    technical = requirements_section(requirement_rows, cover, focused, ui) + decisions_section(summary, decisions, ui) + \
        '<section class="sec technical" id="technical"><h2 class="visually-hidden">%s</h2>%s</section>' % (
            esc(ui['technical_title']), technical_details(reqs, cover, fields, tasks, decisions, focused, ui))
    footer = '<p>%s%s · <a href="%s" target="_blank" rel="noopener noreferrer">%s</a></p><p>%s %s</p>' % (
        esc(ui['made_with']), ' ' + version.group(1) if version else '', REPO_URL, REPO_URL.partition('//')[2], esc(ui['built']), esc(stamp))
    island = json.dumps(dict(
        schema='tackle-plan-view/1', focused=focused, language=lang, built=stamp,
        tasks=[dict(id=t['id'], status=t['status'], deps=t['deps'], title=t['title'], brief=t['brief'], traces=t['traces']) for t in tasks],
        requirements={r: cover[r] for r in cover}, decisions=[d['id'] for d in decisions], snapshot=snapshot, working=working,
        map=map_island),
        ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    print_reports = printable_reports(plan, focused, fields, reqs, requirement_rows, decisions, summary, export_summary, tasks, working, board, snapshot,
                                      stamp, method, title, ui, export_ui, report_stale,
                                      task_reports_section(tasks, ui) + timeline_report(model, ui))
    if args.initiative:
        siblings_html = initiative_progress(members_progress, ui, members, args.output)
    else:
        siblings_html = sibling_plans(ws, ui)
    if siblings_html:
        # Each printed report lists the plans too; a link target prints as text, without href.
        listed = re.sub(r'<a\b[^>]*\bhref="([^"]*)"[^>]*>.*?</a>', r'\g<0><span class="sibling-target">\1</span>',
                        siblings_html, flags=re.S)
        print_reports = print_reports.replace('<div class="report-body">', '<div class="report-body"><section class="report-section report-siblings"><h2>%s</h2>%s</section>' % (
            esc(ui['delivery' if args.initiative else 'siblings' if declared_siblings(ws) else 'rel_parent']), print_safe(listed)))
    lead = recommendation_html(questions, summary, export_summary, tasks, externals, ui)
    print_reports = print_reports.replace('<div class="report-body">', '<div class="report-body">' + lead)
    values = dict(
        lang=lang, title=esc(presentation_title), brand=esc(presentation_title if len(presentation_title) <= 40 else presentation_title[:39] + '…'),
        kicker=esc(presentation_kicker), title_size='long' if len(presentation_title) > 28 else 'short',
        objective=('<p class="objective">%s</p>' % esc(presentation_objective) if presentation_objective else '')
        + hero_links(ws, ui),
        sibling_plans=language_note(ui, unsupported) + siblings_html,
        titleblock=title_block(tasks, reqs, cover, decisions, working, fields, focused, stamp, method, ui),
        nav=''.join('<a href="#%s">%s</a>' % (anchor, esc(label)) for anchor, label in nav),
        status=status_html + timeline_section(model, ui), waiting=waiting_html, overview=overview_html, graph=graph_html, tasks=tasks_html, architecture=map_html, technical=technical,
        export=export_section(export_ui), footer=footer, print_reports=print_reports, island=island,
        ui_skip=esc(ui['skip']), ui_theme=esc(ui['theme']), ui_nav=esc(ui['nav']), ui_freshness=esc(ui['freshness'].format(built=stamp)))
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
