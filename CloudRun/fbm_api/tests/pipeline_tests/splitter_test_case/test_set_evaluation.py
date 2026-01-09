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
import pandas as pd
from tqdm import tqdm
from collections import defaultdict
import numpy as np
from fuzzywuzzy import fuzz

settings = get_settings()


def get_ground_truth_values():

    bq_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    query = """
        WITH UniqueDocs AS (
            -- Identify unique (document_id, doc_uuid) combinations
            SELECT DISTINCT document_id, uuid
            FROM `proj-myfbm-quickorder-dev.po_extractions_dev.splits_ground_truth`
        ),
        FilteredDocs AS (
            -- Pick only one doc_uuid per document_id (keep the min doc_uuid arbitrarily)
            SELECT document_id, MIN(uuid) AS uuid
            FROM UniqueDocs
            GROUP BY document_id
        )
        -- Keep all rows that belong to the chosen (document_id, doc_uuid) pairs
        SELECT t.document_id, t.document_type, t.page_start, t.page_end, t.parent_num_pages
        FROM `proj-myfbm-quickorder-dev.po_extractions_dev.splits_ground_truth` t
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
        SELECT parent_firestore_id, parent_gcs_uri, num_pages, REGEXP_REPLACE(REGEXP_EXTRACT(parent_gcs_uri, r'([^/]+)$'), r'\.[^.]+$', '') AS document_id, upload_timestamp
        FROM `proj-myfbm-quickorder-dev.po_extractions_dev.parent_pdf_metadata`
        ),

        RankedDocs AS (
        -- Rank rows per document_id based on upload_timestamp (latest = 1)
        SELECT *,
                ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY upload_timestamp DESC) AS row_num
        FROM ExtractedDocs
        ),
        UniqueDocumentIds AS (
        SELECT parent_firestore_id, document_id, num_pages, parent_gcs_uri, upload_timestamp
        FROM RankedDocs
        WHERE row_num = 1
        ),


        ChildFirestoreIds AS (
        select c.parent_firestore_id, u.parent_gcs_uri, c.child_firestore_id, document_id, c.document_type, c.page_end, c.page_start, u.num_pages, u.upload_timestamp
        from UniqueDocumentIds u
        LEFT JOIN `proj-myfbm-quickorder-dev.po_extractions_dev.child_pdf_metadata` c
        ON u.parent_firestore_id = c.parent_firestore_id and u.parent_firestore_id is not null and c.child_firestore_id is not null
        ),

        preds AS (
        SELECT document_id, document_type, page_end, page_start, upload_timestamp, num_pages
        FROM (
            SELECT *,
                    ROW_NUMBER() OVER (
                        PARTITION BY document_id, document_type, page_end, page_start
                        ORDER BY upload_timestamp DESC
                    ) AS row_num
            FROM ChildFirestoreIds
            WHERE child_firestore_id is not null 
        ) t
        WHERE row_num = 1 and document_id in (select document_id from `proj-myfbm-quickorder-dev.po_extractions_dev.splits_ground_truth`)
        )

        select * from preds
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


def compare_ground_truth_and_prediction(ground_truth_df, prediction_df):
    """
    Compares ground truth and prediction data at both the document and document-type levels.
    Computes precision, recall, and F1-score for each document, document type, and the overall test set.

    Args:
        ground_truth_df (pd.DataFrame): The ground truth dataset.
        prediction_df (pd.DataFrame): The predictions dataset.

    Returns:
        dict: A dictionary containing evaluation metrics at the document, document-type levels,
              and the overall test set.
    """

    # Ensure relevant columns exist
    required_columns = {"document_id", "document_type", "page_start", "page_end"}
    assert required_columns.issubset(
        ground_truth_df.columns
    ), "Ground truth missing required columns."
    assert required_columns.issubset(
        prediction_df.columns
    ), "Prediction missing required columns."

    # Get unique document IDs present in both datasets
    unique_doc_ids = set(ground_truth_df["document_id"]).intersection(
        set(prediction_df["document_id"])
    )

    print(f"Processing {len(unique_doc_ids)} unique document IDs.")

    # Metrics storage
    doc_level_metrics = defaultdict(lambda: {"TP": 0, "FP": 0, "FN": 0})
    doc_type_metrics = defaultdict(lambda: {"TP": 0, "FP": 0, "FN": 0})

    # Aggregate TP, FP, FN for overall test set
    total_TP, total_FP, total_FN = 0, 0, 0

    for doc_id in tqdm(unique_doc_ids, desc="Processing Documents", unit="doc"):
        # Get subsets for the current document_id
        gt_subset = ground_truth_df[ground_truth_df["document_id"] == doc_id]
        pred_subset = prediction_df[prediction_df["document_id"] == doc_id]

        # Create sets of (document_type, page_start, page_end) for comparison
        gt_set = set(
            zip(
                gt_subset["document_type"],
                gt_subset["page_start"],
                gt_subset["page_end"],
            )
        )
        pred_set = set(
            zip(
                pred_subset["document_type"],
                pred_subset["page_start"],
                pred_subset["page_end"],
            )
        )

        # Compute TP, FP, FN
        true_positives = gt_set & pred_set
        false_positives = pred_set - gt_set
        false_negatives = gt_set - pred_set

        # Store metrics at the **document level**
        TP = len(true_positives)
        FP = len(false_positives)
        FN = len(false_negatives)

        doc_level_metrics[doc_id]["TP"] = TP
        doc_level_metrics[doc_id]["FP"] = FP
        doc_level_metrics[doc_id]["FN"] = FN

        # Store metrics at the **document type level**
        for doc_type, _, _ in true_positives:
            doc_type_metrics[doc_type]["TP"] += 1
        for doc_type, _, _ in false_positives:
            doc_type_metrics[doc_type]["FP"] += 1
        for doc_type, _, _ in false_negatives:
            doc_type_metrics[doc_type]["FN"] += 1

        # Aggregate for overall test set
        total_TP += TP
        total_FP += FP
        total_FN += FN

    # Function to calculate precision, recall, and F1-score
    def calculate_metrics(metrics_dict):
        results = {}
        for key, counts in metrics_dict.items():
            TP, FP, FN = counts["TP"], counts["FP"], counts["FN"]
            precision = TP / (TP + FP) if (TP + FP) > 0 else 0
            recall = TP / (TP + FN) if (TP + FN) > 0 else 0
            f1_score = (
                2 * (precision * recall) / (precision + recall)
                if (precision + recall) > 0
                else 0
            )
            results[key] = {
                "Precision": precision,
                "Recall": recall,
                "F1-Score": f1_score,
                "TP": TP,
                "FP": FP,
                "FN": FN,
            }
        return results

    # Compute final metrics
    document_level_results = calculate_metrics(doc_level_metrics)
    document_type_results = calculate_metrics(doc_type_metrics)

    # Compute overall test set metrics
    overall_precision = (
        total_TP / (total_TP + total_FP) if (total_TP + total_FP) > 0 else 0
    )
    overall_recall = (
        total_TP / (total_TP + total_FN) if (total_TP + total_FN) > 0 else 0
    )
    overall_f1_score = (
        2 * (overall_precision * overall_recall) / (overall_precision + overall_recall)
        if (overall_precision + overall_recall) > 0
        else 0
    )

    test_set_overall = {
        "Precision": overall_precision,
        "Recall": overall_recall,
        "F1-Score": overall_f1_score,
        "Total TP": total_TP,
        "Total FP": total_FP,
        "Total FN": total_FN,
    }

    return {
        "document_level": document_level_results,
        "document_type_level": document_type_results,
        "test_set_overall": test_set_overall,
    }


def print_evaluation_results(results):
    """
    Prints document-level, document-type-level, and overall test set evaluation results
    as formatted DataFrames in the terminal.
    """
    print("\n=== Document-Level Evaluation ===")
    doc_level_df = pd.DataFrame.from_dict(results["document_level"], orient="index")
    print(doc_level_df.to_string(index=True))

    print("\n=== Document-Type Level Evaluation ===")
    doc_type_df = pd.DataFrame.from_dict(results["document_type_level"], orient="index")
    print(doc_type_df.to_string(index=True))

    print("\n=== Overall Test Set Metrics ===")
    overall_df = pd.DataFrame.from_dict([results["test_set_overall"]])
    print(overall_df.to_string(index=False))


import pandas as pd
import json
from collections import defaultdict
from tqdm import tqdm


def generate_document_level_json(ground_truth_df, prediction_df):
    """
    Computes document-level evaluation metrics and formats them into a JSON object
    suitable for insertion into BigQuery.

    Args:
        ground_truth_df (pd.DataFrame): The ground truth dataset.
        prediction_df (pd.DataFrame): The predictions dataset.

    Returns:
        list: A list of JSON objects, one per document_id.
    """

    # Ensure relevant columns exist
    required_columns_gt = {
        "document_id",
        "document_type",
        "page_start",
        "page_end",
        "parent_num_pages",
    }
    required_columns_pred = {"document_id", "document_type", "page_start", "page_end"}

    assert required_columns_gt.issubset(
        set(ground_truth_df.columns)
    ), "Ground truth missing required columns."
    assert required_columns_pred.issubset(
        set(prediction_df.columns)
    ), "Prediction missing required columns."

    # Get unique document IDs present in both datasets
    unique_doc_ids = set(ground_truth_df["document_id"]).intersection(
        set(prediction_df["document_id"])
    )

    print(f"Processing {len(unique_doc_ids)} unique document IDs.")

    document_json_list = []

    for doc_id in tqdm(unique_doc_ids, desc="Processing Documents", unit="doc"):
        # Get subsets for the current document_id
        gt_subset = ground_truth_df[ground_truth_df["document_id"] == doc_id]
        pred_subset = prediction_df[prediction_df["document_id"] == doc_id]

        # Get the parent_num_pages (assuming it's the same across all rows for a document)
        parent_num_pages = (
            int(gt_subset["parent_num_pages"].iloc[0]) if not gt_subset.empty else None
        )

        # Create sets of (document_type, page_start, page_end) for comparison
        gt_set = set(
            zip(
                gt_subset["document_type"],
                gt_subset["page_start"],
                gt_subset["page_end"],
            )
        )
        pred_set = set(
            zip(
                pred_subset["document_type"],
                pred_subset["page_start"],
                pred_subset["page_end"],
            )
        )

        # Compute TP, FP, FN
        true_positives = gt_set & pred_set  # Matches in both
        false_positives = pred_set - gt_set  # Extra predictions
        false_negatives = gt_set - pred_set  # Missing predictions

        # Extract document splits
        document_splits = [
            {"page_start": int(ps), "page_end": int(pe), "document_type": str(dt)}
            for (dt, ps, pe) in gt_set  # Use ground truth for document splits
        ]

        # Compute Precision, Recall, and F1-Score
        TP = int(len(true_positives))
        FP = int(len(false_positives))
        FN = int(len(false_negatives))
        precision = float(TP / (TP + FP)) if (TP + FP) > 0 else 0.0
        recall = float(TP / (TP + FN)) if (TP + FN) > 0 else 0.0
        f1_score = (
            float(2 * (precision * recall) / (precision + recall))
            if (precision + recall) > 0
            else 0.0
        )

        # Construct the JSON object
        document_entry = {
            "document_id": doc_id,
            "parent_num_pages": parent_num_pages,
            "precision": precision,
            "recall": recall,
            "f1_score": f1_score,
            "TP": TP,
            "FP": FP,
            "FN": FN,
            "document_splits": document_splits,
        }

        document_json_list.append(document_entry)

    return document_json_list


if __name__ == "__main__":

    bq_client = BigQueryManager(dataset_id=settings.BIGQUERY_DATASET)

    ground_truth_df = get_ground_truth_values()

    prediction_df = get_prediction_values()

    # eval_results = compare_ground_truth_and_prediction(
    #     ground_truth_df=ground_truth_df, prediction_df=prediction_df
    # )

    # print_evaluation_results(eval_results)

    # create bq object to insert to bq
    document_level_json = generate_document_level_json(ground_truth_df, prediction_df)
    # print(json.dumps(document_level_json, indent=4))

    insert_result = bq_client.insert_rows(
        table_id="splitter_test_set_evaluation", rows=document_level_json
    )

    print(f"Result of insert: {insert_result}")
