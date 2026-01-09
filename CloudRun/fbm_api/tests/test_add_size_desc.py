import sys
import os

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move one level up to the parent directory
parent_dir = os.path.abspath(os.path.join(current_dir, os.pardir))

# Add the parent directory to sys.path
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from models.line import transform_line_data

def test_wallboard_specialties_description_includes_size():
    data = {
        "header": {"customer_Name": "Wallboard Specialties"},
        "extraction": {
            "document_entities": [
                {
                    "type_": "line_items",
                    "id": "1",
                    "properties": [
                        {"type_": "customer_Item_Description", "content": "Drywall"},
                        {"type_": "customer_Item_Size", "content": "4x8"},
                        {"type_": "customer_Quantity", "content": "10"},
                    ],
                }
            ]
        },
    }
    result = transform_line_data(data)
    assert result[0]["customer_Item_Description"] == "Drywall 4x8"
    print("Test passed: Size appended to description.")

def test_wallboard_specialties_description_null_size_exists():
    data = {
        "header": {"customer_Name": "Wallboard Specialties"},
        "extraction": {
            "document_entities": [
                {
                    "type_": "line_items",
                    "id": "1",
                    "properties": [
                        {"type_": "customer_Item_Size", "content": "10 feet"},
                        {"type_": "customer_Quantity", "content": "5"},
                    ],
                }
            ]
        },
    }
    result = transform_line_data(data)
    assert result[0]["customer_Item_Description"] == "10 feet"
    print("Test passed: Size replaces null description.")

def test_comprehensive_size_description_scenarios():
    """Test various scenarios for size and description handling"""
    
    # Test Case 1: Both description and size exist
    data1 = {
        "header": {"customer_Name": "Wallboard Specialties"},
        "extraction": {
            "document_entities": [
                {
                    "type_": "line_items",
                    "id": "1",
                    "properties": [
                        {"type_": "customer_Item_Description", "content": "Steel Beam"},
                        {"type_": "customer_Item_Size", "content": "20ft x 6in"},
                        {"type_": "customer_Quantity", "content": "2"},
                    ],
                }
            ]
        },
    }
    result1 = transform_line_data(data1)
    assert result1[0]["customer_Item_Description"] == "Steel Beam 20ft x 6in"
    print("Test passed: Both description and size - concatenation works.")
    
    # Test Case 2: Only size exists, no description
    data2 = {
        "header": {"customer_Name": "Wallboard Specialties"},
        "extraction": {
            "document_entities": [
                {
                    "type_": "line_items",
                    "id": "1",
                    "properties": [
                        {"type_": "customer_Item_Size", "content": "5 meters"},
                        {"type_": "customer_Quantity", "content": "1"},
                    ],
                }
            ]
        },
    }
    result2 = transform_line_data(data2)
    assert result2[0]["customer_Item_Description"] == "5 meters"
    print("Test passed: Only size exists - description becomes size.")
    
    # Test Case 3: Only description exists, no size
    data3 = {
        "header": {"customer_Name": "Wallboard Specialties"},
        "extraction": {
            "document_entities": [
                {
                    "type_": "line_items",
                    "id": "1",
                    "properties": [
                        {"type_": "customer_Item_Description", "content": "Wooden Plank"},
                        {"type_": "customer_Quantity", "content": "3"},
                    ],
                }
            ]
        },
    }
    result3 = transform_line_data(data3)
    assert result3[0]["customer_Item_Description"] == "Wooden Plank"
    print("Test passed: Only description exists - no change.")
    
    # Test Case 4: Neither description nor size exists
    data4 = {
        "header": {"customer_Name": "Wallboard Specialties"},
        "extraction": {
            "document_entities": [
                {
                    "type_": "line_items",
                    "id": "1",
                    "properties": [
                        {"type_": "customer_Quantity", "content": "1"},
                    ],
                }
            ]
        },
    }
    result4 = transform_line_data(data4)
    assert result4[0].get("customer_Item_Description") is None
    print("Test passed: Neither description nor size - no change.")

if __name__ == "__main__":
    test_wallboard_specialties_description_includes_size()
    test_wallboard_specialties_description_null_size_exists()
    test_comprehensive_size_description_scenarios()