from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from task_dispatch.models import is_dispatcher


# ============================================================
# Mobile app sign-in (token based)
# ============================================================
# The Flutter app can't keep the website's session cookie, so it signs in here
# and gets a token. It then sends "Authorization: Token <key>" with every
# request. Tokens don't use cookies, so there's no CSRF token to pass around.

@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def api_login(request):
    username = str(request.data.get("username", "")).strip()
    password = str(request.data.get("password", ""))
    if not username or not password:
        return Response(
            {"detail": "Enter your username and password."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(request, username=username, password=password)
    if user is None:
        return Response(
            {"detail": "Wrong username or password."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    token, _ = Token.objects.get_or_create(user=user)
    return Response({
        "token": token.key,
        "username": user.username,
        "is_staff": user.is_staff,
        # Lets the app show Task Dispatch only to officials and staff.
        "is_dispatcher": is_dispatcher(user),
    })


@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def api_logout(request):
    # Deleting the token signs this user out of the app everywhere.
    request.auth.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
