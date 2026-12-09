"""One error format for the whole REST API.

Every error answer has a "detail" message the app can show as it is.
Field errors keep their usual DRF shape next to it, so forms can still put
each message under its field:

    {"detail": "Title must be at least 5 characters.",
     "title": ["Title must be at least 5 characters."]}
"""
import logging

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)

SERVER_ERROR_MESSAGE = "Something went wrong on the server. Please try again."


def first_message(data):
    """The first error message in DRF's error data (dicts and lists nest)."""
    if isinstance(data, dict):
        values = data.values()
    elif isinstance(data, (list, tuple)):
        values = data
    else:
        return str(data) if data else None
    for value in values:
        message = first_message(value)
        if message:
            return message
    return None


def api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)

    if response is None:
        # Not an error DRF knows about: a bug. While developing, let Django
        # show the traceback; in production log it and still answer in JSON.
        if settings.DEBUG:
            return None
        logger.exception("Unhandled error in API view %s", context.get("view"))
        return Response(
            {"detail": SERVER_ERROR_MESSAGE},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    data = response.data
    if isinstance(data, dict) and "detail" not in data:
        response.data = {"detail": first_message(data) or "Invalid request.", **data}
    elif isinstance(data, list):
        response.data = {"detail": first_message(data) or "Invalid request.", "errors": data}
    return response
