"""成员四：每日一单词。

数据来源：`words` 表（SQLite / PostgreSQL）。表为空时自动写入本文件内置的 100 条精选词条
（涵盖日常高频、四六级与晨间阅读词汇，均附音标、词性、释义及双语例句），并标记 `is_sample=True`；
若旧数据库仅包含早期 29 条示例词条，也会自动平滑补齐至 100 条。
"""
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Boolean, Integer, String, func, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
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


# (单词, 音标, 词性, 中文释义, 英文例句, 例句翻译) —— 共 100 条精选词库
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
    ('commute', '/kəˈmjuːt/', 'v.', '通勤；上下班往返', 'She listens to morning news during her daily commute.', '她在每天通勤路上收听早间新闻。'),
    ('savor', '/ˈseɪvə(r)/', 'v.', '细细品味；享用', 'Take a quiet moment to savor your morning tea.', '留一点安静的时间，细细品味清晨的茶。'),
    ('wholesome', '/ˈhəʊlsəm/', 'adj.', '有益健康的；朴实的', 'A wholesome breakfast keeps me going until noon.', '一顿健康的早餐能让我撑到中午。'),
    ('abundant', '/əˈbʌndənt/', 'adj.', '丰富的；充裕的', 'Sunlight is abundant on the south balcony.', '朝南的阳台上阳光十分充足。'),
    ('aspire', '/əˈspaɪə(r)/', 'v.', '立志；追求', 'They aspire to build tools that simplify daily life.', '他们立志打造能简化日常生活的工具。'),
    ('authentic', '/ɔːˈθentɪk/', 'adj.', '真实的；地道的', 'This small noodle shop serves authentic local flavor.', '这家小面馆有着地道的本地风味。'),
    ('beacon', '/ˈbiːkən/', 'n.', '灯塔；指路明灯', 'The lighthouse stood as a beacon in the morning mist.', '灯塔在晨雾中宛如一座指路明灯。'),
    ('benevolent', '/bəˈnevələnt/', 'adj.', '仁慈的；善意的', 'A benevolent stranger shared an umbrella at the bus stop.', '公交站旁一位好心的陌生人分了一半雨伞。'),
    ('blossom', '/ˈblɒsəm/', 'v.', '开花；蓬勃发展', 'Cherry trees blossom along the campus avenue every spring.', '每年春天校园大道两旁的樱花树都会盛开。'),
    ('breeze', '/briːz/', 'n.', '微风；轻而易举的事', 'A gentle breeze cooled the classroom after noon.', '午后一阵微风让教室凉爽了下来。'),
    ('cherish', '/ˈtʃerɪʃ/', 'v.', '珍视；怀念', 'We cherish the quiet minutes before the city wakes up.', '我们珍惜城市苏醒前那几分钟的宁静。'),
    ('clarity', '/ˈklærəti/', 'n.', '清晰；明晰', 'Writing things down brings clarity to a busy schedule.', '把事情写下来能让繁忙的日程变得清晰。'),
    ('coherent', '/kəʊˈhɪərənt/', 'adj.', '连贯的；条理清楚的', 'He outlined a coherent plan for the group project.', '他为小组作业梳理出了一份条理清晰的计划。'),
    ('compassion', '/kəmˈpæʃn/', 'n.', '同情；恻隐之心', 'Small acts of compassion warm an ordinary day.', '微小的善意与关怀能温暖平凡的一天。'),
    ('concise', '/kənˈsaɪs/', 'adj.', '简明的；精炼的', 'Keep your morning summary concise and easy to scan.', '让早间摘要保持简明扼要、易于浏览。'),
    ('consistently', '/kənˈsɪstəntli/', 'adv.', '始终如一地；持续地', 'Reading ten minutes consistently beats cramming once a month.', '每天坚持读十分钟胜过一个月突击一次。'),
    ('contemplate', '/ˈkɒntəmpleɪt/', 'v.', '沉思；凝视', 'She paused by the window to contemplate the clouds.', '她在窗边驻足，静静凝望天边的云彩。'),
    ('cordial', '/ˈkɔːdiəl/', 'adj.', '热诚的；友好的', 'We received a cordial welcome from the host family.', '我们受到了寄宿家庭热情友好的欢迎。'),
    ('courteous', '/ˈkɜːtiəs/', 'adj.', '有礼貌的；谦恭的', 'The librarian remained courteous even during exam week.', '即使在考试周，图书管理员依然彬彬有礼。'),
    ('cultivate', '/ˈkʌltɪveɪt/', 'v.', '培养；耕作', 'Good habits take patience to cultivate.', '好习惯需要耐心去培养。'),
    ('dauntless', '/ˈdɔːntləs/', 'adj.', '无畏的；勇敢的', 'Dauntless climbers set off before dawn.', '无畏的登山者在黎明前出发了。'),
    ('dedicate', '/ˈdedɪkeɪt/', 'v.', '致力于；献给', 'She chose to dedicate an hour each morning to coding.', '她决定每天早晨花一小时专心写代码。'),
    ('deliberate', '/dɪˈlɪbərət/', 'adj.', '深思熟虑的；从容的', 'He spoke in a calm and deliberate voice.', '他用平静而从容的语调说话。'),
    ('diligent', '/ˈdɪlɪdʒənt/', 'adj.', '勤勉的；用功的', 'Diligent preparation made the presentation go smoothly.', '充分勤勉的准备让展示进行得非常顺利。'),
    ('discern', '/dɪˈsɜːn/', 'v.', '分辨；察觉', 'In the dim dawn, we could barely discern the mountain ridge.', '在微弱的晨光里，我们勉强能看清山脊的轮廓。'),
    ('diverse', '/daɪˈvɜːs/', 'adj.', '多样的；不同的', 'Five teammates brought diverse ideas to the table.', '五位组员带来了各不相同的创意。'),
    ('dwell', '/dwel/', 'v.', '居住；纠结于', 'Do not dwell on yesterday’s mistakes; start fresh today.', '不必纠结于昨天的失误，今天重新出发。'),
    ('eloquent', '/ˈeləkwənt/', 'adj.', '雄辩的；有说服力的', 'Her eloquent defense convinced everyone in the room.', '她富有说服力的阐述打动了在场所有人。'),
    ('embrace', '/ɪmˈbreɪs/', 'v.', '拥抱；欣然接受', 'Embrace new challenges with an open mind.', '以开放的心态欣然迎接新挑战。'),
    ('endeavor', '/ɪnˈdevə(r)/', 'n.', '努力；尝试', 'Building our first complete app was a rewarding endeavor.', '独立完成第一个完整应用是一次很有收获的尝试。'),
    ('endure', '/ɪnˈdjʊə(r)/', 'v.', '持久；忍耐', 'Classic designs endure long after trends fade.', '经典的设计在潮流褪去后依然经久不衰。'),
    ('enlighten', '/ɪnˈlaɪtn/', 'v.', '启发；阐明', 'A good documentary can entertain and enlighten us.', '一部好纪录片既有趣味又能给人启发。'),
    ('equilibrium', '/ˌiːkwɪˈlɪbriəm/', 'n.', '平衡；均势', 'Exercise helps restore mental equilibrium after study.', '运动有助于在学习之余恢复身心平衡。'),
    ('essential', '/ɪˈsenʃl/', 'adj.', '必不可少的；本质的', 'Adequate sleep is essential for clear thinking.', '充足的睡眠对保持清晰思维必不可少。'),
    ('evoke', '/ɪˈvəʊk/', 'v.', '唤起；勾起', 'Autumn桂花 scents always evoke campus memories.', '秋天的桂花香总会勾起校园回忆。'),
    ('flourish', '/ˈflʌrɪʃ/', 'v.', '繁荣；茁壮成长', 'Ferns flourish in the shaded corner of the courtyard.', '蕨类植物在庭院阴凉的角落里长势旺盛。'),
    ('forgive', '/fəˈɡɪv/', 'v.', '原谅；宽恕', 'Learn to forgive small delays and keep moving forward.', '学会原谅小小的延误，继续向前走。'),
    ('fortitude', '/ˈfɔːtɪtjuːd/', 'n.', '坚韧；刚毅', 'She faced the tough semester with quiet fortitude.', '她以沉静的坚韧面对繁忙的一学期。'),
    ('foster', '/ˈfɒstə(r)/', 'v.', '促进；培育', 'Open discussions foster trust within a team.', '坦诚的讨论能增进团队内部的信任。'),
    ('fragile', '/ˈfrædʒaɪl/', 'adj.', '脆弱的；易碎的', 'Frost formed fragile patterns on the windowpane.', '霜花在玻璃窗上结出了纤巧脆弱的纹路。'),
    ('fulfill', '/fʊlˈfɪl/', 'v.', '履行；实现', 'Checking off the last task brings a sense of fulfillment.', '勾掉最后一项任务会带来满满的成就感。'),
    ('genuine', '/ˈdʒenjuɪn/', 'adj.', '真诚的；真正的', 'His genuine curiosity makes every conversation lively.', '他真诚的好奇心让每次交谈都充满活力。'),
    ('gratitude', '/ˈɡrætɪtjuːd/', 'n.', '感激；感恩', 'Starting the day with gratitude lightens the mood.', '怀着感恩开启新的一天会让心情更轻松。'),
    ('harmony', '/ˈhɑːməni/', 'n.', '和谐；融洽', 'Colors on the page work together in soft harmony.', '页面上的色彩柔和协调地融为一体。'),
    ('horizon', '/həˈraɪzn/', 'n.', '地平线；眼界', 'A thin gold line appeared along the eastern horizon.', '东方地平线上浮现出一道细细的金光。'),
    ('humble', '/ˈhʌmbl/', 'adj.', '谦逊的；朴素的', 'Great engineers stay humble and keep learning.', '优秀的工程师总是保持谦逊、持续学习。'),
    ('illuminate', '/ɪˈluːmɪneɪt/', 'v.', '照亮；阐明', 'Morning sunbeams illuminate the wooden desk.', '清晨的阳光照亮了木书桌。'),
    ('immerse', '/ɪˈmɜːs/', 'v.', '沉浸；专心于', 'I like to immerse myself in a chapter before class.', '我喜欢在课前沉浸地读上一章书。'),
    ('impartial', '/ɪmˈpɑːʃl/', 'adj.', '公正的；不偏不倚的', 'A good moderator gives an impartial summary of views.', '优秀的主持人会公正客观地总结各方观点。'),
    ('incentive', '/ɪnˈsentɪv/', 'n.', '激励；动力', 'Seeing visible progress is the best incentive to continue.', '看到肉眼可见的进步是继续坚持的最大动力。'),
    ('insight', '/ˈɪnsaɪt/', 'n.', '洞见；深刻理解', 'User feedback gave us fresh insight into mobile layout.', '用户反馈让我们对手机端布局有了新的启发。'),
    ('integrity', '/ɪnˈteɡrəti/', 'n.', '诚实正直；完整性', 'Data integrity matters just as much as speed.', '数据的完整性与响应速度同样重要。'),
    ('intuitive', '/ɪnˈtjuːɪtɪv/', 'adj.', '直观的；易懂的', 'An intuitive interface needs almost no instructions.', '直观易懂的界面几乎不需要使用说明。'),
    ('luminous', '/ˈluːmɪnəs/', 'adj.', '发光的；明亮的', 'Snow made the quiet street look luminous at dawn.', '积雪让清晨安静的街道显得格外明亮。'),
    ('meticulous', '/məˈtɪkjələs/', 'adj.', '一丝不苟的；细致的', 'Meticulous testing caught the edge case before launch.', '细致入微的测试在上线前抓住了边界问题。'),
    ('mindful', '/ˈmaɪndfl/', 'adj.', '留心的；专注当下的', 'Be mindful of posture when working long hours.', '长时间伏案时要留意保持良好坐姿。'),
    ('modest', '/ˈmɒdɪst/', 'adj.', '适度的；谦虚的', 'Even modest daily improvements add up over a year.', '哪怕每天只有一点微小的进步，一年下来也十分可观。'),
    ('momentum', '/məˈmentəm/', 'n.', '势头；动力', 'Finishing one easy task builds momentum for the rest.', '先完成一件小事能为后续工作积累势头。'),
    ('nourish', '/ˈnʌrɪʃ/', 'v.', '滋养；抚育', 'Warm soup and good books nourish body and mind.', '热汤与好书滋养着身心。'),
    ('optimism', '/ˈɒptɪmɪzəm/', 'n.', '乐观；乐观主义', 'Her calm optimism steadied the whole group.', '她沉稳乐观的态度稳住了整个团队。'),
    ('perceive', '/pəˈsiːv/', 'v.', '感知；看待', 'How we perceive a rainy day shapes our mood.', '我们如何看待雨天，决定了那一天的好心情。'),
    ('persevere', '/ˌpɜːsɪˈvɪə(r)/', 'v.', '坚持不懈；锲而不舍', 'Persevere through debugging and the answer will surface.', '耐心坚持排查下去，问题答案终会浮现。'),
    ('perspective', '/pəˈspektɪv/', 'n.', '视角；观点', 'Stepping outside gives a fresh perspective on tough problems.', '到户外走走能给棘手问题带来全新的视角。'),
    ('poise', '/pɔɪz/', 'n.', '沉着；优雅从容', 'He answered unexpected questions with poise.', '他沉着从容地回答了意料之外的提问。'),
    ('pragmatic', '/præɡˈmætɪk/', 'adj.', '务实的；讲究实际的', 'We chose a pragmatic design that works offline too.', '我们选择了兼顾离线场景的务实设计方案。'),
    ('pristine', '/ˈprɪstiːn/', 'adj.', '崭新的；纯净原始的', 'Fresh snow left the playground in pristine condition.', '新雪让操场呈现出洁净无瑕的模样。'),
    ('profound', '/prəˈfaʊnd/', 'adj.', '深刻的；深远的', 'Simple routines can have a profound effect on health.', '简单的日常习惯也能对健康产生深远影响。'),
    ('radiant', '/ˈreɪdiənt/', 'adj.', '容光焕发的；灿烂的', 'The sky turned radiant gold above the eastern hills.', '东山之上的天空染上了一层灿烂的金色。'),
    ('resilient', '/rɪˈzɪliənt/', 'adj.', '有韧性的；能迅速恢复的', 'A resilient service degrades gracefully when upstream fails.', '有韧性的服务会在上游故障时平稳降级。'),
    ('serene', '/səˈriːn/', 'adj.', '宁静的；安详的', 'The campus lake looks serene at seven in the morning.', '早晨七点的校园湖面格外宁静。'),
    ('spontaneous', '/spɒnˈteɪniəs/', 'adj.', '自发的；即兴的', 'A spontaneous round of applause filled the classroom.', '教室里响起了一阵自发的掌声。'),
    ('tranquil', '/ˈtræŋkwɪl/', 'adj.', '平静的；安宁的', 'We found a tranquil seat beside the library garden.', '我们在图书馆花园旁找到了一个安静的座位。'),
    ('versatile', '/ˈvɜːsətaɪl/', 'adj.', '多才多艺的；通用的', 'Python is a versatile language for web and data tasks.', 'Python 是一门适用于网页与数据处理的通用语言。'),
    ('vivid', '/ˈvɪvɪd/', 'adj.', '生动的；鲜艳的', 'After the rain, the ginkgo leaves looked extra vivid.', '雨后，银杏叶显得格外鲜亮生动。'),
]

