from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from models import User
from bg_tasks import compute_factorial_task, compute_sum_range_task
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