from fastapi.testclient import TestClient
from fastapi import status
from unittest.mock import AsyncMock, patch

# --- Тест 1: Проверка получения пустого списка ---
def test_get_products_empty(client: TestClient, auth_headers: dict):
    """
    Тест: GET /products (когда продуктов еще нет)
    Проверяем, что аутентифицированный пользователь 
    получает пустой список, а не ошибку.
    
    Фикстуры:
    - client: Наш "Postman"
    - auth_headers: Наш "помощник", который уже залогинился
    """
    # Вызываем эндпоинт, используя "волшебный" заголовок
    response = client.get('/products', headers=auth_headers)

    # Проверяем, что все прошло успешно (код 200)
    assert response.status_code == status.HTTP_200_OK

    # Проверяем, что тело ответа - это пустой список
    assert response.json() == []


# --- Тест 2: Успешное создание продукта ---
def test_create_product(client: TestClient, seller_auth_headers: dict):
    """
    Тест: POST /products (успешное создание продукта)
    Проверяем, что пользователь может создать продукт.
    """
    # 1. Готовим данные для нового продукта
    product_data = {
        "name": "Игровой ПК 'Vortex'",
        "price": 1999.99
    }

    # 2. Отправляем POST-запрос с данными (json=) и заголовком (headers=)
    response = client.post("/products", json=product_data, headers=seller_auth_headers)

    # 3. Проверяем, что сервер ответил "200 OK"
    assert response.status_code == status.HTTP_200_OK

    # 4. Проверяем, что сервер вернул нам созданный продукт
    data = response.json()
    assert data["name"] == "Игровой ПК 'Vortex'"
    assert data["price"] == 1999.99
    assert data["id"] is not None # Убеждаемся, что ID был присвоен

    # 5. Проверяем, что "владелец" - это наш 'test_user' из фикстуры
    assert data["owner_username"] == "test_seller"


# --- Тест 3: Проверка получения списка после создания ---
def test_get_products_after_creation(client: TestClient, seller_auth_headers: dict):
    """
    Тест: GET /products (после создания)
    Проверяем, что эндпоинт GET теперь возвращает продукт,
    который мы только что создали.
    """
    # --- Шаг 1: Сначала создаем продукт ---
    product_data = {
        "name": "Ноутбук 'Shadow'",
        "price": 1200.00
    }
    create_response = client.post("/products", json=product_data, headers=seller_auth_headers)
    assert create_response.status_code == status.HTTP_200_OK

    # --- Шаг 2: Теперь запрашиваем список продуктов ---
    get_response = client.get("/products", headers=seller_auth_headers)

    # Проверяем, что все Ок
    assert get_response.status_code == status.HTTP_200_OK

    # Проверяем, что в списке есть ровно 1 элемент
    data = get_response.json()
    assert len(data) == 1
    assert data[0]["name"] == "Ноутбук 'Shadow'"
    assert data[0]["owner_username"] == "test_seller"



# --- Тест 4: Проверка защиты роутера (без токена) ---
def test_create_product_unauthenticated(client: TestClient):
    """
    Тест: POST /products (без токена)
    Проверяем, что зависимость `Depends(get_current_user)`
    на уровне роутера работает и "выкидывает" неавторизованных.
    """
    product_data = {
        "name": "Украденный ПК",
        "price": 10.00
    }

    # Отправляем запрос БЕЗ auth_headers
    response = client.post("/products", json=product_data)

    # Ожидаем 401 Unauthorized (Нет доступа)
    assert response.status_code == status.HTTP_403_FORBIDDEN
 

# --- Тест 5: Успешное удаление продукта ---
def test_delete_product_success(client: TestClient, admin_auth_headers: dict):
    """Тест: Создаем продукт, удаляем его, проверяем что его нет."""

    # 1. Создаем продукт (чтобы было что удалять)
    create_resp = client.post("/products", json={"name": "Temp", "price": 10}, headers=admin_auth_headers)
    product_id = create_resp.json()["id"]

    # 2. Удаляем его
    delete_resp = client.delete(f"/products/{product_id}", headers=admin_auth_headers)

    # 3. Ожидаем 204 No Content (успешное удаление)
    assert delete_resp.status_code == status.HTTP_204_NO_CONTENT

    # 4. Проверяем, что список продуктов теперь пуст (или этого продукта там нет)
    get_resp = client.get("/products", headers=admin_auth_headers)
    products = get_resp.json()
    # Проверяем, что продукта с таким ID нет в списке
    assert not any(p['id'] == product_id for p in products)


# --- Тест 6: Удаление несуществующего продукта ---
def test_delete_product_not_found(client: TestClient, admin_auth_headers: dict):
    """Тест: Попытка удалить продукт с несуществующим id."""
    fake_id = 999999
    delete_resp = client.delete(f"/products/{fake_id}", headers=admin_auth_headers)
    assert delete_resp.status_code == status.HTTP_404_NOT_FOUND


