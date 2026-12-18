import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Avg, Count, Max, Q
from django.shortcuts import get_object_or_404, render
from django.urls import path
from django.utils.timezone import now
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response

from .live import notify
from .models import Device, Reading
from .partitions import month


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


class Sensor(serializers.ModelSerializer):
    limit = serializers.FloatField(min_value=-100, max_value=200)

    class Meta:
        model = Device
        fields = ["id", "name", "limit"]


class Sample(serializers.Serializer):
    at = serializers.DateTimeField()
    value = serializers.FloatField(min_value=-100, max_value=200)

    def validate_at(self, v):
        if not month(-2) <= v <= now() + timedelta(minutes=5):
            raise serializers.ValidationError("Outside retention or clock tolerance")
        return v


class Batch(serializers.Serializer):
    samples = Sample(many=True, min_length=1, max_length=1000)


@extend_schema(methods=["GET"], responses=Sensor(many=True))
@extend_schema(methods=["POST"], request=Sensor, responses={201: Sensor})
@api_view(["GET", "POST"])
def devices(request):
    if request.method == "GET":
        return Response(Sensor(request.user.device_set.all(), many=True).data)
    form = Sensor(data=request.data)
    form.is_valid(raise_exception=True)
    key = secrets.token_urlsafe(32)
    form.save(owner=request.user, digest=digest(key))
    return Response({**form.data, "key": key}, 201)


@transaction.atomic
def record(device, rows):
    saved = Reading.objects.bulk_create(
        [Reading(device=device, alarm=r["value"] > device.limit, **r) for r in rows],
        ignore_conflicts=True,
    )
    notify(device.owner_id)
    return len(saved)


@extend_schema(
    request=Batch,
    responses={202: dict},
    parameters=[
        OpenApiParameter("X-Device-Key", str, location="header", required=True)
    ],
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([])
def ingest(request):
    d = Device.objects.filter(
        digest=digest(request.headers.get("X-Device-Key", ""))
    ).first()
    if not d:
        return Response({"detail": "Invalid device key"}, 403)
    b = Batch(data=request.data)
    b.is_valid(raise_exception=True)
    return Response({"submitted": record(d, b.validated_data["samples"])}, 202)


def history(d, hours):
    return d.readings.filter(at__gte=now() - timedelta(hours=hours), at__lte=now())


@extend_schema(methods=["PATCH"], request=Sensor, responses=Sensor)
@extend_schema(
    methods=["GET"], responses=dict, parameters=[OpenApiParameter("hours", int)]
)
@api_view(["GET", "PATCH"])
def detail(request, pk: int):
    d = get_object_or_404(request.user.device_set, pk=pk)
    if request.method == "PATCH":
        s = Sensor(d, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)
    h = serializers.IntegerField(min_value=1, max_value=1440).run_validation(
        request.GET.get("hours", 24)
    )
    qs = history(d, h)
    return Response(
        {
            "stats": stats(qs),
            "latest": list(qs.order_by("-at").values("at", "value", "alarm")[:500]),
        }
    )


def stats(qs):
    return qs.aggregate(
        mean=Avg("value"),
        peak=Max("value"),
        total=Count("at"),
        alerts=Count("at", filter=Q(alarm=True)),
    )


@login_required
def home(request):
    devices = list(request.user.device_set.order_by("name"))
    d = next(
        (x for x in devices if str(x.pk) == request.GET.get("id")),
        devices[0] if devices else None,
    )
    h = (
        int(request.GET.get("hours", "24"))
        if request.GET.get("hours") in ("6", "24", "48")
        else 24
    )
    context = dict(devices=devices, d=d, h=h)
    if d:
        qs = history(d, h)
        rows = list(qs.order_by("-at")[:250])
        context.update(
            stats(qs),
            rows=rows[:6],
            series=[[r.at.isoformat(), r.value] for r in reversed(rows)],
        )
    return render(request, "home.html", context)


routes = [
    path("api/devices/", devices),
    path("api/devices/<int:pk>/", detail),
    path("api/ingest/", ingest),
]
