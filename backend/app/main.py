from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.routers import assets, auth, campaigns, catalog, public

app = FastAPI(title="Опись основных средств", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(assets.router)
app.include_router(campaigns.router)
app.include_router(public.router)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.exception_handler(IntegrityError)
async def duplicate_number(_request, _exc):
    return JSONResponse(status_code=409, content={"detail": "Такой номер уже занят"})
