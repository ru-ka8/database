from flask import Flask, render_template, request, redirect, url_for, abort
import sqlite3, os

APP_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(APP_DIR, "Database2.db")

app = Flask(__name__) # Creates the Flask application instance

# ------- DB connection（FK有効・Rowで返す） --------------
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON;")
    return con

# ------- table auto-ditection（列名で判定） --------------
def detect_tables():
    con = db()
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    def has_cols(t, cols):
        try:
            have = {row[1] for row in con.execute(f'PRAGMA table_info("{t}")')}
            return all(c in have for c in cols)
        except sqlite3.OperationalError:
            return False

    idol   = next((t for t in names if has_cols(t, ["名字","名前","所属_id","出身_id","血液型_id"])), None)
    belong = next((t for t in names if has_cols(t, ["所属_id","事務所"])), None)
    home   = next((t for t in names if has_cols(t, ["出身_id","出身地"])), None)
    blood  = next((t for t in names if has_cols(t, ["血液型_id","血液型"])), None)

    view_row = con.execute(
        "SELECT name FROM sqlite_master WHERE type='view' AND name='アイドル一覧'"
    ).fetchone()
    con.close()

    if not all([idol, belong, home, blood]):
        missing = [("アイドル(子)", idol), ("所属", belong), ("出身", home), ("血液型", blood)]
        msg = "必要テーブルが見つかりません: " + ", ".join([k for k, v in missing if v is None])
        raise RuntimeError(msg)

    return {"idol": idol, "belong": belong, "home": home, "blood": blood,
            "view": (view_row[0] if view_row else None)}

TABLES = None
def ensure_tables():
    global TABLES
    if TABLES is None:
        TABLES = detect_tables()
    return TABLES

# -------クエリヘルパ -----------------
def q(sql, params=()):
    con = db()
    rows = con.execute(sql, params).fetchall()
    con.close()
    return rows

def exec_sql(sql, params=()):
    con = db()
    con.execute(sql, params)
    con.commit()
    con.close()

# ------------- route --------------

@app.route("/")
def home():
    t = ensure_tables()
    if t["view"]:
        rows = q(f'SELECT * FROM "{t["view"]}" ORDER BY 誕生日')
    else:
        # use LEFT JOIN to to release 血液型 unspecified
        rows = q(f"""
          SELECT a."アイドル_id", a."名字", a."名前",
                 s."事務所", s."グループ", h."出身地", b."血液型",
                 a."誕生日", a."入所日", a."身長"
          FROM "{t["idol"]}" a
          LEFT JOIN "{t["belong"]}" s ON s."所属_id" = a."所属_id"
          LEFT JOIN "{t["home"]}"   h ON h."出身_id" = a."出身_id"
          LEFT JOIN "{t["blood"]}"  b ON b."血液型_id" = a."血液型_id"
          ORDER BY a."誕生日"
        """)
    return render_template("index.html", rows=rows)

@app.route("/add", methods=["GET","POST"])
def add():
    t = ensure_tables()
    if request.method == "POST":
        d = request.form
        try:
            exec_sql(f'''
              INSERT INTO "{t["idol"]}"
                ("所属_id","名字","名前","出身_id","血液型_id","誕生日","入所日","身長")
              VALUES (?,?,?,?,?,?,?,?)
            ''', (
                d.get("所属_id"), d.get("名字"), d.get("名前"),
                d.get("出身_id"), d.get("血液型_id") or None,
                d.get("誕生日") or None, d.get("入所日") or None, d.get("身長") or None
            ))
            return redirect(url_for("home"))
        except sqlite3.IntegrityError as e:
            return f"保存エラー（外部キーなど）: {e}", 400

    所属   = q(f'SELECT "所属_id","事務所","グループ" FROM "{t["belong"]}" ORDER BY 事務所,グループ')
    出身   = q(f'SELECT "出身_id","出身地" FROM "{t["home"]}" ORDER BY 出身地')
    血液型 = q(f'SELECT "血液型_id","血液型" FROM "{t["blood"]}" ORDER BY 血液型')
    return render_template("add.html", 所属=所属, 出身=出身, 血液型=血液型)

@app.route("/edit/<int:id_>", methods=["GET", "POST"])
def edit(id_):
    t = ensure_tables()
    if request.method == "POST":
        d = request.form
        exec_sql(f'''
          UPDATE "{t["idol"]}"
            SET "名字"=?,"名前"=?,"所属_id"=?,"出身_id"=?,
                "血液型_id"=?, "誕生日"=?, "入所日"=?, "身長"=?
          WHERE "アイドル_id"=?
        ''', (
          d.get("名字"),
          d.get("名前"),
          d.get("所属_id"),
          d.get("出身_id"),
          d.get("血液型_id") or None,   # NULL=NA
          d.get("誕生日")   or None,
          d.get("入所日")   or None,
          d.get("身長")     or None,
          id_
        ))
        return redirect(url_for("home"))

    person = q(f'''
      SELECT "アイドル_id","名字","名前","所属_id","出身_id",
             "血液型_id","誕生日","入所日","身長"
      FROM "{t["idol"]}" WHERE "アイドル_id"=?
    ''', (id_,))
    if not person:
        abort(404)

    所属   = q(f'SELECT "所属_id","事務所","グループ" FROM "{t["belong"]}" ORDER BY 事務所,グループ')
    出身   = q(f'SELECT "出身_id","出身地" FROM "{t["home"]}" ORDER BY 出身地')
    血液型 = q(f'SELECT "血液型_id","血液型" FROM "{t["blood"]}" ORDER BY 血液型')

    return render_template("edit.html",
                           person=person[0], 所属=所属, 出身=出身, 血液型=血液型)

# --- Run the Application ---
if __name__ == "__main__":
    app.run(debug=True)
    # Runs the Flask development server
