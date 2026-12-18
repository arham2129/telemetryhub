import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


@pytest.fixture
def api():
    call_command("seed")
    c = APIClient()
    c.force_login(User.objects.get(username="demo"))
    return c


def test_dashboard(api):
    assert api.get("/").status_code == 200
    api.logout()
    assert api.get("/").status_code == 302


def test_token(api):
    api.logout()
    r = api.post("/api/token/", dict(username="demo", password="demo-local"))
    assert r.status_code == 200
    api.credentials(HTTP_AUTHORIZATION="Bearer " + r.data["access"])
    assert api.get(ENDPOINT).status_code == 200


def test_private():
    assert APIClient().get(ENDPOINT).status_code == 401


from django.utils.timezone import now

from .models import Device, Reading
from .partitions import month, rotate

ENDPOINT = "/api/devices/"


def test_ingest_retry(api):
    d = api.post(ENDPOINT, {"name": "Probe", "limit": 4}).data
    data = {"samples": [{"at": now().isoformat(), "value": 6}]}
    api.logout()
    for _ in range(2):
        assert (
            api.post(
                "/api/ingest/", data, format="json", HTTP_X_DEVICE_KEY=d["key"]
            ).status_code
            == 202
        )
    assert Reading.objects.filter(device_id=d["id"], alarm=True).count() == 1


@pytest.mark.parametrize(
    "samples",
    [
        [],
        [{"value": 999, "at": now()}],
        [{"value": 1, "at": month(-3)}],
        [{"value": 2, "at": month(2)}],
    ],
)
def test_reject(api, samples):
    key = api.post(ENDPOINT, {"name": "x", "limit": 3}).data["key"]
    assert (
        api.post(
            "/api/ingest/", dict(samples=samples), format="json", HTTP_X_DEVICE_KEY=key
        ).status_code
        == 400
    )


def test_key(api):
    assert api.post("/api/ingest/").status_code == 403
    assert "digest" not in api.get(ENDPOINT).data[0]


def test_boundary(api):
    path = ENDPOINT + str(Device.objects.first().pk) + "/"
    assert api.get(path).data["stats"]["total"] > 0
    assert api.patch(path, {"limit": 4}).status_code == 200
    api.force_login(User.objects.create(username="other"))
    assert api.get(path).status_code == 404


def test_pruning():
    rotate()
    plan = Reading.objects.filter(at__gte=month(), at__lt=month(1)).explain()
    assert month().strftime("samples_%Y%m") in plan
    assert month(-1).strftime("samples_%Y%m") not in plan


def test_socket(api):
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer
    from channels.testing import WebsocketCommunicator
    from django.contrib.auth.models import AnonymousUser

    from .live import Updates

    user = User.objects.get(username="demo")

    async def run():
        for actor in (AnonymousUser(), user):
            ws = WebsocketCommunicator(Updates.as_asgi(), "/ws/")
            ws.scope["user"] = actor
            assert (await ws.connect())[0] == actor.is_authenticated
            if actor.is_authenticated:
                await get_channel_layer().group_send(
                    "user." + str(user.id), {"type": "changed"}
                )
                assert await ws.receive_json_from() == {"refresh": True}
            await ws.disconnect()

    async_to_sync(run)()
