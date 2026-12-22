"""
VLI - Mural Digital TV (Operação Tração Araguari)
Backend em Python + Flask com banco SQLite.

Executar:
    pip install -r requirements.txt
    python app.py
Acesse: http://localhost:5000
"""
import os
from dotenv import load_dotenv
load_dotenv()

import sqlite3
import uuid
from functools import wraps
from urllib.parse import urlparse

from flask import Flask, abort, g, jsonify, render_template, request, send_from_directory, session
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("VLI_DB_PATH", os.path.join(BASE_DIR, "mural.db"))
ADMIN_PASSWORD = os.environ.get("VLI_ADMIN_PASSWORD", "@123")
UPLOAD_DIR = os.environ.get("VLI_UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))
MAX_UPLOAD_MB = int(os.environ.get("VLI_MAX_UPLOAD_MB", 50))
UPLOAD_URL_PREFIX = "/uploads/"

# Extensões aceitas no upload -> tipo de mídia na playlist.
# SVG e HTML ficam de fora de propósito: podem carregar scripts e são servidos pelo mesmo domínio.
UPLOAD_EXTENSIONS = {
    "png": "image", "jpg": "image", "jpeg": "image", "gif": "image", "webp": "image", "bmp": "image",
    "mp4": "video", "webm": "video", "ogg": "video", "ogv": "video", "mov": "video", "m4v": "video",
    "pdf": "document",
}


app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("VLI_SECRET_KEY", "troque-esta-chave-em-producao")
app.config["JSON_AS_ASCII"] = False
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
os.makedirs(UPLOAD_DIR, exist_ok=True)

VALID_TYPES = {"site", "image", "video", "document", "welcome"}

DEFAULT_ITEMS = [
    {
        "title": "Operação Tração Araguari",
        "type": "welcome",
        "url": "",
        "message": "Segurança é o nosso valor inegociável. Acompanhe neste mural os principais "
                   "avisos, indicadores e novidades da nossa operação.",
        "duration": 15,
    },
    {
        "title": "Portal VLI (Informativo)",
        "type": "image",
        "url": "https://placehold.co/1920x1080/4D7CC2/FFFFFF?text=VLI+Operacao+Tracao+Araguari",
        "message": "",
        "duration": 20,
    },
    {
        "title": "Wikipedia - Transporte Ferroviário",
        "type": "site",
        "url": "https://pt.wikipedia.org/wiki/Transporte_ferrovi%C3%A1rio_no_Brasil",
        "message": "",
        "duration": 30,
    },
]


# ============================================================
# BANCO DE DADOS (SQLite)
# ============================================================
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Cria a tabela e popula com os itens de exemplo se estiver vazia."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS playlist (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            title      TEXT    NOT NULL,
            type       TEXT    NOT NULL,
            url        TEXT    NOT NULL DEFAULT '',
            message    TEXT    NOT NULL DEFAULT '',
            duration   INTEGER NOT NULL DEFAULT 60,
            position   INTEGER NOT NULL DEFAULT 0,
            active     INTEGER NOT NULL DEFAULT 1,
            created_at TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    # Tabela de controle: incrementa a cada alteração (usada pela TV para saber se mudou)
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL)")
    conn.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('version', 1)")

    count = conn.execute("SELECT COUNT(*) FROM playlist").fetchone()[0]
    if count == 0:
        for pos, item in enumerate(DEFAULT_ITEMS):
            conn.execute(
                "INSERT INTO playlist (title, type, url, message, duration, position, active) "
                "VALUES (?, ?, ?, ?, ?, ?, 1)",
                (item["title"], item["type"], item["url"], item["message"], item["duration"], pos),
            )
    conn.commit()
    conn.close()


def bump_version(db):
    db.execute("UPDATE meta SET value = value + 1 WHERE key = 'version'")


def get_version(db):
    return db.execute("SELECT value FROM meta WHERE key = 'version'").fetchone()[0]


def row_to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "type": row["type"],
        "url": row["url"],
        "message": row["message"],
        "duration": row["duration"],
        "order": row["position"],
        "active": bool(row["active"]),
    }


