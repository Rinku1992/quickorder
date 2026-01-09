import re
import unicodedata
from dataclasses import asdict
from fractions import Fraction
from typing import Any, Dict, List, Optional, Union

import numpy as np
from pydantic import BaseModel, Field, ValidationError, field_validator


class LineItemFields(BaseModel):
    content: Optional[Union[str, int, float]] = Field(alias="value", default=None)
    confidence: Optional[float] = Field(alias="confidence", default=None)


class LineItemModel(BaseModel):
    # Mapped fields
    parent_firestore_id: Optional[str] = Field(default=None)
    customer_Item_Description: Optional[str] = Field(
        alias="customer_Item_Description", default=None
    )
    # customer_Item_Notes: Optional[str] = Field(
    #     alias="customer_Item_Notes", default=None
    # )
    customer_Item_Number: Optional[str] = Field(
        alias="customer_Item_Number", default=None
    )
    customer_Item_Size: Optional[str] = Field(alias="customer_Item_Size", default=None)
    customer_Quantity: Optional[int] = Field(alias="customer_Quantity", default=None)
    customer_UOM: Optional[str] = Field(alias="customer_UOM", default=None)

    bloomreach_Description: Optional[str] = Field(
        alias="bloomreach_Description", default=None
    )
    bloomreach_SKU: Optional[str] = Field(alias="bloomreach_SKU", default=None)


def clean_text(text: str) -> str:
    """
    Cleans the extracted text by:
    1. Normalizing Unicode to NFKC form.
    2. Removing non-printable and unexpected characters.
    3. Stripping excessive whitespace.

    Args:
        value: The input string to clean.

    Returns:
        A cleaned string.
    """
    if not isinstance(text, str):
        return text  # If it's not a string, return as is.

    text = unicodedata.normalize("NFKC", text)

    replacements = {
        r"\^{\\prime\\prime\\prime}": '" ',  # Double prime → double prime symbol
        r"\^{\\prime\\prime}": '" ',  # Double prime → double prime symbol
        r"\^{\\prime}": "' ",  # Single prime → single prime symbol
        r"\s*\\times\s*": "X",  # Times with varied spacing
        # ... other general replacements
    }
    for pattern, replacement in replacements.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    # Ensure there is always a space after " if not already present
    text = re.sub(r'"(\S)', r'" \1', text)
    text = re.sub(r"X(\S)", r"X \1", text)

    # Remove strings that occur between \...{ since we should not have backslashes or curly brackets
    text = re.sub(r"\\\w*\{.*?\}", "", text)
    # Remove curly brackets and retain contents
    text = re.sub(r"\{(.*?)\}", r"\1", text)

    def replace_fraction(match):
        try:
            fraction_str = match.group(0)
            # Check for zero denominator before creating Fraction
            if '/' in fraction_str:
                parts = fraction_str.split('/')
                if len(parts) == 2:
                    try:
                        numerator = int(parts[0])
                        denominator = int(parts[1])
                        if denominator == 0:
                            # Return original string if denominator is zero
                            return fraction_str
                    except ValueError:
                        # If parsing fails, return original string
                        return fraction_str
            return str(Fraction(fraction_str))  # Convert to a Fraction object
        except (ValueError, ZeroDivisionError):
            return match.group(0)  # Return original string if parsing fails

    text = re.sub(
        r"\b(\d+/\d+)\b", replace_fraction, text
    )  # Fractions with word boundaries
    text = re.sub(r"\b(\d+ \d+/\d+)\b", replace_fraction, text)  # Mixed numbers

    text = text.replace("~", " ")  # Tilde to space

    # Split into lines and process each line separately
    lines = text.splitlines()
    cleaned_lines = []

    for line in lines:
        # Clean each line individually
        cleaned_line = line.strip()
        if cleaned_line:  # Skip empty lines
            # Remove non-ASCII characters (except newlines)
            cleaned_line = re.sub(r"[^\x20-\x7E]", "", cleaned_line)
            # Remove multiple spaces
            cleaned_line = re.sub(r"\s+", " ", cleaned_line)
            cleaned_lines.append(cleaned_line)

    return " ".join(cleaned_lines)


