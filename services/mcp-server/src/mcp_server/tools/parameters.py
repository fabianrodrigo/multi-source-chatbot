"""Parameters shared by several tools."""

from typing import Annotated

from pydantic import Field, StringConstraints

ContractorName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    Field(description="Full name of the contractor, such as Emma Wilson"),
]
ProjectName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    Field(description="Full name of the project, such as Harbor Bridge"),
]