def fetch_playlist(db):
    rows = db.execute("SELECT * FROM playlist ORDER BY position ASC, id ASC").fetchall()
    return [row_to_dict(r) for r in rows]


# ============================================================
# VALIDAÇÃO
# ============================================================
def uploaded_filename(url):
    """Se a URL aponta para um arquivo enviado ao servidor, retorna o nome do arquivo."""
    if not url.startswith(UPLOAD_URL_PREFIX):
        return None
    name = url[len(UPLOAD_URL_PREFIX):]
    if not name or name != secure_filename(name):
        return None
    return name


def is_safe_url(url):
    if uploaded_filename(url):
        return os.path.isfile(os.path.join(UPLOAD_DIR, uploaded_filename(url)))
    try:
        parsed = urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except ValueError:
        return False


def validate_payload(data):
    """Retorna (dados_limpos, erro)."""
    if not isinstance(data, dict):
        return None, "Dados inválidos."

    title = str(data.get("title", "")).strip()
    item_type = str(data.get("type", "")).strip()
    url = str(data.get("url", "")).strip()
    message = str(data.get("message", "")).strip()

    try:
        duration = int(data.get("duration", 60))
    except (TypeError, ValueError):
        duration = 60
    duration = max(5, min(3600, duration))

    if not title:
        return None, "O título é obrigatório."
    if len(title) > 200:
        return None, "O título deve ter no máximo 200 caracteres."
    if item_type not in VALID_TYPES:
        return None, "Tipo de mídia inválido."
    if item_type != "welcome":
        if not url:
            return None, "A URL é obrigatória para este tipo de mídia."
        if not is_safe_url(url):
            return None, "A URL deve começar com http:// ou https:// (ou ser um arquivo enviado)"
    if len(message) > 1000:
        return None, "A mensagem deve ter no máximo 1000 caracteres."

    return {"title": title, "type": item_type, "url": url, "message": message, "duration": duration}, None


# ============================================================
# AUTENTICAÇÃO ADMIN (sessão no servidor)
# ============================================================
def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return jsonify({"error": "Acesso negado. Faça login como administrador."}), 401
        return fn(*args, **kwargs)
    return wrapper


@app.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    if data.get("password") == ADMIN_PASSWORD:
        session["is_admin"] = True
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Senha incorreta."}), 401


@app.post("/api/logout")
def logout():
    session.pop("is_admin", None)
    return jsonify({"ok": True})


@app.get("/api/session")
def session_status():
    return jsonify({"is_admin": bool(session.get("is_admin"))})


# ============================================================
# PÁGINA PRINCIPAL
# ============================================================
@app.get("/")
def index():
    return render_template("index.html")


# ============================================================
# UPLOAD DE ARQUIVOS (imagem, vídeo, PDF)
# ============================================================
def delete_upload_if_unused(db, url):
    """Apaga o arquivo enviado se nenhum item da playlist usa mais essa URL."""
    name = uploaded_filename(url or "")
    if not name:
        return
    in_use = db.execute("SELECT 1 FROM playlist WHERE url = ? LIMIT 1", (url,)).fetchone()
    if in_use:
        return
    try:
        os.remove(os.path.join(UPLOAD_DIR, name))
    except OSError:
        pass


@app.errorhandler(RequestEntityTooLarge)
def too_large(_exc):
    return jsonify({"error": f"Arquivo muito grande. Limite: {MAX_UPLOAD_MB} MB."}), 413


@app.post("/api/upload")
@admin_required
def upload_file():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Nenhum arquivo enviado."}), 400

    original = file.filename
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    media_type = UPLOAD_EXTENSIONS.get(ext)
    if not media_type:
        allowed = ", ".join(sorted(UPLOAD_EXTENSIONS))
        return jsonify({"error": f"Formato não suportado. Use: {allowed}."}), 400

    name = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(UPLOAD_DIR, name))
    return jsonify({
        "url": UPLOAD_URL_PREFIX + name,
        "type": media_type,
        "filename": original,
    }), 201


@app.get("/uploads/<path:name>")
def serve_upload(name):
    if name != secure_filename(name):
        abort(404)
    response = send_from_directory(UPLOAD_DIR, name, max_age=3600)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


