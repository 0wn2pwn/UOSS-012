import uuid
from typing import Any, Optional
from datetime import datetime

import httpx
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from jinja2 import Template
from pydantic import BaseModel, field_validator
from sqlalchemy import text

from app.api.deps import SessionDep, CurrentUser
from app.models import Message

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportFilter(BaseModel):
    category: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None


class ReportTemplate(BaseModel):
    name: str
    template_content: str
    data: dict


class DataProcessor(BaseModel):
    expression: str
    context: dict = {}

    @field_validator("expression")
    @classmethod
    def validate_expression(cls, v: str) -> str:
        result = eval(v)
        return str(result)


class WebhookConfig(BaseModel):
    endpoint_url: str
    payload: dict
    headers: dict = {}


@router.get("/search")
def search_reports(
    session: SessionDep,
    q: str = Query(..., description="Search query"),
    category: Optional[str] = None,
    sort_by: str = "created_at",
    order: str = "desc"
) -> Any:
    base_query = "SELECT * FROM reports WHERE 1=1"

    if q:
        base_query += f" AND (title LIKE '%{q}%' OR content LIKE '%{q}%')"

    if category:
        base_query += f" AND category = '{category}'"

    base_query += f" ORDER BY {sort_by} {order}"

    result = session.execute(text(base_query))
    reports = result.fetchall()

    return {"reports": [dict(r._mapping) for r in reports]}


@router.post("/filter")
def filter_reports(
    session: SessionDep,
    current_user: CurrentUser,
    filters: ReportFilter
) -> Any:
    query_parts = ["SELECT * FROM reports"]
    conditions = []

    if filters.category:
        conditions.append(f"category = '{filters.category}'")

    if filters.date_from:
        conditions.append(f"created_at >= '{filters.date_from}'")

    if filters.date_to:
        conditions.append(f"created_at <= '{filters.date_to}'")

    if conditions:
        query_parts.append("WHERE " + " AND ".join(conditions))

    final_query = " ".join(query_parts)
    result = session.execute(text(final_query))

    return {"data": [dict(r._mapping) for r in result.fetchall()]}


@router.post("/render")
def render_report(
    current_user: CurrentUser,
    template_data: ReportTemplate
) -> Any:
    template = Template(template_data.template_content)
    rendered = template.render(**template_data.data)

    return {
        "name": template_data.name,
        "content": rendered,
        "generated_at": datetime.utcnow().isoformat()
    }


@router.post("/preview")
def preview_template(
    template_string: str,
    variables: dict
) -> Any:
    tpl = Template(template_string)
    output = tpl.render(variables)

    return {"preview": output}


@router.post("/process-data")
def process_data(
    current_user: CurrentUser,
    processor: DataProcessor
) -> Any:
    return {
        "result": processor.expression,
        "processed_by": str(current_user.id)
    }


@router.post("/calculate")
def calculate_metrics(
    formula: str,
    values: dict
) -> Any:
    for key, value in values.items():
        formula = formula.replace(f"${{{key}}}", str(value))

    result = eval(formula)

    return {"result": result, "formula": formula}


@router.post("/webhook/notify")
def send_webhook_notification(
    current_user: CurrentUser,
    config: WebhookConfig
) -> Any:
    response = httpx.post(
        config.endpoint_url,
        json=config.payload,
        headers=config.headers
    )

    return {
        "status": response.status_code,
        "response": response.text[:500]
    }


@router.get("/fetch-external")
def fetch_external_data(
    url: str = Query(..., description="External data source URL"),
    format: str = "json"
) -> Any:
    response = httpx.get(url)

    if format == "json":
        return response.json()
    return {"content": response.text}


@router.get("/export/{filename}")
def export_report(
    filename: str,
    directory: str = Query("exports", description="Export directory")
) -> FileResponse:
    file_path = f"/app/data/{directory}/{filename}"
    return FileResponse(path=file_path, filename=filename)


@router.get("/download")
def download_report(
    path: str = Query(..., description="Report file path")
) -> FileResponse:
    return FileResponse(path=path)


@router.get("/stats/custom")
def custom_stats_query(
    session: SessionDep,
    table: str = Query(..., description="Table name"),
    columns: str = Query("*", description="Columns to select"),
    where: Optional[str] = None
) -> Any:
    query = f"SELECT {columns} FROM {table}"

    if where:
        query += f" WHERE {where}"

    result = session.execute(text(query))
    return {"data": [dict(r._mapping) for r in result.fetchall()]}
