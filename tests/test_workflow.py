from src.app import notifications
from src.app.database import SessionLocal
from src.app.inventory.models import InventoryItem
from src.app.security import hash_password
from src.app.suppliers.models import Supplier
from src.app.users.models import User

PASSWORD = "password123"
real_send_email = notifications.send_email


def login(client, email):
    response = client.post(
        "/auth/login",
        json={"email": email, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def user_id(email):
    db = SessionLocal()
    try:
        return db.query(User).filter(User.email == email).first().id
    finally:
        db.close()


def item_id(name):
    db = SessionLocal()
    try:
        return db.query(InventoryItem).filter(InventoryItem.item_name == name).first().id
    finally:
        db.close()


def submit(client, email="staff@test.com", items=None):
    requested_items = items or [{"item_id": item_id("A4 Paper"), "quantity_requested": 5}]
    response = client.post(
        "/requisitions/",
        json={
            "staff_id": user_id(email),
            "items": requested_items,
            "required_for": "Field inspection",
            "request_reason": "Materials required for scheduled work",
        },
        headers=login(client, email),
    )
    assert response.status_code == 200, response.text
    return response.json()


def head_decisions(req, accepted_ids, reasons=None):
    reasons = reasons or {}
    return {
        "items": [
            {
                "requisition_item_id": item["id"],
                "accepted": item["id"] in accepted_ids,
                "reason": reasons.get(item["id"]),
            }
            for item in req["items"]
        ]
    }


def test_login_protected_routes_and_role_checks(seeded):
    correct = seeded.post(
        "/auth/login",
        json={"email": "staff@test.com", "password": PASSWORD},
    )
    wrong = seeded.post(
        "/auth/login",
        json={"email": "staff@test.com", "password": "not-the-password"},
    )
    assert correct.status_code == 200
    assert "password_hash" not in correct.json()["user"]
    assert wrong.status_code == 401
    assert seeded.get("/requisitions/").status_code == 401

    req = submit(seeded)
    forbidden = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "staff@test.com"),
    )
    assert forbidden.status_code == 403


def test_staff_submission_persists_request_details_and_notifies_department_head(seeded, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "src.app.notifications.send_email",
        lambda to, subject, body: sent.append((to, subject, body)) or True,
    )

    req = submit(seeded)

    assert req["required_for"] == "Field inspection"
    assert req["request_reason"] == "Materials required for scheduled work"
    assert [message[0] for message in sent] == ["head@test.com"]
    assert "A4 Paper × 5" in sent[0][2]


def test_staff_profile_updates_are_used_across_requests_and_notifications(seeded, monkeypatch):
    req = submit(seeded)
    staff_id = user_id("staff@test.com")
    staff_headers = login(seeded, "staff@test.com")

    forbidden_email = seeded.put(
        "/users/me",
        json={"email": "self-selected@test.com"},
        headers=staff_headers,
    )
    forbidden_role = seeded.put(
        "/users/me",
        json={"role": "ADMIN"},
        headers=staff_headers,
    )
    assert forbidden_email.status_code == 403
    assert forbidden_role.status_code == 422

    updated = seeded.put(
        "/users/me",
        json={
            "full_name": "Updated Staff",
            "department": "Finance",
            "phone_number": "555-0123",
            "extension": "123",
            "job_title": "Field Officer",
            "office": "Reduit",
            "current_password": PASSWORD,
        },
        headers=staff_headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["full_name"] == "Updated Staff"
    assert updated.json()["email"] == "staff@test.com"
    assert updated.json()["phone_number"] == "555-0123"
    assert updated.json()["extension"] == "123"
    assert updated.json()["department"] == "Finance"
    assert updated.json()["job_title"] == "Field Officer"
    assert updated.json()["office"] == "Reduit"
    assert updated.json()["role"] == "STAFF"

    progress = seeded.get(
        f"/requisitions/staff/{staff_id}/progress",
        headers=staff_headers,
    )
    assert progress.status_code == 200
    assert progress.json()[0]["staff_name"] == "Updated Staff"

    sent = []
    monkeypatch.setattr(
        "src.app.notifications.send_email",
        lambda to, subject, body: sent.append((to, subject, body)) or True,
    )
    decision = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "head@test.com"),
    )
    assert decision.status_code == 200
    assert any(message[0] == "staff@test.com" for message in sent)
    assert seeded.post(
        "/auth/login",
        json={"email": "staff@test.com", "password": PASSWORD},
    ).status_code == 200


