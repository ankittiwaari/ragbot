import uuid
from contextlib import asynccontextmanager
from http import HTTPStatus

import aio_pika
from core.app_logger import correlation_id, setup_logging
from core.config import settings
from core.messaging.publisher import Publisher
from core.messaging.topology import declare_topology
from core.services import auth_service
from fastapi import FastAPI, Response
from starlette.responses import JSONResponse

from api.auth.auth_router import auth_router
from api.chat import chat_router
from api.files import file_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await aio_pika.connect_robust(settings.rabbitmq_url.get_secret_value())
    channel = await connection.channel(publisher_confirms=True)
    topology = await declare_topology(channel=channel)
    app.state.publisher = Publisher(topology.exchange)
    try:
        yield
    finally:
        await connection.close()


setup_logging("api")

app = FastAPI(
    lifespan=lifespan,
    generate_unique_id_function=lambda route: route.name,
)


@app.middleware("http")
async def add_correlation_id(request, call_next):
    cid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    token = correlation_id.set(cid)
    try:
        response = await call_next(request)
        response.headers["x-request-id"] = cid
        return response
    finally:
        correlation_id.reset(token)


@app.exception_handler(auth_service.EmailTakenError)
async def _(request, exc):
    return JSONResponse({"detail": "Email already registered"}, status_code=409)


@app.exception_handler(auth_service.InvalidCredentialsError)
async def _(request, exc):
    return JSONResponse({"detail": "Invalid credentials"}, status_code=401)


@app.get("/health")
async def health():
    return Response(status_code=HTTPStatus.OK)


app.include_router(router=auth_router)
app.include_router(router=file_router.router)
app.include_router(router=chat_router.router)
