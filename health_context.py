"""读取行动教练所需的最小 Garmin 上下文，不保存原始健康档案。"""

import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class HealthContextClient:
    """从受限的 health.tmqx.cn 上游读取短时缓存的睡眠与运动摘要。"""

    def __init__(self, url=None, api_key=None, cache_seconds=300):
        self.url = url or os.environ.get('GARMIN_LIFE_CONTEXT_URL', '').strip()
        self.api_key = api_key or os.environ.get('GARMIN_LIFE_CONTEXT_API_KEY', '')
        self.cache_seconds = cache_seconds
        self._cached_at = 0
        self._cached_value = None

    def get(self):
        if not self.url or not self.api_key:
            return {'status': 'not_configured'}
        if self._cached_value is not None and time.monotonic() - self._cached_at < self.cache_seconds:
            return self._cached_value
        request = Request(
            self.url,
            headers={'Accept': 'application/json', 'X-Life-Coach-Key': self.api_key},
            method='GET'
        )
        try:
            with urlopen(request, timeout=5) as response:
                payload = json.loads(response.read().decode('utf-8'))
        except (HTTPError, URLError, TimeoutError, ValueError):
            return {'status': 'unavailable'}
        except Exception:
            return {'status': 'unavailable'}

        sleep = payload.get('sleep') if isinstance(payload, dict) else {}
        movement = payload.get('movement') if isinstance(payload, dict) else {}
        value = {
            'status': 'available',
            'date': str(payload.get('date') or ''),
            'synced_at': payload.get('syncedAt'),
            'sleep': {
                'start': sleep.get('start'),
                'end': sleep.get('end'),
                'total_minutes': self._number_or_none(sleep.get('totalMinutes')),
                'score': self._number_or_none(sleep.get('score')),
            },
            'movement': {
                'activity_count': self._number_or_none(movement.get('activityCount')),
                'activity_minutes': self._number_or_none(movement.get('activityMinutes')),
            }
        }
        self._cached_at = time.monotonic()
        self._cached_value = value
        return value

    @staticmethod
    def _number_or_none(value):
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
