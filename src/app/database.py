import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import MetaData, create_engine, inspect, text
from sqlalchemy.schema import CreateIndex, CreateTable
from sqlalchemy.orm import declarative_base, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / "config" / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# create_all does not add columns to existing tables, so add newer columns here.
MISSING_COLUMNS = {
    "users": {
        "password_hash": "VARCHAR(255) NULL",
        "active": "BOOLEAN NOT NULL DEFAULT TRUE",
        "phone_number": "VARCHAR(50) NULL",
        "extension": "VARCHAR(20) NULL",
        "job_title": "VARCHAR(100) NULL",
        "office": "VARCHAR(100) NULL",
    },
    "inventory_items": {"active": "BOOLEAN NOT NULL DEFAULT TRUE"},
    "requisitions": {
        "staff_signed_at": "DATETIME NULL",
        "declined_at": "DATETIME NULL",
        "decline_reason": "VARCHAR(255) NULL",
        "declined_by_role": "VARCHAR(20) NULL",
        "comparison_generated_at": "DATETIME NULL",
        "required_for": "VARCHAR(255) NULL",
        "request_reason": "VARCHAR(1000) NULL",
        "procurement_ref": "VARCHAR(100) NULL",
        "supplier_notification_status": "VARCHAR(255) NULL",
    },
    "requisition_items": {
        "custom_item_name": "VARCHAR(255) NULL",
        "head_accepted": "BOOLEAN NULL",
        "head_decision_reason": "VARCHAR(255) NULL",
    },
    "supplier_quotations": {"is_compliant": "BOOLEAN NULL"},
    "payment_and_delivery": {
        "phone_followup_required": "BOOLEAN NULL",
        "quotation_line_id": "INTEGER NULL",
    },
}


def add_missing_columns():
    inspector = inspect(engine)
    for table, columns in MISSING_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {col["name"] for col in inspector.get_columns(table)}
        for name, ddl in columns.items():
            if name not in existing:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def _make_sqlite_item_ids_nullable(tables):
    with engine.connect() as conn:
        foreign_keys_enabled = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.commit()
        try:
            with conn.begin():
                for table_name in tables:
                    inspector = inspect(conn)
                    item_id = next(
                        column for column in inspector.get_columns(table_name)
                        if column["name"] == "item_id"
                    )
                    if item_id["nullable"]:
                        continue

                    metadata = MetaData()
                    metadata.reflect(bind=conn)
                    source = metadata.tables[table_name]
                    temporary_name = f"{table_name}_nullable_migration"
                    clone_metadata = MetaData()
                    for reflected_table in metadata.tables.values():
                        reflected_table.to_metadata(
                            clone_metadata,
                            name=temporary_name if reflected_table.name == table_name else None,
                        )
                    clone = clone_metadata.tables[temporary_name]
                    clone.c.item_id.nullable = True
                    conn.execute(CreateTable(clone))

                    preparer = conn.dialect.identifier_preparer
                    quoted_table = preparer.quote(table_name)
                    quoted_temporary = preparer.quote(temporary_name)
                    columns = ", ".join(
                        preparer.quote(column["name"])
                        for column in inspector.get_columns(table_name)
                    )
                    conn.exec_driver_sql(
                        f"INSERT INTO {quoted_temporary} ({columns}) "
                        f"SELECT {columns} FROM {quoted_table}"
                    )
                    conn.exec_driver_sql(f"DROP TABLE {quoted_table}")
                    conn.exec_driver_sql(
                        f"ALTER TABLE {quoted_temporary} RENAME TO {quoted_table}"
                    )
                    for index in source.indexes:
                        conn.execute(CreateIndex(index))
        finally:
            setting = "ON" if foreign_keys_enabled else "OFF"
            conn.exec_driver_sql(f"PRAGMA foreign_keys={setting}")
            conn.commit()


def make_requisition_item_ids_nullable():
    tables = ("requisitions", "requisition_items")
    inspector = inspect(engine)
    existing = [
        table for table in tables
        if inspector.has_table(table)
        and not next(
            column for column in inspector.get_columns(table)
            if column["name"] == "item_id"
        )["nullable"]
    ]
    if not existing:
        return
    if engine.dialect.name == "sqlite":
        _make_sqlite_item_ids_nullable(existing)
    elif engine.dialect.name == "mysql":
        with engine.begin() as conn:
            for table in existing:
                conn.execute(text(f"ALTER TABLE {table} MODIFY item_id INTEGER NULL"))


def make_supplier_email_nullable():
    inspector = inspect(engine)
    if not inspector.has_table("suppliers"):
        return
    email_column = next(
        (column for column in inspector.get_columns("suppliers") if column["name"] == "email"),
        None,
    )
    if email_column and not email_column["nullable"]:
        with engine.begin() as conn:
            conn.execute(text(
                "ALTER TABLE suppliers MODIFY COLUMN email VARCHAR(254) NULL"
            ))


def backfill_procurement_refs():
    from src.app.requisitions.models import Requisition
    import re

    db = SessionLocal()
    try:
        pattern = re.compile(r"^MCIA/FSA/LVP\(G\)/([0-9]+)/25-26$")
        rows = db.query(Requisition).order_by(Requisition.id).all()
        highest = 89
        for req in rows:
            if req.procurement_ref:
                match = pattern.match(req.procurement_ref.strip())
                if match:
                    highest = max(highest, int(match.group(1)))

        for req in rows:
            if req.procurement_ref:
                continue
            highest += 1
            req.procurement_ref = f"MCIA/FSA/LVP(G)/{highest}/25-26"
        db.commit()
    finally:
        db.close()


def backfill_legacy_procurement_lines():
    from src.app.requisitions.models import Requisition, RequisitionAuditLog, RequisitionItem
    from src.app.tenders.models import SupplierQuotation, SupplierQuotationLine

    db = SessionLocal()
    try:
        for req in db.query(Requisition).all():
            if req.status == "DECLINED" and not req.declined_by_role:
                decline_log = db.query(RequisitionAuditLog).filter(
                    RequisitionAuditLog.requisition_id == req.id,
                    RequisitionAuditLog.action == "DECLINED",
                ).order_by(RequisitionAuditLog.id.desc()).first()
                if decline_log and decline_log.details:
                    role = decline_log.details.split(":", 1)[0].strip().upper()
                    if role in {"DEPT_HEAD", "ADMIN"}:
                        req.declined_by_role = role
            has_lines = db.query(RequisitionItem.id).filter(
                RequisitionItem.requisition_id == req.id
            ).first()
            if has_lines:
                continue
            db.add(RequisitionItem(
                requisition_id=req.id,
                item_id=req.item_id,
                quantity_requested=req.quantity_requested,
                status=req.status,
            ))
        db.flush()

        for quote in db.query(SupplierQuotation).all():
            has_lines = db.query(SupplierQuotationLine.id).filter(
                SupplierQuotationLine.quotation_id == quote.id
            ).first()
            if has_lines:
                continue
            req_item = db.query(RequisitionItem).filter(
                RequisitionItem.requisition_id == quote.requisition_id
            ).order_by(RequisitionItem.id).first()
            if req_item:
                db.add(SupplierQuotationLine(
                    quotation_id=quote.id,
                    requisition_item_id=req_item.id,
                    quoted_item_description=quote.quoted_item_description,
                    total_price=quote.total_price,
                    ai_flag_notes=quote.ai_flag_notes,
                    is_compliant=quote.is_compliant,
                    is_approved_lowest=quote.is_approved_lowest,
                ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
