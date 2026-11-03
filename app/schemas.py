from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar('T')


class Response(BaseModel, Generic[T]):
    code: int = 0
    message: str = 'success'
    data: T
