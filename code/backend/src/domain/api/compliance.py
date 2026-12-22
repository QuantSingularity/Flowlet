"""Compliance routes: screening and case management."""

from flask import request

from ...models.database import db
from ..compliance import cases
from . import api_v2
from .context import require
from .util import body, paging


@api_v2.post("/compliance/screen")
@require("compliance:manage")
def screen_subject(ctx):
    data = body()
    rec, case = cases.screen(
        db.session,
        ctx,
        data.get("subject", ""),
        data.get("subject_type", "person"),
        data.get("subject_ref"),
    )
    return {"screening": rec.to_dict(), "case": case.to_dict() if case else None}, 201


@api_v2.get("/compliance/screenings")
@require("compliance:read")
def list_screenings(ctx):
    limit, offset = paging()
    return {
        "data": [
            r.to_dict() for r in cases.list_screenings(db.session, ctx, limit, offset)
        ]
    }


@api_v2.get("/compliance/cases")
@require("compliance:read")
def list_cases(ctx):
    limit, offset = paging()
    rows = cases.list_cases(db.session, ctx, request.args.get("status"), limit, offset)
    return {"data": [c.to_dict() for c in rows], "limit": limit, "offset": offset}


@api_v2.get("/compliance/cases/<case_id>")
@require("compliance:read")
def get_case(ctx, case_id):
    return cases.get_case(db.session, ctx, case_id).to_dict()


@api_v2.patch("/compliance/cases/<case_id>")
@require("compliance:manage")
def update_case(ctx, case_id):
    data = body()
    return cases.update_case(
        db.session,
        ctx,
        case_id,
        status=data.get("status"),
        assignee=data.get("assignee"),
        note=data.get("note"),
    ).to_dict()
