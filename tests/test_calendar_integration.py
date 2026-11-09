from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.database import Base
from app.modules import calendar


def test_verified_2026_holiday_and_unavailable_next_year():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        calendar.seed_holidays(db)
        national_day = calendar.build_today_payload(db, date(2026, 10, 1))
        assert national_day['is_holiday'] is True
        assert national_day['next_holiday']['name'] == '国庆节'
        later = calendar.build_today_payload(db, date(2026, 11, 5))
        assert later['next_holiday']['name'] == '元旦'
        assert later['next_holiday']['date'] == '2027-01-01'
        assert later['next_holiday']['days_left'] == 57
        assert later['next_holiday']['end_date'] is None
        assert later['next_holiday']['schedule_confirmed'] is False
        assert 2027 not in later['covered_years']
