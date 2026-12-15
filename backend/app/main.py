import asyncio

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager, suppress

from app.config import settings
from app.database import init_db
from app.routers import auth, inventory, sales, report, backup, purchase
from app.services.auth import get_current_user
from app.services.auto_backup import auto_backup_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    init_db()
    backup_task = asyncio.create_task(auto_backup_loop())
    yield
    # Shutdown
    backup_task.cancel()
    with suppress(asyncio.CancelledError):
        await backup_task


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8082", "http://127.0.0.1:8082"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
# 认证路由自己管哪些接口需要登录（/login 必须公开）；其余业务路由一律要求登录
app.include_router(auth.router, prefix=f"{settings.API_PREFIX}/auth", tags=["认证"])

REQUIRE_LOGIN = [Depends(get_current_user)]
app.include_router(inventory.router, prefix=f"{settings.API_PREFIX}/inventory", tags=["库存管理"], dependencies=REQUIRE_LOGIN)
app.include_router(sales.router, prefix=f"{settings.API_PREFIX}/sales", tags=["销售管理"], dependencies=REQUIRE_LOGIN)
app.include_router(report.router, prefix=f"{settings.API_PREFIX}/report", tags=["报表统计"], dependencies=REQUIRE_LOGIN)
app.include_router(backup.router, prefix=f"{settings.API_PREFIX}/backup", tags=["数据备份"], dependencies=REQUIRE_LOGIN)
app.include_router(purchase.router, prefix=f"{settings.API_PREFIX}/purchase", tags=["进货管理"], dependencies=REQUIRE_LOGIN)


@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs"
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}