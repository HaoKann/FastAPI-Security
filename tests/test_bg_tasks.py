from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from models import User
from bg_tasks import compute_factorial_task, compute_sum_range_task, send_email_to_user_task
import pytest


def test_compute_factorial_success():
    mock_conn = AsyncMock()
    mock_redis = AsyncMock()
    with (
        patch('bg_tasks.asyncio.sleep', new_callable=AsyncMock),
        patch('bg_tasks.asyncpg.connect', new_callable=AsyncMock, return_value=mock_conn),
        patch('bg_tasks.aioredis.from_url', new_callable=AsyncMock, return_value=mock_redis),
    ):
        result = compute_factorial_task('test_user', 5)
        
        assert result == 120
        mock_conn.execute.assert_awaited_once()
        mock_redis.publish.assert_awaited_once()
        
        
def test_compute_factorial_redis_error():
    mock_conn = AsyncMock()
    with(
        patch('bg_tasks.asyncio.sleep', new_callable=AsyncMock),
        patch('bg_tasks.asyncpg.connect', new_callable=AsyncMock, return_value=mock_conn),
        patch('bg_tasks.aioredis.from_url', new_callable=AsyncMock, side_effect=Exception('Redis down')),
        patch('bg_tasks.logger.error') as mock_log_error,
    ):
        result = compute_factorial_task('test_user', 5)
        
        assert result == 120
        mock_conn.execute.assert_awaited_once()
        mock_log_error.assert_called_once()
        
        
def test_compute_factorial_db_error_retry():
    with(
        patch('bg_tasks.asyncio.sleep', new_callable=AsyncMock),
        patch('bg_tasks.asyncpg.connect', new_callable=AsyncMock, side_effect=Exception('DB down')),
        patch.object(compute_factorial_task, 'retry', side_effect=RuntimeError('Retry triggered')) as mock_retry,
    ):
        with pytest.raises(RuntimeError):
            compute_factorial_task('test_user', 5)
            
            mock_retry.assert_called_once()
            
            
def test_compute_sum_range_task_success():
    mock_conn = AsyncMock()
    with(
        patch('bg_tasks.asyncio.sleep', new_callable=AsyncMock),
        patch('bg_tasks.asyncpg.connect', new_callable=AsyncMock, return_value=mock_conn),
    ):
        result = compute_sum_range_task(1, 10, 'test_user')
            
        assert result == 55
        mock_conn.execute.assert_awaited_once()


def test_compute_sum_range_db_error_retry():
    with(
        patch('bg_tasks.asyncio.sleep', new_callable=AsyncMock),
        patch('bg_tasks.asyncpg.connect', new_callable=AsyncMock, side_effect=Exception('DB down')),
        patch.object(compute_sum_range_task, 'retry', side_effect=RuntimeError('Retry triggered')) as mock_retry,
    ):
        with pytest.raises(RuntimeError):
            compute_sum_range_task(1, 10, 'test_user')
            
            mock_retry.assert_called_once()
            

def test_send_email_to_user_task_success():
    mock_pdf = MagicMock()
    mock_pdf.getvalue.return_value = b'%PDF-fake'
    with(
        patch('bg_tasks.generate_receipt_pdf', new_callable=MagicMock, return_value=mock_pdf),
        patch('bg_tasks.smtplib.SMTP_SSL', new_callable=MagicMock) as mock_smtp,
    ):
        result = send_email_to_user_task('test@mail.com', 1, 99, 'usd')
                
        mock_server = mock_smtp.return_value.__enter__.return_value
        mock_server.login.assert_called_once()
        mock_server.send_message.assert_called_once()
        assert result == True


def test_send_email_to_user_fail():
    with(
        patch('bg_tasks.smtplib.SMTP_SSL', new_callable=MagicMock, side_effect=Exception('Connection failed...'))
    ):
        result = send_email_to_user_task('test@mail.com', 1, 99, 'usd') 
        assert result == False
        
        
def test_start_factorial_computation_success(client, auth_headers):
    with patch('bg_tasks.compute_factorial_task.delay') as mock_delay:
        response = client.post('/compute/factorial', headers=auth_headers, json={'n': 5})
        
        assert response.status_code == 202
        mock_delay.assert_called_once()
        
        
def test_start_factorial_computation_error(client, auth_headers):
    response = client.post('/compute/factorial', headers=auth_headers, json={'n': -5})
        
    assert response.status_code == 400
        
        
def test_start_sum_computation_success(client, auth_headers):
    with patch('bg_tasks.compute_sum_range_task.delay') as mock_delay:
        response = client.post('/compute/sum', headers=auth_headers, json={'start': 1, 'end': 5})
        
        assert response.status_code == 202
        mock_delay.assert_called_once()
        
        
def test_start_sum_computation_error(client, auth_headers):
        response = client.post('/compute/sum', headers=auth_headers, json={'start': 5, 'end': 1})
        
        assert response.status_code == 400
        
