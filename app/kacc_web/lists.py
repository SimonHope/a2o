"""Query parameters that every list takes. The pages show them in web/src/Pager.tsx and Search.tsx."""
from typing import Annotated, Literal

from fastapi import Query

Words = Annotated[str, Query(max_length=100)]
Page = Annotated[int, Query(ge=1, le=100_000)]
Size = Annotated[int, Query(ge=1, le=500)]
Book = Literal["vat", "nonvat"]
