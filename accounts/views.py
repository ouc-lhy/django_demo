from django.shortcuts import render, redirect
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.http import HttpResponse, JsonResponse
from .forms import CustomUserCreationForm, CustomAuthenticationForm, EmailCodeAuthenticationForm
from .models import EmailVerification, UserProfile
import random
import json
import string
from io import BytesIO
from django.core.cache import cache
from PIL import Image, ImageDraw, ImageFont
import base64


def generate_captcha():
    """生成图片验证码"""
    # 生成4位随机字符（数字和字母）
    characters = string.ascii_letters + string.digits
    captcha_text = ''.join(random.choices(characters, k=4))

    # 创建图片
    width, height = 120, 40
    image = Image.new('RGB', (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(image)

    # 添加干扰线
    for i in range(5):
        x1 = random.randint(0, width)
        y1 = random.randint(0, height)
        x2 = random.randint(0, width)
        y2 = random.randint(0, height)
        draw.line([(x1, y1), (x2, y2)], fill=(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)),
                  width=1)

    # 添加干扰点
    for i in range(100):
        x = random.randint(0, width)
        y = random.randint(0, height)
        draw.point((x, y), fill=(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)))

    # 添加文字（简化版本，实际项目中可以使用字体文件）
    font_size = 24
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except:
        font = ImageFont.load_default()

    text_width = draw.textlength(captcha_text, font=font)
    x = (width - text_width) / 2
    y = (height - font_size) / 2

    # 为每个字符添加随机颜色和轻微扭曲
    for i, char in enumerate(captcha_text):
        char_color = (random.randint(0, 128), random.randint(0, 128), random.randint(0, 128))
        draw.text((x + i * (text_width / len(captcha_text)), y + random.randint(-3, 3)),
                  char, fill=char_color, font=font)

    # 转换为base64
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    captcha_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

    return captcha_text, captcha_base64


def captcha_view(request):
    """生成验证码图片"""
    captcha_text, captcha_base64 = generate_captcha()

    # 存储到session，5分钟过期
    request.session['login_captcha'] = captcha_text
    request.session.set_expiry(300)

    return JsonResponse({
        'captcha_image': f'data:image/png;base64,{captcha_base64}',
        'captcha_key': 'login_captcha'
    })


