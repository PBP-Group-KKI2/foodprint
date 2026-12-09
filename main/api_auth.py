from django.contrib.auth import authenticate
from django.db import transaction
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework import status
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes, throttle_classes,
)
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from main.forms import ExtendedRegisterForm
from main.models import Profile

from task_dispatch.models import is_dispatcher


# ============================================================
# Mobile app sign-in (token based)
# ============================================================
# The Flutter app can't keep the website's session cookie, so it signs in here
# and gets a token. It then sends "Authorization: Token <key>" with every
# request. Tokens don't use cookies, so there's no CSRF token to pass around.

LOGIN_ANSWER = inline_serializer("LoginAnswer", {
    "token": serializers.CharField(),
    "username": serializers.CharField(),
    "is_staff": serializers.BooleanField(),
    "is_dispatcher": serializers.BooleanField(),
})


@extend_schema(
    request=inline_serializer("Login", {
        "username": serializers.CharField(),
        "password": serializers.CharField(),
    }),
    responses=LOGIN_ANSWER,
    summary="Sign in and get a token",
)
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


@extend_schema(request=None, responses={204: None}, summary="Sign out (deletes the token)")
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def api_logout(request):
    # Deleting the token signs this user out of the app everywhere.
    request.auth.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


class RegisterThrottle(AnonRateThrottle):
    """At most 20 new accounts an hour from one address (see settings)."""

    scope = "register"


@extend_schema(
    request=inline_serializer("Register", {
        "username": serializers.CharField(),
        "email": serializers.EmailField(),
        "password": serializers.CharField(),
        "role": serializers.ChoiceField(choices=Profile.ROLE_CHOICES),
    }),
    responses={201: inline_serializer("RegisterAnswer", {
        "username": serializers.CharField(),
        "role": serializers.CharField(),
    })},
    summary="Create an account",
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegisterThrottle])
def api_register(request):
    """Create an account from the app, with the website's sign-up rules.

    Takes username, email, password and role (USERS, ORGANIZATION or
    OFFICIAL). The app signs in with /auth/login/ straight after.
    """
    password = str(request.data.get("password", ""))
    form = ExtendedRegisterForm(data={
        "username": str(request.data.get("username", "")).strip(),
        "email": str(request.data.get("email", "")).strip(),
        "role": request.data.get("role", "USERS"),
        # The app asks for the password twice itself and sends it once.
        "password1": password,
        "password2": password,
    })
    if not form.is_valid():
        errors = {}
        for field, messages in form.errors.items():
            key = "password" if field in ("password1", "password2") else field
            for message in messages:
                if message not in errors.setdefault(key, []):
                    errors[key].append(message)
        raise ValidationError(errors)

    with transaction.atomic():
        user = form.save()
        Profile.objects.create(
            user=user,
            role=form.cleaned_data["role"],
            email=form.cleaned_data["email"],
        )
    return Response(
        {"username": user.username, "role": user.profile.role},
        status=status.HTTP_201_CREATED,
    )
