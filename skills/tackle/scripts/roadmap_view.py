"""Build or check the local roadmap view.

Run from the Git repository root. Exit 0: written or current. Exit 1: stale view or
rejected content. Exit 2: input or operation error.
"""

import argparse
import datetime
import html
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import initiative
import plan_view
import roadmap

VIEW_DIR = Path("docs/roadmap-view")
VIEW = VIEW_DIR / "view.json"
OUTPUT = VIEW_DIR / "index.html"
STAMP = VIEW_DIR / "index.stamp.js"
TEMPLATE = HERE.parent / "references" / "roadmap-view.template.md"
BASE_TEMPLATE = HERE.parent / "references" / "plan-view.template.md"
ARCHIVE = ".archive"
UNSTARTED = {"Draft", "Ready to run", "Skipped"}
TASK_HEADER = ["Task", "What", "Brief", "Depends on", "Status", "Verification"]
ELIGIBLE = {"planned", "scheduled", "proposed"}
EVIDENCE_KEYS = ("kind", "ref", "commit", "version", "repository", "source", "checked_at")


class Reject(Exception):
    pass


class InputError(Exception):
    pass


def need(condition, message):
    if not condition:
        raise Reject(message)


def fields(value, path, required, optional=()):
    need(isinstance(value, dict), path + " must be an object")
    for key in required:
        need(key in value, f"{path}.{key} is required")
    for key in value:
        need(key in required or key in optional, f"{path}.{key} is not allowed")


def text(value, path):
    need(isinstance(value, str) and bool(value.strip()), path + " must be a nonempty string")


def listing(value, path):
    need(isinstance(value, list), path + " must be a list")
    return [(f"{path}[{index}]", entry) for index, entry in enumerate(value)]


def texts(value, path):
    for where, entry in listing(value, path):
        text(entry, where)


def validate_evidence(entry, path):
    fields(entry, path, EVIDENCE_KEYS, ("published",))
    for key in EVIDENCE_KEYS:
        text(entry[key], f"{path}.{key}")
    need(entry["kind"] in ("tag", "commit", "merge_request"), path + ".kind is unknown")
    need(not entry["ref"].startswith("-"), path + ".ref must not start with a dash")
    need(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", entry["commit"]),
         path + ".commit must be a full SHA")
    if "published" in entry:
        need(entry["kind"] == "tag", path + ".published is only allowed for tags")
        need(type(entry["published"]) is bool, path + ".published must be a boolean")


def load_view(path):
    path = Path(path)
    roadmap.no_links(path)
    with path.open(encoding="utf-8") as stream:
        view = roadmap.decode(stream)
    if isinstance(view, dict) and "language" not in view:
        raise InputError("view.language is missing: ask the owner which language to use (en or es)")
    fields(view, "view", ("schema", "language", "project", "versions", "items",
                          "decisions", "inventory", "horizon"))
    need(view["schema"] == "tackle-roadmap-view/1", "view.schema is unknown")
    need(view["language"] in ("en", "es"), "view.language must be en or es")
    fields(view["project"], "view.project", ("name", "what", "audience"))
    for key, value in view["project"].items():
        text(value, "view.project." + key)

    need(isinstance(view["versions"], dict), "view.versions must be an object")
    for name, release in view["versions"].items():
        where = "view.versions." + name
        fields(release, where, ("name", "goal", "risks", "next"), ("scenario",))
        for key in ("name", "goal", "next"):
            text(release[key], f"{where}.{key}")
        for risk_path, risk in listing(release["risks"], where + ".risks"):
            fields(risk, risk_path, ("title", "detail"))
            for key in ("title", "detail"):
                text(risk[key], f"{risk_path}.{key}")
        if "scenario" in release:
            scenario = release["scenario"]
            where += ".scenario"
            fields(scenario, where, ("low_units", "high_units", "method", "coverage"))
            for key in ("low_units", "high_units"):
                need(type(scenario[key]) is int and scenario[key] >= 0,
                     f"{where}.{key} must be a nonnegative integer")
            need(scenario["low_units"] <= scenario["high_units"],
                 where + ".low_units exceeds high_units")
            for key in ("method", "coverage"):
                text(scenario[key], f"{where}.{key}")

    need(isinstance(view["items"], dict), "view.items must be an object")
    for item_id, item in view["items"].items():
        where = "view.items." + item_id
        fields(item, where, ("outcome", "remaining", "evidence", "plan"), ("title", "duplicates"))
        if "title" in item:
            text(item["title"], where + ".title")
        text(item["outcome"], where + ".outcome")
        text(item["remaining"], where + ".remaining")
        for entry_path, entry in listing(item["evidence"], where + ".evidence"):
            validate_evidence(entry, entry_path)
        plan = item["plan"]
        if plan is not None:
            fields(plan, where + ".plan", ("plan_id", "member"))
            text(plan["plan_id"], where + ".plan.plan_id")
            if plan["member"] is not None:
                text(plan["member"], where + ".plan.member")
        if "duplicates" in item:
            text(item["duplicates"], where + ".duplicates")

    for where, decision in listing(view["decisions"], "view.decisions"):
        fields(decision, where, ("title", "impact", "versions"))
        for key in ("title", "impact"):
            text(decision[key], f"{where}.{key}")
        texts(decision["versions"], where + ".versions")
    for where, group in listing(view["inventory"], "view.inventory"):
        fields(group, where, ("collection", "title", "reason", "entries"))
        need(group["collection"] in ("obligation", "correction"), where + ".collection is unknown")
        text(group["title"], where + ".title")
        text(group["reason"], where + ".reason")
        texts(group["entries"], where + ".entries")

    horizon = view["horizon"]
    if horizon is not None:
        fields(horizon, "view.horizon", ("title", "lead", "turns", "question"))
        for key in ("title", "lead", "question"):
            text(horizon[key], "view.horizon." + key)
        for where, turn in listing(horizon["turns"], "view.horizon.turns"):
            fields(turn, where, ("title", "text", "items"))
            text(turn["title"], where + ".title")
            text(turn["text"], where + ".text")
            texts(turn["items"], where + ".items")
    return view


def points(units, divisor=10):
    if units is None:
        return None
    return units // divisor if units % divisor == 0 else units / divisor


def semver(name):
    return tuple(map(int, name.split(".")))


def plan_folder(slug):
    """Where the plan is: the active folder, else its archived copy, else None."""
    return next((folder for folder in (roadmap.PLANS / slug, roadmap.PLANS / ARCHIVE / slug) if folder.is_dir()), None)


class Shelves(initiative.Bundle):
    """Plan files by plan name, wherever the plan is."""

    def read(self, member, rel, tracked=True):
        folder = plan_folder(member)
        if folder and folder.parent.name == ARCHIVE:
            member, rel = ARCHIVE, member + "/" + rel
        return super().read(member, rel, tracked)


def empty_task_table(source):
    """Whether the board holds its task table, nothing under it and no line that reads as a task row."""
    lines = plan_view.sibling_lines(source)
    at = next((index for index, line in enumerate(lines)
               if line.lstrip().startswith("|") and plan_view.cells(line) == TASK_HEADER), None)
    return (at is not None and not "".join(lines[at + 2:at + 3]).strip()
            and not any(re.match(r"\W*T-\d", line) for line in lines))


class Plans:
    """Read linked plans and remember what was read."""

    def __init__(self, inputs, summed):
        self.inputs = inputs
        self.summed = summed
        self.bundle = None
        self.boards = {}

    def require_plan(self, plan_id, path):
        need(plan_folder(plan_id), f"{path}: linked plan is missing: {plan_id}")

    def href(self, slug):
        page = (plan_folder(slug) or roadmap.PLANS / slug) / "plan-view.html"
        present = page.is_file()
        self.inputs["page " + slug] = page.as_posix() if present else "absent"
        if not present:
            return None
        return plan_view.quote_path(os.path.relpath(page, VIEW_DIR).replace(os.sep, "/"))

    def member(self, plan_id, member, path):
        self.require_plan(plan_id, path + ".plan_id")
        if self.bundle is None:
            self.bundle = Shelves(Path.cwd() / roadmap.PLANS)
        children = {}
        if (plan_folder(plan_id) / "initiative.json").exists():
            children = self.bundle.obj(plan_id, "initiative.json").get("children", {})
            need(isinstance(children, dict), path + ": invalid initiative children")
        else:
            self.inputs[f"plans/{plan_id}/initiative.json"] = "absent"
        if children:
            need(member == plan_id or member in children,
                 path + ".member must name a member of the plan, or repeat plan_id for the main plan")
        else:
            need(member is None, path + ".member must be null: the plan has no members")
        slugs = [member or plan_id]
        if member == plan_id:
            slugs += children
            self.summed[plan_id] = slugs
        boards = [self.statuses(slug, path, main=slug == member == plan_id) for slug in slugs]
        if None in boards:
            return {"unknown": True, "cancelled": False, "tasks": None}
        statuses = [status for board in boards for status in board]
        return {
            "unknown": False,
            "started": any(status not in UNSTARTED for status in statuses),
            "cancelled": all(status == "Skipped" for status in statuses),
            "tasks": {"done": statuses.count("Complete"), "total": len(statuses)},
        }

    def statuses(self, slug, path, main):
        """The task statuses of one board, or None when one of them is unknown. A main plan may have no task of its own."""
        if slug not in self.boards:
            try:
                self.boards[slug] = list(initiative.board(self.bundle, slug)[0].values())
            except ValueError as exc:
                if (main and str(exc).endswith(": empty or missing task board")
                        and empty_task_table(self.bundle.read(slug, "task-board.md").decode("utf-8"))):
                    return []
                if not str(exc).endswith(": invalid status"):
                    raise Reject(f"{path}: {exc}") from exc
                self.boards[slug] = None
        return self.boards[slug]


def git_line(args, accepted):
    return roadmap.git(args, accepted=accepted).decode(errors="replace").strip()


