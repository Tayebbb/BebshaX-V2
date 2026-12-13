"""Shared PostgreSQL schema conventions."""

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, MetaData, String, func, text
from sqlalchemy.orm import DeclarativeBase, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "pk": "pk_%(table_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    })


class Created:
    created_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Updated:
    updated_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Scoped:
    workspace_id = mapped_column(String(40), nullable=False)


def resource_id(prefix: str):
    return mapped_column(String(40), primary_key=True, server_default=text(
        f"bebshax_resource_id('{prefix}'::text)"
    ))


def allowed(column: str, values: str):
    literals = ", ".join(repr(value) for value in values.split())
    return CheckConstraint(f"{column} IN ({literals})", name=column)


def reference(
    local_columns: str,
    target_table: str,
    target_columns: str,
    *,
    cascade: bool = False,
    ondelete: str | None = None,
):
    return ForeignKeyConstraint(
        local_columns.split(), [f"{target_table}.{column}" for column in target_columns.split()],
        ondelete="CASCADE" if cascade else ondelete,
    )


def study_reference():
    return reference("workspace_id study_id", "study", "workspace_id id", cascade=True)


def run_reference():
    return reference("workspace_id run_id", "run", "workspace_id id", cascade=True)


def scenario_reference():
    return reference("workspace_id study_id scenario_id", "scenario", "workspace_id study_id id")


def run_study_reference():
    return reference("workspace_id study_id run_id", "run", "workspace_id study_id id", cascade=True)
