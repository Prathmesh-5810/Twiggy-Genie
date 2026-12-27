from contextlib import asynccontextmanager

from fastapi import FastAPI

from auth import eval_router, router as auth_router
from cart import router as cart_router
from catalog import router as catalog_router
from chat import router as chat_router
from orders import router as orders_router
from profiles import router as profile_router
from status_simulator import StatusSimulator
from mcp_server import app as mcp_app, mcp_lifespan


@asynccontextmanager
async def lifespan(app: FastAPI):
    simulator = StatusSimulator()
    simulator.start()
    async with mcp_lifespan():
        try:
            yield
        finally:
            simulator.stop()


app = FastAPI(title="Twiggy Genie API", lifespan=lifespan)

app.include_router(auth_router)
app.include_router(catalog_router)
app.include_router(profile_router)
app.include_router(cart_router)
app.include_router(chat_router)
app.include_router(orders_router)
app.include_router(eval_router)

app.mount("/mcp", mcp_app)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/health")
def health_api():
    return {"status": "ok"}
