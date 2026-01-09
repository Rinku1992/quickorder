import os
import sys
import importlib
import traceback

# Get the directory of the current script
current_dir = os.path.dirname(os.path.abspath(__file__))

# Move two levels up to get the project root
project_root = os.path.abspath(
    os.path.join(current_dir, os.pardir, os.pardir, os.pardir)
)
# Ensure the project root is in sys.path
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Now, re-import the specific class from the updated module
from services import BigQueryManager, GeminiStructuredClient
from utils import extract_file_path

import json
import tempfile
import zipfile
from config import get_settings
from tqdm import tqdm
import pandas as pd
import numpy as np
from fuzzywuzzy import fuzz

settings = get_settings()


def get_ground_truth_values():

    bq_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    query = """
        WITH UniqueDocs AS (
            -- Identify unique (document_id, doc_uuid) combinations
            SELECT DISTINCT document_id, uuid
            FROM `proj-myfbm-quickorder-dev.po_extractions_dev.lines_ground_truth`
        ),
        FilteredDocs AS (
            -- Pick only one doc_uuid per document_id (keep the min doc_uuid arbitrarily)
            SELECT document_id, MIN(uuid) AS uuid
            FROM UniqueDocs
            GROUP BY document_id
        )
        -- Keep all rows that belong to the chosen (document_id, doc_uuid) pairs
        SELECT t.document_id, t.customer_Item_Number, t.customer_Item_Description, t.customer_Item_Size, t.customer_UOM, t.customer_Quantity
        FROM `proj-myfbm-quickorder-dev.po_extractions_dev.lines_ground_truth` t
        JOIN FilteredDocs f
        ON t.document_id = f.document_id AND t.uuid = f.uuid;
    """

    # Run the query using the provided BigQuery client
    results = bq_client.query_table(query)

    if not results:
        print("Query returned no results.")
        return pd.DataFrame()  # Return empty DataFrame if no data

    # Convert list of Row objects into a list of dictionaries
    formatted_results = [dict(row) for row in results]  # Convert each Row to a dict

    # Convert to Pandas DataFrame
    df = pd.DataFrame(formatted_results)

    return df


def get_prediction_values():
    bq_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    query = f"""
        WITH ExtractedDocs AS (
        -- Extract base file name as document_id
        SELECT parent_firestore_id, REGEXP_REPLACE(REGEXP_EXTRACT(parent_gcs_uri, r'([^/]+)$'), r'\.[^.]+$', '') AS document_id, upload_timestamp
        FROM `{settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.PARENT_METADATA_TABLE}`
        ),
        RankedDocs AS (
        -- Rank rows per document_id based on upload_timestamp (latest = 1)
        SELECT *,
                ROW_NUMBER() OVER (PARTITION BY document_id, parent_firestore_id ORDER BY upload_timestamp DESC) AS row_num
        FROM ExtractedDocs
        ),
        UniqueDocumentIds AS (
        SELECT parent_firestore_id, document_id
        FROM RankedDocs
        WHERE row_num = 1
        ),

        ChildFirestoreIds AS (
        select c.parent_firestore_id, c.child_firestore_id, document_id from UniqueDocumentIds u
        LEFT JOIN `{settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.CHILD_METADATA_TABLE}` c
        ON u.parent_firestore_id = c.parent_firestore_id and u.parent_firestore_id is not null and c.child_firestore_id is not null
        )

        SELECT c.document_id, l.customer_Item_Number, l.customer_Item_Description, l.customer_Item_Size, l.customer_UOM, l.customer_Quantity
        FROM (select * from ChildFirestoreIds where child_firestore_id is not null) c
        LEFT JOIN `{settings.PROJECT_ID}.{settings.BIGQUERY_DATASET}.{settings.LINES_TABLE}` l
        ON c.child_firestore_id = l.child_firestore_id
    """

    # Run the query using the provided BigQuery client
    results = bq_client.query_table(query)

    if not results:
        print("Query returned no results.")
        return pd.DataFrame()  # Return empty DataFrame if no data

    # Convert list of Row objects into a list of dictionaries
    formatted_results = [dict(row) for row in results]  # Convert each Row to a dict

    # Convert to Pandas DataFrame
    df = pd.DataFrame(formatted_results)

    return df


