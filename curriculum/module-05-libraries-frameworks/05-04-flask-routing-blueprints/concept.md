## Concept: Python Web Frameworks — Flask vs. Django & Modular Blueprints

Python web backends traditionally split along two philosophies:

| Dimension | **Flask** (Micro-framework) | **Django** (Batteries-included) |
| :--- | :--- | :--- |
| Architecture | Minimal core (`Werkzeug` + `Jinja2`), bring your own ORM/auth | **MTV** (Model–Template–View) with built-in ORM, migrations & Admin |
| Modularity | `Blueprint` modules registered on an app factory | Reusable Django `apps` with `urls.py` & `models.py` |
| Best Fit | Focused APIs, microservices, custom ML wrappers | Full-stack CRUD platforms, admin portals, rapid relational apps |

*(Later in the curriculum, you'll also build async OpenAPI-first services with **FastAPI**!)*

### Flask App Factory, JSON Input & Error Handlers
```python
from flask import Blueprint, Flask, jsonify, request

catalog_bp = Blueprint("catalog", __name__, url_prefix="/catalog")

@catalog_bp.get("/ping")
def ping():
    return jsonify({"pong": True}), 200

@catalog_bp.post("/entries")
def add_entry():
    data = request.get_json(silent=True) or {}
    return jsonify({"received": data}), 201

@catalog_bp.get("/entries/<int:entry_id>")
def get_entry(entry_id: int):
    return jsonify({"id": entry_id}), 200

def create_app() -> Flask:
    app = Flask(__name__)
    app.register_blueprint(catalog_bp)

    @app.errorhandler(404)
    def handle_404(_err: Exception):
        return jsonify({"error": "not found"}), 404

    return app
```

* Remember `isinstance(True, int)` is `True` in Python—always guard `not isinstance(qty, bool) and isinstance(qty, int)` when validating integer JSON fields!

### Challenge
Implement `create_app()` in `flask_service.py` with:
* `GET /health` -> `200` `{"status": "ok"}`
* `items_bp` (`Blueprint` mounted at `/api/items`):
  * `GET /api/items` -> list stored items.
  * `POST /api/items` -> parse JSON via `request.get_json(silent=True)`, strip `name` (require non-empty `str`) and integer `qty > 0` (rejecting booleans with `isinstance(qty, bool)` -> `400`), assign 1-based sequential integer `id`s, and return `201` with `{"id": next_id, "name": cleaned_name, "qty": qty}`.
  * `GET /api/items/<int:item_id>` -> `200` item dict or `404` `{"error": ...}` JSON.
* `@app.errorhandler(404)` returning JSON `{"error": "not found"}` with status `404`.
