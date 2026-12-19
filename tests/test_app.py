from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "TaskFlow API"
    assert "student" in data


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "uptime_seconds" in data


def test_create_list_complete_and_delete_task():
    create_resp = client.post("/tasks", json={"title": "Verify CI pipeline", "priority": "high"})
    assert create_resp.status_code == 201
    created = create_resp.json()
    task_id = created["id"]
    assert created["title"] == "Verify CI pipeline"
    assert created["completed"] is False

    list_resp = client.get("/tasks")
    assert list_resp.status_code == 200
    assert any(item["id"] == task_id for item in list_resp.json())

    complete_resp = client.patch(f"/tasks/{task_id}/complete")
    assert complete_resp.status_code == 200
    assert complete_resp.json()["completed"] is True

    delete_resp = client.delete(f"/tasks/{task_id}")
    assert delete_resp.status_code == 200
    assert delete_resp.json()["deleted"] is True


def test_missing_task_returns_404():
    response = client.get("/tasks/99999")
    assert response.status_code == 404


def test_simulate_error_returns_500():
    response = client.get("/simulate-error")
    assert response.status_code == 500


def test_metrics_endpoint_exposes_prometheus_metrics():
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "http_requests_total" in response.text
    assert "http_request_duration_seconds" in response.text
