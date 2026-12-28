import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.agents.insurance_advisor import init_insurance_agent
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.infra.checkpointer import init_checkpointer, close_checkpointer
from app.middleware.access_log import AccessLogMiddleware
from app.modules.chat_thread.router import router as chat_thread_router
from app.modules.product.router import router as product_router
from app.modules.chat.router import router as chat_router

# 初始化日志系统
configure_logging(settings.logging.level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时检查数据库连通性，退出或启动失败时释放连接池。"""
    logger.info(f"【{settings.app.name}】应用启动中...")
    from app.infra.database import check_database, close_database
    try:
        # 1.检查业务数据库连接
        await check_database()

        # 2.初始化Checkpointer
        checkpointer = await init_checkpointer()

        # 3.初始化保险顾问Agent
        app.state.agent = init_insurance_agent(checkpointer)

        yield
    finally:
        logger.info("应用关闭中... ")
        await close_checkpointer()
        await close_database()


app = FastAPI(
    title=settings.app.name,
    debug=settings.app.debug,
    lifespan=lifespan,
)

app.add_middleware(
    AccessLogMiddleware,
    request_body=settings.logging.request_body,
    response_body=settings.logging.response_body,
    body_max_length=settings.logging.body_max_length,
)

# 创建 app 后注册路由
app.include_router(product_router)
app.include_router(chat_thread_router)
app.include_router(chat_router)


@app.get("/health", summary="健康检测接口")
async def health_check() -> dict[str, str]:
    """确认应用可以响应 HTTP 请求。此接口不检查数据库连接。"""
    logger.info("执行健康检查")
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )
