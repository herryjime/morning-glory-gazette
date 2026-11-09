"""成员四：每日一单词。

本模块只提供后端接口，不含前端代码。前端按 `GET /api/v1/word/today`、
`GET /api/v1/word/random` 取数即可（字段见各接口 docstring 与 `/docs`）。

数据来源：`words` 表（SQLite）。表为空时自动写入本文件内置的 29 条示例词条
（词条与例句均为本组自行编写，可自由使用），并标记 `is_sample=True`；
接口通过 `source` 字段区分“示例词库”与“词库数据”。

选词规则：
- 今日单词：按北京时间（Asia/Shanghai）日期取 `date.toordinal() % 词条数`，
  同一日期、同一词库多次请求结果一致；词库增删后总数变化，结果可能改变。
- 换个单词：随机取一条，并尽量避开当前单词（词库只有一条时允许重复）。
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Boolean, Integer, String, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base, get_db
from app.schemas import Response

router = APIRouter(prefix='/word', tags=['每日一单词'])

BEIJING = ZoneInfo('Asia/Shanghai')
SOURCE_SAMPLE = '示例词库'
SOURCE_CUSTOM = '词库数据'


class Word(Base):
    __tablename__ = 'words'

    id: Mapped[int] = mapped_column(primary_key=True)
    word: Mapped[str] = mapped_column(String(64), unique=True)
    pronunciation: Mapped[Optional[str]] = mapped_column(String(64), default=None)
    part_of_speech: Mapped[Optional[str]] = mapped_column(String(16), default=None)
    meaning: Mapped[str] = mapped_column(String(120))
    example: Mapped[Optional[str]] = mapped_column(String(300), default=None)
    example_translation: Mapped[Optional[str]] = mapped_column(String(300), default=None)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_key: Mapped[int] = mapped_column(Integer, default=0, index=True)


# (单词, 音标, 词性, 中文释义, 英文例句, 例句翻译)
SAMPLE_WORDS: list[tuple[str, Optional[str], Optional[str], str, Optional[str], Optional[str]]] = [
    ('almanac', '/ˈɔːlmənæk/', 'n.', '历书；年鉴', 'Grandpa keeps an almanac beside his armchair.', '爷爷在扶手椅旁放着一本历书。'),
    ('brisk', '/brɪsk/', 'adj.', '轻快的；清爽的', 'A brisk walk before breakfast clears my head.', '早饭前轻快地走一走，能让我头脑清醒。'),
    ('candid', '/ˈkændɪd/', 'adj.', '坦率的；直言不讳的', 'She gave a candid answer to a hard question.', '对一个难题，她给出了坦率的回答。'),
    ('drizzle', '/ˈdrɪzl/', 'n.', '毛毛雨，细雨', 'A light drizzle kept the streets almost empty.', '细雨让街上几乎空无一人。'),
    ('earnest', '/ˈɜːnɪst/', 'adj.', '认真的；诚挚的', 'He made an earnest promise to arrive on time.', '他郑重地答应一定准时到。'),
    ('flutter', '/ˈflʌtə(r)/', 'v.', '轻快地飘动；颤动', 'Pages flutter in the breeze from the open window.', '开着的窗子让书页随风轻飘。'),
    ('glimpse', '/ɡlɪmps/', 'n.', '一瞥；短暂的感受', 'I caught a glimpse of the sunrise between the buildings.', '我从楼缝间瞥见了日出。'),
    ('harbor', '/ˈhɑːbə(r)/', 'n.', '港湾；避风的地方', 'Small boats return to the harbor before dark.', '小船在天黑前回到港湾。'),
    ('invigorate', '/ɪnˈvɪɡəreɪt/', 'v.', '使振奋；给…活力', 'A cool morning shower can invigorate the whole body.', '清晨的凉水澡能让全身振奋起来。'),
    ('jovial', '/ˈdʒəʊviəl/', 'adj.', '快活的；和气的', 'Our jovial neighbor always greets everyone by name.', '我们那位快活的邻居总能叫出每个人的名字。'),
    ('keen', '/kiːn/', 'adj.', '热切的；敏锐的', 'She is keen to learn how the newspaper is made.', '她很想知道这份报纸是怎么做出来的。'),
    ('linger', '/ˈlɪŋɡə(r)/', 'v.', '逗留；缓慢消失', 'The smell of fresh bread lingers in the hallway.', '新烤面包的香气在走廊里久久不散。'),
    ('mellow', '/ˈmeləʊ/', 'adj.', '柔和的；醇厚的', 'The morning light turned mellow as the fog lifted.', '雾气散去，晨光变得柔和起来。'),
    ('nimble', '/ˈnɪmbl/', 'adj.', '灵活的；敏捷的', 'Her nimble fingers finished the knot in seconds.', '她灵巧的手指几秒钟就打好了结。'),
    ('orchard', '/ˈɔːtʃəd/', 'n.', '果园', 'The orchard smells sweet after a rainy night.', '下过一夜雨，果园里满是甜香。'),
    ('placid', '/ˈplæsɪd/', 'adj.', '平静的；温和的', 'The lake stayed placid all through the morning.', '整个上午湖面都很平静。'),
    ('quaint', '/kweɪnt/', 'adj.', '古雅的；别致有趣的', 'We stayed in a quaint inn near the old bridge.', '我们住在老桥旁一家古雅的小旅馆里。'),
    ('rustle', '/ˈrʌsl/', 'v.', '沙沙作响', 'Leaves rustle whenever the wind picks up.', '一起风，树叶就沙沙作响。'),
    ('solace', '/ˈsɒləs/', 'n.', '慰藉；安慰', 'A quiet cup of tea is his morning solace.', '安静地喝杯茶是他早晨的慰藉。'),
    ('timid', '/ˈtɪmɪd/', 'adj.', '胆怯的；羞怯的', 'The timid cat watched us from under the table.', '那只胆小的猫躲在桌下看着我们。'),
    ('uplift', '/ʌpˈlɪft/', 'v.', '鼓舞；使心情振奋', 'A short note of thanks can uplift an entire team.', '一封简短的感谢信能鼓舞整个团队。'),
    ('vigorous', '/ˈvɪɡərəs/', 'adj.', '有力的；精力充沛的', 'He gave the door a vigorous push and it opened.', '他用力一推，门就开了。'),
    ('wander', '/ˈwɒndə(r)/', 'v.', '漫步；闲逛', 'We wander through the market on Sunday mornings.', '周日上午我们会在市场里闲逛。'),
    ('yearn', '/jɜːn/', 'v.', '渴望；向往', 'After weeks indoors, I yearn for a long walk.', '在屋里待了几周，我渴望出去长走一场。'),
    ('zeal', '/ziːl/', 'n.', '热情；热忱', 'She edits the school paper with real zeal.', '她满怀热情地编辑校报。'),
    ('attentive', '/əˈtentɪv/', 'adj.', '专心的；体贴的', 'The attentive reader noticed the missing comma.', '细心的读者注意到了那个漏掉的逗号。'),
    ('commute', '/kəˈmjuːt/', 'v.', '通勤', None, None),
    ('savor', '/ˈseɪvə(r)/', 'v.', '细细品味', None, None),
    ('wholesome', '/ˈhəʊlsəm/', 'adj.', '有益健康的；朴实的', 'A wholesome breakfast keeps me going until noon.', '一顿健康的早餐能让我撑到中午。'),
]


def _seed_if_empty(db: Session) -> None:
    """Initialize the sample dictionary safely when the database is empty."""
    if db.scalar(select(Word.id).limit(1)) is not None:
        return

    rows = [
        dict(
            word=word,
            pronunciation=pronunciation,
            part_of_speech=pos,
            meaning=meaning,
            example=example,
            example_translation=translation,
            is_sample=True,
            sort_key=order,
        )
        for order, (word, pronunciation, pos, meaning, example, translation)
        in enumerate(SAMPLE_WORDS)
    ]
    dialect = db.get_bind().dialect.name
    if dialect not in ('sqlite', 'postgresql'):
        raise RuntimeError('Unsupported database dialect for word seed')
    insert = postgresql_insert if dialect == 'postgresql' else sqlite_insert
    db.execute(insert(Word).values(rows).on_conflict_do_nothing(index_elements=[Word.word]))
    db.commit()


def _serialize(item: Word) -> dict:
    """统一空值处理：字段为空时返回 null，由前端显示“暂无”。"""
    def clean(value: Optional[str]) -> Optional[str]:
        return (value or '').strip() or None

    return {
        'id': item.id,
        'word': item.word,
        'pronunciation': clean(item.pronunciation),
        'part_of_speech': clean(item.part_of_speech),
        'meaning': clean(item.meaning),
        'example': clean(item.example),
        'example_translation': clean(item.example_translation),
        # 便于页面标注“示例数据”
        'source': SOURCE_SAMPLE if item.is_sample else SOURCE_CUSTOM,
    }


def _pick(db: Session, *, selection_date: Optional[date], exclude: Optional[str] = None) -> Optional[Word]:
    _seed_if_empty(db)
    total = db.scalar(select(func.count()).select_from(Word)) or 0
    if total == 0:  # 兜底：写入失败时不编造词条
        return None

    if selection_date is not None:
        offset = selection_date.toordinal() % total
        return db.scalars(
            select(Word).order_by(Word.sort_key, Word.id).offset(offset).limit(1)
        ).first()

    if exclude:
        picked = db.scalars(
            select(Word).where(Word.word != exclude).order_by(func.random()).limit(1)
        ).first()
        if picked is not None:  # 有第二条词条时保证换得动
            return picked
    return db.scalars(select(Word).order_by(func.random()).limit(1)).first()


def _respond(db: Session, *, today: bool, exclude: Optional[str] = None) -> Response:
    current_date = datetime.now(BEIJING).date()
    item = _pick(db, selection_date=current_date if today else None, exclude=exclude)
    if item is None:
        raise HTTPException(503, '词库暂时没有可用词条，请稍后再试或联系管理员导入单词')
    return Response(data={**_serialize(item), 'date': current_date.isoformat(), 'timezone': 'Asia/Shanghai'})


@router.get('/today', response_model=Response[dict])
def get_today_word(db: Session = Depends(get_db)):
    """今日单词：按北京时间日期与稳定顺序选词，同一天多次请求结果一致。"""
    return _respond(db, today=True)


@router.get('/random', response_model=Response[dict])
def get_random_word(
    exclude: Optional[str] = Query(default=None, max_length=64, description='当前单词，尽量避开'),
    db: Session = Depends(get_db),
):
    """随机单词：供“换一个”按钮使用，词库只有一条时允许重复。"""
    return _respond(db, today=False, exclude=(exclude or '').strip() or None)


@router.get('/count', response_model=Response[dict])
def count_words(db: Session = Depends(get_db)):
    """词库概况：便于排查“为什么每天都是同一个词”。"""
    _seed_if_empty(db)
    total = db.scalar(select(func.count()).select_from(Word)) or 0
    samples = db.scalar(select(func.count()).select_from(Word).where(Word.is_sample.is_(True))) or 0
    return Response(data={
        'total': total,
        'sample': samples,
        'source': SOURCE_SAMPLE if total and samples == total else SOURCE_CUSTOM,
    })