def check_evidence(entry, origin):
    if entry["repository"] != (origin or "local"):
        return "foreign", "the reference belongs to another repository"
    if entry["kind"] == "merge_request":
        return "unverifiable", "merge requests are not checked without network access"
    name = "refs/tags/" + entry["ref"] if entry["kind"] == "tag" else entry["ref"]
    resolve = ["rev-parse", "--verify", "--quiet"]
    if not git_line(resolve + [name + "^{object}"], (0, 1, 128)):
        return "absent", "the reference does not exist"
    commit = git_line(resolve + [name + "^{commit}"], (0, 1, 128))
    if commit != entry["commit"]:
        return "stale", "the reference no longer resolves to the recorded commit"
    if git_line(["merge-base", commit, "HEAD"], (0, 1)) != commit:
        return "unverifiable", "the commit is not an ancestor of HEAD"
    return "verified", None


def item_state(retired, evidence, member, version):
    verified = [entry for entry in evidence if entry["status"] == "verified"]
    if retired:
        return "retired"
    if any(entry["published"] for entry in verified):
        return "delivered"
    if verified:
        return "integrated"
    if evidence or (member and member["unknown"]):
        return "unknown"
    if member and member["started"]:
        return "in_progress"
    if member:
        return "planned"
    return "scheduled" if version else "proposed"


def version_state(states):
    if not states:
        return "empty"
    if "unknown" in states:
        return "unknown"
    if states <= {"delivered"}:
        return "delivered"
    if states <= {"delivered", "integrated"}:
        return "integrated"
    if states & {"in_progress", "integrated", "delivered"}:
        return "in_progress"
    return "planned" if "planned" in states else "scheduled"


def compare_revisions(paths, before, after, built):
    snapshots = [roadmap.load(paths, number) for number in range(before, after + 1)]
    first, last = snapshots[0], snapshots[-1]
    old, new = first["items"], last["items"]
    changes = {}
    for previous, current in zip(snapshots, snapshots[1:]):
        for item_id, item in current["items"].items():
            earlier = previous["items"].get(item_id)
            if item_id in old and not item["retired"] and earlier["target"] != item["target"]:
                changes[item_id] = changes.get(item_id, 0) + 1

    def entry(item_id, **extra):
        return dict(id=item_id, title=built[item_id]["title"], **extra)

    capacity = []
    for name in sorted(last["versions"], key=semver):
        was = first["versions"].get(name, {}).get("capacity_units")
        now = last["versions"][name]["capacity_units"]
        if was != now:
            capacity.append({"version": name, "before_points": points(was),
                             "after_points": points(now)})
    estimates = []
    for item_id in sorted(set(old) & set(new)):
        was = roadmap.amount(old[item_id]["estimate"])
        now = roadmap.amount(new[item_id]["estimate"])
        if was != now:
            estimates.append(entry(item_id, before_points=points(was), after_points=points(now)))
    return {
        "before": before,
        "after": after,
        "delivered": [entry(i) for i in sorted(built) if built[i]["state"] == "delivered"],
        "added": [entry(i, version=new[i]["target"]) for i in sorted(set(new) - set(old))],
        "retired": [entry(i) for i in sorted(new)
                    if new[i]["retired"] and not old.get(i, {}).get("retired")],
        "moved": [entry(i, origin=old[i]["target"], destination=new[i]["target"],
                        changes=changes[i]) for i in sorted(changes)],
        "estimates": estimates,
        "capacity": capacity,
        "obligations": [entry(i, state=built[i]["state"]) for i in sorted(built)
                        if built[i]["kind"] == "obligation"
                        and built[i]["state"] not in ("retired",) + DONE],
        "observed_cost": None,
    }


DONE = ("integrated", "delivered")


STATUS_ORDER = ("delivered", "integrated", "in_progress", "planned", "proposed", "unknown",
                "decision", "risk", "inventory")


STATUS_MARKS = {"delivered": "done", "integrated": "done", "in_progress": "check",
                "proposed": "proposed", "unknown": "risk", "decision": "decision",
                "risk": "risk", "inventory": "all"}


FORGE = re.compile(r"https://(github\.com|gitlab\.com)/((?:[A-Za-z0-9._-]+/)+[A-Za-z0-9._-]+?)"
                   r"(?:\.git)?/?")


