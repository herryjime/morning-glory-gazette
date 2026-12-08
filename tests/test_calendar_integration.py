from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.database import Base
from app.modules import calendar


def test_verified_2026_2027_holidays_and_adjusted_workday():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        calendar.seed_holidays(db)

        # 2026-09-20 为国庆调休上班日，但中秋节（09-25）更近，不应跳过中秋节
        adjusted = calendar.build_today_payload(db, date(2026, 9, 20))
        assert adjusted['is_adjusted_workday'] is True
        assert adjusted['next_holiday']['name'] == '中秋节'
        assert adjusted['next_holiday']['days_left'] == 5

        national_day = calendar.build_today_payload(db, date(2026, 10, 1))
        assert national_day['is_holiday'] is True
        assert national_day['next_holiday']['name'] == '国庆节'

        # 2027 年官方假期已核实入库
        dec_2026 = calendar.build_today_payload(db, date(2026, 12, 8))
        assert dec_2026['next_holiday']['name'] == '元旦'
        assert dec_2026['next_holiday']['date'] == '2027-01-01'
        assert dec_2026['next_holiday']['end_date'] == '2027-01-03'
        assert 2027 in dec_2026['covered_years']

        spring_2027 = calendar.build_today_payload(db, date(2027, 2, 5))
        assert spring_2027['is_holiday'] is True
        assert spring_2027['next_holiday']['name'] == '春节'
        assert spring_2027['next_holiday']['length'] == 9

        # 2027 年最后一个假期结束后，提示 2028 年法定元旦且标记未确认具体调休
        later = calendar.build_today_payload(db, date(2027, 11, 5))
        assert later['next_holiday']['name'] == '元旦'
        assert later['next_holiday']['date'] == '2028-01-01'
        assert later['next_holiday']['days_left'] == 57
        assert later['next_holiday']['end_date'] is None
        assert later['next_holiday']['schedule_confirmed'] is False
        assert 2028 not in later['covered_years']
