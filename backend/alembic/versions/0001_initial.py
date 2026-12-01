"""Initial database schema, with indexes, unique constraints, and foreign keys.

Revision ID: 0001
Revises:
"""
from alembic import op
from app.database.connection import Base
from app.database import models
revision='0001'
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    bind=op.get_bind()
    Base.metadata.create_all(bind=bind)
def downgrade():
    bind=op.get_bind()
    Base.metadata.drop_all(bind=bind)