def send_verification_code(email, code, username=None):
    """发送验证码邮件 - 优化版"""
    subject = '您的邮箱验证码 - 用户认证系统'

    if username:
        greeting = f"尊敬的 {username}，"
    else:
        greeting = "您好，"

    message = f"""
{greeting}

感谢您注册我们的网站！

您的验证码是：{code}

此验证码10分钟内有效，请尽快完成注册。

如果您没有进行注册操作，请忽略此邮件。

谢谢！
用户认证系统
    """

    try:
        result = send_mail(
            subject=subject,
            message=message.strip(),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
        return result == 1  # 返回布尔值表示是否成功
    except Exception as e:
        print(f"邮件发送错误: {str(e)}")
        return False


def send_login_verification_code(email, code, username=None):
    """发送登录验证码邮件"""
    subject = '您的登录验证码 - 用户认证系统'

    if username:
        greeting = f"尊敬的 {username}，"
    else:
        greeting = "您好，"

    message = f"""
{greeting}

您正在尝试登录用户认证系统。

您的登录验证码是：{code}

此验证码10分钟内有效，请尽快使用。

如果您没有进行登录操作，请忽略此邮件。

谢谢！
用户认证系统
    """

    try:
        result = send_mail(
            subject=subject,
            message=message.strip(),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
        return result == 1
    except Exception as e:
        print(f"登录验证码邮件发送错误: {str(e)}")
        return False


def validate_registration_data(username, email):
    """验证注册数据的通用函数"""
    errors = []

    if not username or not email:
        errors.append('请填写完整的用户名和邮箱地址')
        return False, errors

    if User.objects.filter(username=username).exists():
        errors.append('该用户名已被使用')

    if User.objects.filter(email=email).exists():
        errors.append('该邮箱已被注册')

    return len(errors) == 0, errors


@require_http_methods(["GET", "POST"])
def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    verification_sent = False
    user_email = ""
    countdown_time = 0
    form = CustomUserCreationForm()

    if request.method == 'POST':
        # 获取验证码请求
        if 'get_verification_code' in request.POST:
            email = request.POST.get('email', '').strip()
            username = request.POST.get('username', '').strip()

            # 验证数据
            is_valid, validation_errors = validate_registration_data(username, email)

            if not is_valid:
                for error in validation_errors:
                    messages.error(request, error)
            else:
                # 生成验证码
                verification_code = str(random.randint(100000, 999999))

                # 保存到session
                request.session['pending_registration'] = {
                    'username': username,
                    'email': email,
                    'verification_code': verification_code,
                    'code_sent_at': timezone.now().isoformat(),
                    'attempts': 0  # 验证尝试次数
                }

                # 发送验证码
                if send_verification_code(email, verification_code, username):
                    verification_sent = True
                    user_email = email
                    countdown_time = 60
                    messages.success(request, f'验证码已发送到 {email}，请查收。')
                else:
                    messages.error(request, '验证码发送失败，请检查邮箱地址或稍后重试。')

            # 保持表单数据
            form = CustomUserCreationForm(initial={
                'username': username,
                'email': email
            })

        # 完成注册请求
        elif 'complete_registration' in request.POST:
            form = CustomUserCreationForm(request.POST)
            if form.is_valid():
                entered_code = form.cleaned_data.get('verification_code', '').strip()
                password1 = form.cleaned_data.get('password1')
                pending_data = request.session.get('pending_registration')

                if not pending_data:
                    messages.error(request, '会话已过期，请重新获取验证码。')
                    return redirect('register')

                # 检查验证码是否过期
                code_sent_at = timezone.datetime.fromisoformat(pending_data['code_sent_at'])
                if timezone.now() > code_sent_at + timezone.timedelta(minutes=10):
                    messages.error(request, '验证码已过期，请重新获取。')
                    request.session.pop('pending_registration', None)
                    return redirect('register')

                # 检查尝试次数
                if pending_data.get('attempts', 0) >= 5:
                    messages.error(request, '验证失败次数过多，请重新获取验证码。')
                    request.session.pop('pending_registration', None)
                    return redirect('register')

                # 验证验证码
                if entered_code == pending_data['verification_code']:
                    try:
                        # 创建用户
                        user = User.objects.create_user(
                            username=pending_data['username'],
                            email=pending_data['email'],
                            password=password1
                        )

                        # 创建验证记录和用户档案
                        EmailVerification.objects.create(
                            user=user,
                            verification_code=pending_data['verification_code'],
                            is_verified=True
                        )
                        UserProfile.objects.create(user=user, email_verified=True)

                        # 清除session
                        request.session.pop('pending_registration', None)

                        messages.success(request, '注册成功！您现在可以登录了。')
                        return redirect('login')

                    except Exception as e:
                        messages.error(request, '注册过程中出现错误，请稍后重试。')
                        print(f"用户创建错误: {str(e)}")
                else:
                    # 增加尝试次数
                    pending_data['attempts'] = pending_data.get('attempts', 0) + 1
                    request.session['pending_registration'] = pending_data

                    remaining_attempts = 5 - pending_data['attempts']
                    messages.error(request, f'验证码错误，还剩{remaining_attempts}次尝试机会。')

                    verification_sent = True
                    user_email = pending_data['email']

                    # 保持表单数据
                    form = CustomUserCreationForm(initial={
                        'username': pending_data['username'],
                        'email': pending_data['email'],
                        'verification_code': entered_code
                    })
            else:
                # 表单验证失败
                pending_data = request.session.get('pending_registration')
                if pending_data:
                    verification_sent = True
                    user_email = pending_data['email']

    # 检查session中是否有待处理的验证
    pending_data = request.session.get('pending_registration')
    if pending_data and not verification_sent:
        # 检查是否过期
        code_sent_at = timezone.datetime.fromisoformat(pending_data['code_sent_at'])
        if timezone.now() <= code_sent_at + timezone.timedelta(minutes=10):
            verification_sent = True
            user_email = pending_data['email']
        else:
            # 清除过期的session
            request.session.pop('pending_registration', None)

    return render(request, 'accounts/register.html', {
        'form': form,
        'verification_sent': verification_sent,
        'user_email': user_email,
        'countdown_time': countdown_time
    })


@require_http_methods(["POST"])
def resend_verification_code_view(request):
    """重新发送验证码"""
    pending_data = request.session.get('pending_registration')

    if not pending_data:
        messages.error(request, '会话已过期，请重新注册。')
        return redirect('register')

    # 生成新验证码
    new_code = str(random.randint(100000, 999999))
    pending_data['verification_code'] = new_code
    pending_data['code_sent_at'] = timezone.now().isoformat()
    pending_data['attempts'] = 0  # 重置尝试次数
    request.session['pending_registration'] = pending_data

    # 重新发送
    if send_verification_code(pending_data['email'], new_code, pending_data['username']):
        messages.success(request, f'新的验证码已发送到 {pending_data["email"]}。')
    else:
        messages.error(request, '验证码发送失败，请稍后重试。')

    return redirect('register')


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = CustomAuthenticationForm(request, data=request.POST)

        if form.is_valid():
            user = form.get_user()

            if user is not None and user.is_active:
                # 检查邮箱验证状态
                try:
                    profile = UserProfile.objects.get(user=user)
                    if not profile.email_verified:
                        messages.warning(request, '您的邮箱尚未验证，部分功能可能受限。')
                except UserProfile.DoesNotExist:
                    # 如果用户档案不存在，创建一个
                    UserProfile.objects.create(user=user)
                    messages.info(request, '欢迎首次登录！')

                # 登录成功后清除验证码session
                if 'login_captcha' in request.session:
                    del request.session['login_captcha']

                login(request, user)
                messages.success(request, f'欢迎回来，{user.username}！')
                next_url = request.GET.get('next', 'dashboard')
                return redirect(next_url)
        else:
            # 让表单的错误消息通过messages显示
            for error in form.errors.get('__all__', []):
                messages.error(request, error)
    else:
        form = CustomAuthenticationForm()

    return render(request, 'accounts/login.html', {'form': form})


@require_http_methods(["GET", "POST"])
def login_with_code_view(request):
    """验证码登录视图"""
    if request.user.is_authenticated:
        return redirect('dashboard')

    verification_sent = False
    user_email = ""
    countdown_time = 0
    form = EmailCodeAuthenticationForm()

    if request.method == 'POST':
        # 获取验证码请求
        if 'get_verification_code' in request.POST:
            username = request.POST.get('username', '').strip()

            if not username:
                messages.error(request, '请输入用户名或邮箱')
            else:
                # 查找用户
                user = None
                try:
                    # 先尝试按用户名查找
                    user = User.objects.get(username=username)
                except User.DoesNotExist:
                    try:
                        # 再尝试按邮箱查找
                        user = User.objects.get(email=username)
                    except User.DoesNotExist:
                        messages.error(request, '用户不存在')

                if user:
                    # 生成验证码
                    verification_code = str(random.randint(100000, 999999))

                    # 保存到session
                    request.session['pending_login'] = {
                        'user_id': user.id,
                        'verification_code': verification_code,
                        'code_sent_at': timezone.now().isoformat(),
                        'attempts': 0
                    }

                    # 发送验证码
                    if send_login_verification_code(user.email, verification_code, user.username):
                        verification_sent = True
                        user_email = user.email
                        countdown_time = 60
                        messages.success(request, f'验证码已发送到 {user.email}，请查收。')
                    else:
                        messages.error(request, '验证码发送失败，请稍后重试。')

            # 保持表单数据
            form = EmailCodeAuthenticationForm(initial={'username': username})

        # 完成登录请求
        elif 'complete_login' in request.POST:
            form = EmailCodeAuthenticationForm(request.POST)
            if form.is_valid():
                entered_code = form.cleaned_data.get('verification_code', '').strip()
                username = form.cleaned_data.get('username')
                pending_data = request.session.get('pending_login')

                if not pending_data:
                    messages.error(request, '会话已过期，请重新获取验证码。')
                    return redirect('login_with_code')

                # 检查验证码是否过期
                code_sent_at = timezone.datetime.fromisoformat(pending_data['code_sent_at'])
                if timezone.now() > code_sent_at + timezone.timedelta(minutes=10):
                    messages.error(request, '验证码已过期，请重新获取。')
                    request.session.pop('pending_login', None)
                    return redirect('login_with_code')

                # 检查尝试次数
                if pending_data.get('attempts', 0) >= 5:
                    messages.error(request, '验证失败次数过多，请重新获取验证码。')
                    request.session.pop('pending_login', None)
                    return redirect('login_with_code')

                # 验证验证码
                if entered_code == pending_data['verification_code']:
                    try:
                        user = User.objects.get(id=pending_data['user_id'])

                        # 检查用户状态
                        if not user.is_active:
                            messages.error(request, '账户已被禁用，请联系管理员。')
                            return redirect('login_with_code')

                        # 登录用户
                        login(request, user)

                        # 清除session
                        request.session.pop('pending_login', None)

                        messages.success(request, f'欢迎回来，{user.username}！')
                        next_url = request.GET.get('next', 'dashboard')
                        return redirect(next_url)

                    except User.DoesNotExist:
                        messages.error(request, '用户不存在')
                else:
                    # 增加尝试次数
                    pending_data['attempts'] = pending_data.get('attempts', 0) + 1
                    request.session['pending_login'] = pending_data

                    remaining_attempts = 5 - pending_data['attempts']
                    messages.error(request, f'验证码错误，还剩{remaining_attempts}次尝试机会。')

                    verification_sent = True
                    try:
                        user = User.objects.get(id=pending_data['user_id'])
                        user_email = user.email
                    except User.DoesNotExist:
                        pass

                    # 保持表单数据
                    form = EmailCodeAuthenticationForm(initial={
                        'username': username,
                        'verification_code': entered_code
                    })
            else:
                # 表单验证失败
                pending_data = request.session.get('pending_login')
                if pending_data:
                    verification_sent = True
                    try:
                        user = User.objects.get(id=pending_data['user_id'])
                        user_email = user.email
                    except User.DoesNotExist:
                        pass

    # 检查session中是否有待处理的登录验证
    pending_data = request.session.get('pending_login')
    if pending_data and not verification_sent:
        # 检查是否过期
        code_sent_at = timezone.datetime.fromisoformat(pending_data['code_sent_at'])
        if timezone.now() <= code_sent_at + timezone.timedelta(minutes=10):
            verification_sent = True
            try:
                user = User.objects.get(id=pending_data['user_id'])
                user_email = user.email
            except User.DoesNotExist:
                pass
        else:
            # 清除过期的session
            request.session.pop('pending_login', None)

    return render(request, 'accounts/login_with_code.html', {
        'form': form,
        'verification_sent': verification_sent,
        'user_email': user_email,
        'countdown_time': countdown_time
    })


@login_required
def dashboard_view(request):
    """用户仪表盘"""
    try:
        profile = UserProfile.objects.get(user=request.user)
        email_verified = profile.email_verified
    except UserProfile.DoesNotExist:
        # 如果用户档案不存在，创建一個
        profile = UserProfile.objects.create(user=request.user)
        email_verified = False

    # 获取用户统计信息
    user_stats = {
        'joined_days': (timezone.now() - request.user.date_joined).days,
        'login_count': getattr(request.user, 'login_count', 0),  # 如果需要可以扩展用户模型
    }

    return render(request, 'accounts/dashboard.html', {
        'email_verified': email_verified,
        'user_stats': user_stats
    })


def logout_view(request):
    """退出登录"""
    if request.user.is_authenticated:
        logout(request)
        messages.info(request, '您已成功退出登录。')
    return redirect('login')