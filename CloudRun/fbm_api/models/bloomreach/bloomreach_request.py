from typing import List

from pydantic import BaseModel, field_validator

class BloomreachRequest(BaseModel):
    header_json_gcs_uri: str
    query: str