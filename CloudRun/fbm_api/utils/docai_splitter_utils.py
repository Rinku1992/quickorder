def get_prediction_splits(pred_entity):
    """
    Overview:
        Extracts the start and end page numbers, prediction type, and confidence from a prediction entity.
        Handles variations in key naming conventions for compatibility with different prediction formats.

    Arguments:
        pred_entity (dict): A dictionary representing a prediction entity containing details
                            such as page anchor, page references, type, and confidence.

    Returns:
        dict: A dictionary containing:
            - type (str): The type of the prediction.
            - start_page (int): The starting page number for the prediction.
            - end_page (int): The ending page number for the prediction.
            - confidence (float): The confidence score of the prediction.
    """
    # Use fallback values for different key names
    page_anchor_key = "page_anchor" if "page_anchor" in pred_entity else "pageAnchor"
    page_refs_key = (
        "page_refs" if "page_refs" in pred_entity[page_anchor_key] else "pageRefs"
    )
    type_key = "type_" if "type_" in pred_entity else "type"

    # Determine the start and end page numbers
    page_refs = pred_entity[page_anchor_key][page_refs_key]
    start_page = page_refs[0].get("page", 0)
    end_page = page_refs[-1].get("page", start_page)

    return {
        "type": pred_entity[type_key],
        "start_page": int(start_page),
        "end_page": int(end_page),
        "confidence": pred_entity["confidence"],
    }


def get_document_splits(pred_json):
    """
    Overview:
        Extracts document splits from the provided prediction JSON by iterating through all prediction entities.

    Arguments:
        pred_json (dict): A dictionary containing the prediction results, including entities with page information
                          and prediction types.

    Returns:
        list: A list of dictionaries where each dictionary represents a document split, including:
            - type (str): The type of the split.
            - start_page (int): The starting page number for the split.
            - end_page (int): The ending page number for the split.
            - confidence (float): The confidence score of the split.
    """
    document_splits = []
    for document in pred_json["entities"]:
        document_splits.append(get_prediction_splits(document))

    return document_splits


def extract_splits_from_documents(
    pdf_uri: str,
    project_id: str,
    processor_model_id: str = None,
    processor_version_id: str = None,
    normalized_fields: list = None,
    batch: bool = False,
):
    """
    Overview:
        Extracts document splits from a PDF using Google's Document AI processor.
        Supports both batch and online processing modes. Processes documents to extract structured
        entities and returns them with metadata.

    Arguments:
        pdf_uri (str): The GCS URI of the input PDF document.
        project_id (str): The Google Cloud project ID.
        processor_model_id (str, optional): The ID of the Document AI processor model to use. Defaults to None.
        processor_version_id (str, optional): The version of the Document AI processor model to use. Defaults to None.
        normalized_fields (list, optional): A list of fields to normalize during processing. Defaults to None.
        batch (bool, optional): Flag indicating whether to use batch processing (True) or online processing (False).
                                Defaults to False.

    Returns:
        list: A list of dictionaries where each dictionary contains:
            - pdf_uri (str): The GCS URI of the processed document.
            - document_dict (dict): The extracted document data, including structured predictions and metadata.
    """
    from services import DocumentAIClient

    docai_client = DocumentAIClient(
        project_id=project_id,
        processor_id=processor_model_id,
        normalized_fields=normalized_fields,
    )

    output_list = []

    if batch:
        metadata_objects = docai_client.batch_process_documents(
            gcs_uri=pdf_uri, processor_version_id=processor_version_id
        )

        document_dict_list = docai_client.extract_batch_document_objects(
            metadata_objects
        )

        output_list = [
            {"pdf_uri": doc["pdf_uri"], "document_dict": doc["document_dict"]}
            for doc in document_dict_list
        ]

    else:
        document_dict = docai_client.online_process_document(
            gcs_uri=pdf_uri, processor_version_id=processor_version_id
        )

        output_list.append({"pdf_uri": pdf_uri, "document_dict": document_dict})

    return output_list