UI = {
    "en": {
        "language_name": "English", "freshness": "Local view",
        "static_copy": "This copy does not update itself. Generate the view again to refresh it.",
        "nav_overview": "Overview", "nav_timeline": "Timeline", "nav_plans": "Plans",
        "nav_pending": "Open work", "nav_vision": "Vision", "theme": "Switch theme",
        "skip": "Skip to content",
        "lead_active": ("{n} version is in progress.", "{n} versions are in progress."),
        "lead_proposed": ("{n} proposed\u00a0version could follow.",
                          "{n} proposed\u00a0versions could follow."),
        "search": "Search", "placeholder": "Scope, risks, decisions", "release": "Release",
        "all_releases": "All releases", "status": "Status", "any_status": "Any status",
        "clear": "Clear filters", "export": "Export PDF",
        "export_title": "Export the full roadmap, including all proposals",
        "nothing": "Nothing matches", "nothing_hint": "Try fewer words, another release or any status.",
        "filter": {"delivered": "Delivered", "integrated": "Integrated",
                   "in_progress": "In progress", "planned": "Not started", "proposed": "Proposed",
                   "unknown": "Unknown", "decision": "Open decision", "risk": "Risk",
                   "inventory": "Inventory"},
        "state": {"delivered": "Delivered", "integrated": "Integrated",
                  "in_progress": "In progress", "planned": "Planned", "scheduled": "Scheduled",
                  "proposed": "Proposed", "unknown": "Unknown", "empty": "Empty",
                  "retired": "Retired"},
        "cancelled": "Planned · cancelled", "candidate": "Candidate",
        "timeline": "Timeline", "timeline_proposed": "Proposed timeline",
        "key_label": "Timeline key", "key_done": "Integrated or delivered",
        "key_active": "In progress", "key_waiting": "Not started",
        "key_proposed": "Proposed, not committed", "budget_title": "Effort, not progress",
        "budget_planned": "Planned or low estimate", "budget_high": "Up to high estimate",
        "budget_reserve": "10% reserve", "earlier": "← Earlier", "later": "Later →",
        "previous_label": "Previous releases", "next_label": "Next releases",
        "col_release": "Release", "col_focus": "Focus",
        "col_outcome": "Outcome · proposals are not commitments",
        "col_effort": "Effort / capacity",
        "planned_value": "{n} planned", "partial_value": "{n} known, incomplete",
        "range_value": "{low}–{high} est.", "of_capacity": "/ {n} pts",
        "not_estimated": "Not estimated",
        "gap": "{done} of {total} features integrated or delivered",
        "gap_active": "{n} in progress", "gap_waiting": "{n} not started",
        "gap_unknown": "{n} unknown",
        "candidates": ("{n} candidate to assess", "{n} candidates to assess"),
        "no_features": "No features in this version.",
        "explore": "Explore scope", "step_title": "{version}, step by step",
        "open_plan": "Open plan", "steps_to_commit": "Steps to commit", "date": "Date: {date}",
        "still_needed": "Still needed", "depends": "Depends on", "evidence": "Evidence",
        "tasks": "Tasks complete: {done} of {total}",
        "points": ("{n} point", "{n} points"),
        "kind": {"tag": "Tag", "commit": "Commit", "merge_request": "Merge request"},
        "verified": "Checked in the repository",
        "published": "declared as published by the owner",
        "unverified": "Not verified: {reason}",
        "reason": {"foreign": "the reference belongs to another repository",
                   "merge_request": "merge requests are not checked without network access",
                   "absent": "the reference does not exist",
                   "stale": "the reference is old and no longer resolves to the recorded commit",
                   "ancestor": "the commit is not an ancestor of HEAD"},
        "evidence_meta": "Cut {version}. Source: {source}. Checked: {checked}.",
        "capacity": "Capacity", "capacity_planned": "{used} of {capacity} points planned",
        "capacity_partial": "{used} of {capacity} points known, estimate incomplete",
        "capacity_unknown": "Not estimated, capacity {capacity} points",
        "reserve": "Reserve: {n} pts.", "margin": "Ordinary margin: {n} pts.",
        "excess": "Over capacity: {n} pts.", "blockers": "Blockers: {n} pts.",
        "scenario": "Effort scenario", "scenario_value": "{low}–{high} points",
        "scenario_note": "Method: {method}. Coverage: {coverage}. Not an approved estimate.",
        "not_started": "Not started", "nothing_waiting": "Nothing waiting to start",
        "waiting_value": ("{n} feature not started", "{n} features not started"),
        "waiting_points": "Estimated: {n} pts.", "waiting_missing": "{n} without estimate.",
        "publication": "Publication", "published_count": "{n} of {total} features published",
        "integrated_count": "{n} of {total} integrated or delivered with checked evidence.",
        "next": "Next decision", "commitment": "Commitment", "proposal_only": "Proposal only",
        "proposal_note": "No plan is linked, so nothing is committed.",
        "note_points": "Points measure effort, not time. Each version keeps 10% of its capacity in reserve.",
        "note_no_dates": "No delivery dates are set.",
        "watch": "What to watch", "delivery": "Delivery",
        "delivery_value": "{done} of {total} committed features integrated or delivered",
        "no_commitment": "No committed version", "future": "Future scope",
        "future_note": "Proposals and unscheduled work are not commitments.",
        "brief_note": "Full scope · Timeline order does not represent duration · Snapshot {date}",
        "gates": "How plans move forward", "assess": "Assess", "commit": "Commit",
        "build": "Build", "integrate": "Integrate", "publish": "Publish", "done": "Done",
        "waiting": "Waiting", "of": "{n} of {total}",
        "proposals_title": "Turn proposals into commitments",
        "proposals_text": "Proposed versions: {versions}. Candidates to assess: {items}.",
        "no_gates": "No versions recorded.",
        "open": "What is still open", "decisions": "Decisions", "risks": "Risks",
        "dependencies": "Unresolved dependencies", "waits_for": "Waits for: {title}",
        "unscheduled": "Without a version", "nothing_open": "Nothing open is recorded.",
        "inventories": "Inventories",
        "inventories_lead": "What must hold. What needs correcting.",
        "inventories_note": "Obligations and fixes can overlap. Open a theme to read its entries.",
        "collection": {
            "obligation": {"one": "obligation", "many": "obligations",
                           "motto": "Protect the workspace, the decision and the proof.",
                           "why": "These set the limits that the work has to respect."},
            "correction": {"one": "fix", "many": "fixes",
                           "motto": "Remove the weak points that cost time and trust.",
                           "why": "Each theme follows one kind of failure."}},
        "themes": ("{n} theme", "{n} themes"),
        "comparison": "Changes from revision {before} to revision {after}",
        "comparison_dates": "Source: roadmap revisions dated {before} and {after}.",
        "current_state": "Current state, snapshot {date}",
        "delivered": "Delivered", "added": "Added", "retired": "Retired", "moved": "Moved",
        "estimates": "Estimate changes", "capacity_changes": "Capacity changes",
        "obligations": "Open obligations", "cost": "Observed cost", "no_data": "No data",
        "none": "None", "no_version": "No version",
        "changes": ("{n} target change", "{n} target changes"),
        "horizon_note": "This is a possible future, drawn from ideas no one has started yet.",
        "horizon_links": "Explore the roadmap", "open_ideas": "Explore the open ideas",
        "see_path": "See the path that led here",
        "snapshot": "Local snapshot {date}", "revision": "Roadmap revision {n}",
        "top": "Back to top",
        "script": {"explore": "Explore scope", "showing_below": "Showing below",
                   "match_one": "{n} match", "match_many": "{n} matches",
                   "no_matches": "No matches", "across_one": "{n} match across the roadmap",
                   "across_many": "{n} matches across the roadmap",
                   "full": "Showing the full roadmap", "window": "{from}–{to} of {total}",
                   "showing": "Showing {name}", "print_title": "{project} roadmap"},
    },
    "es": {
        "language_name": "Español", "freshness": "Vista local",
        "static_copy": "Esta copia no se actualiza sola. Genera la vista de nuevo para refrescarla.",
        "nav_overview": "Resumen", "nav_timeline": "Cronología", "nav_plans": "Planes",
        "nav_pending": "Pendiente", "nav_vision": "Visión", "theme": "Cambiar tema",
        "skip": "Saltar al contenido",
        "lead_active": ("{n} versión está en curso.", "{n} versiones están en curso."),
        "lead_proposed": ("{n} versión propuesta podría venir después.",
                          "{n} versiones propuestas podrían venir después."),
        "search": "Buscar", "placeholder": "Alcance, riesgos, decisiones", "release": "Versión",
        "all_releases": "Todas", "status": "Estado",
        "any_status": "Cualquier estado", "clear": "Limpiar filtros", "export": "Exportar PDF",
        "export_title": "Exportar el roadmap completo, con todas las propuestas",
        "nothing": "No hay coincidencias",
        "nothing_hint": "Prueba con menos palabras, otra versión o cualquier estado.",
        "filter": {"delivered": "Entregada", "integrated": "Integrada",
                   "in_progress": "En curso", "planned": "Sin iniciar", "proposed": "Propuesta",
                   "unknown": "Desconocida", "decision": "Decisión abierta", "risk": "Riesgo",
                   "inventory": "Inventario"},
        "state": {"delivered": "Entregada", "integrated": "Integrada", "in_progress": "En curso",
                  "planned": "Planificada", "scheduled": "Programada", "proposed": "Propuesta",
                  "unknown": "Desconocida", "empty": "Vacía", "retired": "Retirada"},
        "cancelled": "Planificada · cancelado", "candidate": "Candidata",
        "timeline": "Cronología", "timeline_proposed": "Cronología propuesta",
        "key_label": "Leyenda de la cronología", "key_done": "Integrada o entregada",
        "key_active": "En curso", "key_waiting": "Sin iniciar",
        "key_proposed": "Propuesta, sin compromiso", "budget_title": "Esfuerzo, no avance",
        "budget_planned": "Previsto o estimación baja", "budget_high": "Hasta la estimación alta",
        "budget_reserve": "10 % de reserva", "earlier": "← Anteriores", "later": "Siguientes →",
        "previous_label": "Versiones anteriores", "next_label": "Versiones siguientes",
        "col_release": "Versión", "col_focus": "Foco",
        "col_outcome": "Resultado · las propuestas no son compromisos",
        "col_effort": "Esfuerzo / capacidad",
        "planned_value": "{n} previstos", "partial_value": "{n} conocidos, incompleto",
        "range_value": "{low}–{high} est.", "of_capacity": "/ {n} pts",
        "not_estimated": "Sin estimación",
        "gap": "{done} de {total} funcionalidades integradas o entregadas",
        "gap_active": "{n} en curso", "gap_waiting": "{n} sin iniciar",
        "gap_unknown": "{n} desconocidas",
        "candidates": ("{n} candidata por evaluar", "{n} candidatas por evaluar"),
        "no_features": "Esta versión no tiene funcionalidades.",
        "explore": "Ver alcance", "step_title": "{version}, paso a paso",
        "open_plan": "Abrir plan", "steps_to_commit": "Pasos para comprometer",
        "date": "Fecha: {date}", "still_needed": "Falta", "depends": "Depende de",
        "evidence": "Evidencia", "tasks": "Tareas completas: {done} de {total}",
        "points": ("{n} punto", "{n} puntos"),
        "kind": {"tag": "Etiqueta", "commit": "Commit", "merge_request": "Petición de fusión"},
        "verified": "Comprobada en el repositorio",
        "published": "declarada como publicación por el dueño",
        "unverified": "Sin verificar: {reason}",
        "reason": {"foreign": "la referencia pertenece a otro repositorio",
                   "merge_request": "las peticiones de fusión no se comprueban sin acceso a la red",
                   "absent": "la referencia no existe",
                   "stale": "la referencia es antigua y ya no resuelve al commit registrado",
                   "ancestor": "el commit no es ancestro de HEAD"},
        "evidence_meta": "Corte {version}. Fuente: {source}. Comprobada: {checked}.",
        "capacity": "Capacidad", "capacity_planned": "{used} de {capacity} puntos previstos",
        "capacity_partial": "{used} de {capacity} puntos conocidos, estimación incompleta",
        "capacity_unknown": "Sin estimación, capacidad de {capacity} puntos",
        "reserve": "Reserva: {n} pts.", "margin": "Margen ordinario: {n} pts.",
        "excess": "Exceso sobre la capacidad: {n} pts.",
        "blockers": "Bloqueos: {n} pts.",
        "scenario": "Escenario de esfuerzo", "scenario_value": "{low}–{high} puntos",
        "scenario_note": "Método: {method}. Cobertura: {coverage}. No es una estimación aprobada.",
        "not_started": "Sin iniciar", "nothing_waiting": "Nada pendiente de iniciar",
        "waiting_value": ("{n} funcionalidad sin iniciar", "{n} funcionalidades sin iniciar"),
        "waiting_points": "Estimación: {n} pts.", "waiting_missing": "{n} sin estimación.",
        "publication": "Publicación",
        "published_count": "{n} de {total} funcionalidades publicadas",
        "integrated_count": "{n} de {total} integradas o entregadas con evidencia comprobada.",
        "next": "Próxima decisión", "commitment": "Compromiso",
        "proposal_only": "Solo propuesta",
        "proposal_note": "No hay plan enlazado, así que no hay compromiso.",
        "note_points": "Los puntos miden esfuerzo, no tiempo. Cada versión reserva el 10 % de su capacidad.",
        "note_no_dates": "No hay fechas de entrega fijadas.",
        "watch": "Qué vigilar", "delivery": "Entrega",
        "delivery_value": "{done} de {total} funcionalidades comprometidas integradas o entregadas",
        "no_commitment": "Ninguna versión comprometida", "future": "Alcance futuro",
        "future_note": "Las propuestas y el trabajo sin versión no son compromisos.",
        "brief_note": "Alcance completo · El orden no representa duración · Instantánea {date}",
        "gates": "Cómo avanzan los planes", "assess": "Evaluar", "commit": "Comprometer",
        "build": "Construir", "integrate": "Integrar", "publish": "Publicar", "done": "Hecho",
        "waiting": "En espera", "of": "{n} de {total}",
        "proposals_title": "Convertir propuestas en compromisos",
        "proposals_text": "Versiones propuestas: {versions}. Candidatas por evaluar: {items}.",
        "no_gates": "No hay versiones registradas.",
        "open": "Qué sigue abierto", "decisions": "Decisiones", "risks": "Riesgos",
        "dependencies": "Dependencias sin resolver", "waits_for": "Espera a: {title}",
        "unscheduled": "Sin versión", "nothing_open": "No consta nada abierto.",
        "inventories": "Inventarios",
        "inventories_lead": "Lo que debe cumplirse. Lo que hay que corregir.",
        "inventories_note": "Obligaciones y correcciones pueden solaparse. Abre un tema para leer sus entradas.",
        "collection": {
            "obligation": {"one": "obligación", "many": "obligaciones",
                           "motto": "Proteger el espacio de trabajo, la decisión y la prueba.",
                           "why": "Fijan los límites que el trabajo tiene que respetar."},
            "correction": {"one": "corrección", "many": "correcciones",
                           "motto": "Quitar los puntos débiles que cuestan tiempo y confianza.",
                           "why": "Cada tema sigue una clase de fallo."}},
        "themes": ("{n} tema", "{n} temas"),
        "comparison": "Cambios de la revisión {before} a la revisión {after}",
        "comparison_dates": "Fuente: revisiones del roadmap con fecha {before} y {after}.",
        "current_state": "Estado actual, instantánea {date}",
        "delivered": "Entregas", "added": "Altas", "retired": "Retiradas",
        "moved": "Movimientos", "estimates": "Cambios de estimación",
        "capacity_changes": "Cambios de capacidad", "obligations": "Obligaciones pendientes",
        "cost": "Coste observado", "no_data": "Sin dato", "none": "Ninguno",
        "no_version": "Sin versión",
        "changes": ("{n} cambio de destino", "{n} cambios de destino"),
        "horizon_note": "Es un futuro posible, a partir de ideas que nadie ha empezado.",
        "horizon_links": "Explorar el roadmap", "open_ideas": "Explorar las ideas abiertas",
        "see_path": "Ver el camino hasta aquí",
        "snapshot": "Instantánea local {date}", "revision": "Revisión del roadmap {n}",
        "top": "Volver arriba",
        "script": {"explore": "Ver alcance", "showing_below": "Se muestra abajo",
                   "match_one": "{n} coincidencia", "match_many": "{n} coincidencias",
                   "no_matches": "Sin coincidencias",
                   "across_one": "{n} coincidencia en el roadmap",
                   "across_many": "{n} coincidencias en el roadmap",
                   "full": "Se muestra el roadmap completo", "window": "{from}–{to} de {total}",
                   "showing": "Se muestra {name}", "print_title": "Roadmap de {project}"},
    },
}


