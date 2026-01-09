from pydantic import BaseModel
from typing import Optional


class ResourceLabel(BaseModel):
    key: Optional[str] = None
    value: Optional[str] = None
