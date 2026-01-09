import json
import traceback

import requests
from config import get_settings
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse
from logging_config import log_default, log_error
from models import BloomreachRequest, BloomreachResponse
from utils import (
    fetch_bloomreach_data,
    get_bloomreach_params,
    get_json_from_gcs,
    get_secret,
)

settings = get_settings()
router = APIRouter()


def _bloomreach_route(bloomreach_request: BloomreachRequest):
    try:

        header_details = get_json_from_gcs(bloomreach_request.header_json_gcs_uri)

        auth_key = get_secret("BLOOMREACH_AUTH_KEY")
        # Prepare API request parameters
        params = get_bloomreach_params(
            header_details, bloomreach_request.query, auth_key=auth_key
        )

        log_default(
            log_message="Bloomreach Description Input Params",
            json_payload=json.dumps(params),
        )

        data = fetch_bloomreach_data(params)

        log_default(
            log_message="Bloomreach Description Output Payload",
            json_payload=json.dumps(data),
        )

        # Extract SKU numbers (product IDs)
        if "response" in data and "docs" in data["response"]:
            skus = []
            for item in data["response"]["docs"]:
                sku_value = item.get("Sku")
                if sku_value:
                    skus.append(sku_value)
                    continue

                pid_value = item.get("pid")
                if pid_value and not pid_value.startswith("1000_"):
                    skus.append(pid_value)

            return BloomreachResponse(skus=skus, status="success")
        else:
            return BloomreachResponse(skus=[], status="failed")

    except Exception as e:
        stack_trace = traceback.format_exc()
        log_error(
            function_name="_bloomreach_route",
            endpoint="bloomreach",
            log_message=str(e),
            error_type=type(e).__name__,
            stack_trace=stack_trace,
        )
        return {
            "status": "failed",
            "log_message": str(e),
            "error_type": type(e).__name__,
            "stack_trace": stack_trace,
        }


@router.post(
    path="/bloomreach",
    status_code=status.HTTP_200_OK,
)
def bloomreach_route(bloomreach_request: BloomreachRequest):
    response = _bloomreach_route(bloomreach_request=bloomreach_request)
    return response
