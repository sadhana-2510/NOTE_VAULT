
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from sqlalchemy.engine import make_url

from app.config import settings
from app.database import Base, get_db
from app.main import app


# Always use the dedicated test database.
test_url = make_url(settings.database_url).set(database="notes_test")

if test_url.database == make_url(settings.database_url).database:
    raise RuntimeError("Tests must not use the development database.")

test_engine = create_engine(test_url, pool_pre_ping=True)

TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    expire_on_commit=False,
)


@pytest.fixture
def db_session():
    connection = test_engine.connect()
    transaction = connection.begin()

    session = TestingSessionLocal(bind=connection)

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