def test_staff_password_change_requires_and_checks_current_password(seeded):
    headers = login(seeded, "staff@test.com")
    wrong = seeded.put(
        "/users/me",
        json={"current_password": "wrong-password", "new_password": "new-password123"},
        headers=headers,
    )
    assert wrong.status_code == 400
    changed = seeded.put(
        "/users/me",
        json={"current_password": PASSWORD, "new_password": "new-password123"},
        headers=headers,
    )
    assert changed.status_code == 200, changed.text
    assert seeded.post(
        "/auth/login",
        json={"email": "staff@test.com", "password": "new-password123"},
    ).status_code == 200


def test_department_head_can_update_own_profile_but_not_email(seeded):
    headers = login(seeded, "head@test.com")
    response = seeded.put(
        "/users/me",
        json={
            "full_name": "Updated Department Head",
            "department": "Operations",
            "phone_number": "555-0101",
            "job_title": "Operations Head",
            "office": "North Station",
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["full_name"] == "Updated Department Head"
    assert response.json()["department"] == "Operations"
    assert response.json()["phone_number"] == "555-0101"
    assert response.json()["job_title"] == "Operations Head"
    assert response.json()["office"] == "North Station"
    assert response.json()["email"] == "head@test.com"

    email_change = seeded.put(
        "/users/me",
        json={"email": "new-head@test.com"},
        headers=headers,
    )
    assert email_change.status_code == 403


def test_staff_department_change_updates_requisition_routing(seeded):
    req = submit(seeded)
    staff_headers = login(seeded, "staff@test.com")
    updated = seeded.put(
        "/users/me",
        json={
            "department": "Operations",
            "job_title": "Field Officer",
            "office": "North Station",
        },
        headers=staff_headers,
    )
    assert updated.status_code == 200, updated.text

    finance_requests = seeded.get(
        "/requisitions/",
        headers=login(seeded, "head@test.com"),
    )
    assert all(request["id"] != req["id"] for request in finance_requests.json())

    operations_head = seeded.post(
        "/users/",
        json={
            "full_name": "Operations Head",
            "email": "operations-head@test.com",
            "department": "Operations",
            "role": "DEPT_HEAD",
            "password": PASSWORD,
        },
        headers=login(seeded, "admin@test.com"),
    )
    assert operations_head.status_code == 200, operations_head.text
    operations_requests = seeded.get(
        "/requisitions/",
        headers=login(seeded, "operations-head@test.com"),
    )
    assert [request["id"] for request in operations_requests.json()] == [req["id"]]
    assert operations_requests.json()[0]["department"] == "Operations"


def test_only_admin_can_create_users(seeded):
    body = {
        "full_name": "New Staff",
        "email": "new-staff@test.com",
        "department": "Finance",
        "role": "STAFF",
        "password": PASSWORD,
    }
    forbidden = seeded.post(
        "/users/",
        json=body,
        headers=login(seeded, "staff@test.com"),
    )
    created = seeded.post(
        "/users/",
        json=body,
        headers=login(seeded, "admin@test.com"),
    )

    assert forbidden.status_code == 403
    assert created.status_code == 200, created.text


def test_admin_can_change_own_email_but_not_another_admins(seeded):
    db = SessionLocal()
    try:
        db.add(User(
            full_name="Second Admin",
            email="second-admin@test.com",
            role="ADMIN",
            department="Administration",
            password_hash=hash_password(PASSWORD),
        ))
        db.commit()
        other_admin_id = db.query(User).filter(
            User.email == "second-admin@test.com"
        ).first().id
    finally:
        db.close()

    headers = login(seeded, "admin@test.com")
    own_email = seeded.put(
        "/users/me",
        json={"email": "admin-updated@test.com"},
        headers=headers,
    )
    assert own_email.status_code == 200, own_email.text
    assert own_email.json()["email"] == "admin-updated@test.com"
    assert seeded.post(
        "/auth/login",
        json={"email": "admin-updated@test.com", "password": PASSWORD},
    ).status_code == 200

    other_email = seeded.put(
        f"/users/{other_admin_id}",
        json={
            "full_name": "Second Admin",
            "email": "second-admin-updated@test.com",
            "department": "Administration",
            "role": "ADMIN",
            "active": True,
        },
        headers=headers,
    )
    assert other_email.status_code == 403


def test_staff_can_request_custom_item_without_adding_it_to_inventory(seeded, monkeypatch):
    req = submit(
        seeded,
        items=[{"item_name": "USB-C Ethernet adapter", "quantity_requested": 2}],
    )

    assert req["items"][0]["item_id"] is None
    assert req["items"][0]["item_name"] == "USB-C Ethernet adapter"
    db = SessionLocal()
    try:
        assert db.query(InventoryItem).filter(
            InventoryItem.item_name == "USB-C Ethernet adapter"
        ).first() is None
    finally:
        db.close()

    supplier = seeded.post(
        "/suppliers/",
        json={
            "name": "IT Supplier",
            "email": "it@example.com",
            "departments": ["Finance"],
        },
        headers=login(seeded, "admin@test.com"),
    )
    assert supplier.status_code == 200, supplier.text
    sent = []
    monkeypatch.setattr(
        "src.app.notifications.send_email",
        lambda to, subject, body: sent.append((to, subject, body)) or True,
    )
    head = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "head@test.com"),
    )
    assert head.status_code == 200, head.text
    assert any(
        to == "it@example.com" and "USB-C Ethernet adapter × 2" in body
        for to, _, body in sent
    )
    approved = seeded.put(
        f"/requisitions/{req['id']}/sign-admin",
        headers=login(seeded, "admin@test.com"),
    )

    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "PENDING_FOLLOWUP"
    assert approved.json()["items"][0]["status"] == "PENDING_FOLLOWUP"
    assert approved.json()["items"][0]["item_name"] == "USB-C Ethernet adapter"


