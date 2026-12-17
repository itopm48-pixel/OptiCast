"""Panel local: cuentas, archivos privados y programación."""
import functools
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from pathlib import Path

import click
from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

panel = Blueprint("panel", __name__)
SCREENS = ("comedor", "crosscutter", "extrusion", "vulcas", "kalandria", "confections")
WEEKDAYS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")

DEPARTMENT_COLORS = (
    {"bg": "#0ea5e9", "border": "#0284c7", "text": "#ffffff"},  # Sky Blue
    {"bg": "#f59e0b", "border": "#d97706", "text": "#ffffff"},  # Amber / Orange
    {"bg": "#10b981", "border": "#059669", "text": "#ffffff"},  # Emerald Green
    {"bg": "#8b5cf6", "border": "#7c3aed", "text": "#ffffff"},  # Violet / Purple
    {"bg": "#f43f5e", "border": "#e11d48", "text": "#ffffff"},  # Rose / Pink
    {"bg": "#06b6d4", "border": "#0891b2", "text": "#ffffff"},  # Cyan
    {"bg": "#6366f1", "border": "#4f46e5", "text": "#ffffff"},  # Indigo
    {"bg": "#eab308", "border": "#ca8a04", "text": "#ffffff"},  # Golden Yellow
)


def department_color(dept_name, dept_id=0):
    """Asigna un color consistente de `DEPARTMENT_COLORS` para un departamento en la línea de tiempo."""
    idx = (int(dept_id) if dept_id else sum(ord(c) for c in str(dept_name))) % len(DEPARTMENT_COLORS)
    return DEPARTMENT_COLORS[idx]


def time_to_seconds(clock_str):
    """Convierte una hora `'HH:MM'` en segundos transcurridos desde medianoche."""
    parts = clock_str.split(":")
    return int(parts[0]) * 3600 + int(parts[1]) * 60


def schedule_intervals(days, start, end, seconds, mode):
    """Calcula los intervalos `[inicio, fin)` en segundos dentro de la semana (0..604800).

    Maneja avisos puntuales (`moment`), intervalos (`window`) y cruces de medianoche/domingo.
    """
    intervals = []
    week_seconds = 7 * 86400
    start_time_sec = time_to_seconds(start)
    if mode == "moment":
        duration = int(seconds)
    else:
        end_time_sec = time_to_seconds(end)
        if end_time_sec > start_time_sec:
            duration = end_time_sec - start_time_sec
        else:
            duration = (86400 - start_time_sec) + end_time_sec

    for day_str in days:
        d = int(day_str)
        t_start = d * 86400 + start_time_sec
        t_end = t_start + duration
        if t_end > week_seconds:
            intervals.append((t_start, week_seconds))
            intervals.append((0, t_end - week_seconds))
        else:
            intervals.append((t_start, t_end))
    return intervals


