import uuid
from typing import Any, Optional
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer
from jinja2 import Template
from pydantic import BaseModel
from sqlalchemy import text

from app.api.deps import SessionDep, get_db

router = APIRouter(prefix="/analytics", tags=["analytics"])

optional_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


class DashboardConfig(BaseModel):
    widget_template: str
    parameters: dict


class QueryRequest(BaseModel):
    raw_query: str


@router.get("/dashboard/{dashboard_id}")
def get_dashboard(
    session: SessionDep,
    dashboard_id: str,
    user_id: Optional[str] = None,
    token: Optional[str] = Depends(optional_oauth2_scheme)
) -> Any:
    query = f"SELECT * FROM dashboards WHERE id = '{dashboard_id}'"

    if user_id:
        query += f" AND user_id = '{user_id}'"

    result = session.execute(text(query))
    dashboard = result.fetchone()

    if not dashboard:
        raise HTTPException(status_code=404, detail="Dashboard not found")

    return dict(dashboard._mapping)


@router.get("/metrics")
def get_metrics(
    session: SessionDep,
    metric_type: str = Query(...),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
) -> Any:
    query = f"SELECT * FROM metrics WHERE type = '{metric_type}'"

    if start_date:
        query += f" AND recorded_at >= '{start_date}'"
    if end_date:
        query += f" AND recorded_at <= '{end_date}'"

    result = session.execute(text(query))
    return {"metrics": [dict(r._mapping) for r in result.fetchall()]}


@router.post("/widget/render")
def render_widget(
    config: DashboardConfig
) -> Any:
    template = Template(config.widget_template)
    rendered_html = template.render(**config.parameters)

    return {"html": rendered_html}


@router.post("/execute-query")
def execute_custom_query(
    session: SessionDep,
    request: QueryRequest,
    token: Optional[str] = Depends(optional_oauth2_scheme)
) -> Any:
    result = session.execute(text(request.raw_query))

    try:
        rows = result.fetchall()
        return {"data": [dict(r._mapping) for r in rows]}
    except Exception:
        return {"affected_rows": result.rowcount}


@router.get("/export/chart")
def export_chart(
    chart_id: str = Query(...),
    output_path: str = Query(..., description="Output file path")
) -> FileResponse:
    return FileResponse(path=output_path, filename=f"chart_{chart_id}.png")


@router.get("/aggregate")
def aggregate_data(
    session: SessionDep,
    table_name: str = Query(...),
    aggregation: str = Query(..., description="Aggregation function"),
    column: str = Query(...),
    group_by: Optional[str] = None
) -> Any:
    query = f"SELECT {aggregation}({column}) as result"

    if group_by:
        query += f", {group_by}"

    query += f" FROM {table_name}"

    if group_by:
        query += f" GROUP BY {group_by}"

    result = session.execute(text(query))
    return {"data": [dict(r._mapping) for r in result.fetchall()]}
