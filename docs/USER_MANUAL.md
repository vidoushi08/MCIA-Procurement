# MCIA Procurement: User Manual

This manual covers the current requisition workflow for staff, department heads and administrators.

## 1. Getting started

1. Start the API and frontend server as described in the [README](../README.md).
2. Open `http://127.0.0.1:5500/` and sign in.
3. Use your assigned role portal: Staff, Department Head or Administrator.

## 2. Staff

### Submit and follow up on a request

1. Open **Create request**, add each item and quantity, and enter the purpose and specifications.
2. Submit the request. It appears in **Request history** as pending Department Head review.
3. After the Head decides, each line shows whether it was accepted or declined. A declined line also shows the Head's reason.
4. Accepted requests proceed to Administrator approval. Items available in inventory are deducted at approval; accepted shortage lines are marked for supplier follow-up.

When a Head accepts items, active suppliers assigned to the staff member's department receive an email. Staff can follow request status and item decisions in **Request history**.

### Remarks

Use **Remarks** to contact administrators about a procurement issue. Attachments are limited to five PDF/JPG/PNG files, up to 10 MB each.

## 3. Department Head

1. The dashboard lists requests submitted by staff in your department.
2. For every requested line, tick **Accept this item** to approve it. Leave it unticked and enter a reason to decline it.
3. Select **Save item decisions**. Every line must have an explicit decision, and declined lines require a reason.
4. Staff receive the outcome of each line. If any items are accepted, the request proceeds to Administrator approval. Matching active suppliers are emailed about the accepted items.

## 4. Administrator

### Requisitions

Review requests after the Department Head decision. Approve or decline the accepted items. Approved lines with sufficient stock are deducted from inventory; shortage lines are marked **Supplier follow-up required**.

### Suppliers

Create, edit and deactivate suppliers. Enter comma-separated department names (for example `IT, Finance`) to assign a supplier to multiple groups. Deactivated supplier records are retained and can be reactivated from the supplier list.

### Inventory and users

Administrators can create and edit stationery items and user accounts, including roles and departments. Use **Deactivate** to remove an item or account from active use; existing request and audit history is retained. The application does not give portal users unrestricted database or schema access.

### Remarks and audit log

Review and respond to staff remarks. The audit log is available from the Admin portal.

## 5. Current workflow boundary

The active workflow ends at request approval and supplier follow-up. Supplier quotations, comparative tables, tenders, payments and finance screens are not currently available.

## 6. Email setup

Configure `SMTP_HOST`, `SMTP_FROM`, and the optional credentials in `config/.env`. Without a working SMTP configuration, emails are not delivered; the Department Head decision response reports supplier delivery failures.