def build_model(view, paths, compare=None, inputs=None, summed=None):
    inputs = {} if inputs is None else inputs
    snapshot = roadmap.output(roadmap.load(paths, len(paths)))
    items, versions, links = snapshot["items"], snapshot["versions"], snapshot["plan_links"]
    for name in view["versions"]:
        need(name in versions, f"view.versions.{name}: unknown version")
    for name in versions:
        need(name in view["versions"], f"view.versions.{name} is required")
    for index, decision in enumerate(view["decisions"]):
        for position, name in enumerate(decision["versions"]):
            need(name in versions,
                 f"view.decisions[{index}].versions[{position}]: unknown version")
    for item_id in view["items"]:
        need(item_id in items, f"view.items.{item_id}: unknown item id")
    for item_id, item in items.items():
        need(item["retired"] or item_id in view["items"], f"view.items.{item_id} is required")

    titles = {item_id: view["items"].get(item_id, {}).get("title", item["title"])
              for item_id, item in items.items()}
    plans = Plans(inputs, {} if summed is None else summed)
    origin = git_line(["config", "--get", "remote.origin.url"], (0, 1)) or None
    built = {}
    for item_id, item in sorted(items.items()):
        where = "view.items." + item_id
        words = view["items"].get(item_id, {})
        if "duplicates" in words:
            other = words["duplicates"]
            need(other in items and other != item_id, where + ".duplicates: unknown item id")
        evidence = []
        for index, entry in enumerate(words.get("evidence", [])):
            need(entry["version"] in versions, f"{where}.evidence[{index}].version: unknown version")
            status, reason = check_evidence(entry, origin)
            inputs[f"evidence {item_id} {index}"] = status
            evidence.append(dict(entry, published=entry.get("published", False),
                                 status=status, reason=reason))
        member, href = None, None
        plan = words.get("plan")
        if plan and not item["retired"]:
            need(any(link["plan_id"] == plan["plan_id"] and link["version"] == item["target"]
                     for link in links),
                 where + ".plan.plan_id is not linked to the item version")
            member = plans.member(plan["plan_id"], plan["member"], where + ".plan")
            href = plans.href(plan["member"] or plan["plan_id"]) or plans.href(plan["plan_id"])
        built[item_id] = {
            "id": item_id,
            "title": titles[item_id],
            "kind": item["kind"],
            "blocker": item["blocker"],
            "state": item_state(item["retired"], evidence, member, item["target"]),
            "cancelled": bool(member and member["cancelled"]),
            "version": item["target"],
            "outcome": words.get("outcome"),
            "remaining": words.get("remaining"),
            "estimate_points": points(roadmap.amount(item["estimate"])),
            "dependencies": [{"id": dep, "title": titles[dep]}
                             for dep in item["dependencies"]],
            "evidence": evidence,
            "plan_href": href,
            "tasks": member["tasks"] if member else None,
        }

    releases = []
    for name in sorted(versions, key=semver):
        words = view["versions"][name]
        load = snapshot["load"]["versions"][name]
        members = dependency_order(
            [entry for entry in built.values()
             if entry["version"] == name], items)
        linked = sorted((link for link in links if link["version"] == name),
                        key=lambda link: link["revision"])
        href = None
        for link in linked:
            plans.require_plan(link["plan_id"], "roadmap.plan_links")
            href = plans.href(link["plan_id"]) or href
        estimated = not load["incomplete_items"]
        # An entirely unestimated load is unknown, never zero.
        known = estimated or load["total_known_units"] > 0
        excess = max(load["ordinary_excess_scaled_units"], load["total_excess_units"] * 10)
        scenario = words.get("scenario")
        if scenario:
            scenario = {"low_points": points(scenario["low_units"]),
                        "high_points": points(scenario["high_units"]),
                        "method": scenario["method"], "coverage": scenario["coverage"]}
        releases.append({
            "version": name,
            "name": words["name"],
            "goal": words["goal"],
            "state": version_state({entry["state"] for entry in members}),
            "committed": bool(linked),
            "plans": [link["plan_id"] for link in linked],
            "plan_href": href,
            "capacity_points": points(load["capacity_units"]),
            "ordinary_points": points(load["ordinary_units"]) if known else None,
            "blocker_points": points(load["blocker_units"]) if known else None,
            "reserve_points": points(load["reserve_scaled_units"], 100),
            "excess_points": points(excess, 100) if known else None,
            "estimated": estimated,
            "scenario": scenario,
            "risks": words["risks"],
            "next": words["next"],
            "date": versions[name]["date"],
            "items": members,
        })

    horizon = view["horizon"]
    if horizon is not None:
        for index, turn in enumerate(horizon["turns"]):
            for position, item_id in enumerate(turn["items"]):
                where = f"view.horizon.turns[{index}].items[{position}]"
                need(item_id in built, where + ": unknown item id")
                entry = built[item_id]
                need(entry["state"] in ELIGIBLE, where + ": item is not pending and unstarted")
                need(not entry["cancelled"], where + ": item is cancelled")
                need("duplicates" not in view["items"][item_id], where + ": item is a duplicate")
        if not any(turn["items"] for turn in horizon["turns"]):
            horizon = None

    if plans.bundle:
        plans.bundle.verify_inputs()
        inputs.update({"plans/" + key: value for key, value in plans.bundle.inputs.items()})

    return {
        "schema": "tackle-roadmap-model/1",
        "language": view["language"],
        "project": view["project"],
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "roadmap": {key: snapshot[key] for key in ("id", "revision", "date")},
        "versions": releases,
        "unscheduled": dependency_order(
            [entry for entry in built.values()
             if entry["version"] is None and entry["state"] != "retired"], items),
        "retired": dependency_order(
            [entry for entry in built.values() if entry["state"] == "retired"], items),
        "decisions": view["decisions"],
        "inventory": view["inventory"],
        "horizon": horizon,
        "comparison": compare_revisions(paths, *compare, built) if compare else None,
    }


def render(model, template_text, base):
    lang = model["language"]
    ui = UI[lang]
    script = dict(ui["script"])
    script["print_title"] = script["print_title"].format(project=model["project"]["name"])
    data = json.dumps(dict(without_repository(model), ui=script), ensure_ascii=False, sort_keys=True)
    data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    content = ('<div class="tds-roadmap" lang="%s">' % esc(lang)
               + render_intro(model, ui) + render_toolbar(model, ui)
               + render_timeline(model, ui, lang) + render_comparison(model, ui, lang)
               + render_gates(model, ui) + render_pending(model, ui, lang) + "</div>"
               + render_horizon(model, ui))
    return plan_view.fill(template_text, {
        "lang": esc(lang),
        "charset": base["charset"],
        "viewport": base["viewport"],
        "color": base["color"],
        "base_css": base["css"],
        "base_theme": base["theme"],
        "skip": plan_view.fill_some(base["skip"], {"ui_skip": esc(ui["skip"])}),
        "brand": plan_view.fill_some(base["brand"], {"brand": esc(model["project"]["name"])}),
        "theme_button": plan_view.fill_some(base["button"], {"ui_theme": esc(ui["theme"])}),
        "nav": render_nav(model, ui),
        "freshness": esc(ui["language_name"] + " · " + ui["freshness"]),
        "static_copy": esc(ui["static_copy"]),
        "content": content,
        "footer": render_footer(model, ui),
        "data": data,
    })


def esc(value):
    return plan_view.esc(str(value))


def number(value, lang):
    value = round(value, 2)
    shown = str(int(value)) if value == int(value) else str(value)
    return shown.replace(".", ",") if lang == "es" else shown


def plural(ui, key, count):
    return ui[key][0 if count == 1 else 1].format(n=count)


def sentence(value):
    value = value.strip()
    return value if value[-1:] in ".!?…" else value + "."


def mark(status):
    kind = STATUS_MARKS.get(status)
    extra = " tds-mark--" + kind if kind else ""
    return f'<i class="tds-mark{extra}" aria-hidden="true"></i>'


def item_status(entry, committed):
    state = entry["state"]
    if not committed and state in ("planned", "scheduled"):
        return "proposed"
    return "planned" if state == "scheduled" else state


def item_label(ui, entry, committed):
    if entry["cancelled"] and entry["state"] == "planned":
        return ui["cancelled"]
    if not committed and entry["state"] in ("scheduled", "proposed"):
        return ui["candidate"]
    return ui["state"][entry["state"]]


def release_label(ui, release):
    state = release["state"]
    if release["committed"]:
        return ui["state"][state]
    if state in ("scheduled", "planned", "proposed"):
        return ui["state"]["proposed"]
    return ui["state"]["proposed"] + " · " + ui["state"][state]


