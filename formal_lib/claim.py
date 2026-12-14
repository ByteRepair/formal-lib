# Author: Yiannis Charalambous

from typing import Literal

from pydantic import BaseModel, Field

ClaimStatus = Literal["passed", "failed", "unknown", "not_checked"]


class Claim(BaseModel):
    """One row of a verifier's per-claim results table.

    ``status`` is the verifier's word for that claim alone. A failed claim also
    appears in ``VerifierOutput.issues`` when the verifier printed its
    counterexample; an ``unknown`` claim appears only here. Without a verdict on
    every claim (e.g. ESBMC without ``--multi-property`` stops at the first
    violation), a row is not a proof: the run's verdict is
    ``VerifierOutput.successful``.
    """

    property_id: str = Field(description="The verifier's id of the claim.")
    """The verifier's id of the claim (``main.assertion.2``)."""
    status: ClaimStatus = Field(description="The verifier's verdict on the claim.")
    """The verifier's verdict on the claim. A label the spec does not map reads
    ``unknown``."""
    line_number: int = Field(description="The 1-based line of the claim.")
    """The 1-based line of the claim."""
    description: str = Field(description="The claim as the verifier printed it.")
    """The claim as the verifier printed it, with any note it appends, such as
    why the claim is unknown. ESBMC appends the note in parentheses, which a
    description may itself end in, so the two are kept together."""
