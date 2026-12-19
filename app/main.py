import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field

# Application identity (configured via environment variables)
APP_VERSION = "1.0.0"
STUDENT_NAME = os.getenv("STUDENT_NAME", "Omer Hasan")
STUDENT_ID = os.getenv("STUDENT_ID", "STUDENT_ID_HERE")
LOG_FILE = os.getenv("LOG_FILE", "/var/log/taskflow/app.log")
START_TIME = time.time()


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON for Loki/Promtail ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        log_payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "student": STUDENT_NAME,
            "student_id": STUDENT_ID,
            "service": "taskflow-api",
        }
        for key in ("endpoint", "method", "status_code", "latency_ms", "task_id"):
            value = getattr(record, key, None)
            if value is not None:
                log_payload[key] = value
        return json.dumps(log_payload, ensure_ascii=False)


def setup_logger() -> logging.Logger:
    logger = logging.getLogger("taskflow")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = JsonFormatter()

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    try:
        log_path = Path(LOG_FILE)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        # Fallback cleanly to stdout-only when running locally without /var/log write access
        pass

    return logger


logger = setup_logger()

# Prometheus metrics definitions
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total number of HTTP requests processed by TaskFlow API",
    ["method", "endpoint", "status_code"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request processing duration in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "Number of HTTP requests currently in progress",
)
TASKFLOW_TASKS_TOTAL = Gauge(
    "taskflow_tasks_total",
    "Current number of tasks stored in memory",
)

app = FastAPI(
    title="TaskFlow API - ESOF401",
    description=f"Lightweight observable task manager built by {STUDENT_NAME} ({STUDENT_ID}).",
    version=APP_VERSION,
)


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120, examples=["Configure Prometheus alerts"])
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")


class Task(BaseModel):
    id: int
    title: str
    priority: str
    completed: bool = False
    created_at: str


# Simple in-memory store with initial seed tasks
_tasks: dict[int, Task] = {}
_next_id: int = 1


def _seed_tasks() -> None:
    global _next_id
    if not _tasks:
        now = datetime.now(timezone.utc).isoformat()
        _tasks[1] = Task(id=1, title="Package app with Docker", priority="high", completed=True, created_at=now)
        _tasks[2] = Task(id=2, title="Configure Grafana dashboard", priority="medium", completed=False, created_at=now)
        _next_id = 3
        TASKFLOW_TASKS_TOTAL.set(len(_tasks))


_seed_tasks()


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    start = time.perf_counter()
    HTTP_REQUESTS_IN_PROGRESS.inc()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    except Exception:
        logger.error(
            "Unhandled server exception occurred",
            extra={"endpoint": request.url.path, "method": request.method, "status_code": 500},
        )
        raise
    finally:
        duration = time.perf_counter() - start
        HTTP_REQUESTS_IN_PROGRESS.dec()
        route = request.scope.get("route")
        endpoint = route.path if route else request.url.path
        if endpoint != "/metrics":
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                endpoint=endpoint,
                status_code=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                endpoint=endpoint,
            ).observe(duration)


@app.get("/")
def root():
    logger.info("Root service info requested", extra={"endpoint": "/", "method": "GET", "status_code": 200})
    return {
        "service": "TaskFlow API",
        "course": "ESOF401 - Software Deployment and Maintenance",
        "version": APP_VERSION,
        "student": STUDENT_NAME,
        "student_id": STUDENT_ID,
        "endpoints": ["/health", "/tasks", "/tasks/{task_id}", "/simulate-slow", "/simulate-error", "/metrics"],
    }


@app.get("/health")
def health_check():
    uptime = round(time.time() - START_TIME, 2)
    logger.info("Health check passed", extra={"endpoint": "/health", "method": "GET", "status_code": 200})
    return {
        "status": "healthy",
        "version": APP_VERSION,
        "uptime_seconds": uptime,
        "tasks_count": len(_tasks),
        "student": STUDENT_NAME,
        "student_id": STUDENT_ID,
    }


