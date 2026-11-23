"""Create the RiskPilot schema and adopt existing Day 1 analysis data."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    if op.get_context().as_sql or not sa.inspect(op.get_bind()).has_table("risk_analyses"):
        op.create_table(
            "risk_analyses",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("portfolio_name", sa.String(120), nullable=False),
            sa.Column("total_value", sa.Float, nullable=False),
            sa.Column("volatility_annual", sa.Float, nullable=False),
            sa.Column("var_95_1d", sa.Float, nullable=False),
            sa.Column("max_drawdown", sa.Float, nullable=False),
            sa.Column("details", sa.JSON, nullable=False),
        )
    op.create_table(
        "policy_documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("chunks", sa.JSON, nullable=False),
        sa.Column("vectors", sa.JSON, nullable=False),
    )
    op.create_table(
        "portfolios",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("holdings", sa.JSON, nullable=False),
    )
    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("approved", sa.Boolean, nullable=False),
        sa.Column("details", sa.JSON, nullable=False),
        sa.Column("report_pdf", sa.LargeBinary),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_run_id", "audit_events", ["run_id"])


def downgrade():
    op.drop_table("audit_events")
    op.drop_table("workflow_runs")
    op.drop_table("portfolios")
    op.drop_table("policy_documents")
    op.drop_table("risk_analyses")
