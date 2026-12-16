import os
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
env_file = BASE_DIR / '.env'
if env_file.exists():
    environ.Env.read_env(env_file)

DJANGO_ENV = env('DJANGO_ENV', default=os.environ.get('DJANGO_ENV', 'production')).lower()

if DJANGO_ENV in ('development', 'dev', 'local', 'test'):
    from .dev import *  # noqa: F401, F403
else:
    from .prod import *  # noqa: F401, F403
