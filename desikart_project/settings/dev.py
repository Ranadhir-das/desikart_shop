from .base import *  # noqa: F401, F403

DEBUG = env.bool('DEBUG', default=True)

SECRET_KEY = env('SECRET_KEY', default='dev-only-local-fallback-key-never-use-in-prod-change-me')

ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['127.0.0.1', 'localhost', 'testserver'])

CSRF_TRUSTED_ORIGINS = env.list(
    'CSRF_TRUSTED_ORIGINS',
    default=['http://127.0.0.1:8000', 'http://localhost:8000'],
)

SITE_URL = env('SITE_URL', default='http://127.0.0.1:8000').rstrip('/')
