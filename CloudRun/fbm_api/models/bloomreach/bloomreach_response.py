from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class BloomreachResponse(BaseModel):
    skus: List[str]
    status: str
