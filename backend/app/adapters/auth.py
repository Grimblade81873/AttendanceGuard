"""Pluggable authentication providers: LocalAuth and OIDC/OAuth2 SSO JWT placeholder."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional

import jwt
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import create_access_token, decode_access_token, verify_password
from app.models.entities import User


VALID_ROLES = {"teacher", "admin", "viewer"}


class AuthError(RuntimeError):
    """Raised when credentials or tokens cannot be validated."""


@dataclass(frozen=True)
class AuthenticatedIdentity:
    """Normalized identity returned by any AuthProvider."""

    user_id: int
    email: str
    full_name: str
    role: str
    provider: str


class AuthProvider(ABC):
    """Abstract authentication boundary so portals can swap LocalAuth for OIDC SSO."""

    @abstractmethod
    def login_with_credentials(
        self,
        db: Session,
        email: str,
        password: str,
    ) -> tuple[str, AuthenticatedIdentity]:
        """Validate username/password credentials and return (jwt, identity)."""

    @abstractmethod
    def verify_bearer_token(self, db: Session, token: str) -> AuthenticatedIdentity:
        """Validate a bearer token and resolve the active application user."""


class LocalAuthProvider(AuthProvider):
    """Email + bcrypt password authentication issuing ProxyGuard HS256 JWTs."""

    def login_with_credentials(
        self,
        db: Session,
        email: str,
        password: str,
    ) -> tuple[str, AuthenticatedIdentity]:
        normalized_email = email.strip().lower()
        user = db.query(User).filter(User.email == normalized_email).first()
        if not user or not user.is_active or not user.password_hash:
            raise AuthError("Invalid email or password.")
        if not verify_password(password, user.password_hash):
            raise AuthError("Invalid email or password.")

        identity = AuthenticatedIdentity(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            provider="local",
        )
        token = create_access_token(
            {
                "sub": str(user.id),
                "email": user.email,
                "name": user.full_name,
                "role": user.role,
                "provider": "local",
            }
        )
        return token, identity

    def verify_bearer_token(self, db: Session, token: str) -> AuthenticatedIdentity:
        try:
            claims = decode_access_token(token)
        except jwt.PyJWTError as exc:
            raise AuthError(f"Invalid or expired session token: {exc}") from exc

        email = str(claims.get("email", "")).strip().lower()
        sub = claims.get("sub")
        user: Optional[User] = None
        if sub is not None and str(sub).isdigit():
            user = db.query(User).filter(User.id == int(sub)).first()
        if user is None and email:
            user = db.query(User).filter(User.email == email).first()

        if not user or not user.is_active:
            raise AuthError("User account not found or disabled.")

        return AuthenticatedIdentity(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            provider="local",
        )


class OidcAuthProvider(AuthProvider):
    """OIDC/OAuth2 SSO placeholder with JWKS / RSA-HS JWT claim validation.

    In college deployment, configure OIDC_ISSUER_URL, OIDC_AUDIENCE, and
    OIDC_JWKS_URL. Supports injecting a static verification key or custom
    jwks_client for unit testing without an external IdP.
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        verification_key: Any = None,
        algorithms: Optional[list[str]] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._verification_key = verification_key
        self._algorithms = algorithms or ["RS256"]
        self._jwk_client: Optional[jwt.PyJWKClient] = None

    def _get_signing_key(self, token: str) -> Any:
        if self._verification_key is not None:
            return self._verification_key
        if not self.settings.oidc_jwks_url:
            raise AuthError(
                "OIDC_JWKS_URL is not configured; cannot validate SSO tokens."
            )
        if self._jwk_client is None:
            self._jwk_client = jwt.PyJWKClient(self.settings.oidc_jwks_url)
        return self._jwk_client.get_signing_key_from_jwt(token).key

    def login_with_credentials(
        self,
        db: Session,
        email: str,
        password: str,
    ) -> tuple[str, AuthenticatedIdentity]:
        raise AuthError(
            "Password login is disabled when AUTH_PROVIDER=oidc. Use college SSO token."
        )

    def validate_oidc_claims(self, token: str) -> Dict[str, Any]:
        signing_key = self._get_signing_key(token)
        decode_kwargs: Dict[str, Any] = {
            "algorithms": self._algorithms,
            "options": {"verify_aud": bool(self.settings.oidc_audience)},
        }
        if self.settings.oidc_audience:
            decode_kwargs["audience"] = self.settings.oidc_audience
        if self.settings.oidc_issuer_url:
            decode_kwargs["issuer"] = self.settings.oidc_issuer_url

        try:
            return jwt.decode(token, signing_key, **decode_kwargs)
        except jwt.PyJWTError as exc:
            raise AuthError(f"OIDC token validation failed: {exc}") from exc

    def verify_bearer_token(self, db: Session, token: str) -> AuthenticatedIdentity:
        claims = self.validate_oidc_claims(token)
        email = str(claims.get("email") or claims.get("preferred_username") or "").strip().lower()
        if not email:
            raise AuthError("OIDC token missing required email/preferred_username claim.")

        full_name = str(claims.get("name") or email.split("@")[0]).strip()
        raw_role = claims.get(self.settings.oidc_role_claim, self.settings.oidc_default_role)
        if isinstance(raw_role, list):
            raw_role = raw_role[0] if raw_role else self.settings.oidc_default_role
        role = str(raw_role).strip().lower()
        if role not in VALID_ROLES:
            role = self.settings.oidc_default_role

        user = db.query(User).filter(User.email == email).first()
        if user is None:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=None,
                role=role,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        elif not user.is_active:
            raise AuthError("SSO user account is disabled in ProxyGuard.")

        return AuthenticatedIdentity(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            provider="oidc",
        )


def build_auth_provider(settings: Optional[Settings] = None) -> AuthProvider:
    cfg = settings or get_settings()
    if cfg.auth_provider.lower() == "oidc":
        return OidcAuthProvider(settings=cfg)
    return LocalAuthProvider()
