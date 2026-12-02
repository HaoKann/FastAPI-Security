# conftest.py
import os
import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport
from starlette import status
from create_db import get_db_session
from models import Base, User, Product, Cart, CartItem # Импортируем Base, чтобы Алхимия знала, какие таблицы создавать
from websocket import manager
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool


# Устанавливаем переменную окружения ДО импорта приложения
os.environ['TESTING'] = 'True'
print('Starting app import...')

try:
    from main import app
    print('App imported successfully')
except Exception as e:
    print(f"Error importing app: {e}")
    raise

# --- 1. Настройка тестовой БД (в оперативной памяти) ---
# Используем SQLite в памяти: работает молниеносно, данные стираются после остановки
SQLALCHEMY_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False}, # Нужно для работы SQLite
    poolclass=StaticPool, # Гарантирует, что соединение не закроется посреди теста
    echo=False
)

TestingSessionLocal = async_sessionmaker(
    bind=engine, 
    class_=AsyncSession, 
    expire_on_commit=False
)


# --- 2. Фикстуры ---

@pytest.fixture(scope="function")
async def db_session():
    """
    Создает чистую базу данных для каждого теста.
    """
    # 1. Создаем все таблицы перед тестом
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # 2. Выдаем сессию тесту
    async with TestingSessionLocal() as session:
        yield session
        
    # 3. Удаляем все таблицы после завершения теста (убираем за собой)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture(scope='function')
def client(db_session):
    """
    Виртуальный Postman с подмененной базой данных.
    """
    print('Creating TestClient')
    
    # Создаем функцию, которая всегда возвращает нашу тестовую сессию
    def override_get_db():
        yield db_session

    # Говорим FastAPI использовать нашу тестовую сессию вместо боевой
    app.dependency_overrides[get_db_session] = override_get_db
    
    import graphql_app.schema
    graphql_app.schema.async_session_maker = TestingSessionLocal
    
    
    import websocket
    websocket.async_session_maker = TestingSessionLocal
    
    # Очищаем соединения вебсокетов перед тестом
    manager.active_connections = {}

    with TestClient(app, raise_server_exceptions=False) as test_client:
        print('TestClient created')
        yield test_client
        print('TestClient closed')
        
    # Возвращаем всё как было после теста
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def auth_headers(client: TestClient):
    """
    Регистрирует тестового юзера, логинит его и возвращает заголовки с токеном.
    Благодаря реальной тестовой БД в памяти, это работает по-настоящему!
    """
    # Шаг 1: Регистрируем пользователя
    user_data = {
        "username": "test_user",
        "password": "strongpassword123" 
    }
    response_register = client.post('/auth/register', json=user_data)
    assert response_register.status_code == status.HTTP_200_OK

    # Шаг 2: Логинимся
    login_data = {
        "username": "test_user",
        "password": "strongpassword123"
    }
    response_login = client.post('/auth/login', data=login_data)
    assert response_login.status_code == status.HTTP_200_OK

    # Шаг 3: Вытаскиваем токен
    token_data = response_login.json()
    access_token = token_data["access_token"]

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    yield headers
    
    
@pytest.fixture(scope="function")
async def admin_auth_headers(client: TestClient, db_session: AsyncSession):
    """
    Регистрирует тестового админа, меняет ему роль в БД и возвращает заголовки с токеном.
    """
    # Шаг 1: Регистрируем пользователя
    user_data = {
        "username": "test_admin",
        "password": "strongadminpassword123"
    }
    response_register = client.post('/auth/register', json=user_data)
    assert response_register.status_code == status.HTTP_200_OK
    
    # Шаг 2: Делаем его админом напрямую в базе данных
    from sqlalchemy import select
    
    stmt = select(User).where(User.username == 'test_admin')
    result = await db_session.execute(stmt)
    admin_user = result.scalar_one_or_none()
    
    if admin_user:
        admin_user.role = 'admin'
        await db_session.commit()
        
    # Шаг 3: Логинимся
    login_data = {
        "username": "test_admin",
        "password": "strongadminpassword123"
    }
    response_login = client.post('/auth/login', data=login_data)
    assert response_login.status_code == status.HTTP_200_OK
    
    # Шаг 4: Формируем заголовки для запросов
    token_data = response_login.json()
    headers = {
        "Authorization": f"Bearer {token_data['access_token']}"
    }
    
    yield headers
    
@pytest.fixture(scope="function")
async def seller_auth_headers(client: TestClient, db_session: AsyncSession):
    """
    Регистрирует тестового продавца, меняет ему роль в БД и возвращает заголовки с токеном.
    """
    # Шаг 1: Регистрируем пользователя
    user_data = {
        "username": "test_seller",
        "password": "strongadminpassword123"
    }
    response_register = client.post('/auth/register', json=user_data)
    assert response_register.status_code == status.HTTP_200_OK
    
    # Шаг 2: Делаем его админом напрямую в базе данных
    from sqlalchemy import select
    
    stmt = select(User).where(User.username == 'test_seller')
    result = await db_session.execute(stmt)
    seller = result.scalar_one_or_none()
    
    if seller:
        seller.role = 'seller'
        await db_session.commit()
        
    # Шаг 3: Логинимся
    login_data = {
        "username": "test_seller",
        "password": "strongadminpassword123"
    }
    response_login = client.post('/auth/login', data=login_data)
    assert response_login.status_code == status.HTTP_200_OK
    
    # Шаг 4: Формируем заголовки для запросов
    token_data = response_login.json()
    headers = {
        "Authorization": f"Bearer {token_data['access_token']}"
    }
    
    yield headers


@pytest.fixture(scope="function")
async def ac(db_session):
    """
    Асинхронный клиент (AsyncClient) для тестов.
    """
    # Также подменяем базу для асинхронного клиента
    def override_get_db():
        yield db_session
        
    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
        
    app.dependency_overrides.clear()
    
    
@pytest.fixture(scope='function')
async def sample_user(db_session: AsyncSession):
    """Фикстура для создания тестового пользователя."""
    stmt = select(User).where(User.username == 'test_user')
    result = await db_session.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        user = User(
            username='test_user',
            hashed_password='hashed_password',
            avatar_url='http://avatar.png',
            role='user'
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        
    return user


@pytest.fixture(scope='function')
async def sample_product(db_session: AsyncSession, sample_user: User):
    """Фикстура для создания тестового товара."""
    product = Product(
        name='test_product',
        price=1000.0,
        description = 'test_product',
        image_url = 'http://example.com/test_product.jpg',
        owner_username = sample_user.username
    )
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)
    return product


@pytest.fixture(scope='function')
async def cart_with_item(db_session, sample_product, sample_user):
    cart = Cart(user_id=sample_user.id)
    db_session.add(cart)
    await db_session.flush()
        
    cart_item = CartItem(cart_id = cart.id, product_id=sample_product.id, amount=1)
    db_session.add(cart_item)    
    await db_session.commit()
    
    return cart_item