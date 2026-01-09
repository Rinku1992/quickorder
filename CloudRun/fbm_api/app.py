from contextlib import asynccontextmanager, AbstractAsyncContextManager
from collections.abc import Callable
from dotenv import load_dotenv

from fastapi import FastAPI

from services import get_cloud_storage_client
from routes import (
    root,
    split_document,
    text_extraction,
    write_to_bigquery,
    workflow_failure,
    send_email,
)

load_dotenv()


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    """
    Context manager for the FastAPI application lifespan which handles the initialization and closing of connections
    :param fastapi_app: The FastAPI application object
    :type fastapi_app: FastAPI
    """
    print("FBM API starting up")
    fastapi_app.state.gcs_conn = get_cloud_storage_client()
    yield
    print("FBM API shutting down")
    fastapi_app.state.gcs_conn.close()


def add_routers(fastapi_app: FastAPI):
    """
    Attaches the routers to the FastAPI application
    :param fastapi_app: The FastAPI application object
    :type fastapi_app: FastAPI
    """
    fastapi_app.include_router(root.router)
    fastapi_app.include_router(split_document.router)
    fastapi_app.include_router(text_extraction.router)
    fastapi_app.include_router(write_to_bigquery.router)
    fastapi_app.include_router(workflow_failure.router)
    fastapi_app.include_router(send_email.router)


def create_app(
    app_lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]],
) -> FastAPI:
    """
    Creates the FastAPI application object with the specified lifespan and a root redirect to the docs
    :param app_lifespan: The lifespan context manager for the FastAPI application
    :type app_lifespan: Callable[[FastAPI], None]
    :return: The FastAPI application object
    :rtype: FastAPI
    """
    new_app = FastAPI(
        lifespan=app_lifespan,
        title="FBM API",
        description="API to handle processing of PDF invoice documents",
        version="1.0.0",
    )
    add_routers(new_app)
    return new_app


app = create_app(lifespan)
