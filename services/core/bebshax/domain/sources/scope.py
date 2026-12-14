"""Scope a worker's Source lookup to the identity in its job payload."""

from collections.abc import Mapping

from bebshax.data.models import Source


def source_job_scope(payload: Mapping[str, str]):
    return (
        Source.id == payload["source_id"],
        Source.workspace_id == payload["workspace_id"],
        Source.study_id == payload["study_id"],
    )
