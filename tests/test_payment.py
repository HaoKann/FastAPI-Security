from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
from main import app
import io
from models import User, Product, CartItem, Cart
from services.pdf_service import generate_receipt_pdf
from sqlalchemy.ext.asyncio import AsyncSession
from routers.payments import clear_user_cart, find_user_cart_items, buy_products
from fastapi import HTTPException
import pytest

client = TestClient(app)

def test_send_receipt():
    """Тест успешной отправки задачи генерации чека в Celery."""
    
    # С помощью patch заменяем реальную отправку в Celery на заглушку (mock),
    # чтобы при прогоне автотестов не отправлялись реальные письма
    with patch("bg_tasks.send_email_to_user_task.delay") as mock_celery_task:
        
        # Настраиваем возвращаемое значение заглушки
        mock_celery_task.return_value = True
        
        # Делаем запрос к нашему API (эндпоинт должен быть объявление в main.py или роутере)
        response = client.post(
            '/payment/api/test_receipt',
            params={
                "email": "damirbaizhanov02042005@gmail.com",
                "product_id": 101,
                "amount": 150.00
            }
        )
        
        # Проверяем ответы
        assert response.status_code == 200
        assert response.json()['status'] == 'ok'
        
        # Проверяем, что задача Celery действительно вызывалась 1 раз с правильными аргументами
        mock_celery_task.assert_called_once_with(
            user_email='damirbaizhanov02042005@gmail.com',
            product_id=101,
            amount=150.00,
            currency="usd"
        )
              
def test_generate_receipt_pdf_success():
    """Тест успешной генерации PDF-чека."""
    payment_id = "test_pay_12345"
    amount = 99.99
    currency = 'usd'
    user_email = 'testuser@example.com'
    
    # Вызываем функцию генерации
    pdf_buffer = generate_receipt_pdf(
        user_email=user_email,
        payment_id=payment_id,
        amount=amount,
        currency=currency
    )
    
    # 1. Проверяем, что вернулся объект io.BytesIO
    assert isinstance(pdf_buffer, io.BytesIO)
    
    # 2. Проверяем, что курсор находится в начале файла (благодаря buffer.seek(0))
    assert pdf_buffer.tell() == 0
    
    # 3. Получаем байты PDF
    pdf_bytes = pdf_buffer.getvalue()
    
    # 4. Файл не должен быть пустым
    assert len(pdf_bytes) > 0
    
    # 5. Проверяем "магические байты" заголовка PDF (любой валидный PDF начинается с %PDF)
    assert pdf_bytes.startswith(b"%PDF")
        
        
def test_generate_receipt_pdf_different_currencies_and_amount():
    """Тест генерации чека с целыми числами и другими валютами."""
    pdf_buffer = generate_receipt_pdf(
        payment_id='pay_999',
        amount=100.0,
        currency='eur',
        user_email="buyer@domain.com"
    )
    
    pdf_bytes = pdf_buffer.getvalue()
    
    assert isinstance(pdf_buffer, io.BytesIO)
    assert pdf_bytes.startswith(b"%PDF")
    
    
async def test_find_user_cart_items_empty(db_session: AsyncSession, sample_user: User):
    with pytest.raises(HTTPException) as exc_info:
        await find_user_cart_items(db=db_session, username=sample_user.username)
        
    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == 'Ваша корзина пуста'
    
    
async def test_find_user_cart_items_success(db_session: AsyncSession, sample_user: User, sample_product: Product, cart_with_item: Cart):
    cart_items = await find_user_cart_items(db=db_session, username=sample_user.username)
    
    assert len(cart_items) == 1
    assert cart_items[0].product == sample_product
    
    
async def test_clear_user_cart_success(db_session: AsyncSession, sample_user: User, cart_with_item: Cart):
    await clear_user_cart(db=db_session, username=sample_user.username)
    
    with pytest.raises(HTTPException) as exc_info:
        await find_user_cart_items(db=db_session, username=sample_user.username)
    
    assert exc_info.value.status_code == 404
    
    
async def test_buy_products_success(db_session: AsyncSession, sample_user: User, sample_product: Product, cart_with_item: Cart):
    fake_url = "https://checkout.stripe.com/test"
    sample_product.owner_username = 'other_seller'
    await db_session.commit()
            
    with patch(
        "routers.payments.payment_service.create_checkout_session",
        new_callable=AsyncMock,
        return_value=fake_url,
    ):  
        result = await buy_products(db=db_session, current_user=sample_user)
        assert result == {'checkout_url' : fake_url}
        
        
async def test_buy_products_own_item_fails(db_session: AsyncSession, sample_user: User, sample_product: Product, cart_with_item: Cart):
    
    with pytest.raises(HTTPException) as exc_info:
        await buy_products(db=db_session, current_user=sample_user)
        
    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == f'Нельзя купить свой собственный товар: {sample_product.name}'