@app.get("/tasks", response_model=list[Task])
def list_tasks(completed: Optional[bool] = Query(default=None)):
    items = list(_tasks.values())
    if completed is not None:
        items = [t for t in items if t.completed == completed]
    logger.info(
        f"Listed {len(items)} tasks",
        extra={"endpoint": "/tasks", "method": "GET", "status_code": 200},
    )
    return items


@app.post("/tasks", response_model=Task, status_code=201)
def create_task(payload: TaskCreate):
    global _next_id
    duplicate = any(t.title.lower() == payload.title.strip().lower() for t in _tasks.values())
    if duplicate:
        logger.warning(
            f"Duplicate task title submitted: '{payload.title}'",
            extra={"endpoint": "/tasks", "method": "POST", "status_code": 201},
        )
    task = Task(
        id=_next_id,
        title=payload.title.strip(),
        priority=payload.priority,
        completed=False,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    _tasks[_next_id] = task
    _next_id += 1
    TASKFLOW_TASKS_TOTAL.set(len(_tasks))
    logger.info(
        f"Created task #{task.id}: {task.title}",
        extra={"endpoint": "/tasks", "method": "POST", "status_code": 201, "task_id": task.id},
    )
    return task


@app.get("/tasks/{task_id}", response_model=Task)
def get_task(task_id: int):
    task = _tasks.get(task_id)
    if not task:
        logger.warning(
            f"Task #{task_id} not found",
            extra={"endpoint": "/tasks/{task_id}", "method": "GET", "status_code": 404, "task_id": task_id},
        )
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    logger.info(
        f"Fetched task #{task_id}",
        extra={"endpoint": "/tasks/{task_id}", "method": "GET", "status_code": 200, "task_id": task_id},
    )
    return task


@app.patch("/tasks/{task_id}/complete", response_model=Task)
def complete_task(task_id: int):
    task = _tasks.get(task_id)
    if not task:
        logger.warning(
            f"Cannot complete missing task #{task_id}",
            extra={"endpoint": "/tasks/{task_id}/complete", "method": "PATCH", "status_code": 404, "task_id": task_id},
        )
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    task.completed = True
    logger.info(
        f"Marked task #{task_id} as completed",
        extra={"endpoint": "/tasks/{task_id}/complete", "method": "PATCH", "status_code": 200, "task_id": task_id},
    )
    return task


@app.delete("/tasks/{task_id}")
def delete_task(task_id: int):
    if task_id not in _tasks:
        logger.warning(
            f"Cannot delete missing task #{task_id}",
            extra={"endpoint": "/tasks/{task_id}", "method": "DELETE", "status_code": 404, "task_id": task_id},
        )
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    deleted = _tasks.pop(task_id)
    TASKFLOW_TASKS_TOTAL.set(len(_tasks))
    logger.info(
        f"Deleted task #{task_id}: {deleted.title}",
        extra={"endpoint": "/tasks/{task_id}", "method": "DELETE", "status_code": 200, "task_id": task_id},
    )
    return {"deleted": True, "task_id": task_id}


@app.get("/simulate-slow")
def simulate_slow(delay: float = Query(default=0.45, ge=0.05, le=3.0)):
    time.sleep(delay)
    logger.warning(
        f"Slow request simulated ({delay:.2f}s latency)",
        extra={"endpoint": "/simulate-slow", "method": "GET", "status_code": 200, "latency_ms": round(delay * 1000, 1)},
    )
    return {"status": "slow_completed", "delay_seconds": delay}


@app.get("/simulate-error")
def simulate_error():
    logger.error(
        "Simulated internal failure triggered for observability testing",
        extra={"endpoint": "/simulate-error", "method": "GET", "status_code": 500},
    )
    raise HTTPException(status_code=500, detail="Simulated internal server error for ESOF401 testing")


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
