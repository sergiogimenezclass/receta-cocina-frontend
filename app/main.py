import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.api import api_router
from app.core.config import settings
from app.db.session import init_db
from app.services.image_gen_service import GENERATED_IMAGES_DIR

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Inicialización de tablas y seed en SQLite
    init_db()
    yield

app = FastAPI(
    title="Antirrecetario API",
    version="2.0.0",
    description="Backend FastAPI con SQLite, SQLModel y Gemini AI para Antirrecetario",
    lifespan=lifespan
)

# CORS restringido explícitamente a orígenes autorizados
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

# Rutas de la API REST
app.include_router(api_router, prefix="/api")

# Ruta dedicada de la PWA (sin landing)
@app.get("/app", include_in_schema=False)
@app.get("/app/", include_in_schema=False)
def pwa_app():
    return FileResponse("app.html", media_type="text/html")

# Página pública de política de privacidad (requerida por Google OAuth)
@app.get("/privacidad", include_in_schema=False)
def privacy_policy():
    return FileResponse("privacidad.html", media_type="text/html")

# Montaje de archivos estáticos del frontend y fotos generadas por IA
os.makedirs(GENERATED_IMAGES_DIR, exist_ok=True)
app.mount("/generated-images", StaticFiles(directory=GENERATED_IMAGES_DIR), name="generated-images")
app.mount("/css", StaticFiles(directory="css"), name="css")
app.mount("/js", StaticFiles(directory="js"), name="js")
app.mount("/img", StaticFiles(directory="img"), name="img")
app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    from app.core.config import settings
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