_SAMPLE_LOOKUP = {w: (meaning, ex, tr) for w, _, _, meaning, ex, tr in SAMPLE_WORDS}


def _insert_sample_rows(db: Session) -> None:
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


def _seed_if_empty(db: Session) -> None:
    """当词库为空时初始化 100 条示例词库；若旧库仅有早期 29 条纯示例词，也自动升级补齐。"""
    total = db.scalar(select(func.count()).select_from(Word)) or 0
    if total == 0:
        _insert_sample_rows(db)
        return

    samples = db.scalar(select(func.count()).select_from(Word).where(Word.is_sample.is_(True))) or 0
    if samples > 0:
        incomplete = db.scalars(
            select(Word).where(Word.is_sample.is_(True), Word.example.is_(None))
        ).all()
        updated = False
        for row in incomplete:
            entry = _SAMPLE_LOOKUP.get(row.word)
            if entry and entry[1]:
                row.meaning, row.example, row.example_translation = entry
                updated = True
        if updated:
            db.commit()
        if samples == total and total < len(SAMPLE_WORDS):
            _insert_sample_rows(db)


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
        'source': SOURCE_SAMPLE if item.is_sample else SOURCE_CUSTOM,
    }


def _pick(db: Session, *, selection_date: Optional[date], exclude: Optional[str] = None) -> Optional[Word]:
    _seed_if_empty(db)
    total = db.scalar(select(func.count()).select_from(Word)) or 0
    if total == 0:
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
        if picked is not None:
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
    """词库概况：便于查看总词条数与数据来源。"""
    _seed_if_empty(db)
    total = db.scalar(select(func.count()).select_from(Word)) or 0
    samples = db.scalar(select(func.count()).select_from(Word).where(Word.is_sample.is_(True))) or 0
    return Response(data={
        'total': total,
        'sample': samples,
        'source': SOURCE_SAMPLE if total and samples == total else SOURCE_CUSTOM,
    })
