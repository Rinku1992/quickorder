import os

# Determine which configuration to use
env = os.getenv("ENV", "dev")  # Default to 'dev' if ENV is not set

if env == "prod":
    import config_prod as config
else:
    import config_dev as config

PARENT_METADATA_VIEW = f"""
WITH combined_data AS (
  SELECT *, 'api' AS source FROM `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.PARENT_PDF_METADATA_API_TABLE}`
  UNION ALL
  SELECT *, 'cf' AS source FROM `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.PARENT_PDF_METADATA_CF_TABLE}`
),
deduplicated AS (
  SELECT 
    *,
    ROW_NUMBER() OVER (PARTITION BY parent_firestore_id ORDER BY upload_timestamp DESC) AS row_number
  FROM combined_data
)
SELECT * EXCEPT(row_number) 
FROM deduplicated
WHERE row_number = 1;
"""

LINES_VIEW = f"""
-- getting doc timestamps for child firestore ids
WITH document_timestamp AS (
  SELECT
    header.child_firestore_id,
    t1.upload_timestamp
  FROM
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.HEADER_TABLE}` AS header
  INNER JOIN
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.CHILD_PDF_METADATA_TABLE}` AS t0
  ON
    header.child_firestore_id = t0.child_firestore_id
  INNER JOIN
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.PARENT_PDF_METADATA_VIEW}` AS t1
  ON
    t0.parent_firestore_id = t1.parent_firestore_id
),

-- merging lines, headers, and timestamp
lines_header AS (
  SELECT
    l.*,
    h.customer_number,
    d.upload_timestamp
  FROM
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.LINES_TABLE}` l
  LEFT JOIN
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.HEADER_TABLE}` h
  ON
    l.child_firestore_id = h.child_firestore_id
  LEFT JOIN
    document_timestamp d
  ON
    l.child_firestore_id = d.child_firestore_id
),

-- merging myfbmorderlines, myfbmorderheader, and timestamps
-- NOTE: child_firestore_id in myfbm tables actually stores parent_firestore_id values
myfbm_lines_header AS (
  SELECT
    l.child_firestore_id,
    l.customer_Item_Number,
    l.customer_Item_Description,
    l.fbm_Item_Number,
    h.customer_number,
    h.po_received_date as order_date,
    p.upload_timestamp
  FROM
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.MYFBM_LINES_TABLE}` l
  LEFT JOIN
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.MYFBM_HEADER_TABLE}` h
  ON
    l.child_firestore_id = h.child_firestore_id
  LEFT JOIN
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.PARENT_PDF_METADATA_VIEW}` p
  ON
    -- child_firestore_id in myfbm tables actually stores parent_firestore_id
    l.child_firestore_id = p.parent_firestore_id
),

-- deduping myfbm_lines_header table before merging
-- FIX: PARTITION BY customer_Item_Description (not fbm_Item_Number) to get one SKU per customer+item
-- FIX: Use upload_timestamp for precise ordering (has time granularity), fall back to order_date for historical data
myfbm_lines_header_dedup AS (
  SELECT 
    child_firestore_id,
    customer_Item_Number,
    customer_Item_Description,
    fbm_Item_Number,
    customer_number,
    order_date,
    upload_timestamp
  FROM (
    SELECT  
      child_firestore_id,
      customer_Item_Number,
      customer_Item_Description,
      fbm_Item_Number,
      customer_number,
      order_date,
      upload_timestamp,
      ROW_NUMBER() OVER (
        PARTITION BY 
          customer_number,
          customer_Item_Description
        -- Use upload_timestamp (has time precision) first, fall back to order_date (date only) for historical data
        ORDER BY upload_timestamp DESC NULLS LAST, order_date DESC NULLS LAST, fbm_Item_Number ASC
      ) AS rn
    FROM myfbm_lines_header
  )
  WHERE rn = 1
),

-- merge deduped myfbm_lines_header table into lines_header table
merge_table_nondedup AS (
  SELECT  
    a.* EXCEPT(fbm_Item_Number), -- Only remove fbm_Item_Number, not parent_firestore_id
    CASE
      WHEN b.fbm_Item_Number is not NULL
      THEN b.fbm_Item_Number
      ELSE a.fbm_Item_Number
    END as fbm_Item_Number,
    ROW_NUMBER() OVER (
      PARTITION BY a.parent_firestore_id, a.child_firestore_id, a.line_id
      -- Use upload_timestamp (has time precision) first, fall back to order_date (date only) for historical data
      ORDER BY b.upload_timestamp DESC NULLS LAST, b.order_date DESC NULLS LAST, b.fbm_Item_Number ASC
    ) AS rn
  FROM
    lines_header a
  LEFT JOIN
    myfbm_lines_header_dedup b
  ON
    CASE
      WHEN REGEXP_CONTAINS(a.customer_Item_Number, r"FBM")
      THEN a.customer_number = b.customer_number AND a.customer_Item_Number = b.customer_Item_Number
      ELSE a.customer_number = b.customer_number AND a.customer_Item_Description = b.customer_Item_Description
    END
),

merge_table AS (
  SELECT * EXCEPT(rn)
  FROM merge_table_nondedup
  WHERE rn = 1
),

-- filtering to only take the latest date for each customer number, item number, item description combo
filter_table AS (
  SELECT
    customer_number,
    customer_Item_Number,
    customer_Item_Description,
    upload_timestamp,
    fbm_Item_Number
  FROM (
      SELECT
      m.customer_number,
      m.customer_Item_Number,
      m.customer_Item_Description,
      m.upload_timestamp,
      m.fbm_Item_Number,
      ROW_NUMBER() OVER (
        PARTITION BY
          m.customer_number,
          m.customer_Item_Number,
          m.customer_Item_Description
        ORDER BY m.upload_timestamp DESC
      ) AS row_num
    FROM merge_table m
    WHERE fbm_Item_Number is not NULL
    )
  WHERE row_num = 1
),

-- update merge table based on values from filter table for latest fbm item number
updated_merge_table AS (
  SELECT
    m.* EXCEPT(fbm_Item_Number),
    CASE
      WHEN f.fbm_Item_Number is not NULL
      THEN f.fbm_Item_Number
      ELSE m.fbm_Item_Number
    END as fbm_Item_Number
  FROM
    merge_table m
  LEFT JOIN
    filter_table f
  ON
    m.customer_number = f.customer_number
    AND m.customer_Item_Number = f.customer_Item_Number
    AND m.customer_Item_Description = f.customer_Item_Description
),

final_table_with_parent_id_fix AS (
  SELECT
    COALESCE(u.parent_firestore_id, c.parent_firestore_id) AS parent_firestore_id,
    u.* EXCEPT(parent_firestore_id)
  FROM
    updated_merge_table u
  LEFT JOIN
    `{config.PROJECT_ID}.{config.BIGQUERY_DATASET}.{config.CHILD_PDF_METADATA_TABLE}` c
  ON
    u.child_firestore_id = c.child_firestore_id
)

SELECT * FROM final_table_with_parent_id_fix
WHERE parent_firestore_id IS NOT NULL;
"""