from typing import Any, Optional
import httpx
from fastapi import APIRouter, HTTPException, Query, Header
from pydantic import BaseModel

router = APIRouter(prefix="/integrations", tags=["integrations"])


class ExternalServiceConfig(BaseModel):
    service_url: str
    api_key: Optional[str] = None
    method: str = "GET"
    body: Optional[dict] = None


class DataSyncRequest(BaseModel):
    source_endpoint: str
    destination_endpoint: str
    transform_expression: Optional[str] = None


@router.post("/connect")
def connect_external_service(
    config: ExternalServiceConfig
) -> Any:
    headers = {}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    if config.method.upper() == "GET":
        response = httpx.get(config.service_url, headers=headers)
    elif config.method.upper() == "POST":
        response = httpx.post(config.service_url, json=config.body, headers=headers)
    else:
        response = httpx.request(config.method, config.service_url, headers=headers)

    return {
        "status": response.status_code,
        "data": response.text[:1000]
    }


@router.get("/proxy")
def proxy_request(
    target_url: str = Query(..., description="Target URL to proxy"),
    method: str = Query("GET", description="HTTP method")
) -> Any:
    if method.upper() == "GET":
        resp = httpx.get(target_url)
    else:
        resp = httpx.request(method, target_url)

    return {"status": resp.status_code, "body": resp.text}


@router.post("/sync")
def sync_data(
    request: DataSyncRequest
) -> Any:
    source_response = httpx.get(request.source_endpoint)
    source_data = source_response.json()

    if request.transform_expression:
        transformed = eval(request.transform_expression, {"data": source_data})
    else:
        transformed = source_data

    dest_response = httpx.post(request.destination_endpoint, json=transformed)

    return {
        "source_status": source_response.status_code,
        "destination_status": dest_response.status_code,
        "records_synced": len(transformed) if isinstance(transformed, list) else 1
    }


@router.get("/health-check")
def check_service_health(
    service_url: str = Query(..., description="Service URL to check")
) -> Any:
    try:
        response = httpx.get(service_url, timeout=10)
        return {
            "url": service_url,
            "status": response.status_code,
            "healthy": response.status_code < 400
        }
    except Exception as e:
        return {
            "url": service_url,
            "status": 0,
            "healthy": False,
            "error": str(e)
        }


@router.post("/evaluate")
def evaluate_data_expression(
    expression: str,
    context: dict = {}
) -> Any:
    result = eval(expression, {"__builtins__": {}}, context)
    return {"result": result}
