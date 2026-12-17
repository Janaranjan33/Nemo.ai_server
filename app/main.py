import traceback

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.api.routes import router

app = FastAPI(
    title=settings.app_name,
    version="1.0.0"
)


# This must stay ABOVE the CORS middleware
@app.middleware("http")
async def log_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content={"detail": f"Server error: {type(exc).__name__}"},
        )


default_origins = [
    "http://localhost:5173",
    "http://localhost:3000",
    "https://nemoai-eight.vercel.app",
]

env_origins = [
    origin.strip().rstrip("/")
    for origin in settings.frontend_origin.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(set(default_origins + env_origins)),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
def health():
    return {
        "status": "ok",
        "application": "Nemo AI"
    }