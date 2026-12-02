"""add simulation center tables

Revision ID: 7c4f9b2a1d30
Revises: 13961cc6bc5f
Create Date: 2026-11-13 20:30:00.000000

Additive migration only: the existing event, station, laboratory, dataset and
report tables are untouched. Runtime startup also uses
``Base.metadata.create_all`` for local SQLite, so this revision keeps the
Alembic history in lockstep with the models.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7c4f9b2a1d30'
down_revision: Union[str, None] = '13961cc6bc5f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'simulation_runs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('run_code', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=240), nullable=False),
        sa.Column('scenario_type', sa.String(length=24), nullable=False),
        sa.Column('seed', sa.Integer(), nullable=False),
        sa.Column('config_hash', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('parameters', sa.JSON(), nullable=False),
        sa.Column('advanced', sa.JSON(), nullable=False),
        sa.Column('earthquake', sa.JSON(), nullable=True),
        sa.Column('summary', sa.JSON(), nullable=False),
        sa.Column('result', sa.JSON(), nullable=False),
        sa.Column('provenance', sa.JSON(), nullable=False),
        sa.Column('runtime_ms', sa.Float(), nullable=False),
        sa.Column('engine_version', sa.String(length=40), nullable=False),
        sa.Column('is_synthetic', sa.Boolean(), nullable=False),
        sa.Column('created_by', sa.String(length=120), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('run_code'),
    )
    op.create_index(op.f('ix_simulation_runs_scenario_type'), 'simulation_runs', ['scenario_type'], unique=False)
    op.create_index(op.f('ix_simulation_runs_config_hash'), 'simulation_runs', ['config_hash'], unique=False)
    op.create_index(op.f('ix_simulation_runs_created_at'), 'simulation_runs', ['created_at'], unique=False)

    op.create_table(
        'external_resource_probes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('resource_key', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=240), nullable=False),
        sa.Column('url', sa.String(length=500), nullable=False),
        sa.Column('reachable', sa.Boolean(), nullable=False),
        sa.Column('status_code', sa.Integer(), nullable=True),
        sa.Column('content_type', sa.String(length=160), nullable=False),
        sa.Column('content_bytes', sa.Integer(), nullable=True),
        sa.Column('latency_ms', sa.Float(), nullable=False),
        sa.Column('access_status', sa.String(length=48), nullable=False),
        sa.Column('data_available', sa.Boolean(), nullable=False),
        sa.Column('tls_verified', sa.Boolean(), nullable=False),
        sa.Column('detail', sa.JSON(), nullable=False),
        sa.Column('error', sa.Text(), nullable=False),
        sa.Column('checked_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_external_resource_probes_resource_key'),
        'external_resource_probes',
        ['resource_key'],
        unique=False,
    )
    op.create_index(
        op.f('ix_external_resource_probes_checked_at'),
        'external_resource_probes',
        ['checked_at'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_external_resource_probes_checked_at'), table_name='external_resource_probes')
    op.drop_index(op.f('ix_external_resource_probes_resource_key'), table_name='external_resource_probes')
    op.drop_table('external_resource_probes')
    op.drop_index(op.f('ix_simulation_runs_created_at'), table_name='simulation_runs')
    op.drop_index(op.f('ix_simulation_runs_config_hash'), table_name='simulation_runs')
    op.drop_index(op.f('ix_simulation_runs_scenario_type'), table_name='simulation_runs')
    op.drop_table('simulation_runs')
