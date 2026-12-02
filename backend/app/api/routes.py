from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from ..agent.report import to_markdown
from ..demo_endpoints import demo_response
from ..schemas import InvestigationRequest
from ..services.investigation_service import ScenarioNotFound, list_scenarios
from ..tools.registry import build_registry

router = APIRouter()


def svc(request: Request):
    return request.app.state.service


@router.get("/api/health")
def health():
    return {"status": "ok"}


@router.get("/api/tools")
def tools(request: Request):
    return build_registry(svc(request).settings).specs()


@router.get("/api/scenarios")
def scenarios(request: Request):
    return list_scenarios(svc(request).settings)


@router.post("/api/investigations", status_code=202)
def create(req: InvestigationRequest, request: Request):
    s = svc(request)
    try:
        s.validate(req)
    except ScenarioNotFound:
        raise HTTPException(404, f"unknown scenario '{req.scenario}'")
    except ValueError as e:
        raise HTTPException(400, str(e))
    inv_id = s.create(req)
    s.start_background(inv_id)
    return {"id": inv_id, "status": "queued"}


def _row(request, inv_id):
    r = svc(request).db.get(inv_id)
    if not r:
        raise HTTPException(404, "investigation not found")
    return r


@router.get("/api/investigations")
def list_inv(request: Request):
    rows = svc(request).db.list()
    for r in rows:
        r["stats"] = json.loads(r["stats"]) if r["stats"] else None
        r["root_cause"] = json.loads(r["root_cause"]) if r["root_cause"] else None
    return rows


@router.get("/api/investigations/{inv_id}")
def get_inv(inv_id: str, request: Request):
    r = _row(request, inv_id)
    for k in ("request", "report", "stats", "root_cause"):
        r[k] = json.loads(r[k]) if r[k] else None
    return r


@router.get("/api/investigations/{inv_id}/events")
def events(inv_id: str, request: Request, after: int = 0):
    r = _row(request, inv_id)
    return {"status": r["status"], "events": svc(request).db.events(inv_id, after)}


@router.get("/api/investigations/{inv_id}/report")
def report(inv_id: str, request: Request, format: str = "json"):
    r = _row(request, inv_id)
    if not r["report"]:
        raise HTTPException(409, f"no report available (status: {r['status']})")
    data = json.loads(r["report"])
    if format == "md":
        return PlainTextResponse(to_markdown(data), media_type="text/markdown",
                                 headers={"Content-Disposition": f'attachment; filename="{inv_id}.md"'})
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="{inv_id}.json"'})


@router.get("/api/stats")
def stats(request: Request):
    rows = svc(request).db.list(500)
    done = [r for r in rows if r["stats"]]
    st = [json.loads(r["stats"]) for r in done]
    return {"total": len(rows), "completed": sum(r["status"] == "completed" for r in rows),
            "running": sum(r["status"] in ("running", "queued") for r in rows),
            "failed": sum(r["status"] == "failed" for r in rows), "needs_input": sum(r["status"] == "needs_input" for r in rows),
            "tool_calls": sum(s["tool_calls"] for s in st), "recoveries": sum(s["recoveries_attempted"] for s in st),
            "avg_tool_calls": round(sum(s["tool_calls"] for s in st) / len(st), 1) if st else 0,
            "verified_root_causes": sum(1 for r in done if r["root_cause"] and json.loads(r["root_cause"])["status"] == "verified")}


@router.get("/demo/{scenario}/health", include_in_schema=False)
async def demo_health(scenario: str):
    import asyncio
    r = demo_response(scenario)
    if r is None:
        raise HTTPException(404)
    await asyncio.sleep(r[2])
    return JSONResponse(r[1], status_code=r[0])
