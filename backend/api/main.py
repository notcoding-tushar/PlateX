from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import routes_irc, routes_solve, routes_validation
from .config import cors_origins
from .limits import RequestLimits


def create_app() -> FastAPI:
    app = FastAPI(title="PlateX · HOSNT12", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(RequestLimits)
    app.include_router(routes_solve.router)
    app.include_router(routes_irc.router)
    app.include_router(routes_validation.router)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        # Avoid reflecting large inputs or serializing NaN/Inf in the error body.
        return JSONResponse(status_code=422, content={"detail": [
            {"loc": err["loc"], "msg": err["msg"]} for err in exc.errors()[:20]
        ]})

    @app.exception_handler(ArithmeticError)
    @app.exception_handler(ValueError)
    @app.exception_handler(RuntimeError)
    async def analysis_error(request: Request, exc: Exception):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