# --- Тест 7: Попытка удалить чужой продукт ---
def test_delete_others_product_forbidden(client: TestClient, seller_auth_headers: dict):
    """
    Тест безопасности:
    1. User1 создает продукт.
    2. User2 (Вор) пытается его удалить.
    3. Сервер должен запретить (403).
    """

    # 1. User1 (auth_headers) создает продукт
    create_resp = client.post('/products', json={"name": "My precious", "price": 100}, headers=seller_auth_headers)
    product_id = create_resp.json()["id"]

    # 2. Регистрируем ВТОРОГО пользователя ('thief')
    thief_data = {"username": "thief", "password": "strongpassword123"}
    client.post('/auth/register', json=thief_data)

    # 3. Логинимся за вора
    login_resp = client.post('/auth/login', data=thief_data)
    thief_token = login_resp.json()['access_token']
    thief_headers = {"Authorization": f"Bearer {thief_token}"}

    # 4. Вор пытается удалить продукт первого пользователя
    delete_resp = client.delete(f"/products/{product_id}", headers=thief_headers)

    # 5. Ожидаем отказ (403 Forbidden)
    assert delete_resp.status_code == status.HTTP_403_FORBIDDEN


# --- Тест 8: Успешное обновление продукта ---
def test_update_product_success(client: TestClient, seller_auth_headers: dict):
    """Тест: Создаем продукт, обновляем его цену, проверяем."""

    # 1. Создаем продукт "Старый телефон" за 100
    create_resp = client.post("/products", json={"name": "Old phone", "price": 100.00}, headers=seller_auth_headers)
    product_id = create_resp.json()['id']

    # 2. Обновляем цену (меняем на 500) и имя
    update_data = {"name": "New Phone", "price": 500.0}
    update_resp = client.put(f"/products/{product_id}", json=update_data, headers=seller_auth_headers)

    assert update_resp.status_code == status.HTTP_200_OK
    assert update_resp.json()["name"] == "New Phone"
    assert update_resp.json()["price"] == 500.00

    # 3. Проверяем через GET, что в базе данные реально изменились
    get_resp = client.get('/products', headers=seller_auth_headers)
    product_in_list = get_resp.json()[0] # Берем первый (и единственный) продукт
    assert product_in_list["name"] == "New Phone"
    assert product_in_list["price"] == 500.00


# --- Тест 9: Попытка обновить чужой продукт ---
def test_update_others_product_forbidden(client: TestClient, seller_auth_headers: dict):
    """Тест: Вор пытается изменить цену нашего продукта."""

    # 1. Честный юзер создает продукт
    create_resp = client.post('/products', json={"name": "Gold Bar", "price": 1000.0}, headers=seller_auth_headers)
    product_id = create_resp.json()["id"]

    # 2. Регистрируем и логиним вора
    thief_data = {"username": "thief_updater", "password": "strongpassword123"} # Пароль правильный для мока
    client.post('/auth/register', json=thief_data)
    login_resp = client.post('/auth/login', data=thief_data)
    thief_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    # 3. Вор пытается изменить цену на 1.0
    update_resp = client.put(f"/products/{product_id}", json={"price": 1.0}, headers=thief_headers)

    assert update_resp.status_code == status.HTTP_403_FORBIDDEN

def test_delete_products_by_regular_user_forbidden(client: TestClient, auth_headers: dict):
    fake_product_id = 999
    delete_resp = client.delete(f'/products/{fake_product_id}', headers=auth_headers)
    
    assert delete_resp.status_code == status.HTTP_403_FORBIDDEN
    
    
def test_update_products_by_regular_user_forbidden(client: TestClient, auth_headers: dict):
    fake_product_id = 999
    update_resp = client.put(f'/products/{fake_product_id}', headers=auth_headers)
    
    assert update_resp.status_code == status.HTTP_403_FORBIDDEN
    
def test_invalid_product_name(client: TestClient, seller_auth_headers):
    create_product = client.post('/products/', json={'name': '123456', 'price': 100}, headers=seller_auth_headers)
    assert create_product.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    
def test_return_all_products_successfully(client: TestClient, auth_headers, seller_auth_headers, admin_auth_headers):
    seller_prod = client.post('/products/', json={'name': 'prod1', 'price': 100}, headers=seller_auth_headers)
    admin_prod = client.post('/products/', json={'name': 'prod2', 'price': 200}, headers=admin_auth_headers)
    get_all_products = client.get('/products/all', headers=auth_headers)
    
    assert seller_prod.status_code == status.HTTP_200_OK
    assert admin_prod.status_code == status.HTTP_200_OK
    assert get_all_products.json()[0]['name'] == 'prod1'
    assert get_all_products.json()[0]['price'] == 100
    assert get_all_products.status_code == status.HTTP_200_OK
    
    
def test_get_product_success(client: TestClient, auth_headers):
    with (
        patch('routers.products.s3_client.get_presigned_url', new_callable=AsyncMock, return_value='http://image.png'),
        patch('routers.products.s3_client.upload_file', new_callable=AsyncMock, return_value='http://image.png'),
    ):
        product = client.post(
            '/products/', 
            json={'name': 'prod_with_image', 'price': 1000, 'full_image_url': 'http://image.png'},
            headers=auth_headers    
        )
        product_id = product.json()['id']
        add_photo = client.post(f'/products/{product_id}/image', headers=auth_headers, files={'image': ( 'image.png', 'image', 'image/png')})
        get_prod_with_img = client.get(f'/products/{product_id}', headers=auth_headers)
        
        assert product.status_code == status.HTTP_200_OK
        assert add_photo.status_code == status.HTTP_200_OK
        assert get_prod_with_img.json()['full_image_url'] == 'http://image.png'
        