def format_ground_truth_and_prediction(ground_truth_df, prediction_df):
    """
    Formats the ground truth and prediction data into a structured string format
    suitable for use in Gemini API examples.

    Args:
        ground_truth_df (pd.DataFrame): The ground truth dataset.
        prediction_df (pd.DataFrame): The predicted dataset.

    Returns:
        str: A formatted string containing both ground truth and prediction data.
    """

    def format_df(df, title):
        """
        Helper function to format DataFrame rows into structured text.
        """
        formatted_lines = [f"{title}:"]
        for _, row in df.iterrows():
            formatted_lines.append(
                f"customer_Item_Number: {row['customer_Item_Number']}, "
                f"customer_Item_Description: {row['customer_Item_Description']}, "
                f"customer_Item_Size: {row['customer_Item_Size']}, "
                f"customer_UOM: {row['customer_UOM']}, "
                f"customer_Quantity: {row['customer_Quantity']}"
            )
        return "\n".join(formatted_lines)

    # Format both ground truth and prediction data
    ground_truth_text = format_df(ground_truth_df, "Ground Truth")
    prediction_text = format_df(prediction_df, "Prediction")

    # Combine both into a single formatted string
    formatted_output = f"{ground_truth_text}\n\n{prediction_text}"

    return formatted_output


