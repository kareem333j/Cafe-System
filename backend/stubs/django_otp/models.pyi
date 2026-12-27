from django.contrib.auth.models import User
from django.db import models

class DeviceManager(models.Manager["Device"]): ...

class Device(models.Model):
    user: User
    confirmed: bool
    def verify_token(self, token: str) -> bool: ...
    class Meta:
        abstract = True

class ThrottlingMixin(models.Model):
    class Meta:
        abstract = True

class TimestampMixin(models.Model):
    class Meta:
        abstract = True
