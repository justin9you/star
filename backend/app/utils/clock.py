from datetime import datetime


def local_now() -> datetime:
    """当前本机时间（不带时区）。

    数据库统一按本机时间存储，与按日期筛选、日报、单号使用的 date.today() 同一口径，
    前端也直接按本地时间显示。JWT 过期时间不用它，那里必须用 UTC。
    """
    return datetime.now()
