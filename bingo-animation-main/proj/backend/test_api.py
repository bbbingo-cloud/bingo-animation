from fastapi.testclient import TestClient
from app.main import app, init_db

client = TestClient(app)


def test_full_flow():
    init_db()
    assert client.get('/api/health').status_code == 200
    login = client.post('/api/auth/login', json={'username': 'demo', 'password': '123456'})
    assert login.status_code == 200, login.text
    token = login.json()['token']
    headers = {'Authorization': f'Bearer {token}'}
    animes = client.get('/api/animes').json()
    assert len(animes) > 0
    anime_id = animes[0]['id']
    assert client.get(f'/api/animes/{anime_id}').status_code == 200
    assert client.post(f'/api/animes/{anime_id}/rating', json={'score': 5, 'comment': '测试短评'}, headers=headers).status_code == 200
    assert client.put(f'/api/watchlist/{anime_id}', json={'state': '在看', 'progress': 1}, headers=headers).status_code == 200
    assert client.get('/api/watchlist', headers=headers).status_code == 200
    assert client.get('/api/recommendations', headers=headers).status_code == 200
    assert client.get(f'/api/animes/{anime_id}/similar').status_code == 200
    admin_login = client.post('/api/auth/login', json={'username': 'admin', 'password': '123456'})
    admin_headers = {'Authorization': f"Bearer {admin_login.json()['token']}"}
    assert client.get('/api/admin/dashboard', headers=admin_headers).status_code == 200
    assert client.get('/api/admin/settings', headers=admin_headers).status_code == 200
    assert client.get('/api/admin/audit-logs', headers=admin_headers).status_code == 200
