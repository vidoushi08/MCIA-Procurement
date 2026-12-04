from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.app.database import (
    engine,
    Base,
    add_missing_columns,
    make_requisition_item_ids_nullable,
    backfill_legacy_procurement_lines,
    make_supplier_email_nullable,
    backfill_procurement_refs,
)

from src.app import audit as audit_models
from src.app.auth import router as auth_router
from src.app.users import models as user_models, router as user_router
from src.app.inventory import models as inventory_models, router as inventory_router
from src.app.requisitions import models as req_models, router as req_router
# Keep legacy data tables registered without exposing their workflow routers.
from src.app.tenders import models as tender_models
from src.app.finance import models as finance_models
from src.app.suppliers import models as supplier_models, router as supplier_router
from src.app import audit_router

Base.metadata.create_all(bind=engine)
add_missing_columns()
make_requisition_item_ids_nullable()
make_supplier_email_nullable()
backfill_legacy_procurement_lines()
backfill_procurement_refs()


app = FastAPI(
    title="MCIA Stationery Procurement & Inventory System",
    description="Departmental requisitions, item-level approvals, and supplier follow-up.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(user_router.router)
app.include_router(inventory_router.router)
app.include_router(req_router.router)
app.include_router(supplier_router.router)
app.include_router(audit_router.router)

@app.get("/")
def read_root():
    return {"status": "MCIA Procurement Engine Online"}

