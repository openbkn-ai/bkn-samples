"""Container adapter for the sample. Internal HTTP only."""

from dataclasses import replace
from pathlib import Path

from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.config import load_settings
from app.main import create_app
from progress import attach_progress


def application():
    settings = load_settings(Path(__file__).with_name('sample.toml'))
    if settings.database['name'] != 'ecommerce_ops_zh_cn' or settings.auth_enabled:
        raise RuntimeError('Expected the token-free ecommerce sample database')
    app = create_app(replace(settings, sample_mode=True, token=""))
    attach_progress(app.state.store.db)

    @app.get('/health/ready', include_in_schema=False)
    def readiness():
        try:
            with app.state.store.db.engine.connect() as connection:
                for table in ('orders', 'after_sales_cases', 'after_sales_escalations',
                              'after_sales_handling_records', 'after_sales_case_progress'):
                    connection.execute(text(f'SELECT 1 FROM {table} LIMIT 0'))
                return {'status': 'ready'}
        except SQLAlchemyError:
            return JSONResponse({'status': 'unavailable'}, status_code=503)

    return app