def check_schedule_conflict(db, targets, days, start, end, seconds, mode, exclude_id=None):
    """Verifica que una programación no se cruce con otra activa en la misma TV y día.

    Lanza `ValueError` con el detalle del anuncio en conflicto si hay solapamiento.
    """
    new_intervals = schedule_intervals(days, start, end, seconds, mode)
    query = """
        SELECT s.*, acc.name AS department_name
        FROM schedules s
        JOIN accounts acc ON acc.id = s.owner
        WHERE s.enabled = 1
    """
    params = []
    if exclude_id:
        query += " AND s.id != ?"
        params.append(exclude_id)
    active_schedules = db.execute(query, params).fetchall()

    for other in active_schedules:
        other_targets = set(json.loads(other["targets"]))
        common_targets = set(targets) & other_targets
        if not common_targets:
            continue
        other_days = json.loads(other["days"])
        other_intervals = schedule_intervals(
            other_days, other["start"], other["end"], other["seconds"], other["mode"]
        )
        has_conflict = False
        conflict_point = 0
        for (s1, e1) in new_intervals:
            for (s2, e2) in other_intervals:
                if max(s1, s2) < min(e1, e2):
                    has_conflict = True
                    conflict_point = max(s1, s2)
                    break
            if has_conflict:
                break

        if has_conflict:
            day_idx = (conflict_point // 86400) % 7
            conflict_day_name = WEEKDAYS[day_idx]
            screen_list = ", ".join(sorted(common_targets))
            other_title = other["title"]
            dept = other["department_name"]
            raise ValueError(
                f"El horario se cruza con '{other_title}' ({dept}) en la pantalla '{screen_list}' el día {conflict_day_name}."
            )


def database():
    if "db" not in g:
        root = Path(current_app.config.get("DATA_DIR", current_app.instance_path))
        root.mkdir(parents=True, exist_ok=True)
        (root / "uploads").mkdir(exist_ok=True)
        g.db = sqlite3.connect(root / "opticast.sqlite", timeout=10)
        g.db.row_factory = sqlite3.Row
        initialized = current_app.extensions.setdefault("opticast_databases", set())
        if str(root) in initialized:
            return g.db
        g.db.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0);
        CREATE UNIQUE INDEX IF NOT EXISTS one_department_account ON accounts(name) WHERE admin=0;
        CREATE TABLE IF NOT EXISTS assets (
            id TEXT PRIMARY KEY, owner INTEGER, name TEXT NOT NULL, filename TEXT NOT NULL,
            targets TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
            seconds INTEGER NOT NULL DEFAULT 5, builtin INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS shifts (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, start TEXT NOT NULL,
            end TEXT NOT NULL, days TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS schedules (
            id TEXT PRIMARY KEY, owner INTEGER NOT NULL, asset TEXT NOT NULL,
            title TEXT NOT NULL, targets TEXT NOT NULL, days TEXT NOT NULL,
            start TEXT NOT NULL, end TEXT, seconds INTEGER NOT NULL,
            mode TEXT NOT NULL, shift_id INTEGER, enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS carousel_items (
            screen TEXT NOT NULL, asset TEXT NOT NULL, position INTEGER NOT NULL,
            seconds INTEGER NOT NULL DEFAULT 5, PRIMARY KEY(screen, asset));
        CREATE TABLE IF NOT EXISTS external_items (
            asset TEXT PRIMARY KEY, group_key TEXT NOT NULL, expires_at INTEGER);
        CREATE TABLE IF NOT EXISTS migrations (name TEXT PRIMARY KEY);
        """)
        # Importar una sola vez la publicación existente, conservando su orden.
        if not g.db.execute("SELECT 1 FROM migrations WHERE name='carousel_items'").fetchone():
            positions = {screen: 0 for screen in SCREENS}
            for asset in g.db.execute("SELECT * FROM assets WHERE enabled=1 ORDER BY name,id").fetchall():
                for screen in json.loads(asset["targets"]):
                    if screen in positions:
                        g.db.execute("INSERT OR IGNORE INTO carousel_items VALUES(?,?,?,?)",
                                     (screen, asset["id"], positions[screen], asset["seconds"]))
                        positions[screen] += 1
            g.db.execute("INSERT INTO migrations VALUES('carousel_items')")
        if not g.db.execute("SELECT 1 FROM shifts").fetchone():
            g.db.executemany("INSERT INTO shifts(name,start,end,days) VALUES (?,?,?,?)", (
                ("Turno 1 · por confirmar", "06:00", "14:00", "[]"),
                ("Turno 2 · por confirmar", "14:00", "22:00", "[]")))
        g.db.commit()
        initialized.add(str(root))
    return g.db


def root_dir():
    return Path(current_app.config.get("DATA_DIR", current_app.instance_path))


def api_key():
    """Obtiene o genera en `instance/api.key` la clave secreta para la API externa."""
    configured = current_app.config.get("API_KEY") or os.environ.get("OPTICAST_API_KEY")
    if configured:
        return configured
    root = root_dir()
    root.mkdir(parents=True, exist_ok=True)
    key_file = root / "api.key"
    try:
        descriptor = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as file:
            file.write(secrets.token_hex(24))
    except FileExistsError:
        pass
    return key_file.read_text().strip()


def require_api_key(fn):
    """Decorador que valida la clave de API en `X-API-Key` o `Authorization: Bearer`."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        provided = request.headers.get("X-API-Key", "")
        if not provided:
            auth = request.headers.get("Authorization", "")
            if auth.lower().startswith("bearer "):
                provided = auth[7:].strip()
        if not provided or not secrets.compare_digest(provided, api_key()):
            return jsonify(error="No autorizado. Envía una clave válida en X-API-Key o Authorization: Bearer."), 401
        return fn(*args, **kwargs)
    return wrapper


def validate_media_file(file):
    """Valida extensión y firma binaria (magic bytes) de imágenes y videos admitidos."""
    if not file or not file.filename:
        raise ValueError("Selecciona un archivo.")
    original = secure_filename(file.filename)
    suffix = Path(original).suffix.lower()
    head = file.stream.read(32)
    file.stream.seek(0)
    signatures = {
        ".jpg": head.startswith(b"\xff\xd8\xff"), ".jpeg": head.startswith(b"\xff\xd8\xff"),
        ".png": head.startswith(b"\x89PNG\r\n\x1a\n"), ".gif": head.startswith((b"GIF87a", b"GIF89a")),
        ".mp4": len(head) >= 12 and head[4:8] == b"ftyp", ".webm": head.startswith(b"\x1aE\xdf\xa3")}
    if not signatures.get(suffix):
        raise ValueError(f"El archivo '{original}' no tiene un formato de imagen o video admitido.")
    return original, suffix


def cleanup_external_items(db, group_key=None, only_expired=False, defer_unlink=False):
    """Elimina de BD y disco los elementos externos expirados o pertenecientes a un `group_key`."""
    now = int(time.time())
    if only_expired:
        rows = db.execute(
            "SELECT e.asset, a.filename FROM external_items e LEFT JOIN assets a ON a.id=e.asset "
            "WHERE e.expires_at IS NOT NULL AND e.expires_at <= ?",
            (now,),
        ).fetchall()
    elif group_key is not None:
        rows = db.execute(
            "SELECT e.asset, a.filename FROM external_items e LEFT JOIN assets a ON a.id=e.asset "
            "WHERE e.group_key=?",
            (group_key,),
        ).fetchall()
    else:
        rows = []
    if not rows:
        return [] if defer_unlink else 0
    asset_ids = [row["asset"] for row in rows]
    placeholders = ",".join("?" for _ in asset_ids)
    db.execute(f"DELETE FROM carousel_items WHERE asset IN ({placeholders})", asset_ids)
    db.execute(f"DELETE FROM external_items WHERE asset IN ({placeholders})", asset_ids)
    db.execute(f"DELETE FROM assets WHERE id IN ({placeholders})", asset_ids)
    paths = [root_dir() / "uploads" / row["filename"] for row in rows if row["filename"]]
    if defer_unlink:
        return paths
    db.commit()
    for path in paths:
        path.unlink(missing_ok=True)
    return len(asset_ids)


def current_user():
    return database().execute("SELECT * FROM accounts WHERE id=?", (session.get("account"),)).fetchone()


def csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(24)
    return session["csrf"]


def protected(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return redirect(url_for("panel.login"))
        if request.method == "POST" and not secrets.compare_digest(request.form.get("csrf", ""), csrf()):
            abort(400)
        return fn(user, *args, **kwargs)
    return wrapper


def owned_asset(user, asset_id):
    row = database().execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
    if not row or (not user["admin"] and row["owner"] != user["id"] and not row["builtin"]):
        abort(404)
    return row


def selection(name, allowed):
    values = request.form.getlist(name)
    if not values or any(value not in allowed for value in values):
        raise ValueError("Selecciona al menos una opción válida.")
    return json.dumps(sorted(set(values)))


def clock(value):
    parts = value.split(":")
    if len(parts) != 2 or not all(x.isdigit() for x in parts):
        raise ValueError("Indica una hora válida.")
    hour, minute = map(int, parts)
    if not 0 <= hour < 24 or not 0 <= minute < 60:
        raise ValueError("Indica una hora válida.")
    return f"{hour:02}:{minute:02}"


def number(value, low, high):
    try:
        result = int(value)
    except (ValueError, TypeError):
        raise ValueError("Indica una duración válida.")
    if not low <= result <= high:
        raise ValueError(f"La duración debe estar entre {low} y {high} segundos.")
    return result


@panel.route("/login", methods=["GET", "POST"])
def login():
    """Autentica a una cuenta de departamento o administrador mediante sesión segura."""
    if request.method == "POST":
        if not secrets.compare_digest(request.form.get("csrf", ""), csrf()):
            abort(400)
        user = database().execute("SELECT * FROM accounts WHERE username=?", (request.form.get("username", "").strip(),)).fetchone()
        if user and check_password_hash(user["password"], request.form.get("password", "")):
            session.clear()
            session["account"] = user["id"]
            return redirect(url_for("panel.home"))
        flash("Usuario o contraseña incorrectos.", "error")
    return render_template("login.html", csrf=csrf())


@panel.post("/logout")
@protected
def logout(user):
    """Cierra la sesión actual del panel."""
    session.clear()
    return redirect(url_for("panel.login"))


@panel.get("/panel")
@protected
def home(user):
    """Renderiza el panel principal (`files`, `carousel`, `scheduled` con timeline, o `settings`)."""
    db = database()
    assets = db.execute("SELECT * FROM assets WHERE owner=? OR builtin=1 OR ?=1 ORDER BY name", (user["id"], user["admin"])).fetchall()
    schedules = db.execute("""
        SELECT s.*, a.name AS asset_name, acc.name AS department_name
        FROM schedules s
        JOIN assets a ON a.id=s.asset
        JOIN accounts acc ON acc.id=s.owner
        WHERE s.owner=? OR ?=1
        ORDER BY s.start
    """, (user["id"], user["admin"])).fetchall()

    timeline_rows = db.execute("""
        SELECT s.*, a.name AS asset_name, acc.name AS department_name
        FROM schedules s
        JOIN assets a ON a.id=s.asset
        JOIN accounts acc ON acc.id=s.owner
        WHERE s.enabled=1
        ORDER BY s.start
    """).fetchall()

    timeline_items = []
    for row in timeline_rows:
        item = dict(row)
        item["color"] = department_color(row["department_name"], row["owner"])
        item["can_edit"] = bool(user["admin"] or row["owner"] == user["id"])
        timeline_items.append(item)

    dept_rows = db.execute("SELECT id, name FROM accounts ORDER BY name").fetchall()
    departments = [{"id": r["id"], "name": r["name"], "color": department_color(r["name"], r["id"])} for r in dept_rows]

    view = request.args.get("view", "files")
    if view not in ("files", "carousel", "scheduled", "settings"):
        view = "files"
    if view == "settings" and not user["admin"]:
        abort(403)
    screen = request.args.get("screen", SCREENS[0])
    if screen not in SCREENS:
        abort(404)
    rows = db.execute("SELECT c.*,a.name,a.filename,a.owner,a.builtin FROM carousel_items c JOIN assets a ON a.id=c.asset WHERE c.screen=? ORDER BY c.position,c.asset", (screen,)).fetchall()
    rows = [row for row in rows if asset_path(row).is_file()]
    editable = [row["asset"] for row in rows if user["admin"] or row["owner"] == user["id"]]
    legacy_root = Path(current_app.static_folder) / screen
    legacy = [name for name in sorted(os.listdir(legacy_root))
              if Path(name).suffix.lower() in (".jpg", ".jpeg", ".png", ".gif", ".mp4", ".webm")
              and (legacy_root / name).is_file()] if legacy_root.is_dir() else []
    return render_template("panel.html", user=user, assets=assets, schedules=schedules,
                           timeline_items=timeline_items, timeline_json=timeline_items,
                           departments=departments, department_color=department_color,
                           view=view, screen=screen, carousel=rows, editable=editable, legacy=legacy,
                           selected_asset=request.args.get("asset", ""),
                           shifts=db.execute("SELECT * FROM shifts").fetchall(),
                           accounts=db.execute("SELECT id,name,username FROM accounts").fetchall() if user["admin"] else [],
                           api_key=api_key() if user["admin"] else "",
                           screens=[{"name": n} for n in SCREENS],
                           weekdays=WEEKDAYS, csrf=csrf(), loads=json.loads)


@panel.post("/panel/accounts")
@protected
def add_account(user):
    """Crea una nueva cuenta de departamento (solo administrador)."""
    if not user["admin"]:
        abort(403)
    name = request.form.get("name", "").strip()[:100]
    username = request.form.get("username", "").strip()[:60]
    password = request.form.get("password", "")
    if not name or not username or len(password) < 10:
        flash("Indica departamento, usuario y contraseña de al menos 10 caracteres.", "error")
    else:
        try:
            if database().execute("SELECT 1 FROM accounts WHERE name=?", (name,)).fetchone():
                flash("Ese departamento ya tiene una cuenta.", "error")
                return redirect(url_for("panel.home", view="settings", _anchor="cuentas"))
            database().execute("INSERT INTO accounts(name,username,password) VALUES(?,?,?)", (name, username, generate_password_hash(password)))
            database().commit()
            flash("Cuenta de departamento creada.", "success")
        except sqlite3.IntegrityError:
            flash("Ese usuario ya existe.", "error")
    return redirect(url_for("panel.home", view="settings", _anchor="cuentas"))


@panel.post("/panel/upload")
@protected
def upload(user):
    """Sube un archivo multimedia a la biblioteca del usuario y opcionalmente crea una programación."""
    if request.form.get("intent") == "scheduled" and request.form.get("source") == "existing":
        return add_schedule.__wrapped__(user)
    try:
        scheduled = request.form.get("intent") == "scheduled"
        targets = selection("targets", SCREENS) if scheduled else "[]"
        seconds = duration() if scheduled else 5
        file = request.files.get("file")
        original, suffix = validate_media_file(file)
        asset_id = uuid.uuid4().hex
        filename = asset_id + suffix
        destination = root_dir() / "uploads" / filename
        temp = destination.with_suffix(".tmp")
        try:
            file.save(temp)
            os.replace(temp, destination)
            database().execute("INSERT INTO assets(id,owner,name,filename,targets,seconds,enabled) VALUES(?,?,?,?,?,?,?)",
                               (asset_id, user["id"], (request.form.get("name", "").strip() or request.form.get("title", "").strip())[:120] or original,
                                filename, targets, seconds, 0))
            if scheduled:
                insert_program(user, owned_asset(user, asset_id))
            database().commit()
        except Exception:
            database().rollback()
            temp.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            raise
        flash("Aviso guardado." if scheduled else "Archivo guardado en tu biblioteca.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("panel.home", view="scheduled" if request.form.get("intent") == "scheduled" else "files"))


@panel.post("/panel/carousel")
@protected
def add_carousel(user):
    """Agrega un archivo de la biblioteca al carrusel habitual de una o varias TVs."""
    asset = owned_asset(user, request.form.get("asset"))
    if asset["builtin"] and not user["admin"]:
        abort(403)
    try:
        targets = json.loads(selection("targets", SCREENS))
        seconds = duration()
        db = database()
        db.execute("BEGIN IMMEDIATE")
        for screen in targets:
            position = db.execute("SELECT COALESCE(MAX(position),-1)+1 FROM carousel_items WHERE screen=?", (screen,)).fetchone()[0]
            db.execute("INSERT INTO carousel_items VALUES(?,?,?,?) ON CONFLICT(screen,asset) DO UPDATE SET seconds=excluded.seconds",
                       (screen, asset["id"], position, seconds))
        db.commit()
        flash("Archivo agregado al carrusel.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("panel.home", view="carousel", screen=request.form.get("screen", SCREENS[0])))


@panel.post("/panel/carousel/<screen>/<asset_id>")
@protected
def update_carousel(user, screen, asset_id):
    """Reordena (`up`/`down`), actualiza duración (`save`) o retira (`remove`) un elemento del carrusel."""
    if screen not in SCREENS:
        abort(404)
    owned_asset(user, asset_id)
    db = database()
    db.execute("BEGIN IMMEDIATE")
    row = db.execute("SELECT c.*,a.owner FROM carousel_items c JOIN assets a ON a.id=c.asset WHERE c.screen=? AND c.asset=?", (screen, asset_id)).fetchone()
    if not row or (not user["admin"] and row["owner"] != user["id"]):
        abort(404)
    action = request.form.get("action")
    if action == "remove":
        db.execute("DELETE FROM carousel_items WHERE screen=? AND asset=?", (screen, asset_id))
        flash("Archivo retirado de esta TV. Sigue en tu biblioteca.", "success")
    elif action in ("up", "down"):
        # Reordenar únicamente los puestos propios; otros departamentos conservan sus puestos.
        comparison, direction = ("<", "DESC") if action == "up" else (">", "ASC")
        other = db.execute(f"SELECT c.asset,c.position FROM carousel_items c JOIN assets a ON a.id=c.asset WHERE c.screen=? AND c.position {comparison} ? AND (a.owner=? OR ?=1) ORDER BY c.position {direction},c.asset LIMIT 1",
                           (screen, row["position"], user["id"], user["admin"])).fetchone()
        if other:
            db.execute("UPDATE carousel_items SET position=? WHERE screen=? AND asset=?", (other["position"], screen, asset_id))
            db.execute("UPDATE carousel_items SET position=? WHERE screen=? AND asset=?", (row["position"], screen, other["asset"]))
    elif action == "save":
        try:
            seconds = duration()
            db.execute("UPDATE carousel_items SET seconds=? WHERE screen=? AND asset=?", (seconds, screen, asset_id))
            flash("Duración guardada.", "success")
        except ValueError as error:
            flash(str(error), "error")
    else:
        abort(400)
    db.commit()
    return redirect(url_for("panel.home", view="carousel", screen=screen))


@panel.post("/panel/assets/<asset_id>")
@protected
def update_asset(user, asset_id):
    """Elimina un archivo propio (y sus carruseles/programaciones) o actualiza sus destinos."""
    row = owned_asset(user, asset_id)
    if row["builtin"]:
        abort(403)
    try:
        if request.form.get("action") == "delete":
            database().execute("DELETE FROM carousel_items WHERE asset=?", (asset_id,))
            database().execute("DELETE FROM schedules WHERE asset=?", (asset_id,))
            database().execute("DELETE FROM assets WHERE id=?", (asset_id,))
            database().commit()
            (root_dir() / "uploads" / row["filename"]).unlink(missing_ok=True)
            flash("Archivo eliminado.", "success")
        else:
            targets = selection("targets", SCREENS)
            seconds = number(request.form.get("seconds"), 1, 28800)
            database().execute("UPDATE assets SET targets=?,seconds=?,enabled=? WHERE id=?",
                               (targets, seconds, int(bool(request.form.get("enabled"))), asset_id))
            database().execute("DELETE FROM carousel_items WHERE asset=?", (asset_id,))
            if request.form.get("enabled"):
                for screen in json.loads(targets):
                    position = database().execute("SELECT COALESCE(MAX(position),-1)+1 FROM carousel_items WHERE screen=?", (screen,)).fetchone()[0]
                    database().execute("INSERT INTO carousel_items VALUES(?,?,?,?)", (screen, asset_id, position, seconds))
            database().commit()
            flash("Contenido actualizado.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("panel.home", view="files"))


@panel.post("/panel/schedules")
@protected
def add_schedule(user):
    """Crea una programación de aviso (`moment`) o intervalo (`window`) validando cruces."""
    try:
        asset = owned_asset(user, request.form.get("asset"))
        insert_program(user, asset)
        database().commit()
        flash("Programación guardada.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("panel.home", view="scheduled"))


def duration():
    value = number(request.form.get("seconds"), 1, 28800)
    if request.form.get("unit") == "minutes":
        value *= 60
    if value > 28800:
        raise ValueError("La duración máxima es de 8 horas.")
    return value


def insert_program(user, asset):
    targets = selection("targets", SCREENS)
    days = selection("days", tuple(str(n) for n in range(7)))
    mode = request.form.get("mode")
    if mode not in ("moment", "window"):
        raise ValueError("Selecciona un tipo de programación.")
    start = clock(request.form.get("start", ""))
    end = clock(request.form.get("end", "")) if mode == "window" else None
    if start == end:
        raise ValueError("El inicio y fin del intervalo deben ser diferentes.")
    seconds = duration()
    shift_id = request.form.get("shift") or None
    if shift_id and not database().execute("SELECT 1 FROM shifts WHERE id=? AND enabled=1", (shift_id,)).fetchone():
        raise ValueError("El turno aún no está confirmado y activo.")
    title = request.form.get("title", "").strip()[:120] or asset["name"]
    check_schedule_conflict(database(), json.loads(targets), json.loads(days), start, end, seconds, mode)
    database().execute("INSERT INTO schedules VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
        uuid.uuid4().hex, user["id"], asset["id"], title, targets, days, start, end,
        seconds, mode, shift_id, 1))


@panel.post("/panel/schedules/<schedule_id>")
@protected
def update_schedule(user, schedule_id):
    """Edita, pausa/reactiva o elimina una programación existente verificando conflictos."""
    row = database().execute("SELECT * FROM schedules WHERE id=? AND (owner=? OR ?=1)", (schedule_id, user["id"], user["admin"])).fetchone()
    if not row:
        abort(404)
    if request.form.get("action") == "delete":
        database().execute("DELETE FROM schedules WHERE id=?", (schedule_id,))
        flash("Programación eliminada.", "success")
    elif request.form.get("action") == "save":
        try:
            targets = selection("targets", SCREENS)
            days = selection("days", tuple(str(n) for n in range(7)))
            start = clock(request.form.get("start", ""))
            end = clock(request.form.get("end", "")) if row["mode"] == "window" else None
            if start == end:
                raise ValueError("El inicio y fin deben ser diferentes.")
            seconds = duration()
            check_schedule_conflict(database(), json.loads(targets), json.loads(days), start, end, seconds, row["mode"], exclude_id=schedule_id)
            database().execute("UPDATE schedules SET targets=?,days=?,start=?,end=?,seconds=? WHERE id=?", (targets, days, start, end, seconds, schedule_id))
            flash("Programación actualizada.", "success")
        except ValueError as error:
            flash(str(error), "error")
    else:
        new_enabled = int(not row["enabled"])
        if new_enabled:
            try:
                check_schedule_conflict(database(), json.loads(row["targets"]), json.loads(row["days"]), row["start"], row["end"], row["seconds"], row["mode"], exclude_id=schedule_id)
                database().execute("UPDATE schedules SET enabled=? WHERE id=?", (new_enabled, schedule_id))
                flash("Programación activada.", "success")
            except ValueError as error:
                flash(f"No se puede activar: {error}", "error")
        else:
            database().execute("UPDATE schedules SET enabled=? WHERE id=?", (new_enabled, schedule_id))
            flash("Programación pausada.", "success")
    database().commit()
    return redirect(url_for("panel.home", view="scheduled"))


@panel.post("/panel/shifts/<int:shift_id>")
@protected
def update_shift(user, shift_id):
    """Actualiza horario, días y estado activo de un turno (solo administrador)."""
    if not user["admin"]:
        abort(403)
    try:
        days = selection("days", tuple(str(n) for n in range(7)))
        start, end = clock(request.form.get("start", "")), clock(request.form.get("end", ""))
        if start == end:
            raise ValueError("El inicio y fin deben ser diferentes.")
        database().execute("UPDATE shifts SET name=?,start=?,end=?,days=?,enabled=? WHERE id=?", (
            request.form.get("name", "Turno").strip()[:100], start, end, days,
            int(bool(request.form.get("enabled"))), shift_id))
        database().commit()
        flash("Turno actualizado.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("panel.home", view="settings", _anchor="turnos"))


def asset_path(row):
    if row["builtin"]:
        return Path(current_app.root_path) / "assets" / row["filename"]
    return root_dir() / "uploads" / row["filename"]


@panel.get("/media/<asset_id>")
def asset_file(asset_id):
    """Sirve el archivo multimedia si pertenece al usuario o está publicado en algún carrusel/aviso activo."""
    row = database().execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
    if not row:
        abort(404)
    user = current_user()
    allowed = user and (user["admin"] or row["owner"] == user["id"] or row["builtin"])
    if not allowed:
        # Los archivos publicados en los carruseles se reproducen sin sesión ni clave.
        assigned = database().execute("SELECT 1 FROM carousel_items WHERE asset=? LIMIT 1", (asset_id,)).fetchone()
        scheduled = database().execute("SELECT 1 FROM schedules WHERE asset=? AND enabled=1 LIMIT 1", (asset_id,)).fetchone()
        allowed = row["builtin"] or assigned or scheduled
    if not allowed:
        abort(404)
    path = asset_path(row)
    if not path.is_file():
        abort(404)
    return send_file(path, conditional=True, max_age=86400)


def _parse_external_screens():
    raw_list = request.form.getlist("screens") or request.form.getlist("targets")
    if not raw_list and request.args.get("screens"):
        raw_list = [request.args.get("screens")]
    screens = []
    for item in raw_list:
        for part in item.split(","):
            val = part.strip().lower()
            if val:
                screens.append(val)
    if not screens:
        raise ValueError("Indica al menos una pantalla en 'screens' (ej. 'comedor,extrusion' o 'all').")
    if "all" in screens:
        return list(SCREENS)
    invalid = [s for s in screens if s not in SCREENS]
    if invalid:
        raise ValueError(f"Pantallas no válidas: {', '.join(invalid)}. Disponibles: {', '.join(SCREENS)}.")
    return sorted(set(screens))


def _parse_external_group(raw):
    group = re.sub(r"[^a-zA-Z0-9_-]", "", (raw or "default").strip())[:60]
    return group or "default"


@panel.route("/api/external/carousel", methods=["POST", "PUT"])
@require_api_key
def external_carousel_sync():
    """Sincroniza imágenes desde una app externa (`multipart/form-data`) con TTL y reemplazo por grupo."""
    try:
        targets = _parse_external_screens()
        seconds = number(request.form.get("seconds", "10"), 1, 28800)
        ttl_raw = request.form.get("ttl", "3600")
        try:
            ttl = int(ttl_raw)
        except (ValueError, TypeError):
            raise ValueError("El parámetro 'ttl' debe ser un número entero de segundos (0 = sin expiración).")
        if not 0 <= ttl <= 604800:
            raise ValueError("El parámetro 'ttl' debe estar entre 0 y 604800 segundos.")
        group = _parse_external_group(request.form.get("group"))
        replace = request.form.get("replace", "true").strip().lower() not in ("false", "0", "no")

        files = [f for f in (request.files.getlist("files") or request.files.getlist("file")) if f and f.filename]
        if not files:
            raise ValueError("Envía al menos un archivo en el campo 'files'.")

        validated = []
        for file in files:
            original, suffix = validate_media_file(file)
            validated.append((file, original, suffix))

        expires_at = (int(time.time()) + ttl) if ttl > 0 else None
        saved_paths = []
        created = []
        db = database()
        try:
            for file, original, suffix in validated:
                asset_id = uuid.uuid4().hex
                filename = asset_id + suffix
                destination = root_dir() / "uploads" / filename
                temp = destination.with_suffix(".tmp")
                file.save(temp)
                os.replace(temp, destination)
                saved_paths.append(destination)
                created.append({"id": asset_id, "name": original, "filename": filename, "seconds": seconds})

            db.execute("BEGIN IMMEDIATE")
            old_paths = cleanup_external_items(db, group_key=group, defer_unlink=True) if replace else []
            targets_json = json.dumps(targets)
            for item in created:
                db.execute(
                    "INSERT INTO assets(id,owner,name,filename,targets,seconds,enabled) VALUES(?,?,?,?,?,?,?)",
                    (item["id"], None, f"[{group}] {item['name']}"[:120], item["filename"], targets_json, seconds, 1),
                )
                db.execute(
                    "INSERT INTO external_items(asset,group_key,expires_at) VALUES(?,?,?)",
                    (item["id"], group, expires_at),
                )
                for screen in targets:
                    position = db.execute(
                        "SELECT COALESCE(MAX(position),-1)+1 FROM carousel_items WHERE screen=?",
                        (screen,),
                    ).fetchone()[0]
                    db.execute(
                        "INSERT INTO carousel_items(screen,asset,position,seconds) VALUES(?,?,?,?)",
                        (screen, item["id"], position, seconds),
                    )
            db.commit()
            for old_path in old_paths:
                old_path.unlink(missing_ok=True)
        except Exception:
            db.rollback()
            for path in saved_paths:
                path.unlink(missing_ok=True)
            raise

        return jsonify(
            ok=True,
            group=group,
            screens=targets,
            count=len(created),
            seconds=seconds,
            ttl=ttl,
            expires_at=expires_at,
            replaced=replace,
            assets=created,
        ), 200
    except ValueError as error:
        return jsonify(ok=False, error=str(error)), 400


@panel.get("/api/external/carousel")
@require_api_key
def external_carousel_list():
    """Lista los elementos externos activos (limpiando primero los expirados)."""
    db = database()
    cleanup_external_items(db, only_expired=True)
    group = request.args.get("group")
    if group is not None:
        group = _parse_external_group(group)
        rows = db.execute(
            "SELECT e.asset, e.group_key, e.expires_at, a.name, a.targets, a.seconds "
            "FROM external_items e JOIN assets a ON a.id=e.asset WHERE e.group_key=? ORDER BY a.name",
            (group,),
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT e.asset, e.group_key, e.expires_at, a.name, a.targets, a.seconds "
            "FROM external_items e JOIN assets a ON a.id=e.asset ORDER BY e.group_key, a.name",
        ).fetchall()
    items = [
        {
            "id": r["asset"],
            "group": r["group_key"],
            "name": r["name"],
            "screens": json.loads(r["targets"]),
            "seconds": r["seconds"],
            "expires_at": r["expires_at"],
        }
        for r in rows
    ]
    return jsonify(ok=True, count=len(items), items=items), 200


@panel.delete("/api/external/carousel")
@require_api_key
def external_carousel_delete():
    """Elimina manualmente todos los elementos externos de un `group`."""
    group = _parse_external_group(request.args.get("group"))
    deleted = cleanup_external_items(database(), group_key=group)
    return jsonify(ok=True, group=group, deleted=deleted), 200


def managed_manifest(screen):
    """Reproducción pública para las TVs; la administración usa cuentas."""
    if screen not in SCREENS:
        return {"media": [], "schedules": [], "shifts": []}
    db = database()
    cleanup_external_items(db, only_expired=True)
    records = {}
    entries = []
    programs = []
    for row in db.execute("SELECT * FROM assets ORDER BY name, id"):
        path = asset_path(row)
        if not path.is_file():
            continue
        stat = path.stat()
        item = {"file": "managed/" + row["filename"], "version": f"{stat.st_mtime_ns:x}-{stat.st_size:x}",
                "size": stat.st_size, "seconds": row["seconds"],
                "url": url_for("panel.asset_file", asset_id=row["id"])}
        records[row["id"]] = item
    for row in db.execute("SELECT asset,seconds FROM carousel_items WHERE screen=? ORDER BY position,asset", (screen,)):
        if row["asset"] in records:
            entries.append({**records[row["asset"]], "seconds": row["seconds"]})
    for row in db.execute("SELECT * FROM schedules WHERE enabled=1 ORDER BY id"):
        if screen in json.loads(row["targets"]) and row["asset"] in records:
            programs.append({"id": row["id"], "media": records[row["asset"]], "days": json.loads(row["days"]),
                             "start": row["start"], "end": row["end"], "seconds": row["seconds"],
                             "mode": row["mode"], "shift": row["shift_id"],
                             "priority": 100 if row["asset"] == "ley-silla" else 10})
    shifts = [dict(row) for row in db.execute("SELECT * FROM shifts WHERE enabled=1")]
    for shift in shifts:
        shift["days"] = json.loads(shift["days"])
    return {"media": entries, "schedules": programs, "shifts": shifts}


def init_management(app):
    """Registra el blueprint `panel`, configura límites/clave de sesión y el comando `create-admin`."""
    app.register_blueprint(panel)
    app.config.setdefault("MAX_CONTENT_LENGTH", 64 * 1024 * 1024)
    if app.config["MAX_CONTENT_LENGTH"] is None:
        app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
    # Debe existir antes de que Flask abra la primera sesión.
    if not app.secret_key:
        root = Path(app.config.get("DATA_DIR", app.instance_path))
        root.mkdir(parents=True, exist_ok=True)
        key_file = root / "session.key"
        try:
            descriptor = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w") as file:
                file.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        app.secret_key = key_file.read_text()

    @app.teardown_appcontext
    def close_db(error):
        db = g.pop("db", None)
        if db:
            db.close()

    @app.cli.command("create-admin")
    @click.option("--username", prompt="Usuario administrador")
    @click.password_option(confirmation_prompt=True)
    def create_admin(username, password):
        if len(password) < 10:
            raise click.ClickException("La contraseña debe tener al menos 10 caracteres.")
        db = database()
        try:
            db.execute("INSERT INTO accounts(name,username,password,admin) VALUES(?,?,?,1)",
                       ("Administración", username, generate_password_hash(password)))
            db.commit()
        except sqlite3.IntegrityError:
            raise click.ClickException("El usuario ya existe.")
        click.echo("Administrador creado. Abre /login.")

    @app.before_request
    def secret_and_builtin():
        image = Path(app.root_path) / "assets" / "ley-silla.png"
        initialized = app.extensions.setdefault("opticast_builtins", set())
        data_path = str(root_dir())
        if image.is_file() and data_path not in initialized:
            db = database()
            db.execute("INSERT OR IGNORE INTO assets VALUES(?,?,?,?,?,?,?,?)", (
                "ley-silla", None, "Ley Silla · descanso sentado", "ley-silla.png", "[]", 0, 5, 1))
            db.commit()
            initialized.add(data_path)
