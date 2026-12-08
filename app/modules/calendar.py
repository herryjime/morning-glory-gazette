"""成员二：日期与节假日模块。

数据来源为国务院办公厅发布的年度节假日安排通知（新华社、人民日报等权威媒体发布），
核实后以种子数据写入数据库表 ``calendar_holidays``，并记录来源链接、发布日期和覆盖年份。
接口只使用库中已核实的官方数据，不会根据周末或农历推算官方假日。

接口：
    GET /api/v1/calendar/today      北京时间日期、星期、当天类型与下一个假期
    GET /api/v1/calendar/holidays   已核实的假期列表，便于核对来源与覆盖年份
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from threading import Lock
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, UniqueConstraint, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base, get_db
from app.schemas import Response

router = APIRouter(prefix='/calendar', tags=['日期与节假日'])

TIMEZONE_NAME = 'Asia/Shanghai'
TIMEZONE = ZoneInfo(TIMEZONE_NAME)
WEEKDAYS = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
DAY_TYPE_WORKDAY = '工作日'
DAY_TYPE_WEEKEND = '周末'
DAY_TYPE_HOLIDAY = '节假日'
DAY_TYPE_ADJUSTED = '调休上班'

# 数据状态：前端据此区分「数据正常」「暂无数据」「数据未覆盖当年」。
STATUS_OK = 'ok'
STATUS_NO_DATA = 'no_data'
STATUS_OUTDATED = 'outdated'


class CalendarHoliday(Base):
    """节假日与调休日历。

    只记录官方通知中明确的日期：``holiday`` 为放假日期，``adjusted`` 为调休上班日期。
    普通周末不入库，避免把推测结果当成官方安排。
    """

    __tablename__ = 'calendar_holidays'
    __table_args__ = (UniqueConstraint('day', name='uq_calendar_holidays_day'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    day_type: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(32))
    year: Mapped[int]
    holiday_start: Mapped[str] = mapped_column(String(10))
    holiday_end: Mapped[str] = mapped_column(String(10))
    note: Mapped[Optional[str]] = mapped_column(String(120), default=None)
    source: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str] = mapped_column(String(300))
    published_at: Mapped[str] = mapped_column(String(10))  # 通知发布日期
    updated_at: Mapped[str] = mapped_column(String(10))  # 数据核实入库日期


SOURCE_2026 = '国务院办公厅关于2026年部分节假日安排的通知（新华社发布）'
URL_2026 = 'https://www.chinanews.com/gn/2025/11-04/10509754.shtml'
PUBLISHED_2026 = '2025-11-04'

SOURCE_2027 = '国务院办公厅关于2027年部分节假日安排的通知（国办发明电〔2026〕10号）'
URL_2027 = 'https://www.gov.cn/zhengce/content/202611/content_6985172.htm'
PUBLISHED_2027 = '2026-11-05'



def _holiday(name, start, end, year, source, url, published, note=None, adjusted=()):
    """展开一段连续放假区间，并附带调休上班日期。"""
    rows = []
    current = date.fromisoformat(start)
    last = date.fromisoformat(end)
    while current <= last:
        rows.append({'day': current.isoformat(), 'day_type': DAY_TYPE_HOLIDAY, 'name': name,
                     'year': year, 'holiday_start': start, 'holiday_end': end,
                     'note': note, 'source': source, 'source_url': url,
                     'published_at': published, 'updated_at': published})
        current += timedelta(days=1)
    for day in adjusted:
        rows.append({'day': day, 'day_type': DAY_TYPE_ADJUSTED, 'name': name,
                     'year': year, 'holiday_start': start, 'holiday_end': end,
                     'note': f'{name}调休上班', 'source': source, 'source_url': url,
                     'published_at': published, 'updated_at': published})
    return rows


# 核实过的官方安排。新增年份时按同样格式补充，并同步更新交付说明中的数据来源。
HOLIDAY_SEED: list[dict] = [
    # 2026 年：国务院办公厅 2025-11-04 通知
    *_holiday('元旦', '2026-01-01', '2026-01-03', 2026, SOURCE_2026, URL_2026, PUBLISHED_2026,
              adjusted=['2026-01-04']),
    *_holiday('春节', '2026-02-15', '2026-02-23', 2026, SOURCE_2026, URL_2026, PUBLISHED_2026,
              note='农历腊月二十八至正月初七',
              adjusted=['2026-02-14', '2026-02-28']),
    *_holiday('清明节', '2026-04-04', '2026-04-06', 2026, SOURCE_2026, URL_2026, PUBLISHED_2026),
    *_holiday('劳动节', '2026-05-01', '2026-05-05', 2026, SOURCE_2026, URL_2026, PUBLISHED_2026,
              adjusted=['2026-05-09']),
    *_holiday('端午节', '2026-06-19', '2026-06-21', 2026, SOURCE_2026, URL_2026, PUBLISHED_2026),
    *_holiday('中秋节', '2026-09-25', '2026-09-27', 2026, SOURCE_2026, URL_2026, PUBLISHED_2026),
    *_holiday('国庆节', '2026-10-01', '2026-10-07', 2026, SOURCE_2026, URL_2026, PUBLISHED_2026,
              adjusted=['2026-09-20', '2026-10-10']),

    # 2027 年：国务院办公厅 2026-11-05 通知（国办发明电〔2026〕10号）
    *_holiday('元旦', '2027-01-01', '2027-01-03', 2027, SOURCE_2027, URL_2027, PUBLISHED_2027),
    *_holiday('春节', '2027-02-05', '2027-02-13', 2027, SOURCE_2027, URL_2027, PUBLISHED_2027,
              note='农历除夕至正月初八',
              adjusted=['2027-01-31', '2027-02-14']),
    *_holiday('清明节', '2027-04-03', '2027-04-05', 2027, SOURCE_2027, URL_2027, PUBLISHED_2027),
    *_holiday('劳动节', '2027-05-01', '2027-05-05', 2027, SOURCE_2027, URL_2027, PUBLISHED_2027,
              adjusted=['2027-05-08']),
    *_holiday('端午节', '2027-06-09', '2027-06-09', 2027, SOURCE_2027, URL_2027, PUBLISHED_2027),
    *_holiday('中秋节', '2027-09-15', '2027-09-15', 2027, SOURCE_2027, URL_2027, PUBLISHED_2027),
    *_holiday('国庆节', '2027-10-01', '2027-10-07', 2027, SOURCE_2027, URL_2027, PUBLISHED_2027,
              adjusted=['2027-09-26', '2027-10-09']),
]

_seed_lock = Lock()
_seeded = False


def seed_holidays(db: Session) -> int:
    """把核实过的节假日写入数据库；已存在的日期不重复写入。返回新写入条数。"""
    existing = set(db.scalars(select(CalendarHoliday.day)).all())
    added = 0
    for row in HOLIDAY_SEED:
        if row['day'] in existing:
            continue
        db.add(CalendarHoliday(**row))
        existing.add(row['day'])
        added += 1
    if added:
        db.commit()
    return added


def ensure_holiday_data(db: Session) -> None:
    """首次调用时自动补齐种子数据，避免必须手动执行脚本。"""
    global _seeded
    with _seed_lock:
        if _seeded:
            return
        seed_holidays(db)
        _seeded = True


def reset_seed_state() -> None:
    """测试辅助：更换数据库后允许重新执行种子写入。"""
    global _seeded
    with _seed_lock:
        _seeded = False


def beijing_now() -> datetime:
    return datetime.now(TIMEZONE)


def beijing_today() -> date:
    """统一的「今天」：一律按北京时间，不依赖服务器本地时区。"""
    return beijing_now().date()


def _years(db: Session) -> list[int]:
    return sorted(set(db.scalars(select(CalendarHoliday.year)).all()))


def _day_type(today: date, record: Optional[CalendarHoliday]) -> str:
    if record is not None:
        return record.day_type
    return DAY_TYPE_WEEKEND if today.weekday() >= 5 else DAY_TYPE_WORKDAY


def _holiday_payload(record: CalendarHoliday, today: date) -> dict:
    start = date.fromisoformat(record.holiday_start)
    end = date.fromisoformat(record.holiday_end)
    return {
        'name': record.name,
        'date': start.isoformat(),
        'end_date': end.isoformat(),
        'days_left': max((start - today).days, 0),
        'days_to_end': max((end - today).days, 0),
        'length': (end - start).days + 1,
        'in_progress': start <= today <= end,
        'note': record.note,
        'source': record.source,
        'source_url': record.source_url,
        'published_at': record.published_at,
    }


def _next_holiday(db: Session, today: date) -> Optional[dict]:
    """向后查找下一个假期。

    当天正处于法定放假区间（day_type == '节假日'）时，返回当天所在的假期本身
    （days_left = 0，in_progress = true），不跳到下一个假期；当天为工作日、周末或调休上班日时，
    一律向后查找最近的一个未开始假期，避免节后调休显示已结束假期或跨月调休跳过更近的节日。
    """
    today_iso = today.isoformat()
    today_record = db.scalar(select(CalendarHoliday).where(CalendarHoliday.day == today_iso))
    if today_record is not None and today_record.day_type == DAY_TYPE_HOLIDAY:
        return _holiday_payload(today_record, today)

    upcoming = db.scalar(
        select(CalendarHoliday)
        .where(CalendarHoliday.day_type == DAY_TYPE_HOLIDAY, CalendarHoliday.day > today_iso)
        .order_by(CalendarHoliday.day)
        .limit(1)
    )
    if upcoming is not None:
        return _holiday_payload(upcoming, today)
    # 只在已收录年度最后一个假期结束之后提示下一年的法定元旦日期。
    # 元旦日期明确，但不能据此推算连休或调休日。
    if today.year in _years(db) and today.month >= 10:
        latest = db.scalar(select(CalendarHoliday.holiday_end)
            .where(CalendarHoliday.year == today.year, CalendarHoliday.day_type == DAY_TYPE_HOLIDAY)
            .order_by(CalendarHoliday.holiday_end.desc()).limit(1))
        if latest and today > date.fromisoformat(latest):
            new_year = date(today.year + 1, 1, 1)
            return {'name': '元旦', 'date': new_year.isoformat(), 'end_date': None,
                    'days_left': (new_year - today).days, 'days_to_end': None, 'length': None,
                    'in_progress': False, 'schedule_confirmed': False,
                    'note': '法定节日日期；具体放假及调休安排以官方通知为准。',
                    'source': '全国年节及纪念日放假办法',
                    'source_url': 'https://app.www.gov.cn/govdata/gov/202411/12/521605/article.html',
                    'published_at': None}
    return None


def build_today_payload(db: Session, today: Optional[date] = None) -> dict:
    today = today or beijing_today()
    record = db.scalar(select(CalendarHoliday).where(CalendarHoliday.day == today.isoformat()))
    years = _years(db)
    if not years:
        status = STATUS_NO_DATA
    elif today.year not in years:
        status = STATUS_OUTDATED
    else:
        status = STATUS_OK
    updated = db.scalars(
        select(CalendarHoliday.updated_at).where(CalendarHoliday.year.in_(years))
    ).all() if years else []
    return {
        'date': today.isoformat(),
        'weekday': WEEKDAYS[today.weekday()],
        'day_type': _day_type(today, record),
        'day_name': record.name if record is not None else None,
        'day_note': record.note if record is not None else None,
        'is_holiday': record is not None and record.day_type == DAY_TYPE_HOLIDAY,
        'is_adjusted_workday': record is not None and record.day_type == DAY_TYPE_ADJUSTED,
        'next_holiday': _next_holiday(db, today),
        'holiday_data_status': status,
        'covered_years': years,
        'data_updated_at': max(updated, default=None),
        'timezone': TIMEZONE_NAME,
        'server_time': beijing_now().isoformat(timespec='seconds'),
    }


def _parse_day(value: Optional[str]) -> date:
    if not value:
        return beijing_today()
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(400, '日期格式不正确，请使用 YYYY-MM-DD，例如 2027-01-01')


@router.get('/today', response_model=Response[dict])
def get_today(
    day: Optional[str] = Query(None, description='可选，按 YYYY-MM-DD 查看指定日期，默认北京时间今天'),
    db: Session = Depends(get_db),
):
    """返回北京时间日期、星期、当天类型和下一个假期。

    节假日数据缺失或未覆盖当天的年份时，``next_holiday`` 为 null，
    ``holiday_data_status`` 为 ``no_data`` 或 ``outdated``，前端据此给出明确提示，不做推测。
    """
    ensure_holiday_data(db)
    return Response(data=build_today_payload(db, _parse_day(day)))


@router.get('/holidays', response_model=Response[dict])
def list_holidays(
    year: Optional[int] = Query(None, ge=1949, le=2100, description='可选，按年份筛选'),
    db: Session = Depends(get_db),
):
    """列出已核实的官方假期，便于核对数据来源、更新时间和覆盖年份。"""
    ensure_holiday_data(db)
    stmt = select(CalendarHoliday)
    if year is not None:
        stmt = stmt.where(CalendarHoliday.year == year)
    records = db.scalars(stmt.order_by(CalendarHoliday.day)).all()
    return Response(data={
        'year': year,
        'covered_years': _years(db),
        'count': len(records),
        'holidays': [{
            'day': r.day,
            'name': r.name,
            'start_date': r.holiday_start,
            'end_date': r.holiday_end,
            'day_type': r.day_type,
            'note': r.note,
            'source': r.source,
            'source_url': r.source_url,
            'published_at': r.published_at,
        } for r in records],
    })