def test_requisition_rejects_empty_custom_item_name(seeded):
    response = seeded.post(
        "/requisitions/",
        json={
            "staff_id": user_id("staff@test.com"),
            "items": [{"item_name": "   ", "quantity_requested": 1}],
        },
        headers=login(seeded, "staff@test.com"),
    )

    assert response.status_code == 422


def test_department_head_makes_item_by_item_decisions_with_required_reason(seeded, monkeypatch):
    req = submit(seeded, items=[
        {"item_id": item_id("A4 Paper"), "quantity_requested": 5},
        {"item_id": item_id("Stapler"), "quantity_requested": 2},
    ])
    headers = login(seeded, "head@test.com")
    sent = []
    monkeypatch.setattr(
        "src.app.notifications.send_email",
        lambda to, subject, body: sent.append((to, subject, body)) or True,
    )
    decision = head_decisions(
        req,
        {req["items"][0]["id"]},
        {req["items"][1]["id"]: "Not required for this work"},
    )

    response = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=decision,
        headers=headers,
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "PENDING_ADMIN"
    assert result["head_approval_status"] == "Partially approved"
    lines = {line["item_name"]: line for line in result["items"]}
    assert lines["A4 Paper"]["head_accepted"] is True
    assert lines["Stapler"]["head_accepted"] is False
    assert lines["Stapler"]["head_decision_reason"] == "Not required for this work"
    assert [message[0] for message in sent] == ["staff@test.com"]
    assert "Not required for this work" in sent[0][2]


def test_department_head_cannot_submit_missing_lines_or_reason(seeded):
    req = submit(seeded, items=[
        {"item_id": item_id("A4 Paper"), "quantity_requested": 5},
        {"item_id": item_id("Stapler"), "quantity_requested": 2},
    ])
    headers = login(seeded, "head@test.com")
    first_line = req["items"][0]["id"]

    no_reason = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json={"items": [{"requisition_item_id": first_line, "accepted": False}]},
        headers=headers,
    )
    missing_line = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json={"items": [{"requisition_item_id": first_line, "accepted": True}]},
        headers=headers,
    )

    assert no_reason.status_code == 422
    assert missing_line.status_code == 422


