import datetime
import logging
import inspect
import re
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from src.app import notifications
from src.app.database import get_db
from src.app.inventory import models as inventory_models
from src.app.requisitions import models, schemas
from src.app.security import get_current_user, require_roles
from src.app.suppliers import models as supplier_models
from src.app.users import models as user_models
from src.app.quotation_pdf import build_quotation_pdf

router = APIRouter(prefix="/requisitions", tags=["Requisitions & Approvals"])
logger = logging.getLogger("mcia.requisitions")


def log_action(db: Session, req_id: int, action: str, details: str = None):
    db.add(models.RequisitionAuditLog(requisition_id=req_id, action=action, details=details))


def _procurement_ref(req: models.Requisition) -> str:
    return req.procurement_ref or f"MCIA/FSA/LVP(G)/{89 + req.id}/25-26"


def _next_procurement_ref(db: Session) -> str:
    pattern = re.compile(r"^MCIA/FSA/LVP\(G\)/([0-9]+)/25-26$")
    highest = 89
    for row in db.query(models.Requisition).with_for_update().all():
        if row.procurement_ref:
            match = pattern.match(row.procurement_ref.strip())
            if match:
                highest = max(highest, int(match.group(1)))
    return f"MCIA/FSA/LVP(G)/{highest + 1}/25-26"


def _request_items(db: Session, req: models.Requisition, create_legacy: bool = False):
    rows = db.query(models.RequisitionItem).filter(
        models.RequisitionItem.requisition_id == req.id
    ).order_by(models.RequisitionItem.id).all()
    if rows or not create_legacy:
        return rows
    row = models.RequisitionItem(
        requisition_id=req.id,
        item_id=req.item_id,
        quantity_requested=req.quantity_requested,
        status=req.status,
    )
    db.add(row)
    db.flush()
    return [row]


def _line_item_name(db: Session, line: models.RequisitionItem) -> str:
    if line.custom_item_name:
        return line.custom_item_name
    if line.item_id is not None:
        item = db.query(inventory_models.InventoryItem).filter(
            inventory_models.InventoryItem.id == line.item_id
        ).first()
        if item:
            return item.item_name
        return f"Item #{line.item_id}"
    return "Unspecified item"


def _item_summary(db: Session, req: models.Requisition) -> str:
    summary = []
    for line in _request_items(db, req):
        summary.append(f"{_line_item_name(db, line)} × {line.quantity_requested}")
    return "; ".join(summary)


def _send_staff_email(db: Session, req: models.Requisition, subject: str, body: str):
    staff = db.query(user_models.User).filter(user_models.User.id == req.staff_id).first()
    if staff is None:
        logger.error("Cannot notify missing staff user %s for requisition %s", req.staff_id, req.id)
        return
    notifications.send_email(staff.email, subject, body)


