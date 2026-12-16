from unittest.mock import AsyncMock, patch

def test_upload_file_error(client):
    with patch('routers.media.s3_client.upload_file', new_callable=AsyncMock) as mock_upload:
        response = client.post('/media/upload', files={'file': ('notes.txt', b'hello', 'text/plain')})
        
        assert response.status_code == 400 
        mock_upload.assert_not_awaited()
        
def test_upload_file_success(client):
    with patch('routers.media.s3_client.upload_file', new_callable=AsyncMock, return_value='https://avatar.png') as mock_upload:
        response = client.post('/media/upload', files={'file': ( 'image.png', 'image', 'image/png')})
        
        assert response.status_code == 200
        assert response.json()['filename'] == 'image.png'
        assert response.json()['url'] == 'https://avatar.png'