def test_supplier_emails_only_go_to_active_suppliers_in_matching_departments(seeded, monkeypatch):
    db = SessionLocal()
    try:
        db.add_all([
            User(
                full_name="IT Staff",
                email="it@test.com",
                role="STAFF",
                department="IT",
                password_hash=hash_password(PASSWORD),
            ),
            User(
                full_name="IT Head",
                email="it-head@test.com",
                role="DEPT_HEAD",
                department="IT",
                password_hash=hash_password(PASSWORD),
            ),
            InventoryItem(
                item_name="IT Adapter",
                department_category="IT",
                quantity_in_stock=0,
            ),
        ])
        db.commit()
    finally:
        db.close()
    headers = login(seeded, "admin@test.com")
    suppliers = [
        {"name": "Shared Supplier", "email": "shared@example.com", "departments": ["Finance", "IT"]},
        {"name": "Finance Supplier", "email": "finance@example.com", "departments": ["Finance"]},
        {"name": "IT Supplier", "email": "it@example.com", "departments": ["IT"]},
        {"name": "Other Department", "email": "ops@example.com", "departments": ["Operations"]},
    ]
    for supplier in suppliers:
        response = seeded.post("/suppliers/", json=supplier, headers=headers)
        assert response.status_code == 200, response.text

    disabled = seeded.post(
        "/suppliers/",
        json={"name": "Inactive", "email": "inactive@example.com", "departments": ["IT"]},
        headers=headers,
    ).json()
    seeded.delete(f"/suppliers/{disabled['id']}", headers=headers)
    req = submit(
        seeded,
        "it@test.com",
        [{"item_id": item_id("IT Adapter"), "quantity_requested": 1}],
    )
    sent = []
    monkeypatch.setattr(
        "src.app.notifications.send_email",
        lambda to, subject, body: sent.append((to, subject, body)) or True,
    )

    response = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "it-head@test.com"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["supplier_notification_status"] == "Email sent to 2 supplier(s)."
    assert len(sent) == 3
    supplier_messages = [message for message in sent if message[0] != "it@test.com"]
    assert {message[0] for message in supplier_messages} == {
        "shared@example.com",
        "it@example.com",
    }
    assert all("IT Adapter × 1" in message[2] for message in supplier_messages)


def test_supplier_email_failure_is_visible_to_head(seeded):
    seeded.post(
        "/suppliers/",
        json={"name": "Finance Supplier", "email": "finance@example.com", "departments": ["Finance"]},
        headers=login(seeded, "admin@test.com"),
    )
    req = submit(seeded)

    response = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "head@test.com"),
    )

    assert response.status_code == 200
    assert response.json()["supplier_notification_status"] == (
        "Email delivery failed for 1 of 1 suppliers."
    )


def test_admin_approval_handles_stock_and_supplier_followup_without_tender(seeded):
    req = submit(seeded, items=[
        {"item_id": item_id("A4 Paper"), "quantity_requested": 10},
        {"item_id": item_id("Stapler"), "quantity_requested": 2},
    ])
    head = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {line["id"] for line in req["items"]}),
        headers=login(seeded, "head@test.com"),
    )
    assert head.status_code == 200

    response = seeded.put(
        f"/requisitions/{req['id']}/sign-admin",
        headers=login(seeded, "admin@test.com"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "PENDING_FOLLOWUP"
    lines = {line["item_name"]: line for line in response.json()["items"]}
    assert lines["A4 Paper"]["status"] == "FULFILLED_FROM_STOCK"
    assert lines["Stapler"]["status"] == "PENDING_FOLLOWUP"
    db = SessionLocal()
    try:
        assert db.query(InventoryItem).filter(
            InventoryItem.item_name == "A4 Paper"
        ).first().quantity_in_stock == 40
    finally:
        db.close()
    assert seeded.get("/tenders/open", headers=login(seeded, "admin@test.com")).status_code == 404
    assert seeded.get("/finance/", headers=login(seeded, "admin@test.com")).status_code == 404


def test_admin_approval_finishes_in_scope_when_stock_is_available(seeded):
    req = submit(seeded)
    head = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "head@test.com"),
    )
    assert head.status_code == 200

    approved = seeded.put(
        f"/requisitions/{req['id']}/sign-admin",
        headers=login(seeded, "admin@test.com"),
    )

    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["items"][0]["status"] == "FULFILLED_FROM_STOCK"


