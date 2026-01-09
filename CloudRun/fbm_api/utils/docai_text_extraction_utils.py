def extract_values_from_documents(
    pdf_uri: str,
    project_id: str,
    processor_model_id: str = None,
    processor_version_id: str = None,
    normalized_fields: list = [],
    batch: bool = False,
):
    """
    Overview:
        Extracts structured values from a PDF document using Google's Document AI processor.
        Supports both batch and online processing modes. Processes the document(s) to extract
        key information and parses the document objects for further use.

    Arguments:
        pdf_uri (str): The GCS URI of the input PDF document.
        project_id (str): The Google Cloud project ID.
        processor_model_id (str, optional): The ID of the Document AI processor model to use. Defaults to None.
        processor_version_id (str, optional): The version of the Document AI processor model to use. Defaults to None.
        normalized_fields (list, optional): A list of fields to normalize during processing. Defaults to an empty list.
        batch (bool, optional): Flag indicating whether to use batch processing (True) or online processing (False).
                                Defaults to False.

    Returns:
        list: A list of dictionaries, where each dictionary contains:
            - pdf_uri (str): The GCS URI of the processed document.
            - parsed_output (dict): The parsed and structured output extracted from the document.
            - document_dict (dict): The raw document object containing all metadata and extracted fields.
    """
    from services import DocumentAIClient

    docai_client = DocumentAIClient(
        project_id=project_id,
        processor_id=processor_model_id,
        normalized_fields=normalized_fields,
    )

    parsed_output_list = []

    if batch:
        metadata_objects = docai_client.batch_process_documents(
            gcs_uri=pdf_uri,
            processor_version_id=processor_version_id,
            parse_document_objects=True,
        )

        document_dict_list = docai_client.extract_batch_document_objects(
            metadata_objects
        )

        parsed_output_list = [
            {
                "pdf_uri": document_dict["pdf_uri"],
                "parsed_output": docai_client.parse_document_object(
                    document_dict["document_dict"]
                ),
                "document_dict": document_dict,
            }
            for document_dict in document_dict_list
        ]

    else:
        document_dict = docai_client.online_process_document(
            gcs_uri=pdf_uri, processor_version_id=processor_version_id
        )

        parsed_output = docai_client.parse_document_object(document_dict)
        parsed_output_list.append(
            {
                "pdf_uri": pdf_uri,
                "parsed_output": parsed_output,
                "document_dict": document_dict,
            }
        )

    return parsed_output_list