def clean_dict_for_bq(data):
    """
    Recursively removes NaN values from a dictionary and replaces them with None.
    Ensures BigQuery-safe insertion.

    Args:
        data (dict): Dictionary containing raw data.

    Returns:
        dict: Dictionary with NaN values replaced with None.
    """
    if isinstance(data, dict):
        return {k: clean_dict_for_bq(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [clean_dict_for_bq(item) for item in data]
    elif isinstance(data, float) and np.isnan(data):
        return None  # Convert NaN to None for BQ compatibility
    return data


def filter_bq_repeated_fields(df):
    """
    Removes `document_id` and any unnecessary fields from DataFrames before converting to BQ-compatible list.

    Args:
        df (pd.DataFrame): The DataFrame to clean.

    Returns:
        list: A list of dictionaries with only the relevant fields.
    """
    # Define only the relevant fields (matching the BQ schema)
    valid_fields = [
        "customer_Item_Number",
        "customer_Item_Description",
        "customer_Item_Size",
        "customer_UOM",
        "customer_Quantity",
    ]

    # Remove invalid fields and NaN values
    return df[valid_fields].replace({np.nan: None}).to_dict(orient="records")


def create_test_set_evaluation_data(
    document_id,
    ground_truth_df,
    prediction_df,
    num_pred_matches_fuzzy,
    fuzzy_frac,
    llm_match_score,
):
    """
    Creates a structured dictionary for test set evaluation, including
    ground truth and prediction line items while ensuring BQ-safe values.

    Args:
        document_id (str): Unique document identifier.
        ground_truth_df (pd.DataFrame): DataFrame containing ground truth line items.
        prediction_df (pd.DataFrame): DataFrame containing predicted line items.
        num_pred_matches_fuzzy (int): Number of correct predictions based on fuzzy matching.
        fuzzy_frac (float): Fraction of correct fuzzy matches.
        llm_match_score (dict): Dictionary containing {"number_correct_rows": int}.

    Returns:
        dict: A dictionary structured to match the BigQuery table schema.
    """

    # Convert DataFrames to list of dictionaries while **removing document_id**
    ground_truth_items = filter_bq_repeated_fields(ground_truth_df)
    prediction_items = filter_bq_repeated_fields(prediction_df)

    # Construct the dictionary
    test_set_record = {
        "document_id": document_id,
        "num_ground_truth_line_items": int(ground_truth_df.shape[0]),  # Ensure int type
        "num_correct_preds_fuzzy": int(num_pred_matches_fuzzy),  # Ensure int type
        "fuzzy_match_score": (
            float(fuzzy_frac) if fuzzy_frac is not None else 0.0
        ),  # Avoid NaN
        "num_correct_preds_llm": int(
            llm_match_score.get("number_correct_rows", 0)
        ),  # Default to 0
        "llm_match_score": (
            float(llm_match_score.get("number_correct_rows", 0))
            / ground_truth_df.shape[0]
            if ground_truth_df.shape[0] > 0
            else 0.0
        ),
        "ground_truth_items": ground_truth_items,  # **No document_id field**
        "prediction_items": prediction_items,  # **No document_id field**
    }

    # Ensure all NaN values are converted to None for BQ insertion
    return clean_dict_for_bq(test_set_record)


def compare_ground_truth_and_prediction(ground_truth_df, prediction_df):
    """
    Compares ground truth and prediction data by document ID,
    creating subsets and passing them to `gemini_evaluate_line_items`.

    Args:
        ground_truth_df (pd.DataFrame): The ground truth dataset.
        prediction_df (pd.DataFrame): The predictions dataset.
    """

    gemini_client = GeminiStructuredClient(
        settings.PROJECT_ID, settings.VERTEX_LOCATION
    )

    # Get unique document IDs from both DataFrames
    unique_doc_ids = set(ground_truth_df["document_id"]).intersection(
        set(prediction_df["document_id"])
    )

    print(f"Processing {len(unique_doc_ids)} unique document IDs.")

    document_match_scores = []

    for doc_id in tqdm(unique_doc_ids, desc="Processing Documents", unit="doc"):

        # Create subsets of the data for the current document_id
        ground_truth_subset = ground_truth_df[ground_truth_df["document_id"] == doc_id]
        prediction_subset = prediction_df[prediction_df["document_id"] == doc_id]

        # Call evaluation function
        llm_match_score = gemini_evaluate_line_items(
            gemini_client=gemini_client,
            generation_config=match_gemini_config,
            input_value=format_ground_truth_and_prediction(
                ground_truth_subset, prediction_subset
            ),
        )

        num_pred_matches_fuzzy, fuzzy_match, fuzzy_frac = compute_match_score(
            ground_truth_subset, prediction_subset
        )

        document_match_scores.append(
            create_test_set_evaluation_data(
                document_id=doc_id,
                ground_truth_df=ground_truth_subset,
                prediction_df=prediction_subset,
                num_pred_matches_fuzzy=num_pred_matches_fuzzy,
                fuzzy_frac=fuzzy_frac,
                llm_match_score=llm_match_score,
            )
        )

    return document_match_scores


def save_dataframe(df, filename):
    """
    Saves a DataFrame to the same directory as the script being executed.

    Args:
        df (pd.DataFrame): The DataFrame to save.
        filename (str): The name of the file (without extension).
    """
    # Get the script directory
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # Construct file paths
    csv_path = os.path.join(script_dir, f"test_subset_csvs/{filename}.csv")

    # Save as CSV
    df.to_csv(csv_path, index=False)

    print(f"Saved DataFrame to:\n- {csv_path}")


def compute_match_score(ground_truth_df, prediction_df, threshold=80):
    """
    Compares line items using fuzzy matching and calculates a file-level match score.

    Args:
        ground_truth_df (pd.DataFrame): The ground truth dataset.
        prediction_df (pd.DataFrame): The predicted dataset.
        threshold (int): Similarity threshold (0-100) for fuzzy matching.

    Returns:
        str: A score in the format "matched_rows / total_rows".
    """
    matched_rows = 0

    for _, gt_row in ground_truth_df.iterrows():
        best_match = None
        best_score = 0

        for _, pred_row in prediction_df.iterrows():
            # Compute fuzzy match scores
            item_number_score = fuzz.ratio(
                str(gt_row["customer_Item_Number"]),
                str(pred_row["customer_Item_Number"]),
            )
            description_score = fuzz.partial_ratio(
                str(gt_row["customer_Item_Description"]),
                str(pred_row["customer_Item_Description"]),
            )
            size_score = fuzz.ratio(
                str(gt_row["customer_Item_Size"]), str(pred_row["customer_Item_Size"])
            )
            uom_score = fuzz.ratio(
                str(gt_row["customer_UOM"]), str(pred_row["customer_UOM"])
            )

            # Numerical tolerance for quantity matching
            quantity_match = (
                abs(
                    float(gt_row["customer_Quantity"])
                    - float(pred_row["customer_Quantity"])
                )
                <= 1
            )

            # Compute overall score (weighted sum of similarities)
            overall_score = (
                item_number_score * 0.3
                + description_score * 0.3
                + size_score * 0.2
                + uom_score * 0.1
            ) + (
                10 if quantity_match else 0
            )  # Boost score if quantity is within tolerance

            # Track the best match
            if overall_score > best_score and overall_score >= threshold:
                best_score = overall_score
                best_match = pred_row

        # Count it as a match if a valid prediction is found
        if best_match is not None:
            matched_rows += 1

    # Compute the file match score
    total_rows = ground_truth_df.shape[0]
    file_score = f"{matched_rows}/{total_rows}"
    score_fraction = matched_rows / total_rows

    return matched_rows, file_score, score_fraction


match_gemini_config = {
    "fields": ["number_correct_rows"],
    "multimodal": False,
    "system_instructions": "Evaluate the number of ground truth line items that correctly match predicted line items based on fuzzy matching. Return the result as an integer representing the number of correctly matched rows.",
    "examples": [
        {
            "input": """Ground Truth:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48

Prediction:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48""",
            "output": {"number_correct_rows": 2},
        },
        {
            "input": """Ground Truth:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48

Prediction:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPTNTDRUM, customer_Item_Description: WESTPAC TNT MUD 30 GAL DRUM, customer_Item_Size: 1.00 BAR, customer_UOM: BAR, customer_Quantity: 2""",
            "output": {"number_correct_rows": 1},
        },
        {
            "input": """Ground Truth:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48
customer_Item_Number: WPTNTDRUM, customer_Item_Description: WESTPAC TNT MUD 30 GAL DRUM, customer_Item_Size: 1.00 BAR, customer_UOM: BAR, customer_Quantity: 2

Prediction:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48
customer_Item_Number: WPTNTDRUM, customer_Item_Description: WESTPAC TNT MUD 30 GAL DRUM, customer_Item_Size: 1.00 BAR, customer_UOM: BAR, customer_Quantity: 2""",
            "output": {"number_correct_rows": 3},
        },
        {
            "input": """Ground Truth:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48
customer_Item_Number: WPTNTDRUM, customer_Item_Description: WESTPAC TNT MUD 30 GAL DRUM, customer_Item_Size: 1.00 BAR, customer_UOM: BAR, customer_Quantity: 2

Prediction:
customer_Item_Number: WPTNTDRUM, customer_Item_Description: WESTPAC TNT MUD 30 GAL DRUM, customer_Item_Size: 1.00 BAR, customer_UOM: BAR, customer_Quantity: 2
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48""",
            "output": {"number_correct_rows": 2},
        },
        {
            "input": """Ground Truth:
customer_Item_Number: WPTNTLT, customer_Item_Description: WESTPAC TNT LT TAPING & TOPPING, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 64
customer_Item_Number: WPAP, customer_Item_Description: WESTPAC ALL PURPOSE MUD RED DOT 50LB, customer_Item_Size: 1.00 BOX, customer_UOM: BOX, customer_Quantity: 48
customer_Item_Number: WPTNTDRUM, customer_Item_Description: WESTPAC TNT MUD 30 GAL DRUM, customer_Item_Size: 1.00 BAR, customer_UOM: BAR, customer_Quantity: 2

Prediction:
customer_Item_Number: ABC123, customer_Item_Description: RANDOM ITEM, customer_Item_Size: 1.00 PCS, customer_UOM: PCS, customer_Quantity: 10
customer_Item_Number: XYZ456, customer_Item_Description: TEST MATERIAL, customer_Item_Size: 2.00 BOX, customer_UOM: BOX, customer_Quantity: 5""",
            "output": {"number_correct_rows": 0},
        },
    ],
    "response_schema": {
        "type": "OBJECT",
        "properties": {
            "number_correct_rows": {
                "type": "INTEGER",
                "description": "An integer representing the number of correctly matched rows.",
            }
        },
        "required": ["number_correct_rows"],
    },
    "response_mime_type": "application/json",
    "input_prefix": "Matching Results: ",
}


def gemini_evaluate_line_items(gemini_client, generation_config, input_value):

    match_score = gemini_client.text_predict(
        input_value, generation_config=generation_config
    )

    return match_score


if __name__ == "__main__":

    bq_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    ground_truth_df = get_ground_truth_values()

    prediction_df = get_prediction_values()

    match_bq_object = compare_ground_truth_and_prediction(
        ground_truth_df=ground_truth_df, prediction_df=prediction_df
    )

    insert_result = bq_client.insert_rows(
        table_id="text_extractor_test_set_evaluation", rows=match_bq_object
    )

    print(f"Result of insert: {insert_result}")