def test_admin_can_manage_suppliers_but_other_roles_cannot(seeded):
    forbidden = seeded.get("/suppliers/", headers=login(seeded, "staff@test.com"))
    assert forbidden.status_code == 403
    headers = login(seeded, "admin@test.com")
    created = seeded.post(
        "/suppliers/",
        json={
            "name": "IT Supplier",
            "email": "it@example.com",
            "departments": ["IT", "Finance"],
        },
        headers=headers,
    )
    assert created.status_code == 200, created.text
    supplier_id = created.json()["id"]

    updated = seeded.put(
        f"/suppliers/{supplier_id}",
        json={
            "name": "Updated Supplier",
            "email": "updated@example.com",
            "departments": ["IT"],
            "active": True,
        },
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["departments"] == ["IT"]
    removed = seeded.delete(f"/suppliers/{supplier_id}", headers=headers)
    assert removed.status_code == 200
    assert removed.json()["active"] is False
    logs = seeded.get("/audit-logs", headers=headers)
    assert logs.status_code == 200
    assert {"SUPPLIER_CREATED", "SUPPLIER_UPDATED", "SUPPLIER_DEACTIVATED"} <= {
        entry["action"] for entry in logs.json()
    }


def test_admin_can_edit_and_deactivate_inventory_and_users(seeded):
    headers = login(seeded, "admin@test.com")
    inventory_id = item_id("A4 Paper")
    item = seeded.put(
        f"/inventory/{inventory_id}",
        json={
            "item_name": "A4 Paper",
            "department_category": "Finance",
            "sub_category": "Paper",
            "quantity_in_stock": 24,
            "active": False,
        },
        headers=headers,
    )
    assert item.status_code == 200
    staff_inventory = seeded.get("/inventory/", headers=login(seeded, "staff@test.com"))
    assert all(row["id"] != inventory_id for row in staff_inventory.json())

    account_id = user_id("other@test.com")
    updated_user = seeded.put(
        f"/users/{account_id}",
        json={
            "full_name": "Updated Staff",
            "email": "updated-other@test.com",
            "department": "Operations",
            "role": "STAFF",
            "active": False,
            "phone_number": "555-2222",
            "extension": "222",
            "job_title": "Field Officer",
            "office": "Reduit",
        },
        headers=headers,
    )
    assert updated_user.status_code == 200
    assert updated_user.json()["email"] == "updated-other@test.com"
    assert updated_user.json()["active"] is False
    assert updated_user.json()["phone_number"] == "555-2222"
    assert updated_user.json()["extension"] == "222"
    assert updated_user.json()["job_title"] == "Field Officer"
    assert updated_user.json()["office"] == "Reduit"
    assert seeded.post(
        "/auth/login",
        json={"email": "other@test.com", "password": PASSWORD},
    ).status_code == 401

    self_deactivate = seeded.delete(
        f"/users/{user_id('admin@test.com')}",
        headers=headers,
    )
    assert self_deactivate.status_code == 400


def test_department_head_cannot_approve_another_department_request(seeded):
    req = submit(seeded)
    db = SessionLocal()
    try:
        db.add(User(
            full_name="Operations Head",
            email="operations-head@test.com",
            role="DEPT_HEAD",
            department="Operations",
            password_hash=hash_password(PASSWORD),
        ))
        db.commit()
    finally:
        db.close()
    response = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "operations-head@test.com"),
    )
    assert response.status_code == 403


def test_legacy_requisition_and_quote_backfill_remains_idempotent(seeded):
    import datetime

    from src.app.database import backfill_legacy_procurement_lines
    from src.app.requisitions.models import Requisition, RequisitionItem
    from src.app.tenders.models import SupplierQuotation, SupplierQuotationLine

    db = SessionLocal()
    try:
        legacy = Requisition(
            staff_id=user_id("staff@test.com"),
            item_id=item_id("Stapler"),
            quantity_requested=3,
            status="TENDER_OPEN",
            head_signed=True,
            admin_signed=True,
        )
        db.add(legacy)
        db.flush()
        quote = SupplierQuotation(
            requisition_id=legacy.id,
            supplier_name="Legacy Supplier",
            supplier_email="legacy@example.com",
            supplier_phone="5551111",
            quoted_item_description="Stapler, 3 units",
            total_price=90,
            expected_delivery_date=datetime.datetime(2030, 1, 10),
        )
        db.add(quote)
        db.commit()
        req_id, quote_id = legacy.id, quote.id
    finally:
        db.close()

    backfill_legacy_procurement_lines()
    backfill_legacy_procurement_lines()

    db = SessionLocal()
    try:
        request_lines = db.query(RequisitionItem).filter(
            RequisitionItem.requisition_id == req_id
        ).all()
        quote_lines = db.query(SupplierQuotationLine).filter(
            SupplierQuotationLine.quotation_id == quote_id
        ).all()
        assert len(request_lines) == 1
        assert request_lines[0].status == "TENDER_OPEN"
        assert len(quote_lines) == 1
        assert quote_lines[0].requisition_item_id == request_lines[0].id
    finally:
        db.close()