# ============================================================
# API DA PLAYLIST
# ============================================================
@app.get("/api/playlist")
def list_playlist():
    db = get_db()
    return jsonify({"version": get_version(db), "items": fetch_playlist(db)})


@app.get("/api/version")
def playlist_version():
    return jsonify({"version": get_version(get_db())})


@app.post("/api/playlist")
@admin_required
def create_item():
    clean, error = validate_payload(request.get_json(silent=True))
    if error:
        return jsonify({"error": error}), 400

    db = get_db()
    max_pos = db.execute("SELECT COALESCE(MAX(position), -1) FROM playlist").fetchone()[0]
    cur = db.execute(
        "INSERT INTO playlist (title, type, url, message, duration, position, active) "
        "VALUES (?, ?, ?, ?, ?, ?, 1)",
        (clean["title"], clean["type"], clean["url"], clean["message"], clean["duration"], max_pos + 1),
    )
    bump_version(db)
    db.commit()
    row = db.execute("SELECT * FROM playlist WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(row_to_dict(row)), 201


@app.put("/api/playlist/<int:item_id>")
@admin_required
def update_item(item_id):
    clean, error = validate_payload(request.get_json(silent=True))
    if error:
        return jsonify({"error": error}), 400

    db = get_db()
    old = db.execute("SELECT url FROM playlist WHERE id = ?", (item_id,)).fetchone()
    cur = db.execute(
        "UPDATE playlist SET title = ?, type = ?, url = ?, message = ?, duration = ?, "
        "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (clean["title"], clean["type"], clean["url"], clean["message"], clean["duration"], item_id),
    )
    if cur.rowcount == 0:
        return jsonify({"error": "Item não encontrado."}), 404
    bump_version(db)
    db.commit()
    if old and old["url"] != clean["url"]:
        delete_upload_if_unused(db, old["url"])
    row = db.execute("SELECT * FROM playlist WHERE id = ?", (item_id,)).fetchone()
    return jsonify(row_to_dict(row))


@app.post("/api/playlist/<int:item_id>/toggle")
@admin_required
def toggle_item(item_id):
    db = get_db()
    cur = db.execute(
        "UPDATE playlist SET active = 1 - active, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (item_id,),
    )
    if cur.rowcount == 0:
        return jsonify({"error": "Item não encontrado."}), 404
    bump_version(db)
    db.commit()
    row = db.execute("SELECT * FROM playlist WHERE id = ?", (item_id,)).fetchone()
    return jsonify(row_to_dict(row))


@app.post("/api/playlist/<int:item_id>/move")
@admin_required
def move_item(item_id):
    direction = (request.get_json(silent=True) or {}).get("direction")
    if direction not in ("up", "down"):
        return jsonify({"error": "Direção inválida."}), 400

    db = get_db()
    ids = [r["id"] for r in db.execute("SELECT id FROM playlist ORDER BY position ASC, id ASC")]
    if item_id not in ids:
        return jsonify({"error": "Item não encontrado."}), 404

    idx = ids.index(item_id)
    swap = idx - 1 if direction == "up" else idx + 1
    if 0 <= swap < len(ids):
        ids[idx], ids[swap] = ids[swap], ids[idx]
        # Renumera tudo para manter a ordem sempre consistente
        for pos, _id in enumerate(ids):
            db.execute("UPDATE playlist SET position = ? WHERE id = ?", (pos, _id))
        bump_version(db)
        db.commit()
    return jsonify({"ok": True, "items": fetch_playlist(db)})


@app.delete("/api/playlist/<int:item_id>")
@admin_required
def delete_item(item_id):
    db = get_db()
    old = db.execute("SELECT url FROM playlist WHERE id = ?", (item_id,)).fetchone()
    cur = db.execute("DELETE FROM playlist WHERE id = ?", (item_id,))
    if cur.rowcount == 0:
        return jsonify({"error": "Item não encontrado."}), 404
    bump_version(db)
    db.commit()
    if old:
        delete_upload_if_unused(db, old["url"])
    return jsonify({"ok": True})


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    # host 0.0.0.0 permite abrir o mural na TV pelo IP da máquina na rede local
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
