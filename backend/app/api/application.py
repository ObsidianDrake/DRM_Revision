from fastapi import Depends, FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Config
from app.core.paths import FRONTEND

from . import errors
from .dependencies import session
from .revisions import router


def create_app(config: Config, engine):
    app = FastAPI(title="DRM_Revision", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config = config
    app.state.engine = engine
    errors.install(app)
    base = config.base_path
    app.include_router(router, prefix=base)

    @app.get(base + "/api/health")
    def health(db: Session = Depends(session)):
        db.execute(text("SELECT 1"))
        return {"status": "ok", "workspace": "revisions"}

    if FRONTEND.is_dir():
        if base:

            @app.get(base)
            def add_slash():
                return RedirectResponse(base + "/")

        app.mount(base + "/", StaticFiles(directory=FRONTEND, html=True))
    return app
