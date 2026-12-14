# 晨光早报（Morning Glory Gazette）

一款**移动端优先**的晨间个人信息聚合首页，基于 **Python FastAPI + SQLAlchemy + PostgreSQL/SQLite** 构建。围绕五人团队模块化协作设计，将每日高频使用的**城市天气与空气质量、北京时间日历与法定节假日、中文实时热点、每日英语单词、每日精选图片**以及**跨端同步任务清单**整合为一体。

- **线上公网首页**：https://morning-glory-gazette.onrender.com/
- **在线 API 文档（Swagger UI）**：https://morning-glory-gazette.onrender.com/docs

---

## 一、五人团队分工与模块划分

每个功能模块在 `app/modules/` 下独立实现 `APIRouter`，由 `app/main.py` 统一挂载至 `/api/v1` 前缀，共享数据库连接池与统一 JSON 响应契约：

| 模块 | 负责人 | 代码文件 | 核心功能说明 |
| :--- | :--- | :--- | :--- |
| **新闻模块**（组长） | 马军 | `app/modules/news.py` | 百度实时热搜（兼容 `rankList`）+ 今日头条热榜双源兜底、5 分钟服务端缓存、热点摘要详情 |
| **天气与空气质量** | 周焱晖 | `app/modules/weather.py` | 支持任意中文城市检索、批量查询 `/batch`、实时气温与今日温差、国标 `HJ 633-2012` AQI 评级、和风/Open-Meteo/`wttr.in` 多源自动降级 |
| **日期与节假日** | 李卓远 | `app/modules/calendar.py` | 强制按北京时间（`Asia/Shanghai`）计算，内置已核实的 2026–2027 国务院官方放假与调休安排、精准节日倒计时 |
| **每日一单词** | 杨瑞 | `app/modules/word.py` | 内置 100 条精选词库（含音标、词性、释义与双语例句），按北京时间日期稳定轮换，前端支持英文语音朗读 |
| **每日一图** | 陈冠宏 | `app/modules/daily_image.py` | 站内自绘 CC0 SVG 插画秒开兜底，后台异步加载 Unsplash 地点主题照片或每日固定精选摄影 |
| **任务清单与认证** | 公共扩展 | `app/modules/tasks.py` | 近 7 天按日待办管理，支持 `X-Task-Space` 免登录本机空间与 `Bearer Token` 账号跨端同步、登录防暴力破解限流 |

---

## 二、核心 API 接口一览

所有接口遵循统一响应信封：成功返回 `{"code": 0, "message": "success", "data": ...}`；失败返回对应 HTTP 状态码及 `{"code": <status>, "message": "<可读错误提示>", "data": null}`。

| 分类 | 方法与路径 | 说明 |
| :--- | :--- | :--- |
| 系统 | `GET /health` | 服务健康探针，供 Render / Docker 自动探活 |
| 天气 | `GET /api/v1/weather?city=成都` | 单城市实时天气、今日最高/最低温与国标空气质量 AQI |
| 天气 | `GET /api/v1/weather/batch?cities=成都,北京,...` | 首页批量城市天气查询（内部信号量限流防上游封禁，最多 24 城） |
| 日历 | `GET /api/v1/calendar/today` | 北京时间今日信息、工作日/调休/节假日类型及下一个法定节日倒计时 |
| 日历 | `GET /api/v1/calendar/holidays?year=2027` | 查询已核实入库的官方放假与调休日期明细及数据来源 |
| 新闻 | `GET /api/v1/news?refresh=false` | 获取 10 条中文实时热搜（`refresh=true` 可跳过缓存强制刷新） |
| 单词 | `GET /api/v1/word/today` / `/random` / `/count` | 获取今日固定单词、排除当前词的随机单词及词库统计 |
| 图片 | `GET /api/v1/image/today` / `/discover?daily=true` / `/destination` | 获取站内今日插画、每日精选在线摄影或 Unsplash 地点主题图片 |
| 认证 | `POST /api/v1/tasks/auth/register` / `/login` | 注册或登录账号并签发 30 天有效期三段式 HMAC 无状态 Token（同一 IP+账号 5 分钟内连续输错 5 次触发 `429` 限流保护） |
| 认证 | `GET /api/v1/tasks/auth/me` | 校验当前 `Authorization: Bearer <token>` 登录身份 |
| 任务 | `GET / POST / PATCH / DELETE /api/v1/tasks` | 按日期增删改查个人待办事项（严格按 `owner_id` 隔离，越权返回 `404`） |

---

## 三、本地快速启动

要求 **Python 3.10+**。在项目根目录执行：

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # 无第三方密钥也可直接启动（自动使用免密钥数据源）
uvicorn app.main:app --reload --port 8004
```

浏览器打开 http://127.0.0.1:8004/ 即可预览移动端首页（支持通过浏览器“添加到主屏幕”以 PWA 全屏模式运行）；接口调试可访问 http://127.0.0.1:8004/docs 。

### 可选环境变量（`.env`）

项目在**零密钥**状态下即可完整运行全部模块；如需接入特定第三方官方源，可在 `.env` 或云平台环境变量中按需填写（切勿将真实密钥提交到代码仓库）：

- `SECRET_KEY`：任务账号 Token 的 HMAC-SHA256 签名密钥（云端 `render.yaml` 会自动生成随机值）。
- `DATABASE_URL`：默认使用项目根目录 `sqlite:///./app.db`；填入 `postgres://...` 或 `postgresql://...` 时自动切换至 PostgreSQL。
- `QWEATHER_KEY` & `QWEATHER_HOST`：配置后优先启用**和风天气**官方实测气温与中国环境监测总站 AQI，异常时自动降级回 Open-Meteo / `wttr.in`。
- `UNSPLASH_ACCESS_KEY`：配置后启用 `/api/v1/image/destination` 地点主题摄影，未配置时自动降级至每日精选摄影与站内插画。

---

## 四、运行自动化测试与部署

项目根目录已配置 `pytest.ini`，测试均采用内存数据库与 Mock 上游网络，无需外网或第三方密钥即可直接运行全部 **45 项测试用例**：

```bash
pytest -q
```

云端生产部署支持 **Render Blueprint**（`render.yaml` 一键创建 Web 服务 + 托管 PostgreSQL）、**Zeabur / Railway**（`Dockerfile` / `Procfile` 动态 `$PORT`）以及 **Linux Docker Compose**（`compose.yaml`），详细步骤见 [DEPLOYMENT.md](DEPLOYMENT.md)。
