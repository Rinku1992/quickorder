from fastapi import APIRouter

router = APIRouter()

@router.get('/')
async def hello_world():
    return "Welcome from the FBM API!"