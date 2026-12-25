from core.exceptions.response_exception import ResponseException
from fastapi import Request


async def response_envelop(request: Request, call_next):
    try:
        response = await call_next(request)
        return {"error": None, "message": "Success", "data": response}
    except ResponseException:
        return {"error": True, "message": "An error occurred!"}


def format_response(data, message, error=None):
    return {"data": data, "message": message, "error": None}