def _send_suppliers_for_accepted_lines(
    db: Session,
    req: models.Requisition,
    staff: user_models.User,
    accepted_lines: List[models.RequisitionItem],
) -> str:
    supplier_rows = (
        db.query(supplier_models.Supplier)
        .join(supplier_models.SupplierDepartment)
        .filter(supplier_models.Supplier.active.is_(True))
        .distinct()
        .all()
    )
    department_key = staff.department.strip().casefold()
    suppliers = [
        supplier for supplier in supplier_rows
        if supplier.email
        and any(row.department.strip().casefold() == department_key for row in supplier.departments)
    ]
    if not suppliers:
        logger.error(
            "No active suppliers configured for department %s (requisition %s)",
            staff.department,
            req.id,
        )
        return "No active suppliers are configured for this department."

    accepted_items = []
    pdf_items = []
    for line in accepted_lines:
        item_name = _line_item_name(db, line)
        accepted_items.append(f"{item_name} × {line.quantity_requested}")
        pdf_items.append({
            "description": f"{item_name}\nSpecifications: {req.request_reason or ''}".strip(),
            "quantity": line.quantity_requested,
            "make": "",
            "country": "",
        })
    ref = _procurement_ref(req)
    body = (
        f"Please find attached the Request for Quotation for {ref}.\n\n"
        f"Supplier: {{supplier_name}}\n"
        f"Department: {staff.department}\n"
        f"Requested by: {staff.full_name}\n"
        f"Required for: {req.required_for or 'Not specified'}\n"
        f"Specifications: {req.request_reason or 'Not specified'}\n"
        f"Approved items: {'; '.join(accepted_items)}"
    )
    failed = []
    for supplier in suppliers:
        supplier_body = body.replace("To {supplier_name}", f"To {supplier.name}")
        supplier_body = supplier_body.replace("{supplier_name}", supplier.name)
        pdf = build_quotation_pdf(
            supplier_name=supplier.name,
            procurement_ref=ref,
            issue_date=datetime.datetime.now().strftime("%d %B %Y"),
            closing_date="To be confirmed",
            closing_time="13h30",
            items=pdf_items,
            validity="1 month",
        )
        attachment = {
            "filename": f"Request for Quotation - {ref} - {supplier.name}.pdf",
            "content_type": "application/pdf",
            "data": pdf,
        }
        try:
            signature = inspect.signature(notifications.send_email)
            supports_attachment = "attachment" in signature.parameters
        except (TypeError, ValueError):
            supports_attachment = False
        delivered = (
            notifications.send_email(
                supplier.email,
                f"Request for Quotation - {ref}",
                supplier_body,
                attachment=attachment,
            )
            if supports_attachment
            else notifications.send_email(
                supplier.email,
                f"Request for Quotation - {ref}",
                supplier_body,
            )
        )
        if not delivered:
            failed.append(supplier.email)
    if failed:
        logger.error(
            "Supplier notification failed for requisition %s: %s",
            req.id,
            ", ".join(failed),
        )
        return f"Email delivery failed for {len(failed)} of {len(suppliers)} suppliers."
    return f"Email sent to {len(suppliers)} supplier(s)."


def _head_decision_status(lines: List[models.RequisitionItem]) -> str:
    accepted = sum(
        line.head_accepted is True or (line.head_accepted is None and line.status == "PENDING_ADMIN")
        for line in lines
    )
    declined = sum(
        line.head_accepted is False or (line.head_accepted is None and line.status == "DECLINED")
        for line in lines
    )
    if accepted and declined:
        return "Partially approved"
    if accepted:
        return "Approved"
    if declined:
        return "Declined"
    return "Pending"


def _staff_decision_message(db: Session, lines: List[models.RequisitionItem]) -> str:
    outcomes = []
    for line in lines:
        name = _line_item_name(db, line)
        if line.status == "DECLINED":
            outcomes.append(
                f"Declined: {name} × {line.quantity_requested} "
                f"(Reason: {line.head_decision_reason})"
            )
        else:
            outcomes.append(f"Accepted: {name} × {line.quantity_requested}")
    return "; ".join(outcomes)


