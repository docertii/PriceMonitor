from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.robotparser import RobotFileParser
import ipaddress
import socket
from django.conf import settings
from .catalog import STORES


class FetchError(ValueError):
    pass


def validate_url(url, domain, resolve=False):
    try:
        parsed = urlsplit(url)
        hosts = {domain, 'www.' + domain}
        if domain not in {d for _, d in STORES} or parsed.scheme != 'https' or parsed.hostname not in hosts:
            raise ValueError()
        if parsed.username or parsed.password or parsed.port not in (None, 443) or parsed.query or parsed.fragment:
            raise ValueError()
        if resolve:
            addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
                raise ValueError()
        return url
    except (ValueError, OSError):
        raise FetchError('Нужна HTTPS-ссылка на выбранный магазин без параметров, авторизации и нестандартного порта.') from None


class StoreRedirect(HTTPRedirectHandler):
    def __init__(self, domain):
        self.domain = domain

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl, self.domain, resolve=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, domain, limit=None):
    validate_url(url, domain, resolve=True)
    limit = limit or settings.MAX_PAGE_BYTES
    req = Request(url, headers={'User-Agent': settings.COLLECT_USER_AGENT, 'Accept': 'text/html,text/plain;q=0.9'})
    try:
        with build_opener(StoreRedirect(domain)).open(req, timeout=settings.COLLECT_TIMEOUT) as response:
            content_type = response.headers.get_content_type()
            if content_type not in ('text/html', 'text/plain', 'application/xhtml+xml'):
                raise FetchError('Магазин вернул не HTML-страницу.')
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise FetchError('Страница превышает допустимый размер.')
            encoding = response.headers.get_content_charset() or 'utf-8'
            try:
                html = raw.decode(encoding)
            except (UnicodeError, LookupError):
                html = raw.decode('utf-8', errors='replace')
            return html, raw
    except HTTPError as error:
        raise FetchError(f'HTTP {error.code}: магазин не выдал страницу. Защита и ограничения не обходятся.') from None
    except (URLError, OSError):
        raise FetchError('Сетевая ошибка или тайм-аут при обращении к магазину.') from None


class ShopFetcher:
    def __init__(self):
        self.robots = {}

    def fetch(self, url, domain):
        if domain not in self.robots:
            try:
                text, _ = download('https://' + domain + '/robots.txt', domain, 256 * 1024)
                policy = RobotFileParser()
                policy.parse(text.splitlines())
                self.robots[domain] = policy
            except FetchError as error:
                # Conservative: inability to read policy is recorded, not silently ignored.
                self.robots[domain] = error
        policy = self.robots[domain]
        if isinstance(policy, FetchError):
            raise FetchError('Не удалось проверить robots.txt; магазин пропущен.')
        if not policy.can_fetch(settings.COLLECT_USER_AGENT, url):
            raise FetchError('Путь запрещён для автоматического сбора в robots.txt.')
        return download(url, domain)
