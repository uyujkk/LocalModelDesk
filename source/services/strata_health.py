"""Direct Strata health probe. Only a refused connection means offline."""
from http.client import HTTPException
import json
import urllib.error
import urllib.request

from i18n import tr
from . import ControlError


def local_opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def read_health(opener, url: str) -> dict | None:
    try:
        with opener.open(url.rstrip("/") + "/health", timeout=4) as response:
            result = json.load(response)
        if not isinstance(result, dict):
            raise ControlError(tr('8080 接口返回的不是预期的服务状态。'))
        return result
    except urllib.error.HTTPError as exc:
        raise ControlError(tr('8080 状态接口返回 HTTP {0}，未按离线服务处理。', exc.code)) from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, ConnectionRefusedError):
            return None
        raise ControlError(tr('Strata 状态暂时不可读：{0}', exc.reason)) from exc
    except ConnectionRefusedError:
        return None
    except (OSError, HTTPException) as exc:
        raise ControlError(tr('Strata 状态暂时不可读：{0}', exc)) from exc
    except ValueError as exc:
        raise ControlError(tr('8080 接口返回了无法解析的状态，未操作该服务。')) from exc