def tally(items):
    states = [entry["state"] for entry in items]
    return {
        "total": len(states),
        "done": sum(state in DONE for state in states),
        "published": states.count("delivered"),
        "active": states.count("in_progress"),
        "waiting": sum(state in ("planned", "scheduled") for state in states),
        "unknown": states.count("unknown"),
    }


def gap_text(release, ui):
    counts = tally(release["items"])
    if not counts["total"]:
        return ui["no_features"]
    if not release["committed"] and not (counts["done"] or counts["active"] or counts["unknown"]):
        return plural(ui, "candidates", counts["total"])
    parts = [ui["gap"].format(**counts)]
    for key in ("active", "waiting", "unknown"):
        if counts[key]:
            parts.append(ui["gap_" + key].format(n=counts[key]))
    return keep_numbers(", ".join(parts)) + "."


def effort_data(release, ui, lang):
    """Return the effort text and the bar shape; the shape is None when nothing is estimated."""
    capacity = release["capacity_points"]

    def share(value):
        return min(100.0, value * 100 / capacity) if capacity else 0.0

    scenario = release["scenario"]
    approved = release["estimated"] and release["items"]
    if release["ordinary_points"] is not None and (approved or not scenario):
        used = release["ordinary_points"] + release["blocker_points"]
        key = "planned_value" if release["estimated"] else "partial_value"
        return ui[key].format(n=number(used, lang)), (share(used), 0.0, False)
    if scenario:
        low, high = scenario["low_points"], scenario["high_points"]
        shown = ui["range_value"].format(low=number(low, lang), high=number(high, lang))
        return shown, (share(low), share(high) - share(low), True)
    return ui["not_estimated"], None


def render_effort(release, ui, lang):
    value, shape = effort_data(release, ui, lang)
    capacity = ui["of_capacity"].format(n=number(release["capacity_points"], lang))
    return (f'<div class="tds-effort"><p class="tds-effort-value">{esc(value)} '
            f'<span>{esc(capacity)}</span></p>{budget_bar(shape)}</div>')


def render_intro(model, ui):
    project = model["project"]
    releases = model["versions"]
    parts = [sentence(project["what"]), sentence(project["audience"])]
    active = sum(release["committed"] and release["state"] == "in_progress"
                 for release in releases)
    proposed = sum(pending_proposal(release, release["committed"]) for release in releases)
    if active:
        parts.append(plural(ui, "lead_active", active))
    if proposed:
        parts.append(plural(ui, "lead_proposed", proposed))
    return ('<section class="tds-intro" id="overview" aria-labelledby="rm-title">'
            '<h1 class="tds-title" id="rm-title">Roadmap</h1>'
            f'<p class="tds-lead">{esc(keep_numbers(" ".join(parts)))}</p></section>')


def present_statuses(model):
    found = set()
    for release in model["versions"]:
        found.update(item_status(entry, release["committed"]) for entry in release["items"])
        if release["risks"]:
            found.add("risk")
    found.update(entry["state"] for entry in model["unscheduled"])
    if model["decisions"]:
        found.add("decision")
    if model["inventory"]:
        found.add("inventory")
    return [status for status in STATUS_ORDER if status in found]


def render_select(name, label, every, choices):
    options = [("", every, every, '<i class="tds-mark tds-mark--all" aria-hidden="true"></i>')]
    options += choices
    rows = "".join(
        f'<li class="tds-option" id="rm-{name}-{index}" role="option" '
        f'aria-selected="{"true" if not index else "false"}" data-value="{esc(value)}" '
        f'data-label="{esc(short)}">{icon}<span class="tds-option-text">{esc(long)}</span>'
        '<span class="tds-option-count"></span></li>'
        for index, (value, short, long, icon) in enumerate(options))
    return (f'<div class="tds-select" data-tds-filter="{name}">'
            '<button class="tds-control tds-select-button" type="button" role="combobox" '
            'aria-haspopup="listbox" aria-expanded="false" '
            f'aria-controls="rm-{name}-list" aria-labelledby="rm-{name}-label rm-{name}-value">'
            f'<span class="tds-control-label" id="rm-{name}-label">{esc(label)}</span>'
            f'<span class="tds-select-value" id="rm-{name}-value">{esc(every)}</span>'
            '<i class="tds-chevron" aria-hidden="true"></i></button>'
            f'<ul class="tds-options" id="rm-{name}-list" role="listbox" '
            f'aria-labelledby="rm-{name}-label" hidden>{rows}</ul></div>')


def render_toolbar(model, ui):
    releases = []
    for release in model["versions"]:
        releases.append((release["version"], release["version"],
                         release["version"] + " " + release["name"],
                         mark(release_status(release))))
    statuses = [(status, ui["filter"][status], ui["filter"][status], mark(status))
                for status in present_statuses(model)]
    return (
        '<div class="tds-toolbar" role="search" aria-label="Roadmap" data-tds-toolbar hidden>'
        '<div class="tds-control tds-search">'
        f'<label class="tds-control-label" for="rm-q">{esc(ui["search"])}</label>'
        '<input class="tds-search-input" id="rm-q" type="search" autocomplete="off" '
        f'placeholder="{esc(ui["placeholder"])}"></div>'
        + render_select("release", ui["release"], ui["all_releases"], releases)
        + render_select("status", ui["status"], ui["any_status"], statuses)
        + '<button class="tds-control tds-button" type="button" data-tds-clear disabled>'
        f'{esc(ui["clear"])}</button>'
        '<button class="tds-control tds-button tds-button--primary" type="button" data-tds-export '
        f'title="{esc(ui["export_title"])}">{esc(ui["export"])}</button></div>'
        '<p class="tds-result" role="status" data-tds-result hidden></p>'
        f'<div class="tds-empty" data-tds-empty hidden><h2 class="tds-h2">{esc(ui["nothing"])}</h2>'
        f'<p>{esc(ui["nothing_hint"])}</p><button class="tds-control tds-button" type="button" '
        f'data-tds-clear>{esc(ui["clear"])}</button></div>')


def render_station(release, selected, ui, lang):
    version = esc(release["version"])
    classes = "tds-station"
    segments = ""
    if release["committed"]:
        classes += " tds-station--active"
        kinds = {"integrated": "is-done", "delivered": "is-done", "in_progress": "is-check"}
        segments = "".join(
            f'<i class="{kinds[entry["state"]]}"></i>' if entry["state"] in kinds else "<i></i>"
            for entry in release["items"])
    if selected:
        classes += " is-selected"
    return (f'<li class="{classes}"><span class="tds-track" aria-hidden="true">{segments}</span>'
            f'<p class="tds-station-status">{esc(release_label(ui, release))}</p>'
            f'<p class="tds-station-name"><a href="#version-{version}" '
            f'data-tds-station="version-{version}">'
            f'<span class="tds-station-version">{version}</span> '
            f'<span>{esc(release["name"])}</span></a></p>'
            f'<p class="tds-station-goal">{esc(release["goal"])}</p>'
            f'<p class="tds-station-gap">{esc(gap_text(release, ui))}</p>'
            + render_effort(release, ui, lang)
            + f'<p class="tds-station-cue" data-tds-cue>{esc(ui["explore"])}</p></li>')


