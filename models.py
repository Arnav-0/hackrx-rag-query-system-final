# models.py

from pydantic import BaseModel
from typing import List, Optional


class QueryResponse(BaseModel):
    decision: str
    amount: Optional[float]
    justification: str
    mapped_clauses: List[str]
