"""HTTP for the local interface. Listens on 127.0.0.1 only and answers only its own page."""

from pathlib import Path

from fastapi import Body, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import app as core
from .. import paths
from ..ai import setup as ai_setup
from ..core.errors import Problem

WEB = Path(__file__).resolve().parent.parent / 'web'
api = FastAPI(title='flat-finder-pl', docs_url=None, redoc_url=None, openapi_url=None)


def _local(value, scheme=''):
    return value in {f'{scheme}{host}:{paths.PORT}' for host in ('127.0.0.1', 'localhost')}


@api.middleware('http')
async def only_this_computer(request: Request, call_next):
    """Refuse other sites' pages (Origin) and other names for this address (Host)."""
    if request.headers.get('host') != 'testserver' and not _local(request.headers.get('host', '')):
        return JSONResponse({'error': 'forbidden'}, 403)
    origin = request.headers.get('origin')
    if request.method != 'GET' and origin and not _local(origin, 'http://'):
        return JSONResponse({'error': 'forbidden'}, 403)
    if int(request.headers.get('content-length') or 0) > 2_000_000:
        return JSONResponse({'error': 'too_large'}, 413)
    return await call_next(request)


@api.exception_handler(Problem)
def problem(request, error):
    return JSONResponse({'error': error.code, 'params': error.params}, 400)


@api.exception_handler(ValueError)
def bad_value(request, error):
    return JSONResponse({'error': 'text', 'params': {'text': str(error)}}, 400)


@api.get('/api/ping')
def ping():
    return {'app': 'flat-finder-pl'}


@api.get('/api/state')
def state():
    return core.state()


@api.post('/api/search')
def search():
    return {'started': core.start_search()}


@api.post('/api/stop')
def stop():
    core.stop_search()
    return {'ok': True}


@api.post('/api/clear')
def clear():
    core.clear_listings()
    return {'ok': True}


@api.post('/api/settings')
def save_settings(data: dict = Body(...)):
    return core.save_settings(data)


@api.post('/api/import')
def import_listing(data: dict = Body(...)):
    return {'key': core.import_manual(data)}


@api.post('/api/mark')
def mark(data: dict = Body(...)):
    core.set_mark(data)
    return {'ok': True}


@api.post('/api/marks/import')
def marks_import(data: dict = Body(...)):
    core.import_marks(data)
    return {'ok': True}


@api.get('/api/ai')
def ai_config():
    return ai_setup.public_config(paths.ROOT)


@api.post('/api/ai')
def ai_save(data: dict = Body(...)):
    out = ai_setup.save(paths.ROOT, data)
    core.ai_kick()
    return out


@api.post('/api/ai/delete')
def ai_delete(data: dict = Body(...)):
    return ai_setup.delete_key(paths.ROOT, data.get('provider'))


@api.get('/')
def index():
    return FileResponse(WEB / 'index.html', headers={'Cache-Control': 'no-store'})


api.mount('/', StaticFiles(directory=WEB), name='web')
