import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select, update

from app.core import security
from app.core.config import get_settings
from app.models import RefreshToken, User
from app.repositories import refresh_token_repository
from tests.api_helpers import API, PASSWORD, bearer, cookie_header, refresh_cookie, register


def _claims(**overrides):
    now = int(datetime.now(UTC).timestamp())
    claims = {"sub": str(uuid.uuid4()), "typ": "access", "iat": now, "exp": now + 600}
    claims.update(overrides)
    return claims


def _token(claims, secret=None, algorithm="HS256"):
    return jwt.encode(claims, secret or get_settings().jwt_secret, algorithm=algorithm)


async def _me(client, headers):
    return await client.get(f"{API}/auth/me", headers=headers)


# ---------- registro ----------


async def test_register_creates_the_business_and_its_owner(client):
    owner = await register(client, business_name="Barbería Ñandú")

    body = owner.response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == get_settings().access_token_minutes * 60
    assert body["user"]["role"] == "owner"
    assert body["business"]["name"] == "Barbería Ñandú"
    assert len(body["business"]["code"]) == 6


async def test_register_sets_a_locked_down_refresh_cookie(client):
    owner = await register(client)

    cookie = next(
        h for h in owner.response.headers.get_list("set-cookie") if h.startswith("refresh_token=")
    ).lower()
    assert "httponly" in cookie  # JavaScript no puede leerla
    assert "path=/api/v1/auth" in cookie  # solo viaja a /auth
    assert "samesite=lax" in cookie
    assert "max-age=" in cookie
    assert owner.refresh not in owner.response.text  # nunca en el cuerpo de la respuesta


async def test_register_stores_an_argon2_hash_and_a_hashed_refresh_token(client, maker):
    owner = await register(client)

    async with maker() as s:
        stored = (await s.execute(select(User.password_hash, User.email))).one()
        token_hash = (await s.execute(select(RefreshToken.token_hash))).scalar_one()
    assert stored.password_hash.startswith("$argon2id$")
    assert PASSWORD not in stored.password_hash
    assert stored.email == owner.email.lower()
    assert token_hash == security.hash_refresh_token(owner.refresh)
    assert token_hash != owner.refresh


async def test_the_access_token_leads_to_the_new_user(client):
    owner = await register(client, email="Dueño.Mixto@Example.com")
    body = (await _me(client, owner.headers)).json()
    assert body["user"]["email"] == "dueño.mixto@example.com"
    assert body["business"]["code"] == owner.business_code


async def test_each_registration_gets_its_own_business_code(client):
    codes = {(await register(client)).business_code for _ in range(5)}
    assert len(codes) == 5


async def test_registering_the_same_email_twice_is_a_conflict_ignoring_case(client):
    await register(client, email="ana@example.com")
    response = await client.post(
        f"{API}/auth/register",
        json={"business_name": "Otro local", "email": "ANA@Example.com", "password": PASSWORD},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_in_use"


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"password": "corta"}, "password"),
        ({"password": "x" * 129}, "password"),
        ({"email": "no-es-un-correo"}, "email"),
        ({"business_name": "A"}, "business_name"),
        ({"business_name": "   "}, "business_name"),
    ],
)
async def test_registration_validates_its_input(client, overrides, field):
    payload = {"business_name": "Mi local", "email": "ok@example.com", "password": PASSWORD}
    payload.update(overrides)
    response = await client.post(f"{API}/auth/register", json=payload)
    assert response.status_code == 422
    fields = [e["field"][-1] for e in response.json()["error"]["details"]["errors"]]
    assert field in fields


async def test_a_failed_registration_leaves_no_orphan_business(client, maker):
    await register(client, email="ana@example.com")
    await client.post(
        f"{API}/auth/register",
        json={"business_name": "Huérfano", "email": "ana@example.com", "password": PASSWORD},
    )
    from app.models import Business

    async with maker() as s:
        names = (await s.execute(select(Business.name))).scalars().all()
    assert "Huérfano" not in names


# ---------- login ----------


async def test_login_with_the_right_password(client):
    owner = await register(client)
    response = await client.post(
        f"{API}/auth/login", json={"email": owner.email, "password": owner.password}
    )
    assert response.status_code == 200
    assert (await _me(client, bearer(response.json()["access_token"]))).status_code == 200
    assert refresh_cookie(response) != owner.refresh  # cada sesión tiene su propia cookie


async def test_login_ignores_email_case_and_spaces(client):
    owner = await register(client, email="ana@example.com")
    response = await client.post(
        f"{API}/auth/login", json={"email": "  ANA@example.com ", "password": owner.password}
    )
    assert response.status_code == 200