def render_print_route(releases, ui, lang):
    head = "".join(f"<th>{esc(ui[key])}</th>"
                   for key in ("col_release", "col_focus", "col_outcome", "col_effort"))
    rows = []
    for release in releases:
        focus = release["name"] + " · " + release_label(ui, release)
        value, _ = effort_data(release, ui, lang)
        capacity = ui["of_capacity"].format(n=number(release["capacity_points"], lang))
        rows.append(f'<tr><td>{esc(release["version"])}</td><td>{esc(focus)}</td>'
                    f'<td>{esc(release["goal"])}</td><td>{esc(value + " " + capacity)}</td></tr>')
    return (f'<table class="tds-print-route"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def evidence_url(entry):
    """A web address only for a checked reference on a plain https forge origin."""
    found = FORGE.fullmatch(entry["repository"])
    if entry["status"] != "verified" or not found:
        return None
    host, project = found.groups()
    base = f"https://{host}/{project}"
    if host == "gitlab.com":
        base += "/-"
    if entry["kind"] == "commit":
        return base + "/commit/" + entry["commit"]
    if not re.fullmatch(r"[A-Za-z0-9._+/-]+", entry["ref"]):
        return None
    tags = "/tags/" if host == "gitlab.com" else "/releases/tag/"
    return base + tags + entry["ref"]


def render_evidence(entry, ui):
    ref = entry["ref"]
    if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", ref):
        ref = ref[:12]
    name = esc(ui["kind"][entry["kind"]] + " " + ref)
    url = evidence_url(entry)
    if url:
        name = f'<a href="{esc(url)}">{name}</a>'
    if entry["status"] == "verified":
        verdict = ui["verified"]
        if entry["published"]:
            verdict += ", " + ui["published"]
    else:
        key = entry["status"]
        if key == "unverifiable":
            key = "merge_request" if entry["kind"] == "merge_request" else "ancestor"
        verdict = ui["unverified"].format(reason=ui["reason"][key])
    meta = ui["evidence_meta"].format(version=entry["version"], source=entry["source"],
                                      checked=entry["checked_at"])
    return f"{name}: {esc(sentence(verdict))} {esc(meta)}"


def render_item_details(entry, ui, lang, version_href=None):
    """Outcome, pending work, dependencies, effort, plan link and evidence of one feature."""
    out = []
    if entry["outcome"]:
        out.append(f'<p>{esc(entry["outcome"])}</p>')
    if entry["remaining"]:
        out.append(f'<p><b>{esc(ui["still_needed"])}</b> {esc(entry["remaining"])}</p>')
    if entry["dependencies"]:
        titles = "; ".join(dep["title"] for dep in entry["dependencies"])
        out.append(f'<p><b>{esc(ui["depends"])}</b> {esc(titles)}</p>')
    if entry["evidence"]:
        lines = "<br>".join(render_evidence(found, ui) for found in entry["evidence"])
        out.append(f'<p><b>{esc(ui["evidence"])}</b> {lines}</p>')
    if entry["plan_href"] and entry["plan_href"] != version_href:
        out.append(f'<p class="tds-plan-link"><a href="{esc(entry["plan_href"])}">'
                   f'{esc(ui["open_plan"])}</a></p>')
    effort = []
    if entry["tasks"]:
        effort.append(f'<p>{esc(ui["tasks"].format(**entry["tasks"]))}</p>')
    size = entry["estimate_points"]
    if size is None:
        effort.append(f'<p>{esc(ui["not_estimated"])}</p>')
    else:
        key = 0 if size == 1 else 1
        effort.append(f'<p>{esc(ui["points"][key].format(n=number(size, lang)))}</p>')
        if size <= 25:
            effort.append(f'<i class="tds-units" style="--tds-n:{size:g}" aria-hidden="true"></i>')
    out.append(f'<div class="tds-cell-effort">{"".join(effort)}</div>')
    return "".join(out)


def render_cell(entry, release, ui, lang):
    status = item_status(entry, release["committed"])
    return (f'<li class="tds-cell" data-tds-item data-release="{esc(release["version"])}" '
            f'data-status="{status}"><p class="tds-cell-state">{mark(status)}'
            f'{esc(item_label(ui, entry, release["committed"]))}</p>'
            f'<h4 class="tds-h4">{esc(entry["title"])}</h4>'
            + render_item_details(entry, ui, lang, release["plan_href"]) + "</li>")


def capacity_fact(release, ui, lang):
    capacity = release["capacity_points"]
    reserve = release["reserve_points"]
    ordinary = release["ordinary_points"]
    scenario = release["scenario"]
    _, shape = effort_data(release, ui, lang)
    title = ui["capacity"]
    notes = [ui["reserve"].format(n=number(reserve, lang))]
    bar = ""
    load_notes = []
    if ordinary is not None:
        used = ordinary + release["blocker_points"]
        if release["blocker_points"]:
            load_notes.append(ui["blockers"].format(n=number(release["blocker_points"], lang)))
        if release["excess_points"]:
            load_notes.append(ui["excess"].format(n=number(release["excess_points"], lang)))
        elif release["estimated"]:
            margin = max(0, min(capacity - reserve - ordinary, capacity - used))
            load_notes.append(ui["margin"].format(n=number(margin, lang)))
    if shape is None:
        head = ui["capacity_unknown"].format(capacity=number(capacity, lang))
    elif shape[2]:
        title = ui["scenario"]
        head = ui["scenario_value"].format(low=number(scenario["low_points"], lang),
                                           high=number(scenario["high_points"], lang))
        notes.insert(0, ui["scenario_note"].format(method=scenario["method"],
                                                   coverage=scenario["coverage"]))
        if ordinary is not None and release["items"]:
            notes.append(sentence(ui["capacity_partial"].format(
                used=number(used, lang), capacity=number(capacity, lang))))
            notes += load_notes
    else:
        key = "capacity_planned" if release["estimated"] else "capacity_partial"
        head = ui[key].format(used=number(used, lang), capacity=number(capacity, lang))
        bar = budget_bar(shape)
        notes += load_notes
    return title, head, bar, " ".join(notes)


def fact(title, strong, body, release=None, status="", bar=""):
    attrs = ""
    if release is not None:
        attrs = f' data-tds-item data-release="{esc(release)}" data-status="{status}"'
    return (f'<div class="tds-fact"{attrs}><dt>{esc(title)}</dt><dd><strong>{esc(strong)}</strong>'
            f'{bar}{esc(body)}</dd></div>')


def render_facts(release, ui, lang):
    version = release["version"]
    status = release_status(release)
    title_capacity, head, bar, body = capacity_fact(release, ui, lang)
    facts = []
    if release["committed"]:
        counts = tally(release["items"])
        waiting = [entry for entry in release["items"]
                   if entry["state"] in ("planned", "scheduled")]
        sizes = [entry["estimate_points"] for entry in waiting
                 if entry["estimate_points"] is not None]
        notes = []
        if sizes:
            notes.append(ui["waiting_points"].format(n=number(sum(sizes), lang)))
        if len(waiting) > len(sizes):
            notes.append(ui["waiting_missing"].format(n=len(waiting) - len(sizes)))
        title = plural(ui, "waiting_value", len(waiting)) if waiting else ui["nothing_waiting"]
        facts.append(fact(title_capacity, head, body, version, status, bar))
        facts.append(fact(ui["not_started"], title, " ".join(notes), version, status))
        facts.append(fact(
            ui["publication"],
            ui["published_count"].format(n=counts["published"], total=counts["total"]),
            ui["integrated_count"].format(n=counts["done"], total=counts["total"]),
            version, status))
        facts.append(fact(ui["next"], release["next"], "", version, status))
    else:
        facts.append(fact(title_capacity, head, body, version, status, bar))
        facts.append(fact(ui["next"], release["next"], "", version, status))
        facts.append(fact(ui["commitment"], ui["proposal_only"], ui["proposal_note"],
                          version, status))
    return f'<dl class="tds-facts" data-tds-group>{"".join(facts)}</dl>'


def render_panel(release, selected, ui, lang):
    version = esc(release["version"])
    committed = release["committed"]
    classes = "tds-panel" + ("" if committed else " tds-panel--proposed")
    if selected:
        classes += " is-selected"
    if committed:
        title = ui["step_title"].format(version=release["version"]) + " · " + release["name"]
    else:
        title = release["version"] + " · " + release["name"]
    lead = release["goal"]
    if release["date"]:
        lead = sentence(lead) + " " + ui["date"].format(date=release["date"])
    button = ""
    if not committed:
        button = ('<a class="tds-control tds-button" href="#plans">'
                  f'{esc(ui["steps_to_commit"])}</a>')
    elif release["plan_href"]:
        button = ('<a class="tds-control tds-button tds-button--primary" '
                  f'href="{esc(release["plan_href"])}">{esc(ui["open_plan"])}</a>')
    if release["items"]:
        cells = "".join(render_cell(entry, release, ui, lang) for entry in release["items"])
        cells = f'<ul class="tds-cells" role="list">{cells}</ul>'
    else:
        cells = (f'<ul class="tds-cells" role="list"><li class="tds-cell">'
                 f'<p>{esc(ui["no_features"])}</p></li></ul>')
    return (f'<article class="{classes}" id="version-{version}" '
            f'aria-labelledby="version-{version}-title" data-release="{version}" '
            f'data-plans="{esc(" ".join(release["plans"]))}" data-name="{esc(release["name"])}"><div class="tds-panel-head"><div>'
            f'<h3 class="tds-h3" id="version-{version}-title" tabindex="-1">{esc(title)}</h3>'
            f'<p>{esc(lead)}</p></div>{button}</div>{cells}'
            + render_facts(release, ui, lang) + "</article>")


def proposal_items(model):
    entries = list(model["unscheduled"])
    for release in model["versions"]:
        if not release["committed"]:
            entries += release["items"]
    return [entry for entry in entries if pending_proposal(entry)]


def render_brief(model, ui, lang):
    committed = [release for release in model["versions"] if release["committed"]]
    counts = tally([entry for release in committed for entry in release["items"]])
    facts = []
    if committed:
        notes = [ui["gap_" + key].format(n=counts[key])
                 for key in ("active", "waiting", "unknown") if counts[key]]
        facts.append(fact(ui["delivery"], ui["delivery_value"].format(**counts),
                          ", ".join(notes)))
        current = next((release for release in committed if release["state"] not in DONE),
                       committed[-1])
        title, head, _, body = capacity_fact(current, ui, lang)
        facts.append(fact(title + " · " + current["version"], head, body))
    else:
        facts.append(fact(ui["delivery"], ui["no_commitment"], ""))
    future = proposal_items(model)
    if future:
        facts.append(fact(ui["future"], plural(ui, "candidates", len(future)),
                          ui["future_note"]))
    note = ui["brief_note"].format(date=model["generated_at"][:10])
    return (f'<section class="tds-print-brief"><h2 class="tds-h2">{esc(ui["watch"])}</h2>'
            f'<dl class="tds-facts">{"".join(facts)}</dl>'
            f'<p class="tds-note">{esc(note)}</p></section>')


def selected_version(releases):
    for wanted in (("in_progress",), ("planned", "scheduled", "unknown")):
        for release in releases:
            if release["state"] in wanted:
                return release["version"]
    return releases[0]["version"] if releases else None


def render_timeline(model, ui, lang):
    releases = model["versions"]
    selected = selected_version(releases)
    proposed = any(not release["committed"] for release in releases)
    title = ui["timeline_proposed"] if proposed else ui["timeline"]
    keys = "".join(
        f"<li>{mark(status)}{esc(ui[key])}</li>"
        for status, key in (("delivered", "key_done"), ("in_progress", "key_active"),
                            ("planned", "key_waiting"), ("proposed", "key_proposed")))
    stations = "".join(render_station(release, release["version"] == selected, ui, lang)
                       for release in releases)
    panels = "".join(render_panel(release, release["version"] == selected, ui, lang)
                     for release in releases)
    note = ui["note_points"]
    if not any(release["date"] for release in releases):
        note += " " + ui["note_no_dates"]
    return (
        '<section class="tds-section tds-section--route" id="versions" '
        'aria-labelledby="rm-versions-title"><div class="tds-section-head">'
        f'<h2 class="tds-h2" id="rm-versions-title">{esc(title)}</h2>'
        f'<ul class="tds-key" aria-label="{esc(ui["key_label"])}">{keys}</ul></div>'
        f'<div class="tds-budget-key"><b>{esc(ui["budget_title"])}</b>'
        f'<span><i></i>{esc(ui["budget_planned"])}</span>'
        f'<span><i></i>{esc(ui["budget_high"])}</span>'
        f'<span><i></i>{esc(ui["budget_reserve"])}</span></div>'
        '<div class="tds-window" hidden>'
        '<button type="button" class="tds-control tds-button" data-page="-1" '
        f'aria-label="{esc(ui["previous_label"])}">{esc(ui["earlier"])}</button>'
        '<span role="status"></span>'
        '<button type="button" class="tds-control tds-button" data-page="1" '
        f'aria-label="{esc(ui["next_label"])}">{esc(ui["later"])}</button></div>'
        + render_print_route(releases, ui, lang)
        + f'<ol class="tds-route">{stations}</ol>'
        + render_brief(model, ui, lang)
        + f'<div class="tds-lens" data-tds-lens>{panels}</div>'
        f'<p class="tds-note">{esc(note)}</p></section>')


def render_comparison(model, ui, lang):
    report = model["comparison"]
    if not report:
        return ""

    def size(value):
        return ui["not_estimated"] if value is None else number(value, lang)

    def place(value):
        return ui["no_version"] if value is None else value

    def ledger(key, rows):
        body = "".join(f"<li><b>{esc(title)}</b><span>{esc(detail)}</span></li>"
                       for title, detail in rows) or f'<li><span>{esc(ui["none"])}</span></li>'
        return (f'<div class="tds-ledger"><h3 class="tds-h3">{esc(ui[key])} '
                f'({len(rows)})</h3><ul role="list">{body}</ul></div>')

    changed = [
        ("added", [(e["title"], place(e["version"])) for e in report["added"]]),
        ("retired", [(e["title"], "") for e in report["retired"]]),
        ("moved", [(e["title"], "%s → %s · %s" % (
            place(e["origin"]), place(e["destination"]), plural(ui, "changes", e["changes"])))
            for e in report["moved"]]),
        ("estimates", [(e["title"], "%s → %s" % (size(e["before_points"]),
                                                 size(e["after_points"])))
                       for e in report["estimates"]]),
        ("capacity_changes", [(e["version"], "%s → %s" % (
            ui["no_data"] if e["before_points"] is None else number(e["before_points"], lang),
            number(e["after_points"], lang))) for e in report["capacity"]]),
    ]
    present = [
        ("delivered", [(e["title"], "") for e in report["delivered"]]),
        ("obligations", [(e["title"], ui["state"][e["state"]]) for e in report["obligations"]]),
    ]
    ledgers = [ledger(key, rows) for key, rows in changed]
    cost = report["observed_cost"]
    cost = ui["no_data"] if cost is None else str(cost)
    ledgers.append(f'<div class="tds-ledger"><h3 class="tds-h3">{esc(ui["cost"])}</h3>'
                   f'<ul role="list"><li><span>{esc(cost)}</span></li></ul></div>')
    title = ui["comparison"].format(**report)
    source = ui["comparison_dates"].format(
        before=report.get("before_date") or ui["no_data"],
        after=report.get("after_date") or ui["no_data"])
    current = ui["current_state"].format(date=model["generated_at"][:10])
    return ('<section class="tds-section" id="comparison" aria-labelledby="rm-comparison-title">'
            f'<div class="tds-section-head"><h2 class="tds-h2" id="rm-comparison-title">'
            f'{esc(title)}</h2><p>{esc(source)}</p></div>'
            f'<div class="tds-ledgers" id="comparison-changes">{"".join(ledgers)}</div>'
            '<div id="comparison-current"><div class="tds-section-head">'
            f'<h2 class="tds-h2">{esc(current)}</h2></div><div class="tds-ledgers">'
            f'{"".join(ledger(key, rows) for key, rows in present)}</div></div></section>')


def render_steps(steps, ui):
    rows = "".join(
        f'<li{" class=" + chr(34) + kind + chr(34) if kind else ""}><b>{esc(ui[name])}</b>'
        f'<span>{esc(detail)}</span></li>' for name, kind, detail in steps)
    return f'<ol class="tds-steps tds-steps--five">{rows}</ol>'


def release_steps(release, ui):
    items = release["items"]
    counts = tally(items)
    total = counts["total"]
    built = sum(entry["state"] in DONE or bool(
        entry["tasks"] and entry["tasks"]["total"] == entry["tasks"]["done"])
        for entry in items)
    steps = [("assess", bool(total), ui["done"] if total else ui["waiting"]),
             ("commit", bool(total), ui["done"] if total else ui["waiting"])]
    for name, value in (("build", built), ("integrate", counts["done"]),
                        ("publish", counts["published"])):
        steps.append((name, bool(total) and value == total,
                      ui["of"].format(n=value, total=total)))
    result, pending = [], True
    for name, done, detail in steps:
        kind = "is-done" if done else ("is-next" if pending else "")
        pending = pending and done
        result.append((name, kind, detail))
    return result


def render_gates(model, ui):
    gates = []
    for release in model["versions"]:
        if not release["committed"]:
            continue
        status = release_status(release)
        text_line = sentence(gap_text(release, ui)) + " " + release["next"]
        gates.append(
            f'<li class="tds-gate" data-tds-item data-release="{esc(release["version"])}" '
            f'data-status="{status}"><div><h3 class="tds-h3">'
            f'{esc(release["version"] + " · " + release["name"])}</h3><p>{esc(text_line)}</p></div>'
            + render_steps(release_steps(release, ui), ui) + "</li>")
    proposals = [release["version"] for release in model["versions"]
                 if pending_proposal(release, release["committed"])]
    candidates = len(proposal_items(model))
    if proposals or candidates:
        steps = [("assess", "is-next", plural(ui, "candidates", candidates))]
        steps += [(name, "", ui["waiting"])
                  for name in ("commit", "build", "integrate", "publish")]
        text_line = ui["proposals_text"].format(versions=len(proposals), items=candidates)
        gates.append(
            f'<li class="tds-gate" data-tds-item data-release="{esc(" ".join(proposals))}" '
            f'data-status="proposed"><div><h3 class="tds-h3">{esc(ui["proposals_title"])}</h3>'
            f'<p>{esc(text_line)}</p></div>{render_steps(steps, ui)}</li>')
    body = (f'<ul class="tds-gates" role="list">{"".join(gates)}</ul>' if gates
            else f'<p>{esc(ui["no_gates"])}</p>')
    return ('<section class="tds-section" id="plans" aria-labelledby="rm-plans-title" '
            'data-tds-group><div class="tds-section-head">'
            f'<h2 class="tds-h2" id="rm-plans-title">{esc(ui["gates"])}</h2></div>{body}</section>')


def ledger_row(release, status, body):
    return (f'<li data-tds-item data-release="{esc(release)}" data-status="{status}">'
            f'{body}</li>')


def render_ledger(title, rows):
    if not rows:
        return ""
    return (f'<div class="tds-ledger" data-tds-group><h3 class="tds-h3">{esc(title)}</h3>'
            f'<ul role="list">{"".join(rows)}</ul></div>')


def render_pending(model, ui, lang):
    releases = model["versions"]
    active = [(entry, release["committed"]) for release in releases for entry in release["items"]]
    active += [(entry, False) for entry in model["unscheduled"]]
    states = {entry["id"]: entry["state"] for entry, _ in active}
    states.update({entry["id"]: entry["state"] for entry in model["retired"]})

    decisions = [ledger_row(" ".join(decision["versions"]), "decision",
                            f'<b>{esc(decision["title"])}</b>'
                            f'<span>{esc(decision["impact"])}</span>')
                 for decision in model["decisions"]]
    risks = [ledger_row(release["version"], "risk",
                        f'<b>{esc(risk["title"])}</b><span>{esc(risk["detail"])}</span>'
                        f'<span>{esc(release["version"] + " · " + release["name"])}</span>')
             for release in releases for risk in release["risks"]]
    waits = []
    for entry, committed in active:
        for dep in entry["dependencies"]:
            if states.get(dep["id"]) not in DONE:
                waits.append(ledger_row(
                    entry["version"] or "", item_status(entry, committed),
                    f'<b>{esc(entry["title"])}</b>'
                    f'<span>{esc(ui["waits_for"].format(title=dep["title"]))}</span>'))
    unscheduled = [ledger_row(
        "", entry["state"],
        f'<b>{esc(entry["title"])}</b><span>{esc(item_label(ui, entry, False))}</span>'
        + render_item_details(entry, ui, lang)) for entry in model["unscheduled"]]
    ledgers = (render_ledger(ui["decisions"], decisions) + render_ledger(ui["risks"], risks)
               + render_ledger(ui["dependencies"], waits)
               + render_ledger(ui["unscheduled"], unscheduled))
    body = (f'<div class="tds-ledgers">{ledgers}</div>' if ledgers
            else f'<p>{esc(ui["nothing_open"])}</p>')
    return ('<section class="tds-section" id="pending" aria-labelledby="rm-pending-title" '
            'data-tds-group><div class="tds-section-head">'
            f'<h2 class="tds-h2" id="rm-pending-title">{esc(ui["open"])}</h2></div>{body}'
            + render_inventories(model, ui) + "</section>")


def render_inventories(model, ui):
    sets = []
    for collection, style in (("obligation", "obligations"), ("correction", "fixes")):
        groups = [group for group in model["inventory"] if group["collection"] == collection]
        if not groups:
            continue
        words = ui["collection"][collection]
        total = sum(len(group["entries"]) for group in groups)
        noun = words["one"] if total == 1 else words["many"]
        figure = (f'<p class="tc-figure"><b>{total}</b> <span>'
                  f'{esc(noun + " / " + plural(ui, "themes", len(groups)))}</span></p>')
        heading = (f'<h3 id="tc-{style}-title">{esc(words["motto"])}</h3>'
                   f'<p class="tc-why">{esc(words["why"])}</p>')
        if collection == "correction":
            heading = f'<div class="tc-intro-text">{heading}</div>'
        details = []
        for index, group in enumerate(groups):
            count = len(group["entries"])
            label = f'{count} {words["one"] if count == 1 else words["many"]}'
            rows = "".join(f'<li data-tds-item data-status="inventory">{esc(value)}</li>'
                           for value in group["entries"])
            is_open = " open" if collection == "obligation" and not index else ""
            details.append(
                f'<details data-tds-group{is_open}><summary>'
                f'<span class="tc-name">{esc(group["title"])}</span>'
                f'<span class="tc-reason">{esc(group["reason"])}</span>'
                f'<span class="tc-count"><i style="--n:{count}" aria-hidden="true"></i>'
                f'<span>{esc(label)}</span></span></summary><ul>{rows}</ul></details>')
        sets.append(
            f'<section data-tds-group class="tc-set tc-{style}" '
            f'aria-labelledby="tc-{style}-title"><div class="tc-intro">{figure}{heading}</div>'
            f'<div class="tc-ledger">{"".join(details)}</div></section>')
    if not sets:
        return ""
    return ('<div class="tds-inventories tds-collection" data-tds-inventories data-tds-group>'
            f'<header class="tc-head"><h2>{esc(ui["inventories"])}</h2>'
            f'<p class="tc-lead">{esc(ui["inventories_lead"])}</p>'
            f'<p class="tc-note">{esc(ui["inventories_note"])}</p></header>'
            + "".join(sets) + "</div>")


def render_horizon(model, ui):
    horizon = model["horizon"]
    if horizon is None:
        return ""
    turns = "".join(
        f'<div class="tds-horizon__turn"><h3>{esc(turn["title"])}</h3>'
        f'<p>{esc(turn["text"])}</p></div>' for turn in horizon["turns"] if turn["items"])
    return (
        '<section id="horizon" class="tds-horizon" aria-labelledby="horizon-title">'
        '<div class="tds-horizon__inner"><header class="tds-horizon__open">'
        f'<h2 id="horizon-title" class="tds-horizon__title">{esc(horizon["title"])}</h2>'
        f'<p class="tds-horizon__lead">{esc(horizon["lead"])}</p></header>'
        f'<div class="tds-horizon__thread">{turns}</div><div class="tds-horizon__close">'
        f'<p class="tds-horizon__question">{esc(horizon["question"])}</p>'
        f'<p class="tds-horizon__note">{esc(ui["horizon_note"])}</p>'
        f'<nav class="tds-horizon__links" aria-label="{esc(ui["horizon_links"])}">'
        f'<a href="#pending">{esc(ui["open_ideas"])}</a>'
        f'<a href="#versions">{esc(ui["see_path"])}</a></nav></div></div></section>')


def render_nav(model, ui):
    links = [("overview", "nav_overview"), ("versions", "nav_timeline"), ("plans", "nav_plans"),
             ("pending", "nav_pending")]
    if model["horizon"] is not None:
        links.append(("horizon", "nav_vision"))
    return "".join(f'<a href="#{anchor}">{esc(ui[key])}</a>' for anchor, key in links)


def render_footer(model, ui):
    parts = [model["project"]["name"],
             ui["snapshot"].format(date=model["generated_at"][:10]),
             ui["revision"].format(n=model["roadmap"]["revision"]),
             ui["language_name"]]
    return f'{esc(" · ".join(parts))} · <a href="#main">{esc(ui["top"])}</a>'


def date_comparison(report, paths):
    """Record the date of both compared revisions as the source of the comparison."""
    for side in ("before", "after"):
        report[side + "_date"] = roadmap.output(roadmap.load(paths, report[side]))["date"][:10]


def dependency_order(entries, items):
    """Dependencies first, through any chain; otherwise by title."""
    def ancestors(item_id):
        found, pending = set(), list(items[item_id]["dependencies"])
        while pending:
            dep = pending.pop()
            if dep not in found:
                found.add(dep)
                pending.extend(items[dep]["dependencies"])
        return found

    waits = {entry["id"]: ancestors(entry["id"]) for entry in entries}
    left = sorted(entries, key=lambda entry: (entry["title"].casefold(), entry["id"]))
    ordered = []
    while left:
        present = {entry["id"] for entry in left}
        chosen = next((entry for entry in left if not waits[entry["id"]] & present), left[0])
        left.remove(chosen)
        ordered.append(chosen)
    return ordered


def budget_bar(shape):
    if not shape:
        return ""
    low, band, ranged = shape
    extra = " tds-budget--range" if ranged else ""
    return (f'<div class="tds-budget{extra}" aria-hidden="true" '
            f'style="--low:{low:.4f}%;--band:{band:.4f}%"><i></i><i></i><i></i></div>')


def keep_numbers(value):
    """Keep a number on the same line as the word that follows it."""
    return re.sub(r"(?<=\d) (?=[^\W\d_])", "\u00a0", value)


def without_repository(value):
    """Copy the model for the page without repository addresses."""
    if isinstance(value, dict):
        return {key: without_repository(entry) for key, entry in value.items()
                if key != "repository"}
    if isinstance(value, list):
        return [without_repository(entry) for entry in value]
    return value


def pending_proposal(subject, committed=False):
    """The one test for a version or feature that is still only a proposal."""
    return not committed and subject["state"] not in DONE


def release_status(release):
    if pending_proposal(release, release["committed"]):
        return "proposed"
    return "planned" if release["state"] in ("scheduled", "empty") else release["state"]


def read_templates():
    try:
        document = TEMPLATE.read_text(encoding="utf-8")
        own = re.findall(r"^(`{3,})html[^\n]*\n(.*?)^\1", document, re.M | re.S)
        if len(own) != 1:
            raise ValueError("the roadmap template needs exactly one html block")
        source = BASE_TEMPLATE.read_text(encoding="utf-8")
        blocks = re.findall(r"^(`{3,})html[^\n]*\n(.*?)^\1", source, re.M | re.S)
        block = next((body for _, body in blocks if "/* tackle-base:start */" in body), source)
        return own[0][1].rstrip("\n"), plan_view.base_parts(block)
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read the templates: {exc}") from exc


def input_record(inputs, paths, compare):
    for path in paths:
        inputs["roadmap " + path.name] = plan_view.file_digest(path)
    inputs["view.json"] = plan_view.file_digest(VIEW)
    for path in (TEMPLATE, BASE_TEMPLATE, Path(__file__).resolve(), HERE / "roadmap.py",
                 HERE / "initiative.py", HERE / "plan_view.py"):
        inputs["tool " + path.name] = plan_view.file_digest(path)
    inputs["compare"] = "%d:%d" % compare if compare else "none"
    inputs = dict(sorted(inputs.items()))
    return {"schema": "tackle-input-digest/1", "digest": initiative.sha(initiative.encode(inputs)),
            "inputs": inputs, "map": "none", "map_scope": "none"}


def saved_compare():
    header = plan_view.read_page_header(OUTPUT)
    found = re.search(r'<meta name="tackle-input-digest" content="([^"]*)">', header)
    try:
        pair = json.loads(html.unescape(found.group(1)))["inputs"]["compare"]
        before, after = pair.split(":")
        return int(before), int(after)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def write_page(page, record):
    digest = json.dumps(record, separators=(",", ":"))
    meta = '<meta name="tackle-input-digest" content="%s">' % plan_view.esc(digest)
    page = re.sub(r"(?i)(<head\b[^>]*>)", lambda found: found.group(1) + meta, page)
    revision = initiative.sha(page.encode("utf-8"))[:16]
    meta = '<meta name="tackle-file-revision" content="%s" data-stamp="%s" data-page="%s">' % (
        revision, STAMP.name, OUTPUT.name)
    page = re.sub(r"(?i)(<head\b[^>]*>)", lambda found: found.group(1) + meta, page)
    stamp = ("window.TacklePlanViewStamp=window.TacklePlanViewStamp||{};"
             "window.TacklePlanViewStamp[%s]=%s;\n") % (
        json.dumps(OUTPUT.name), json.dumps(revision))
    for target, content in ((OUTPUT, page + "\n"), (STAMP, stamp)):
        roadmap.no_links(target)
        partial = target.with_name("." + target.name + ".partial")
        roadmap.no_links(partial)
        partial.write_text(content, encoding="utf-8")
        os.replace(partial, target)


def private_plans(view, summed):
    """The plans or parts the page takes progress from whose boards Git ignores."""
    linked = {item["plan"]["member"] or item["plan"]["plan_id"] for item in view["items"].values() if item["plan"]}
    names = sorted({name for slug in linked for name in summed.get(slug, [slug])})
    boards = {str(plan_folder(name) / "task-board.md"): name for name in names}
    hidden = roadmap.ignored(list(boards)) if boards else ()
    return [name for board, name in boards.items() if board in hidden]


def run(args):
    roadmap.repository()
    if args.check and not OUTPUT.is_file():
        print("view stale: no preview")
        return 1
    paths = roadmap.names()
    if not paths:
        raise InputError("no roadmap revisions found")
    private = roadmap.visibility([VIEW, OUTPUT, STAMP])
    compare = saved_compare() if args.check else args.compare and tuple(args.compare)
    if compare and not 1 <= compare[0] < compare[1] <= len(paths):
        raise InputError("compare needs existing revisions A < B")
    template, base = read_templates()
    view = load_view(VIEW)
    inputs, summed = {}, {}
    model = build_model(view, paths, compare, inputs, summed)
    record = input_record(inputs, paths, compare)
    if args.check:
        return plan_view.check_view(record, OUTPUT)
    if model["comparison"]:
        date_comparison(model["comparison"], paths)
    write_page(render(model, template, base), record)
    exposed = [] if private else private_plans(view, summed)
    if exposed:
        print("roadmap view: this page is not private and shows progress of private plans: " + ", ".join(exposed),
              file=sys.stderr)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--check", action="store_true", help="Compare inputs without writing")
    actions.add_argument("--compare", nargs=2, type=int, metavar=("A", "B"),
                         help="Add a comparison of two roadmap revisions")
    args = parser.parse_args(argv)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    try:
        return run(args)
    except (InputError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        code, message = 2, str(exc)
    except roadmap.Error as exc:
        message = str(exc)
        code = 2 if message.startswith("git ") and " failed:" in message else 1
    except (Reject, ValueError, TypeError, KeyError, RecursionError) as exc:
        code, message = 1, str(exc)
    print("roadmap view: " + message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
