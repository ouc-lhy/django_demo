# 用户认证系统（Django）

一个基于 Django 的用户认证示例项目，支持邮箱验证码注册、密码登录、验证码登录、用户仪表盘等功能，集成图片验证码与邮件服务，适用于学习 Web 开发与安全实践。

## 运行项目

1. 安装依赖：  
   ```bash
   pip install django pillow
   ```

2. 迁移数据库：  
   ```bash
   python manage.py migrate
   ```

3. 启动开发服务器：  
   ```bash
   python manage.py runserver
   ```

访问 `http://127.0.0.1:8000` 即可查看应用。

## 配置发件邮箱

编辑 `myproject/settings.py`，修改以下两项：

```python
EMAIL_HOST_USER = 'your_email@example.com'      # 发件人邮箱地址（需开启 SMTP 服务）
EMAIL_HOST_PASSWORD = 'your_smtp_auth_code'     # 邮箱的 SMTP 授权码
DEFAULT_FROM_EMAIL = 'your_email@example.com'   # 默认发件人显示地址（通常与 EMAIL_HOST_USER 一致）
```

> **注意**：需在邮箱服务商（如 163、QQ、Gmail）中**开启 SMTP 服务**，并使用**授权码**（非登