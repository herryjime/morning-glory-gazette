from fastapi import APIRouter
from pydantic import BaseModel, Field
from app.schemas import Response

router = APIRouter(prefix='/example', tags=['示例模块'])


class Greeting(BaseModel):
    name: str = Field(min_length=1, max_length=50)


@router.post('/greet', response_model=Response[dict[str, str]])
def greet(body: Greeting):
    return Response(data={'greeting': f'你好，{body.name}！'})
