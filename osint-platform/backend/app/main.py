from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
import redis.asyncio as redis
import json
import os

app = FastAPI(title="OSINT Platform API")

# Подключение к Redis для очереди задач
redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"), decode_responses=True)

class TargetRequest(BaseModel):
    target: str  # IP, домен или URL
    target_type: str  # ip, domain, url

@app.post("/api/v1/analyze")
async def start_analysis(request: TargetRequest, background_tasks: BackgroundTasks):
    """
    Отправляет задачу в очередь. В будущем здесь будет роутинг 
    по разным микросервисам в зависимости от target_type.
    """
    task = {
        "target": request.target,
        "type": request.target_type,
        "status": "pending"
    }
    
    # В реальном проекте здесь отправка в RabbitMQ/Redis Queue
    await redis_client.lpush("osint_tasks_queue", json.dumps(task))
    
    return {"message": "Task added to queue", "target": request.target}

@app.get("/api/v1/graph/{target}")
async def get_graph_data(target: str):
    """
    Заглушка для получения данных графа из Neo4j.
    """
    # Здесь будет запрос к Neo4j: MATCH (n)-[r]->(m) WHERE n.name = $target RETURN n, r, m
    mock_graph_data = {
        "nodes": [
            {"id": "1", "label": "example.com", "type": "domain", "country": "US"},
            {"id": "2", "label": "192.168.1.1", "type": "ip", "country": "DE"},
            {"id": "3", "label": "CVE-2024-1234", "type": "cve", "severity": "High"}
        ],
        "edges": [
            {"source": "1", "target": "2", "label": "resolves_to"},
            {"source": "2", "target": "3", "label": "vulnerable_to"}
        ]
    }
    return mock_graph_data
