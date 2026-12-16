from unittest.mock import AsyncMock, patch


def test_upload_avatar_no_image(auth_headers, client):
    with patch('routers.users.s3_client.upload_file', new_callable=AsyncMock) as mock_upload:
        response = client.post('/users/me/avatar', headers=auth_headers, files={'file': ('notes.txt', b'hello', 'text/plain')})
        
        assert response.status_code == 400
        mock_upload.assert_not_awaited()


def test_upload_avatar_s3_failure(auth_headers, client):
    with patch('routers.users.s3_client.upload_file', new_callable=AsyncMock, return_value=None) as mock_upload:
        response = client.post('/users/me/avatar', headers=auth_headers, files={'file': ( 'image.png', 'image', 'image/png')})
        
        assert response.status_code == 503
        mock_upload.assert_awaited_once()
        
        
def test_upload_avatar_success(auth_headers, client):
    with patch('routers.users.s3_client.upload_file', new_callable=AsyncMock, return_value='htpps://avatar.png' ) as mock_upload:
        response = client.post('/users/me/avatar', headers=auth_headers, files={'file': ('avatar.png', 'avatar', 'image/png')})
        
        assert response.status_code == 200
        assert response.json()['message'] == 'Avatar updated successfully'
        assert response.json()['avatar_url'] == 'htpps://avatar.png'
        assert response.json()['user']['username'] == 'test_user'
        mock_upload.assert_awaited_once()