"""Приложение сервиса заказов: методы, работа при старте и доводка оплаты, пока сервис работает."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from orders.api import router
from orders.startup import on_startup, settle_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    await on_startup()
    settle = asyncio.create_task(settle_loop())
    yield
    settle.cancel()


app = FastAPI(lifespan=lifespan)
app.include_router(router)