@router.post("/", response_model=schemas.RequisitionResponse)
def submit_requisition(
    req: schemas.RequisitionCreate,
    db: Session = Depends(get_db),
    current: user_models.User = Depends(require_roles("STAFF")),
):
    if req.staff_id != current.id:
        raise HTTPException(status_code=403, detail="Staff can only submit requisitions for themselves")

    requested_items = req.items
    if not requested_items and req.item_id is not None and req.quantity_requested is not None:
        requested_items = [
            schemas.RequisitionItemCreate(item_id=req.item_id, quantity_requested=req.quantity_requested)
        ]
    if not requested_items:
        raise HTTPException(status_code=422, detail="At least one requested item is required")
    item_ids = [line.item_id for line in requested_items if line.item_id is not None]
    inventory = (
        db.query(inventory_models.InventoryItem).filter(
            inventory_models.InventoryItem.id.in_(item_ids)
        ).all()
        if item_ids else []
    )
    inventory_by_id = {item.id: item for item in inventory}
    if len(inventory_by_id) != len(item_ids):
        raise HTTPException(status_code=404, detail="One or more stationery items were not found")
    item_names = []
    for line in requested_items:
        if line.item_name:
            item_names.append(line.item_name.casefold())
            continue
        item = inventory_by_id[line.item_id]
        if not item.active:
            raise HTTPException(status_code=404, detail=f"{item.item_name} is no longer available")
        if current.department.strip().lower() != item.department_category.strip().lower():
            raise HTTPException(status_code=400, detail=f"{item.item_name} is not available to your department")
        item_names.append(item.item_name.casefold())
    if len(item_names) != len(set(item_names)):
        raise HTTPException(status_code=400, detail="Each item can appear only once in a request")

    first = requested_items[0]
    procurement_ref = _next_procurement_ref(db)
    new_req = models.Requisition(
        staff_id=current.id,
        item_id=first.item_id,
        quantity_requested=first.quantity_requested,
        required_for=req.required_for.strip() if req.required_for else None,
        request_reason=req.request_reason.strip() if req.request_reason else None,
        procurement_ref=procurement_ref,
        staff_signed=True,
        staff_signed_at=datetime.datetime.utcnow(),
        status="PENDING_HEAD",
    )
    db.add(new_req)
    db.flush()
    for line in requested_items:
        db.add(models.RequisitionItem(
            requisition_id=new_req.id,
            item_id=line.item_id,
            custom_item_name=line.item_name,
            quantity_requested=line.quantity_requested,
            status="PENDING_HEAD",
        ))
    details = "; ".join(
        f"{line.quantity_requested} x "
        f"{line.item_name or inventory_by_id[line.item_id].item_name}"
        for line in requested_items
    )
    log_action(db, new_req.id, "SUBMITTED", f"Staff {current.id} requested {details}"[:255])
    db.commit()
    db.refresh(new_req)
    ref = _procurement_ref(new_req)
    body = (
        f"New requisition {ref} from {current.full_name} ({current.department}): "
        f"{_item_summary(db, new_req)}. "
        f"Required for: {new_req.required_for or 'Not specified'}. "
        f"Specifications: {new_req.request_reason or 'Not specified'}. "
        "Please sign in to review."
    )
    heads = db.query(user_models.User).filter(user_models.User.role == "DEPT_HEAD").all()
    matching_heads = [
        head for head in heads
        if head.department.strip().casefold() == current.department.strip().casefold()
    ]
    if not matching_heads:
        logger.error(
            "No Department Head recipients configured for department %s",
            current.department,
        )
    for department_head in matching_heads:
        notifications.send_email(
            department_head.email,
            f"New requisition {ref} awaiting Head review",
            body,
        )
    return enrich(db, [new_req])[0]


@router.put("/{req_id}/sign-head", response_model=schemas.RequisitionResponse)
def department_head_sign(
    req_id: int,
    decision: schemas.HeadDecisionRequest,
    db: Session = Depends(get_db),
    head: user_models.User = Depends(require_roles("DEPT_HEAD")),
):
    req = db.query(models.Requisition).filter(models.Requisition.id == req_id).with_for_update().first()
    if not req:
        raise HTTPException(status_code=404, detail="Requisition not found")
    staff = db.query(user_models.User).filter(user_models.User.id == req.staff_id).first()
    if staff is None or staff.department.strip().lower() != head.department.strip().lower():
        raise HTTPException(status_code=403, detail="Department Head can only sign requests from their own department")
    if req.status != "PENDING_HEAD":
        raise HTTPException(status_code=400, detail=f"Requisition is {req.status}, not awaiting Department Head approval")

    requested_items = _request_items(db, req, create_legacy=True)
    decisions = {item.requisition_item_id: item for item in decision.items}
    line_ids = {line.id for line in requested_items}
    if len(decisions) != len(decision.items) or set(decisions) != line_ids:
        raise HTTPException(
            status_code=422,
            detail="Provide exactly one decision for every requested item",
        )
    for line in requested_items:
        item_decision = decisions[line.id]
        line.head_accepted = item_decision.accepted
        line.status = "PENDING_ADMIN" if item_decision.accepted else "DECLINED"
        line.head_decision_reason = (
            None if item_decision.accepted else item_decision.reason.strip()
        )

    req.head_signed = True
    req.head_signed_at = datetime.datetime.utcnow()
    accepted_lines = [line for line in requested_items if line.status == "PENDING_ADMIN"]
    rejected_lines = [line for line in requested_items if line.status == "DECLINED"]
    if accepted_lines:
        req.status = "PENDING_ADMIN"
    else:
        req.status = "DECLINED"
        req.declined_at = datetime.datetime.utcnow()
        req.declined_by_role = "DEPT_HEAD"
        req.decline_reason = "All requested items were declined"
    log_action(
        db,
        req.id,
        "HEAD_DECISION",
        f"{len(accepted_lines)} accepted; {len(rejected_lines)} declined",
    )
    db.commit()
    db.refresh(req)
    ref = _procurement_ref(req)
    _send_staff_email(
        db,
        req,
        f"Department Head decision for {ref}",
        f"The Department Head reviewed your request. "
        f"{_staff_decision_message(db, requested_items)}",
    )
    supplier_status = None
    if accepted_lines:
        supplier_status = _send_suppliers_for_accepted_lines(db, req, staff, accepted_lines)
        req.supplier_notification_status = supplier_status
        db.commit()
        db.refresh(req)
    response = enrich(db, [req])[0]
    return response


