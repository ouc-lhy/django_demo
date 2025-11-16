from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
import random


class EmailVerification(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    verification_code = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_verified = models.BooleanField(default=False)

    def is_code_expired(self):
        """检查验证码是否过期"""
        expiration_time = self.created_at + timedelta(minutes=10)
        return timezone.now() > expiration_time

    def generate_new_code(self):
        """生成新的验证码"""
        self.verification_code = str(random.randint(100000, 999999))
        self.created_at = timezone.now()
        self.save()
        return self.verification_code

    def __str__(self):
        return f"{self.user.username} - {self.verification_code}"


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    email_verified = models.BooleanField(default=False)

    def __str__(self):
        return self.user.username