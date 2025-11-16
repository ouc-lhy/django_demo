from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate
import re


class CustomUserCreationForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入有效的邮箱地址',
            'id': 'email_input'
        })
    )
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '只能包含数字,字母,下划线（3-20个字符）',
            'minlength': '3',
            'maxlength': '20'
        })
    )
    password1 = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入密码（至少8个字符）',
            'minlength': '8'
        }),
        help_text="密码必须包含至少8个字符，且不能全是数字。"
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '请再次输入密码'
        })
    )
    verification_code = forms.CharField(
        required=False,
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入6位验证码',
            'id': 'verification_code_input',
            'pattern': '[0-9]{6}',
            'title': '请输入6位数字验证码'
        }),
        help_text="请输入发送到您邮箱的6位数字验证码。"
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2', 'verification_code')

    def clean_email(self):
        email = self.cleaned_data.get('email').strip().lower()
        if not email:
            raise ValidationError('邮箱地址不能为空')

        # 邮箱格式验证
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, email):
            raise ValidationError('请输入有效的邮箱地址')

        # 检查邮箱是否已被注册
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('该邮箱已被注册')

        return email

    def clean_username(self):
        username = self.cleaned_data.get('username').strip()
        if not username:
            raise ValidationError('用户名不能为空')

        if len(username) < 3:
            raise ValidationError('用户名至少需要3个字符')

        if len(username) > 20:
            raise ValidationError('用户名不能超过20个字符')

        # 用户名格式验证（只允许字母、数字、下划线）
        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            raise ValidationError('用户名只能包含字母、数字和下划线')

        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('该用户名已被使用')

        return username

    def clean_verification_code(self):
        verification_code = self.cleaned_data.get('verification_code', '').strip()
        if verification_code:
            if not verification_code.isdigit() or len(verification_code) != 6:
                raise ValidationError('验证码必须是6位数字')
        return verification_code

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            raise ValidationError({'password2': '两次输入的密码不一致'})

        if password1 and password1.isdigit():
            raise ValidationError({'password1': '密码不能全是数字'})

        return cleaned_data


class CustomAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入用户名或邮箱',
            'autofocus': True
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入密码'
        })
    )
    # 添加图片验证码字段
    captcha = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入图片验证码',
            'autocomplete': 'off'
        }),
        error_messages={'required': '请输入图片验证码'}
    )

    error_messages = {
        'invalid_login': '用户名/邮箱或密码错误',
        'inactive': '账户已被禁用，请联系管理员。',
        'invalid_captcha': '验证码错误',
    }

    def clean_username(self):
        """允许用户名或邮箱格式"""
        username = self.cleaned_data.get('username')
        if not username:
            raise ValidationError('请输入用户名或邮箱')
        return username

    def clean_captcha(self):
        """验证图片验证码"""
        captcha = self.cleaned_data.get('captcha', '').strip()
        if not captcha:
            raise ValidationError('请输入图片验证码')

        # 从session中获取验证码
        stored_captcha = self.request.session.get('login_captcha')
        if not stored_captcha:
            raise ValidationError('验证码已过期，请刷新重试')

        if captcha.lower() != stored_captcha.lower():
            raise ValidationError('验证码错误')

        return captcha

    def clean(self):
        # 先验证验证码
        captcha = self.cleaned_data.get('captcha')
        if captcha and self.errors.get('captcha'):
            # 如果验证码有错误，直接返回，不进行后续认证
            return self.cleaned_data

        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username is not None and password:
            # 首先尝试用用户名认证
            self.user_cache = authenticate(self.request, username=username, password=password)

            # 如果用户名认证失败，尝试用邮箱认证
            if self.user_cache is None:
                try:
                    # 查找邮箱对应的用户
                    user_by_email = User.objects.get(email=username)
                    self.user_cache = authenticate(self.request, username=user_by_email.username, password=password)
                except User.DoesNotExist:
                    pass

            if self.user_cache is None:
                raise self.get_invalid_login_error()
            else:
                self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


class EmailCodeAuthenticationForm(forms.Form):
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入用户名或邮箱',
            'autofocus': True
        })
    )
    verification_code = forms.CharField(
        max_length=6,
        min_length=6,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '请输入6位验证码',
            'pattern': '[0-9]{6}',
            'title': '请输入6位数字验证码'
        }),
        help_text="请输入发送到您邮箱的6位数字验证码。"
    )

    error_messages = {
        'invalid_login': '验证码错误或已过期',
        'inactive': '账户已被禁用，请联系管理员。',
    }

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if not username:
            raise ValidationError('请输入用户名或邮箱')
        return username

    def clean_verification_code(self):
        verification_code = self.cleaned_data.get('verification_code', '').strip()
        if not verification_code:
            raise ValidationError('验证码不能为空')
        if not verification_code.isdigit() or len(verification_code) != 6:
            raise ValidationError('验证码必须是6位数字')
        return verification_code