@router.put("/{req_id}/decline", response_model=schemas.RequisitionResponse)
def decline_requisition(
    req_id: int,
    body: schemas.DeclineRequest,
    db: Session = Depends(get_db),
    current: user_models.User = Depends(require_roles("DEPT_HEAD", "ADMIN")),
):
    req = db.query(models.Requisition).filter(models.Requisition.id == req_id).with_for_update().first()
    if not req:
        raise HTTPException(status_code=404, detail="Requisition not found")

    role = current.role.upper()
    if role == "DEPT_HEAD":
        staff = db.query(user_models.User).filter(user_models.User.id == req.staff_id).first()
        if staff is None or staff.department.strip().lower() != current.department.strip().lower():
            raise HTTPException(status_code=403, detail="Department Head can only decline requests from their own department")
        if req.status != "PENDING_HEAD":
            raise HTTPException(status_code=400, detail=f"Requisition is {req.status}, not awaiting Department Head approval")
    elif req.status != "PENDING_ADMIN":
        raise HTTPException(status_code=400, detail=f"Requisition is {req.status}, not awaiting Administrator approval")

    req.status = "DECLINED"
    req.declined_at = datetime.datetime.utcnow()
    req.declined_by_role = role
    req.decline_reason = body.reason.strip()
    for line in _request_items(db, req, create_legacy=True):
        line.status = "DECLINED"
        if role == "DEPT_HEAD":
            line.head_accepted = False
            line.head_decision_reason = req.decline_reason
    log_action(db, req.id, "DECLINED", f"{role}: {req.decline_reason}")
    db.commit()
    db.refresh(req)
    ref = _procurement_ref(req)
    role_label = "Department Head" if role == "DEPT_HEAD" else "Administrator"
    _send_staff_email(
        db,
        req,
        f"Requisition {ref} declined by {role_label}",
        f"Your requisition {ref} was declined by {role_label}. "
        f"Reason: {req.decline_reason}",
    )
    return enrich(db, [req])[0]


@router.put("/{req_id}/sign-admin", response_model=schemas.RequisitionResponse)
def admin_sign_and_check_stock(
    req_id: int,
    db: Session = Depends(get_db),
    _admin: user_models.User = Depends(require_roles("ADMIN")),
):
    req = db.query(models.Requisition).filter(models.Requisition.id == req_id).with_for_update().first()
    if not req:
        raise HTTPException(status_code=404, detail="Requisition not found")
    if req.status != "PENDING_ADMIN":
        raise HTTPException(status_code=400, detail=f"Requisition is {req.status}, not awaiting Administrator approval")
    if not req.head_signed:
        raise HTTPException(status_code=400, detail="Department Head signature is required before Admin approval")
    if req.admin_signed:
        raise HTTPException(status_code=400, detail="Administrator has already signed this request")

    requested_items = _request_items(db, req, create_legacy=True)
    accepted_lines = [line for line in requested_items if line.status == "PENDING_ADMIN"]
    if not accepted_lines:
        raise HTTPException(status_code=400, detail="No items remain for Administrator approval")

    stock_by_line = {}
    for line in accepted_lines:
        if line.item_id is None:
            stock_by_line[line.id] = None
            continue
        item = db.query(inventory_models.InventoryItem).filter(
            inventory_models.InventoryItem.id == line.item_id
        ).with_for_update().first()
        if not item:
            raise HTTPException(status_code=404, detail=f"Stationery item {line.item_id} not found")
        stock_by_line[line.id] = item

    req.head_signed = True
    req.admin_signed = True
    req.admin_signed_at = datetime.datetime.utcnow()
    needs_followup = False
    for line in accepted_lines:
        item = stock_by_line[line.id]
        if item is not None and item.quantity_in_stock >= line.quantity_requested:
            item.quantity_in_stock -= line.quantity_requested
            line.status = "FULFILLED_FROM_STOCK"
            log_action(db, req.id, "STOCK_DEDUCTED", f"{line.quantity_requested} x {item.item_name}")
        else:
            line.status = "PENDING_FOLLOWUP"
            needs_followup = True
            reason = (
                f"Off-catalog item: {_line_item_name(db, line)}"
                if item is None
                else f"Insufficient stock for {item.item_name}"
            )
            log_action(db, req.id, "FOLLOWUP_REQUIRED", reason)
    req.status = "PENDING_FOLLOWUP" if needs_followup else "APPROVED"
    log_action(db, req.id, "ADMIN_SIGNED")
    db.commit()
    db.refresh(req)
    ref = _procurement_ref(req)
    _send_staff_email(
        db,
        req,
        f"Requisition {ref} approved by Administrator",
        f"Your requisition {ref} was approved by the Administrator. "
        f"Status: {req.status}. Items: {_item_summary(db, req)}.",
    )
    return enrich(db, [req])[0]


