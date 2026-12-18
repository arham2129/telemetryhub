from django.contrib.auth.models import User
from django.db import models


class Device(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=64)
    digest = models.CharField(max_length=64, unique=True)
    limit = models.FloatField(default=8)

    def __str__(self):
        return self.name


class Reading(models.Model):
    device = models.ForeignKey(
        Device, on_delete=models.CASCADE, related_name="readings"
    )
    at = models.DateTimeField()
    pk = models.CompositePrimaryKey("device_id", "at")
    value = models.FloatField()
    alarm = models.BooleanField()

    class Meta:
        managed = False
        db_table = "samples"