def test_admin_cannot_sign_before_head(seeded):
    req = submit(seeded)
    response = seeded.put(
        f"/requisitions/{req['id']}/sign-admin",
        headers=login(seeded, "admin@test.com"),
    )
    assert response.status_code == 400


def test_staff_cannot_view_another_users_requests(seeded):
    response = seeded.get(
        f"/requisitions/staff/{user_id('other@test.com')}/progress",
        headers=login(seeded, "staff@test.com"),
    )
    assert response.status_code == 403


def test_head_cannot_decide_the_same_request_twice(seeded):
    req = submit(seeded)
    headers = login(seeded, "head@test.com")
    first = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=headers,
    )
    second = seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=headers,
    )
    assert first.status_code == 200
    assert second.status_code == 400


def test_head_can_decline_a_request_and_notify_staff(seeded, monkeypatch):
    req = submit(seeded)
    sent = []
    monkeypatch.setattr(
        "src.app.notifications.send_email",
        lambda to, subject, body: sent.append((to, subject, body)) or True,
    )
    response = seeded.put(
        f"/requisitions/{req['id']}/decline",
        json={"reason": "Not needed this quarter"},
        headers=login(seeded, "head@test.com"),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "DECLINED"
    assert response.json()["items"][0]["head_decision_reason"] == "Not needed this quarter"
    assert sent[0][0] == "staff@test.com"


def test_admin_can_decline_only_after_head_approval(seeded, monkeypatch):
    req = submit(seeded)
    admin = login(seeded, "admin@test.com")
    early = seeded.put(
        f"/requisitions/{req['id']}/decline",
        json={"reason": "Not ready"},
        headers=admin,
    )
    assert early.status_code == 400
    seeded.put(
        f"/requisitions/{req['id']}/sign-head",
        json=head_decisions(req, {req["items"][0]["id"]}),
        headers=login(seeded, "head@test.com"),
    )
    sent = []
    monkeypatch.setattr(
        "src.app.notifications.send_email",
        lambda to, subject, body: sent.append((to, subject, body)) or True,
    )
    declined = seeded.put(
        f"/requisitions/{req['id']}/decline",
        json={"reason": "Not approved"},
        headers=admin,
    )
    assert declined.status_code == 200
    assert declined.json()["status"] == "DECLINED"
    assert sent[0][0] == "staff@test.com"


def test_department_heads_only_see_their_department(seeded):
    submit(seeded)
    created = seeded.post(
        "/users/",
        json={
            "full_name": "Other Department Head",
            "email": "other-head@test.com",
            "department": "Estates",
            "role": "DEPT_HEAD",
            "password": PASSWORD,
        },
        headers=login(seeded, "admin@test.com"),
    )
    assert created.status_code == 200
    other = seeded.get("/requisitions/", headers=login(seeded, "other-head@test.com"))
    finance = seeded.get("/requisitions/", headers=login(seeded, "head@test.com"))
    assert other.json() == []
    assert finance.json()[0]["staff_name"] == "staff"




def test_smtp_failures_are_logged(monkeypatch, caplog):
    import smtplib

    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_FROM", "procurement@example.com")
    monkeypatch.setenv("SMTP_PORT", "587")

    class FailedSMTP:
        def __init__(self, host, port, timeout):
            raise smtplib.SMTPConnectError(421, "Connection refused")

    monkeypatch.setattr(notifications.smtplib, "SMTP", FailedSMTP)
    assert real_send_email("staff@example.com", "Test notification", "Test body") is False
    assert "SMTP delivery failed" in caplog.text
