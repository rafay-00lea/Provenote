from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import select
from app.core.config import settings
from app.core.db import engine
from app.routers.auth import router as auth_router
from app.routers.decisions import router as decisions_router
from app.routers.knowledge import router as knowledge_router
from app.routers.workspaces import router as workspaces_router
from app.routers.ai import router as ai_router
from app.routers.reviews import router as reviews_router
from app.routers.audit import router as audit_router
from app.routers.tasks import router as tasks_router
from app.routers.contradictions import router as contradictions_router
from app.routers.gaps import router as gaps_router
from app.routers.evolution import router as evolution_router
from app.routers.graph import router as graph_router
from app.routers.search import router as search_router
from app.routers.dashboard import router as dashboard_router
from app.routers.notebooks import router as notebooks_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Verify DB connectivity on startup
    try:
        from sqlmodel import Session, text
        with Session(engine) as session:
            session.exec(text("SELECT 1"))
    except Exception as e:
        print(f"Warning: Database startup ping failed: {e}")
    yield

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)

# CORS middleware
if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Health check endpoint for container and uptime probes."""
    return {"status": "healthy", "project": settings.PROJECT_NAME}

# Include routers
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(workspaces_router, prefix=settings.API_V1_STR)
app.include_router(knowledge_router, prefix=settings.API_V1_STR)
app.include_router(decisions_router, prefix=settings.API_V1_STR)
app.include_router(ai_router, prefix=settings.API_V1_STR)
app.include_router(reviews_router, prefix=settings.API_V1_STR)
app.include_router(audit_router, prefix=settings.API_V1_STR)
app.include_router(tasks_router, prefix=settings.API_V1_STR)
app.include_router(contradictions_router, prefix=settings.API_V1_STR)
app.include_router(gaps_router, prefix=settings.API_V1_STR)
app.include_router(evolution_router, prefix=settings.API_V1_STR)
app.include_router(graph_router, prefix=settings.API_V1_STR)
app.include_router(search_router, prefix=settings.API_V1_STR)
app.include_router(dashboard_router, prefix=settings.API_V1_STR)
app.include_router(notebooks_router, prefix=settings.API_V1_STR)
