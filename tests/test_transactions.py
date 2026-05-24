# tests/test_transactions.py
import io
import pytest


@pytest.mark.asyncio
async def test_list_transactions_empty(client):
    response = await client.get("/transactions/")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_create_transaction(client):
    payload = {"date": "2024-03-15T10:30:00", "amount": 49.99, "name": "Tesco"}
    response = await client.post("/transactions/", json=payload)
    assert response.status_code == 201
    body = response.json()
    assert body["amount"] == 49.99
    assert body["name"] == "Tesco"
    assert "id" in body


@pytest.mark.asyncio
async def test_create_transaction_negative_amount(client):
    payload = {"date": "2024-03-15T10:30:00", "amount": -10.00}
    response = await client.post("/transactions/", json=payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_list_transactions_after_insert(client):
    payload = {"date": "2024-04-01T09:00:00", "amount": 120.00, "name": "Amazon"}
    await client.post("/transactions/", json=payload)
    response = await client.get("/transactions/")
    assert response.status_code == 200
    assert len(response.json()) >= 1


@pytest.mark.asyncio
async def test_upload_csv_valid(client):
    csv_content = "date,amount,name\n2024-03-01,25.50,Costa\n2024-03-02,1200.00,Unknown Merchant\n"
    files = {"file": ("transactions.csv", io.BytesIO(csv_content.encode()), "text/csv")}
    response = await client.post("/transactions/upload", files=files)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert "flagged" in body
    assert "results" in body
    for row in body["results"]:
        assert "fraud_score" in row
        assert "is_high_risk" in row


@pytest.mark.asyncio
async def test_upload_csv_missing_amount(client):
    csv_content = "date,name\n2024-03-01,Costa\n"
    files = {"file": ("transactions.csv", io.BytesIO(csv_content.encode()), "text/csv")}
    response = await client.post("/transactions/upload", files=files)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_upload_non_csv(client):
    files = {"file": ("data.json", io.BytesIO(b'{"key": "value"}'), "application/json")}
    response = await client.post("/transactions/upload", files=files)
    assert response.status_code == 400
