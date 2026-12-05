import os,tempfile
from pathlib import Path
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
# Isolate test DB before any application import.
TEST_DIR=tempfile.TemporaryDirectory()
os.environ['DATABASE_URL']='sqlite:///'+str(Path(TEST_DIR.name)/'tests.db')
os.environ['RAG_BACKEND']='lexical'
os.environ['SEED_DEMO']='true'
os.environ['JWT_SECRET']='test-secret-not-for-production'
from app.main import app
from app.database.connection import Base,engine,SessionLocal
from app.database.seed import seed
from app.database.models import User
from app.services.auth_service import make_token

@pytest.fixture(autouse=True)
def reset():
    Base.metadata.drop_all(engine);Base.metadata.create_all(engine);seed();yield
@pytest.fixture
def client():
    with TestClient(app) as c:yield c
@pytest.fixture
def db():
    with SessionLocal() as session:yield session
@pytest.fixture
def alice(db):return db.query(User).filter_by(email='aarav@example.com').one()
@pytest.fixture
def maya(db):return db.query(User).filter_by(email='maya@example.com').one()
@pytest.fixture
def admin(db):return db.query(User).filter_by(email='admin@supportbot.local').one()
@pytest.fixture
def headers(alice):return {'Authorization':'Bearer '+make_token(alice)}
@pytest.fixture
def admin_headers(admin):return {'Authorization':'Bearer '+make_token(admin)}
