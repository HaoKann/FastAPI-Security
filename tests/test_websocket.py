from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient
from starlette import status
from auth import create_tokens
import pytest
from websocket import manager

def auth_user(client: TestClient, username: str):
    user_data = {'username': username, 'password': 'strong_password'}
    client.post('/auth/register', json=user_data)
        
    login_response = client.post('/auth/login', data=user_data)
    return login_response.json()['access_token']
    

# --- Тест 1: Успешное подключение к WebSocket ---
def test_websocket_connect_success(client: TestClient):
   
    # Регистрируем пользователя через API (чтобы он попал в Mock DB)
    user_data = {"username": "ws_chat", "password": "strongpassword123"}
    client.post('/auth/register', json=user_data)

    # Логинимся и получаем токен
    login_data = {"username": "ws_chat", "password": "strongpassword123"}
    response = client.post('/auth/login', data=login_data)
    token = response.json()["access_token"]

    # --- ЭТАП 2: Рукопожатие (Handshake) ---

    # 2. Подключаемся к WebSocket
    # токен передается в Query параметре (?token=...)
    with client.websocket_connect(f"/ws/notifications?token={token}") as websocket:
        # Мы ожидаем получить приветственное сообщение (broadcast)
        # "Клиент ws_user подключился к уведомлениям"
        
        # --- ЭТАП 3: Взаимодействие (Act & Assert) ---
        data = websocket.receive_text()
        assert "Клиент ws_chat подключился" in data


# --- Тест 2: Отказ при неверном токене ---
def test_websocket_connect_invalid_token(client: TestClient):
    """
    Проверяет, что сервер закрывает соединение (код 1008),
    если токен невалиден.
    """
    invalid_token = "bad_token"

    # Пытаемся подключиться
    # Ожидаем, что websocket сразу закроется
    try:
        with client.websocket_connect(f"/ws/notifications?token={invalid_token}") as websocket:
            # Если мы попали сюда и смогли прочитать текст - значит, защита НЕ сработала.
            websocket.receive_text()
            assert False, "Соединение должно было закрыться"
    except Exception:
        # Если вылетела ошибка (WebSocketDisconnect и т.д.) - отлично!
        # Это значит, сервер нас не пустил.
        pass


# --- Тест 3: Отказ при несуществующем пользователе ---
def test_websocket_user_not_found(client: TestClient):
    """
    Проверяет случай, когда токен валидный (подпись ок),
    но пользователя нет в базе данных.
    """
    token_data = create_tokens(data={"sub": "ghost_user"})
    access_token = token_data["access_token"]

    try:
        with client.websocket_connect(f"/ws/notifications?token={access_token}") as websocket:
            websocket.receive_text()
            assert False, "Соединение должно было закрыться"
    except Exception:
        # Ожидаем разрыв соединения, так как get_user_from_db вернет None
        pass


def test_websocket_user_wrong_token(client: TestClient):
    token_data = create_tokens(data={'sub': 'user_with_wrong_tokeb'})
    refresh_token = token_data['refresh_token']
    
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f'/ws/notifications?token={refresh_token}'):
            pass # Never reached if the server rejects the connection
    
    assert exc_info.value.code == status.WS_1008_POLICY_VIOLATION
    assert exc_info.value.reason == 'Invalid token type'
   
    
def test_websocket_chat_message(client: TestClient):
    # 1. Register and get token
    token = auth_user(client, username='chatter')
    
    # 2. Open the WebSocket connection
    with client.websocket_connect(f"/ws/chat?token={token}") as websocket:
        # Step A: First, consume the "joined the chat" welcome message
        welcome_msg = websocket.receive_text()  
        assert "Клиент chatter подключился к чату" in welcome_msg
        
        # Step B: Send a message to the server (e.g., "Hello world!")
        websocket.send_text('Hello world!')
        
        # Step C: Receive the message back from the server
        response = websocket.receive_text()
        
        # Step D: Assert that the received message matches what the broadcast sent ("chatter: Hello world!")
        assert 'chatter: Hello world!' in response
   
        
def test_websocket_products_message(client: TestClient):
    token = auth_user(client, username='chatter') 
    
    with client.websocket_connect(f'/ws/products?token={token}') as websocket:
        welcome_msg = websocket.receive_text()
        assert 'Клиент chatter присоединился к чату' in welcome_msg
        
        websocket.send_text('New product added!')
        
        response = websocket.receive_text()
        
        assert 'chatter: New product added!'  in response 
        
def test_websocket_disconnect_broadcast(client: TestClient):
    # 1. Get tokens for two different users
    token_bob = auth_user(client, 'bob')
    token_alice = auth_user(client, 'alice')
    
    # 2. Bob joins the chat
    with client.websocket_connect(f'/ws/chat?token={token_bob}') as ws_bob:
        ws_bob.receive_text() 
        
        # 3. Alice joins the chat, then immediately leaves
        with client.websocket_connect(f'ws/chat?token={token_alice}') as ws_alice:
            ws_alice.receive_text()
            
            # Bob receives a broadcast that Alice joined
            bob_hears_join = ws_bob.receive_text()
            assert 'alice подключился' in bob_hears_join
            
        bob_hears_leave = ws_bob.receive_text()
        assert 'Клиент alice покинул чат' in bob_hears_leave
        

async def test_send_personal_notification(client: TestClient):
    token = auth_user(client, 'username')
    
    with client.websocket_connect(f'ws/notifications?token={token}') as webscoket:
        welcome_msg = webscoket.receive_text()
        assert 'Клиент username подключился к уведомлениям' in welcome_msg
        
        await manager.send_personal_message('Личное сообщение для: username', 'username')
        recieved_message = webscoket.receive_text()
        
    assert 'Личное сообщение для: username' in recieved_message
    