async def test_wrong_password_and_unknown_email_look_exactly_the_same(client):
    owner = await register(client)
    wrong = await client.post(
        f"{API}/auth/login", json={"email": owner.email, "password": "incorrecta-123"}
    )
    unknown = await client.post(
        f"{API}/auth/login", json={"email": "nadie@example.com", "password": "incorrecta-123"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # no se puede averiguar qué correos existen
    assert wrong.json()["error"]["code"] == "invalid_credentials"
    assert wrong.headers["www-authenticate"] == "Bearer"


async def test_a_disabled_account_cannot_log_in(client, maker):
    owner = await register(client)
    async with maker() as s:
        await s.execute(update(User).values(is_active=False))
        await s.commit()

    good = await client.post(
        f"{API}/auth/login", json={"email": owner.email, "password": owner.password}
    )
    bad = await client.post(
        f"{API}/auth/login", json={"email": owner.email, "password": "incorrecta-123"}
    )
    assert good.status_code == 403
    assert good.json()["error"]["code"] == "account_disabled"
    assert bad.status_code == 401  # sin la contraseña correcta no se revela nada


# ---------- el token de acceso ----------


async def test_missing_token_is_rejected_with_the_standard_challenge(client):
    response = await client.get(f"{API}/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", ["Bearer", "Bearer ", "Basic abc", "Token abc", "abc"])
async def test_malformed_authorization_headers_are_rejected(client, header):
    response = await client.get(f"{API}/auth/me", headers={"Authorization": header})
    assert response.status_code == 401


async def test_garbage_token_is_rejected(client):
    response = await _me(client, bearer("esto.no.es-un-jwt"))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


async def test_expired_token_is_rejected_as_expired(client):
    owner = await register(client)
    past = int(datetime.now(UTC).timestamp()) - 3600
    token = _token(_claims(sub=owner.user_id, iat=past - 600, exp=past))
    response = await _me(client, bearer(token))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


async def test_token_signed_with_a_different_secret_is_rejected(client):
    owner = await register(client)
    forged = _token(_claims(sub=owner.user_id), secret="otra-clave-" * 5)
    assert (await _me(client, bearer(forged))).status_code == 401


async def test_token_with_alg_none_is_rejected(client):
    owner = await register(client)
    unsigned = jwt.encode(_claims(sub=owner.user_id), key="", algorithm="none")
    assert (await _me(client, bearer(unsigned))).status_code == 401


async def test_a_valid_token_for_a_user_that_does_not_exist_is_rejected(client):
    assert (await _me(client, bearer(_token(_claims())))).status_code == 401


async def test_deactivating_a_user_takes_effect_immediately(client, maker):
    owner = await register(client)
    assert (await _me(client, owner.headers)).status_code == 200
    async with maker() as s:
        await s.execute(update(User).values(is_active=False))
        await s.commit()
    # El token sigue sin vencer, pero ya no abre ninguna puerta
    assert (await _me(client, owner.headers)).status_code == 401


async def test_role_comes_from_the_database_not_from_the_token(client, maker):
    owner = await register(client)
    forged = _token({**_claims(sub=owner.user_id), "role": "owner", "business_id": str(uuid.uuid4())})
    body = (await _me(client, bearer(forged))).json()
    assert body["business"]["code"] == owner.business_code  # el negocio sale de la base


# ---------- renovar la sesión ----------


async def test_refresh_rotates_the_token(client):
    owner = await register(client)

    response = await client.post(f"{API}/auth/refresh", headers=cookie_header(owner.refresh))

    assert response.status_code == 200
    new_refresh = refresh_cookie(response)
    assert new_refresh != owner.refresh
    assert (await _me(client, bearer(response.json()["access_token"]))).status_code == 200


async def test_each_refresh_token_works_only_once(client):
    owner = await register(client)
    second = refresh_cookie(
        await client.post(f"{API}/auth/refresh", headers=cookie_header(owner.refresh))
    )
    third = await client.post(f"{API}/auth/refresh", headers=cookie_header(second))
    assert third.status_code == 200


async def test_reusing_an_old_refresh_token_closes_every_session_of_that_user(client):
    owner = await register(client)
    rotated = refresh_cookie(
        await client.post(f"{API}/auth/refresh", headers=cookie_header(owner.refresh))
    )

    replay = await client.post(f"{API}/auth/refresh", headers=cookie_header(owner.refresh))
    legitimate = await client.post(f"{API}/auth/refresh", headers=cookie_header(rotated))

    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_refresh_token"
    # Alerta de robo: hasta el token "bueno" quedó revocado
    assert legitimate.status_code == 401


async def test_reuse_detection_does_not_touch_other_users(client):
    ana = await register(client)
    beto = await register(client)
    await client.post(f"{API}/auth/refresh", headers=cookie_header(ana.refresh))
    await client.post(f"{API}/auth/refresh", headers=cookie_header(ana.refresh))  # replay

    assert (
        await client.post(f"{API}/auth/refresh", headers=cookie_header(beto.refresh))
    ).status_code == 200


async def test_refresh_without_a_cookie_is_rejected(client):
    client.cookies.clear()
    response = await client.post(f"{API}/auth/refresh")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_refresh_token"


async def test_refresh_with_an_invented_token_is_rejected(client):
    response = await client.post(f"{API}/auth/refresh", headers=cookie_header("inventado" * 8))
    assert response.status_code == 401


async def test_an_expired_refresh_token_is_rejected(client, maker):
    owner = await register(client)
    raw, token_hash = security.new_refresh_token()
    async with maker() as s:
        await refresh_token_repository.add(
            s,
            user_id=uuid.UUID(owner.user_id),
            token_hash=token_hash,
            expires_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        await s.commit()
    response = await client.post(f"{API}/auth/refresh", headers=cookie_header(raw))
    assert response.status_code == 401


async def test_refresh_is_refused_for_a_deactivated_user(client, maker):
    owner = await register(client)
    async with maker() as s:
        await s.execute(update(User).values(is_active=False))
        await s.commit()
    response = await client.post(f"{API}/auth/refresh", headers=cookie_header(owner.refresh))
    assert response.status_code == 401


# ---------- cerrar sesión ----------


async def test_logout_revokes_the_session_and_clears_the_cookie(client):
    owner = await register(client)

    response = await client.post(f"{API}/auth/logout", headers=cookie_header(owner.refresh))

    assert response.status_code == 204
    cleared = next(
        h for h in response.headers.get_list("set-cookie") if h.startswith("refresh_token=")
    ).lower()
    assert "max-age=0" in cleared
    after = await client.post(f"{API}/auth/refresh", headers=cookie_header(owner.refresh))
    assert after.status_code == 401


async def test_logout_is_idempotent(client):
    client.cookies.clear()
    assert (await client.post(f"{API}/auth/logout")).status_code == 204
    owner = await register(client)
    for _ in range(2):
        response = await client.post(f"{API}/auth/logout", headers=cookie_header(owner.refresh))
        assert response.status_code == 204


async def test_logout_closes_only_that_session(client):
    owner = await register(client)
    other = await client.post(
        f"{API}/auth/login", json={"email": owner.email, "password": owner.password}
    )
    await client.post(f"{API}/auth/logout", headers=cookie_header(owner.refresh))

    still = await client.post(f"{API}/auth/refresh", headers=cookie_header(refresh_cookie(other)))
    assert still.status_code == 200
    closed = await client.post(f"{API}/auth/refresh", headers=cookie_header(owner.refresh))
    assert closed.status_code == 401


# ---------- límites de intentos ----------


async def test_five_wrong_passwords_lock_that_email_for_a_while(client, rate_limit_on):
    owner = await register(client)
    for _ in range(5):
        wrong = await client.post(
            f"{API}/auth/login", json={"email": owner.email, "password": "incorrecta-123"}
        )
        assert wrong.status_code == 401

    blocked = await client.post(
        f"{API}/auth/login", json={"email": owner.email, "password": owner.password}
    )

    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["retry-after"]) > 0


async def test_a_successful_login_resets_the_failure_count(client, rate_limit_on):
    owner = await register(client)
    credentials = {"email": owner.email, "password": "incorrecta-123"}
    for _ in range(4):
        await client.post(f"{API}/auth/login", json=credentials)
    ok = await client.post(
        f"{API}/auth/login", json={"email": owner.email, "password": owner.password}
    )
    assert ok.status_code == 200
    for _ in range(4):
        again = await client.post(f"{API}/auth/login", json=credentials)
        assert again.status_code == 401


async def test_failures_of_one_email_do_not_lock_another(client, rate_limit_on):
    ana = await register(client)
    beto = await register(client)
    for _ in range(5):
        await client.post(
            f"{API}/auth/login", json={"email": ana.email, "password": "incorrecta-123"}
        )
    ok = await client.post(
        f"{API}/auth/login", json={"email": beto.email, "password": beto.password}
    )
    assert ok.status_code == 200


async def test_login_is_limited_per_ip_too(client, rate_limit_on):
    codes = []
    for i in range(22):
        response = await client.post(
            f"{API}/auth/login", json={"email": f"nadie{i}@example.com", "password": "incorrecta-123"}
        )
        codes.append(response.status_code)
    assert codes[:20] == [401] * 20
    assert codes[20:] == [429, 429]


async def test_registration_is_limited_per_ip(client, rate_limit_on):
    for _ in range(5):
        await register(client)
    response = await client.post(
        f"{API}/auth/register",
        json={"business_name": "Uno más", "email": "uno@example.com", "password": PASSWORD},
    )
    assert response.status_code == 429
    assert "retry-after" in response.headers


async def test_taking_tickets_is_limited_per_ip(client, shop, rate_limit_on):
    codes = []
    for i in range(32):
        response = await client.post(
            f"/api/v1/public/businesses/{shop.code}/tickets",
            json={
                "service_id": str(shop.service_id),
                "client_name": f"Cliente {i}",
                "client_token": f"token-numero-{i:04d}-xxxx",
            },
        )
        codes.append(response.status_code)
    assert codes[:30] == [201] * 30
    assert codes[30:] == [429, 429]