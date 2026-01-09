from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class HeaderModel(BaseModel):
    parent_firestore_id: Optional[str] = Field(default=None)
    child_firestore_id: str = Field(...)
    customer_notes: Optional[bool] = Field(default=None)
    po_status: Optional[str] = Field(default=None)
    po_received_date: Optional[float] = Field(default=None)
    csd_order_number: Optional[str] = Field(default=None)
    replication_status_message: Optional[str] = Field(default=None)
    assigned_to: Optional[str] = Field(default=None)
    branch_number: Optional[str] = Field(default=None)
    branch_name: Optional[str] = Field(default=None)
    branch_address: Optional[str] = Field(default=None)
    branch_contacts: Optional[str] = Field(default=None)
    inside_sales_rep: Optional[str] = Field(default=None)
    outside_sales_rep: Optional[str] = Field(default=None)
    customer_number: Optional[int] = Field(default=None)
    customer_name: Optional[str] = Field(default=None)
    customer_po: Optional[str] = Field(default=None)
    placed_by_customer_name: Optional[str] = Field(default=None)
    placed_by_customer_email: Optional[str] = Field(default=None)
    placed_by_customer_phone: Optional[str] = Field(default=None)
    ship_to_number: Optional[str] = Field(default=None)
    ship_to_name: Optional[str] = Field(default=None)
    ship_to_address: Optional[str] = Field(default=None)
    job_site_contact_name: Optional[str] = Field(default=None)
    ship_to_email: Optional[str] = Field(default=None)
    job_site_contact_phone: Optional[str] = Field(default=None)
    ship_via: Optional[str] = Field(default=None)
    ship_to_notes: Optional[str] = Field(default=None)
    requested_delivery_date: Optional[str] = Field(default=None)
    requested_delivery_time: Optional[str] = Field(default=None)
    order_header_notes: Optional[str] = Field(default=None)
    myfbm_number: Optional[str] = Field(default=None)
    placed_by_asm_user_name: Optional[str] = Field(default=None)
    placed_by_asm_user_email: Optional[str] = Field(default=None)


def transform_header_data(header_data: Dict[str, Any]) -> Dict[str, Any]:
    formatted_data = {}
    field_types = HeaderModel.__annotations__

    for key, value in header_data.items():
        key = key.lower()
        expected_type = field_types.get(key)
        
        # Only process fields that exist in the BigQuery schema (HeaderModel)
        if expected_type is None:
            continue  # Skip fields not in the schema (like file_type)

        if key in ("po_received_date", "requested_delivery_date"):
            if value:
                try:
                    formatted_data[key] = datetime.strptime(value, "%m/%d/%Y").strftime(
                        "%Y-%m-%d"
                    )
                except ValueError:
                    formatted_data[key] = None  # Handle invalid format gracefully
            else:
                formatted_data[key] = None
        elif expected_type == float:
            try:
                formatted_data[key] = float(value) if value is not None else None
            except ValueError:
                formatted_data[key] = None
            try:
                formatted_data[key] = (
                    datetime.strptime(value, "%m/%d/%Y") if value else None
                )
            except ValueError:
                formatted_data[key] = None
        elif expected_type == bool:
            formatted_data[key] = bool(value) if value is not None else None
        elif expected_type == int:
            formatted_data[key] = (
                int(value) if value is not None and str(value).isdigit() else None
            )
        elif expected_type == float:
            try:
                formatted_data[key] = float(value) if value is not None else None
            except ValueError:
                formatted_data[key] = None
        elif expected_type == List[str]:
            formatted_data[key] = value if isinstance(value, list) else []
        elif expected_type == List[float]:
            formatted_data[key] = (
                [float(v) for v in value] if isinstance(value, list) else []
            )
        else:
            formatted_data[key] = str(value) if value is not None else None

    return formatted_data
