from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.config import settings
from app.modules import example, items, weather, calendar, news, word, daily_image, tasks
from app.database import Base, engine

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title=settings.app_name, lifespan=lifespan)
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=['*'], allow_headers=['*'])
app.include_router(example.router, prefix='/api/v1')
app.include_router(items.router, prefix='/api/v1')

# 五位成员分别负责一个模块。
for router in (weather.router, calendar.router, news.router, word.router, daily_image.router, tasks.router):
    app.include_router(router, prefix='/api/v1')

@app.get('/', include_in_schema=False)
def index():
    return FileResponse(static_dir / 'index.html')


@app.get('/health', tags=['系统'])
def health():
    return {'code': 0, 'message': 'success', 'data': {'status': 'ok'}}


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={'code': exc.status_code, 'message': str(exc.detail), 'data': None}, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={'code': 422, 'message': '请求参数不正确', 'data': None})