@router.get("/staff/{staff_id}/progress", response_model=List[schemas.RequisitionResponse])
def get_live_progress_tracker(
    staff_id: int,
    db: Session = Depends(get_db),
    current: user_models.User = Depends(get_current_user),
):
    if current.role.upper() == "STAFF" and current.id != staff_id:
        raise HTTPException(status_code=403, detail="Staff can only view their own requisitions")
    reqs = db.query(models.Requisition).filter(models.Requisition.staff_id == staff_id).all()
    return enrich(db, reqs)


@router.get("/", response_model=List[schemas.RequisitionResponse])
def get_all_requisitions(
    db: Session = Depends(get_db),
    current: user_models.User = Depends(require_roles("DEPT_HEAD", "ADMIN")),
):
    query = db.query(models.Requisition)
    if current.role.upper() == "DEPT_HEAD":
        staff_ids = [u.id for u in db.query(user_models.User).all()
                     if u.department.strip().lower() == current.department.strip().lower()]
        query = query.filter(models.Requisition.staff_id.in_(staff_ids))
    return enrich(db, query.order_by(models.Requisition.id.desc()).all())


def enrich(db: Session, reqs: List[models.Requisition]) -> List[dict]:
    staff_by_id = {u.id: u for u in db.query(user_models.User).all()}
    item_by_id = {i.id: i for i in db.query(inventory_models.InventoryItem).all()}
    rows = []
    for req in reqs:
        data = schemas.RequisitionResponse.model_validate(req).model_dump()
        staff = staff_by_id.get(req.staff_id)
        request_items = _request_items(db, req)
        if request_items:
            data["items"] = []
            for line in request_items:
                item = item_by_id.get(line.item_id)
                data["items"].append({
                    "id": line.id,
                    "item_id": line.item_id,
                    "quantity_requested": line.quantity_requested,
                    "status": line.status,
                    "head_accepted": line.head_accepted,
                    "item_name": line.custom_item_name or (item.item_name if item else None),
                    "department_category": item.department_category if item else (
                        staff.department if staff and line.custom_item_name else None
                    ),
                    "quotation_count": 0,
                    "head_decision_reason": line.head_decision_reason,
                })
        else:
            item = item_by_id.get(req.item_id)
            data["items"] = [{
                "id": None,
                "item_id": req.item_id,
                "quantity_requested": req.quantity_requested,
                "status": req.status,
                "head_accepted": None,
                "item_name": item.item_name if item else None,
                "department_category": item.department_category if item else None,
                "head_decision_reason": None,
            }]
        first = data["items"][0]
        data["item_name"] = first["item_name"]
        data["staff_name"] = staff.full_name if staff else None
        data["department"] = staff.department if staff else None
        line_head_status = _head_decision_status(request_items) if request_items else "Pending"
        data["head_approval_status"] = (
            "Declined" if req.declined_by_role == "DEPT_HEAD" and req.status == "DECLINED"
            else line_head_status if req.head_signed
            else "Pending"
        )
        data["admin_approval_status"] = (
            "Declined" if req.declined_by_role == "ADMIN"
            else "Approved" if req.admin_signed
            else "Pending"
        )
        rows.append(data)
    return rows
