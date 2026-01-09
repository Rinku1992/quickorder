CREATE OR REPLACE TABLE `proj-myfbm-quickorder-dev.po_extractions_dev.lines` (
  PRIMARY KEY(child_firestore_id, line_id) NOT ENFORCED,
  child_firestore_id STRING NOT NULL OPTIONS(description="Firestore ID for child PDF (PDF created after splitting)"),
  line_id INT64 NOT NULL OPTIONS(description="Unique ID for line row"),
  
  customer_Item_Number STRING OPTIONS(description="Item Number or Product Code"),
  customer_Item_Number_confidence FLOAT64 OPTIONS(description="Confidence score for customer_Item_Number"),
  
  customer_Item_Description STRING OPTIONS(description="Item Name or Product Description"),
  customer_Item_Description_confidence FLOAT64 OPTIONS(description="Confidence score for customer_Item_Description"),
  
  customer_Item_Size STRING OPTIONS(description="Size / Dimension of the SKU (Optional)"),
  customer_Item_Size_confidence FLOAT64 OPTIONS(description="Confidence score for customer_Item_Size"),
  
  customer_UOM STRING OPTIONS(description="Unit of Measure of the SKU / Product"),
  customer_UOM_confidence FLOAT64 OPTIONS(description="Confidence score for customer_UOM"),
  
  customer_Quantity INT64 OPTIONS(description="Quantity Ordered"),
  customer_Quantity_confidence FLOAT64 OPTIONS(description="Confidence score for customer_Quantity"),

  fbm_Quantity STRING OPTIONS(description="FBM Quanity"),
  fbm_UOM STRING OPTIONS(description="FBM Unit of Measure"),
  fbm_Item_Number STRING OPTIONS(description="FBM Item Number"),
  
  bloomreach_SKU ARRAY<STRING> OPTIONS(description="Response from Bloomreach after searching SKU"),
  bloomreach_Description ARRAY<STRING> OPTIONS(description="Response from Bloomreach after searching description")
);


