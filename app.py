import csv
import io
import os
import re
import sqlite3
from datetime import datetime
from functools import wraps
from flask import Flask, Response, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Si existe una ruta de disco persistente (ej. /var/data en Render), usa esa carpeta;
# de lo contrario usa database/agenda_marketing.db en local.
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "database"))
DB_PATH = os.path.join(DATA_DIR, "agenda_marketing.db")

app = Flask(
    __name__,
    static_folder=BASE_DIR,
    static_url_path="",
    template_folder=os.path.join(BASE_DIR, "templates"),
)
app.secret_key = os.environ.get("SECRET_KEY", "cambia-esta-clave-en-produccion-2026")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("APP_ENV") == "production"

VALID_STATUSES = {"Agendado", "Contactado", "Propuesta", "Cerrado", "Descartado"}
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            correo TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            rol TEXT NOT NULL DEFAULT 'Captador',
            activo INTEGER NOT NULL DEFAULT 1,
            creado_en TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            nombre TEXT NOT NULL,
            empresa TEXT NOT NULL,
            rubro TEXT NOT NULL,
            servicio TEXT NOT NULL DEFAULT 'Marketing 360°',
            correo TEXT NOT NULL,
            telefono TEXT NOT NULL,
            fecha TEXT NOT NULL,
            hora TEXT NOT NULL,
            estado TEXT NOT NULL DEFAULT 'Agendado',
            notas TEXT DEFAULT '',
            creado_en TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        );
        """
    )

    cur.execute("SELECT COUNT(*) AS total FROM users;")
    if cur.fetchone()["total"] == 0:
        initial_admin_password = os.environ.get("INITIAL_ADMIN_PASSWORD")
        if os.environ.get("APP_ENV") == "production":
            if not initial_admin_password or len(initial_admin_password) < 12:
                conn.close()
                raise RuntimeError(
                    "Set INITIAL_ADMIN_PASSWORD to at least 12 characters before production startup."
                )
        else:
            initial_admin_password = initial_admin_password or "admin123"

        cur.execute(
            "INSERT INTO users (nombre, correo, password_hash, rol, activo) VALUES (?, ?, ?, ?, 1);",
            (
                "Admin Principal",
                "admin@agencia.local",
                generate_password_hash(initial_admin_password),
                "Administrador",
            ),
        )

    conn.commit()
    conn.close()


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    row = conn.execute(
        "SELECT id, nombre, correo, rol, activo FROM users WHERE id = ? AND activo = 1;",
        (uid,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "Sesión expirada o inactiva."}), 401
            return redirect(url_for("login"))
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "No autenticado."}), 401
        if user["rol"] != "Administrador":
            return jsonify({"error": "Acceso restringido a administradores."}), 403
        return fn(*args, **kwargs)

    return wrapper


def validate_appointment(data):
    nombre = (data.get("nombre") or "").strip()
    empresa = (data.get("empresa") or "").strip()
    rubro = (data.get("rubro") or "").strip()
    servicio = (data.get("servicio") or "Marketing 360°").strip()
    correo = (data.get("correo") or "").strip().lower()
    telefono = (data.get("telefono") or "").strip()
    fecha = (data.get("fecha") or "").strip()
    hora = (data.get("hora") or "").strip()
    estado = (data.get("estado") or "Agendado").strip()
    notas = (data.get("notas") or "").strip()

    if not all([nombre, empresa, rubro, correo, telefono, fecha, hora]):
        return None, "Completa todos los campos obligatorios."

    if not EMAIL_REGEX.match(correo):
        return None, "El formato de correo electrónico no es válido."

    digits = re.sub(r"\D", "", telefono)
    if len(digits) < 7:
        return None, "Ingresa un teléfono válido (mínimo 7 dígitos)."

    if estado not in VALID_STATUSES:
        return None, "Estado no válido."

    return {
        "nombre": nombre,
        "empresa": empresa,
        "rubro": rubro,
        "servicio": servicio,
        "correo": correo,
        "telefono": telefono,
        "fecha": fecha,
        "hora": hora,
        "estado": estado,
        "notas": notas,
    }, None


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo = (request.form.get("correo") or "").strip().lower()
        password = request.form.get("password") or ""

        conn = get_db()
        row = conn.execute(
            "SELECT id, nombre, correo, password_hash, rol, activo FROM users WHERE correo = ?;",
            (correo,),
        ).fetchone()
        conn.close()

        if row and check_password_hash(row["password_hash"], password):
            if not row["activo"]:
                return render_template("login.html", error="Este usuario está desactivado.")
            session["user_id"] = row["id"]
            return redirect(url_for("index"))

        return render_template("login.html", error="Correo o contraseña incorrectos.")

    if current_user():
        return redirect(url_for("index"))
    return render_template("login.html", error=None)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    return render_template("index.html", user=current_user())


@app.get("/api/users")
@admin_required
def list_users():
    conn = get_db()
    rows = conn.execute("SELECT id, nombre, correo, rol, activo, creado_en FROM users ORDER BY id ASC;").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.post("/api/users")
@admin_required
def create_user():
    data = request.get_json(silent=True) or {}
    nombre = (data.get("nombre") or "").strip()
    correo = (data.get("correo") or "").strip().lower()
    password = data.get("password") or ""
    rol = (data.get("rol") or "Captador").strip()

    if not nombre or not correo or len(password) < 4:
        return jsonify({"error": "Nombre, correo y contraseña (mín. 4 caracteres) son obligatorios."}), 400
    if not EMAIL_REGEX.match(correo):
        return jsonify({"error": "Correo electrónico inválido."}), 400
    if rol not in {"Captador", "Administrador"}:
        rol = "Captador"

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (nombre, correo, password_hash, rol, activo) VALUES (?, ?, ?, ?, 1);",
            (nombre, correo, generate_password_hash(password), rol),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, nombre, correo, rol, activo FROM users WHERE id = ?;",
            (cur.lastrowid,),
        ).fetchone()
        return jsonify(dict(row)), 201
    except sqlite3.IntegrityError:
        return jsonify({"error": "Ya existe un usuario con ese correo."}), 409
    finally:
        conn.close()


@app.patch("/api/users/<int:user_id>/active")
@admin_required
def toggle_user_active(user_id):
    me = current_user()
    if me["id"] == user_id:
        return jsonify({"error": "No puedes desactivar tu propio usuario."}), 400

    data = request.get_json(silent=True) or {}
    activo = 1 if data.get("activo") else 0

    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE users SET activo = ? WHERE id = ?;", (activo, user_id))
    conn.commit()
    changed = cur.rowcount
    conn.close()

    if changed == 0:
        return jsonify({"error": "Usuario no encontrado."}), 404
    return jsonify({"status": "ok", "activo": activo})


@app.get("/api/appointments")
@login_required
def list_appointments():
    user = current_user()
    conn = get_db()
    if user["rol"] == "Administrador":
        rows = conn.execute(
            """
            SELECT a.*, u.nombre AS creado_por
            FROM appointments a
            LEFT JOIN users u ON a.user_id = u.id
            ORDER BY a.fecha DESC, a.hora DESC, a.id DESC;
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT a.*, u.nombre AS creado_por
            FROM appointments a
            LEFT JOIN users u ON a.user_id = u.id
            WHERE a.user_id = ?
            ORDER BY a.fecha DESC, a.hora DESC, a.id DESC;
            """,
            (user["id"],),
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.post("/api/appointments")
@login_required
def create_appointment():
    user = current_user()
    data = request.get_json(silent=True) or {}
    cleaned, err = validate_appointment(data)
    if err:
        return jsonify({"error": err}), 400

    conn = get_db()
    try:
        cur = conn.cursor()
        conflict = cur.execute(
            "SELECT id, empresa FROM appointments WHERE user_id = ? AND fecha = ? AND hora = ?;",
            (user["id"], cleaned["fecha"], cleaned["hora"]),
        ).fetchone()
        if conflict:
            return jsonify(
                {
                    "error": f"Ya tienes una cita el {cleaned['fecha']} a las {cleaned['hora']} ({conflict['empresa']})."
                }
            ), 409

        cur.execute(
            """
            INSERT INTO appointments (user_id, nombre, empresa, rubro, servicio, correo, telefono, fecha, hora, estado, notas)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                user["id"],
                cleaned["nombre"],
                cleaned["empresa"],
                cleaned["rubro"],
                cleaned["servicio"],
                cleaned["correo"],
                cleaned["telefono"],
                cleaned["fecha"],
                cleaned["hora"],
                cleaned["estado"],
                cleaned["notas"],
            ),
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT a.*, u.nombre AS creado_por
            FROM appointments a
            LEFT JOIN users u ON a.user_id = u.id
            WHERE a.id = ?;
            """,
            (cur.lastrowid,),
        ).fetchone()
        return jsonify(dict(row)), 201
    finally:
        conn.close()


@app.put("/api/appointments/<int:app_id>")
@login_required
def edit_appointment(app_id):
    user = current_user()
    data = request.get_json(silent=True) or {}
    cleaned, err = validate_appointment(data)
    if err:
        return jsonify({"error": err}), 400

    conn = get_db()
    try:
        cur = conn.cursor()
        existing = cur.execute("SELECT * FROM appointments WHERE id = ?;", (app_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Cita no encontrada."}), 404
        if user["rol"] != "Administrador" and existing["user_id"] != user["id"]:
            return jsonify({"error": "Sin permisos para editar esta cita."}), 403

        conflict = cur.execute(
            "SELECT id, empresa FROM appointments WHERE user_id = ? AND fecha = ? AND hora = ? AND id != ?;",
            (existing["user_id"], cleaned["fecha"], cleaned["hora"], app_id),
        ).fetchone()
        if conflict:
            return jsonify(
                {
                    "error": f"Choque de horario con {conflict['empresa']} el {cleaned['fecha']} a las {cleaned['hora']}."
                }
            ), 409

        cur.execute(
            """
            UPDATE appointments
            SET nombre = ?, empresa = ?, rubro = ?, servicio = ?, correo = ?, telefono = ?, fecha = ?, hora = ?, estado = ?, notas = ?
            WHERE id = ?;
            """,
            (
                cleaned["nombre"],
                cleaned["empresa"],
                cleaned["rubro"],
                cleaned["servicio"],
                cleaned["correo"],
                cleaned["telefono"],
                cleaned["fecha"],
                cleaned["hora"],
                cleaned["estado"],
                cleaned["notas"],
                app_id,
            ),
        )
        conn.commit()
        return jsonify({"status": "updated"})
    finally:
        conn.close()


@app.patch("/api/appointments/<int:app_id>/status")
@login_required
def patch_status(app_id):
    user = current_user()
    data = request.get_json(silent=True) or {}
    estado = (data.get("estado") or "").strip()
    if estado not in VALID_STATUSES:
        return jsonify({"error": "Estado inválido."}), 400

    conn = get_db()
    try:
        cur = conn.cursor()
        existing = cur.execute("SELECT user_id FROM appointments WHERE id = ?;", (app_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Cita no encontrada."}), 404
        if user["rol"] != "Administrador" and existing["user_id"] != user["id"]:
            return jsonify({"error": "Sin permisos."}), 403

        cur.execute("UPDATE appointments SET estado = ? WHERE id = ?;", (estado, app_id))
        conn.commit()
        return jsonify({"status": "ok"})
    finally:
        conn.close()


@app.delete("/api/appointments/<int:app_id>")
@login_required
def remove_appointment(app_id):
    user = current_user()
    conn = get_db()
    try:
        cur = conn.cursor()
        existing = cur.execute("SELECT user_id FROM appointments WHERE id = ?;", (app_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Cita no encontrada."}), 404
        if user["rol"] != "Administrador" and existing["user_id"] != user["id"]:
            return jsonify({"error": "Sin permisos para eliminar."}), 403

        cur.execute("DELETE FROM appointments WHERE id = ?;", (app_id,))
        conn.commit()
        return jsonify({"status": "deleted"})
    finally:
        conn.close()


@app.get("/api/appointments/export")
@login_required
def export_csv():
    user = current_user()
    estado = (request.args.get("estado") or "").strip()
    rubro = (request.args.get("rubro") or "").strip()
    d_from = (request.args.get("from") or "").strip()
    d_to = (request.args.get("to") or "").strip()
    scope = (request.args.get("scope") or "").strip()
    q = (request.args.get("q") or "").strip().lower()

    conn = get_db()
    if user["rol"] == "Administrador" and scope != "mine":
        rows = conn.execute(
            """
            SELECT a.*, u.nombre AS creado_por
            FROM appointments a
            LEFT JOIN users u ON a.user_id = u.id
            ORDER BY a.fecha DESC, a.hora DESC;
            """
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT a.*, u.nombre AS creado_por
            FROM appointments a
            LEFT JOIN users u ON a.user_id = u.id
            WHERE a.user_id = ?
            ORDER BY a.fecha DESC, a.hora DESC;
            """,
            (user["id"],),
        ).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["ID", "Contacto", "Empresa", "Rubro", "Servicio", "Correo", "Telefono", "Fecha", "Hora", "Estado", "Asesor", "Notas"]
    )

    for r in rows:
        item = dict(r)
        if estado and estado != "all" and item["estado"] != estado:
            continue
        if rubro and rubro != "all" and item["rubro"] != rubro:
            continue
        if d_from and item["fecha"] < d_from:
            continue
        if d_to and item["fecha"] > d_to:
            continue
        if q and not any(
            q in (item.get(k) or "").lower()
            for k in ("nombre", "empresa", "rubro", "servicio", "correo", "telefono", "creado_por")
        ):
            continue
        writer.writerow([
            item["id"],
            item["nombre"],
            item["empresa"],
            item["rubro"],
            item["servicio"],
            item["correo"],
            item["telefono"],
            item["fecha"],
            item["hora"],
            item["estado"],
            item["creado_por"] or "",
            item["notas"] or "",
        ])

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=citas_marketing.csv"},
    )


@app.get("/api/database/backup")
@admin_required
def backup_database():
    init_db()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        DB_PATH,
        as_attachment=True,
        download_name=f"agenda_marketing_backup_{stamp}.db",
    )


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(debug=False, host="0.0.0.0", port=port)