def get_line_item_bounding_box(line_item):
    """Computes the overall bounding box of a line item based on its properties' coordinates."""

    all_x = []
    all_y = []
    pages = []

    # Iterate over all properties in the line item
    for prop in line_item.get("properties", []):
        coordinates = prop.get("coordinates", [])
        page = prop.get("page_number")

        if page is not None:
            pages.append(page)

        # Extract x, y values from all points in the bounding box
        for point in coordinates:
            all_x.append(point["x"])
            all_y.append(point["y"])

    # Compute the overall bounding box
    if not all_x or not all_y:
        return None  # Skip items with no coordinates

    bounding_box = {
        "x_min": min(all_x),
        "y_min": min(all_y),
        "x_max": max(all_x),
        "y_max": max(all_y),
        "width": max(all_x) - min(all_x),
        "height": max(all_y) - min(all_y),
        "y_median": float(np.median(all_y)),
        "min_page": min(pages) if len(pages) > 0 else None,
    }

    return bounding_box


def transform_line_data(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Transforms extracted document line items, orders them by vertical position, and formats the output."""

    document_entities = data.get("extraction", {}).get("document_entities", [])
    extracted_data = []

    # Extract line items with bounding boxes
    line_items = []
    
    # Get customer name for conditional logic
    customer_name = data.get("header", {}).get("customer_Name", "").lower()

    for entity in document_entities:
        if entity["type_"] == "line_items":
            line_item_dict = {"line_id": entity.get("id")}

            # Compute bounding box
            bounding_box = get_line_item_bounding_box(entity)
            if bounding_box:
                line_item_dict["bounding_box"] = bounding_box  # Store bounding box

            for prop in entity.get("properties", []):
                field_name = prop["type_"]

                if field_name in LineItemModel.__fields__:
                    if field_name == "customer_Quantity":
                        formatted_value = prop.get("content")
                        if isinstance(formatted_value, str):
                            try:
                                # Strip all letters from the quantity value to handle alphanumeric inputs like "2500.00SF"
                                # Keep only digits, decimal points, and common quantity symbols
                                cleaned_value = re.sub(r'[a-zA-Z]', '', formatted_value)
                                # Also remove common non-numeric characters
                                cleaned_value = cleaned_value.replace(",", "").replace("$", "")
                                # Remove any remaining whitespace
                                cleaned_value = cleaned_value.strip()
                                
                                if cleaned_value:  # Only process if we have a non-empty string after cleaning
                                    formatted_value = float(cleaned_value)
                                    formatted_value = int(round(formatted_value))  # Convert to int safely
                                else:
                                    formatted_value = None
                            except ValueError:
                                formatted_value = (
                                    None  # Set default value if conversion fails
                                )

                        if isinstance(
                            formatted_value, int
                        ):  # Ensuring only integers get through
                            line_item_dict[field_name] = formatted_value
                            line_item_dict[f"{field_name}_confidence"] = prop.get(
                                "confidence"
                            )
                        else:
                            line_item_dict[field_name] = (
                                None  # Default if still invalid
                            )

                    elif field_name in ["bloomreach_SKU", "bloomreach_Description"]:
                        line_item_dict[field_name] = prop.get("content")
                    else:
                        # Apply text cleaning to general text fields
                        line_item_dict[field_name] = clean_text(prop.get("content", ""))
                        line_item_dict[f"{field_name}_confidence"] = prop.get(
                            "confidence"
                        )
            
             # --- Append Size to Description for Wallboard Specialties (and extensible for others) ---
            if line_item_dict.get("customer_Item_Size"):
                if line_item_dict.get("customer_Item_Description"):
                    # If both description and size exist, concatenate them
                    line_item_dict["customer_Item_Description"] = (
                        f"{line_item_dict['customer_Item_Description']} {line_item_dict['customer_Item_Size']}"
                    )
                else:
                    # If description is null but size exists, replace description with size
                    line_item_dict["customer_Item_Description"] = line_item_dict["customer_Item_Size"]

            line_items.append(line_item_dict)  # Store for sorting

    # Sort line items by vertical position (y_min)
    line_items.sort(
        key=lambda item: (
            item.get("bounding_box", {}).get(
                "min_page", float("inf")
            ),  # Sort by page number first
            item.get("bounding_box", {}).get(
                "y_median", float("inf")
            ),  # Then by vertical position
        )
    )

    # Reassign IDs sequentially
    for new_id, item in enumerate(line_items):
        item["line_id"] = str(new_id)
        item.pop("bounding_box", None)  # Remove bounding box

    return line_items