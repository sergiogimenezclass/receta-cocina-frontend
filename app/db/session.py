import os
from sqlalchemy import text
from sqlmodel import SQLModel, create_engine, Session
from app.core.config import settings

# Asegurar que el directorio de la base de datos exista
db_dir = os.path.dirname(settings.DATABASE_URL.replace("sqlite:///", ""))
if db_dir:
    os.makedirs(db_dir, exist_ok=True)

engine = create_engine(
    settings.DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False}
)

def _run_lightweight_migrations():
    """Agrega columnas nuevas en SQLite sin perder datos existentes."""
    with engine.begin() as conn:
        for table_name in ("user_plates", "weekly_planner", "components"):
            cols = conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            col_names = {row[1] for row in cols}
            if cols and "user_id" not in col_names:
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN user_id VARCHAR"))

        img_cols = conn.execute(text("PRAGMA table_info(image_generation_logs)")).fetchall()
        if img_cols:
            existing_img_cols = {row[1] for row in img_cols}
            extra_img_columns = [
                ("user_prompt", "VARCHAR DEFAULT ''"),
                ("ai_response_json", "VARCHAR DEFAULT '{}'"),
                ("image_prompt", "VARCHAR DEFAULT ''"),
                ("modo", "VARCHAR DEFAULT 'caliente'"),
                ("proteina_id", "VARCHAR"),
                ("carbo_id", "VARCHAR"),
                ("vegetal_id", "VARCHAR"),
                ("vegetal_secundario_id", "VARCHAR"),
                ("grasa_id", "VARCHAR"),
                ("review_status", "VARCHAR DEFAULT 'pending'"),
                ("approved_catalog_plate_id", "VARCHAR"),
                ("reviewed_at", "VARCHAR"),
            ]
            for col_name, col_def in extra_img_columns:
                if col_name not in existing_img_cols:
                    conn.execute(text(f"ALTER TABLE image_generation_logs ADD COLUMN {col_name} {col_def}"))

def init_db():
    SQLModel.metadata.create_all(engine)
    _run_lightweight_migrations()
    # Importar y ejecutar seed si la base está vacía
    from app.db.seed import seed_database
    with Session(engine) as session:
        seed_database(session)

def get_session():
    with Session(engine) as session:
        yield session
