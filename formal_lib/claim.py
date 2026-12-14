# Author: Yiannis Charalambous

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ClaimStatus = Literal["passed", "failed", "unknown", "not_checked"]


class Claim(BaseModel):
    """One row of a verifier's per-claim results table.

    A failed claim also appears in ``VerifierOutput.issues`` when the verifier
    printed its counterexample; an unknown one only here. A row is the
    verifier's word on that claim alone, not the run's verdict
    (``VerifierOutput.successful``).
    """

    file: Path = Field(description="The file the claim is in.")
    """The file the claim is in."""
    function: str | None = Field(default=None, description="Its function.")
    """The function the claim is in, when the verifier names one."""
    property_id: str = Field(description="The verifier's id of the claim.")
    """The verifier's id of the claim (``main.assertion.2``)."""
    status: ClaimStatus = Field(description="The verifier's verdict on the claim.")
    """The verifier's verdict on the claim; an unmapped label reads ``unknown``."""
    line_number: int = Field(description="The 1-based line of the claim.")
    """The 1-based line of the claim."""
    description: str = Field(description="The claim as the verifier printed it.")
    """The claim as the verifier printed it, with any note it appends, such as
    why the claim is unknown."""
