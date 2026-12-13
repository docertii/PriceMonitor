from pathlib import Path
import secrets
BASE_DIR=Path(__file__).resolve().parent.parent
RUNTIME_DIR=BASE_DIR/'runtime'
RUNTIME_DIR.mkdir(exist_ok=True)
key=RUNTIME_DIR/'secret.key'
if not key.exists():
    try:
        with key.open('x') as stream:stream.write(secrets.token_urlsafe(50))
    except FileExistsError:pass
SECRET_KEY=key.read_text().strip()
DEBUG=False
ALLOWED_HOSTS=['127.0.0.1','localhost','[::1]']
INSTALLED_APPS=['django.contrib.contenttypes','django.contrib.staticfiles','prices']
MIDDLEWARE=['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF='config.urls'
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.messages.context_processors.messages']}}]
DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':RUNTIME_DIR/'prices.sqlite3','OPTIONS':{'timeout':20}}}
SESSION_ENGINE='django.contrib.sessions.backends.signed_cookies'
MESSAGE_STORAGE='django.contrib.messages.storage.session.SessionStorage'
LANGUAGE_CODE='ru-ru'
TIME_ZONE='Asia/Yekaterinburg'
USE_TZ=True
STATIC_URL='/static/'
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
WSGI_APPLICATION='config.wsgi.application'
COLLECT_TIMEOUT=20
COLLECT_DELAY=1.5
MAX_PAGE_BYTES=5*1024*1024
COLLECT_USER_AGENT='PriceMonitorLab/1.0 (educational price comparison)'
LOGGING={'version':1,'disable_existing_loggers':False,'handlers':{'collection':{'class':'logging.handlers.RotatingFileHandler','filename':RUNTIME_DIR/'collection.log','maxBytes':1048576,'backupCount':3,'encoding':'utf-8','formatter':'standard'}},'formatters':{'standard':{'format':'{asctime} {levelname} {message}','style':'{'}},'loggers':{'prices':{'handlers':['collection'],'level':'INFO','propagate':False}}}
