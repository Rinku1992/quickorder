import logging
import json
import requests
from typing import Dict
from config import get_settings
from google.cloud import storage
from logging_config import log_default, log_error

settings = get_settings()


# TODO: import any needed functions from utils (check common.py)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def get_bloomreach_params(
    header_details: Dict[str, str], query: str, auth_key: str
) -> Dict[str, str]:
    """
    Generate parameters for a Bloomreach API request.

    This function constructs a dictionary of parameters required to make a request
    to the Bloomreach API. It uses settings and secret values to populate the necessary
    fields.

    Args:
        header_details (dict): A dictionary containing header details, specifically
                               the "branch_number" which is used as the view_id.
        query (str): The search query string.

    Returns:
        dict: A dictionary containing the parameters for the Bloomreach API request.
              The dictionary includes the following keys:
              - account_id: The Bloomreach account ID.
              - auth_key: The authentication key retrieved from secrets.
              - domain_key: The Bloomreach domain key.
              - view_id: The branch number from header_details.
              - request_type: The type of request, set to "search".
              - search_type: The type of search, set to "keyword".
              - url: The Bloomreach staging endpoint URL.
              - q: The search query.
              - rows: The number of rows to return, set to 10.
              - start: The starting index for the search results, set to 0.
              - fl: The fields to return, set to "pid".
    """

    account_id = settings.BLOOMREACH_ACCOUNT_ID
    domain_key = settings.BLOOMREACH_DOMAIN_KEY

    params = [
        ("account_id", account_id),
        ("auth_key", auth_key),
        ("domain_key", domain_key),
        ("view_id", header_details.get("branch_number")),
        ("request_type", "search"),
        ("search_type", "keyword"),
        ("url", "null"),
        ("q", query),
        ("rows", 10),
        ("start", 0),
        ("fl", "pid,Sku"),
        ("fq", 'Standalone_Base_Product:"No"'),
        ("fq", 'Standalone_Base_Product:"Yes"'),
        ("_br_uid_2", "null"),
        ("ref_url", "na"),
        ("catalog", "myfbm"),
    ]
    return params


def fetch_bloomreach_data(params):
    """
    Fetch data from the Bloomreach API using the provided parameters.

    Args:
        params (dict): A dictionary of query parameters to be sent with the GET request.

    Returns:
        dict: The JSON response from the Bloomreach API.

    """
    response = requests.get(settings.BLOOMREACH_STAGING_EP, params=params)
    response.raise_for_status()  # Raise an exception for 4xx/5xx status codes
    log_default(
        log_message="Bloomreach Description Output URL",
        json_payload=json.dumps(response.url),
    )
    data = response.json()
    return data
