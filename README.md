# 五人项目通用后端框架

使用 Python、FastAPI 和 SQLAlchemy。提供统一返回格式、配置、跨域设置、数据库会话、示例接口和自动接口文档。

## 启动

需要 Python 3.10 或以上。在本目录执行：

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env  # Windows 可手动复制文件
uvicorn app.main:app --reload
```

打开 http://127.0.0.1:8000/docs 测试接口；健康检查为 `/health`。示例：向 `/api/v1/example/greet` 发送 `{"name":"小组"}`。

## 五人分工

1. 每人负责一个模块，在 `app/modules/` 下新建文件，参考 `example.py` 创建独立的 `APIRouter`。
2. 在 `app/main.py` 导入并用 `app.include_router(模块.router, prefix='/api/v1')` 注册。
3. 开始之前共同约定模块路径、请求参数、返回字段和数据库表，避免重复实现。
4. 成功响应使用 `Response(data=...)`，错误响应包含 `code`、`message`、`data`；HTTP 状态码也表示错误。
5. 数据库操作可以注入 `Depends(get_db)`；需要自行定义 SQLAlchemy 模型和迁移。本框架不会自动建表。

默认使用本地 SQLite。部署时按需调整 `.env` 中数据库地址和允许跨域的前端地址，密钥不要提交到代码仓库。接入第三方服务时也应从环境变量读取密钥。

运行测试：`python -m pytest -q`。这只是项目起点，登录鉴权、数据库迁移、生产环境部署和具体业务功能需要根据选题补充。

## 基础网页与数据库

运行服务后访问 http://127.0.0.1:8000/。页面可添加、查看和删除示例记录，数据保存在项目目录的 `app.db` 中。数据库启动时也会自动创建示例表；如果修改了 `DATABASE_URL`，数据将存入该配置指向的数据库。`app/modules/items.py` 是前端与数据库联通的示例模块，确定选题后可以替换。`create_all` 不会迁移已有表结构，修改模型后需另行管理迁移。

## 晨光早报五个模块

- `app/modules/weather.py`：天气，`GET /api/v1/weather?city=北京`。
- `app/modules/calendar.py`：日期与节假日，`GET /api/v1/calendar/today`。
- `app/modules/news.py`：新闻，`GET /api/v1/news`。
- `app/modules/word.py`：每日一单词，`GET /api/v1/word/today`。
- `app/modules/daily_image.py`：每日图片，`GET /api/v1/image/today`。

日期接口返回北京时间，节假日数据仍待接入。其余四个接口目前返回 501，表示功能尚未实现；组员可各自编辑对应文件，接入数据并根据需要增加接口。启动后在 `/docs` 查看和测试。

## 每日图片模块（成员五）

- 后端：`app/modules/daily_image.py`，`GET /api/v1/image/today`、`GET /api/v1/image/random?exclude=<当前图片地址>`。
- 返回 `data`：`title`、`image_url`、`author`、`source_url`；无作者/来源时为 `null`。
- 今日图片按北京时间日期稳定选取（同一天结果一致，跨天轮换）；`exclude` 支持完整 URL 或站内路径。
- 图片为站内自绘 SVG 插画（CC0，无第三方依赖），见 `app/static/images/NOTICE.md`；清单为空或文件缺失时返回 503。
- 前端：`app/static/js/daily_image.js`，含加载中/成功/无数据/失败四种状态，图片失效时显示备用画面，全部使用 `textContent` 写入。
- 测试：`tests/test_daily_image.py`（稳定性、exclude、路径安全、空清单降级等 32 项断言）。

## 每日地点图片（Unsplash）

每日按北京时间从项目地点清单中选择主题，通过 Unsplash 搜索横图；“换一张”仍在同一地点主题内切换。照片为关键词搜索结果，不能保证实际拍摄地点；页面提供说明和摄影师、Unsplash 链接。图片搜索结果在服务端缓存一小时；没有密钥、网络不可用或图片加载失败时，页面会提示并使用站内插画。

在 Unsplash 开发者平台创建应用，取得 Access Key，写入本机 `.env`：

```text
UNSPLASH_ACCESS_KEY=在此填入自己的密钥
```

不要将真实密钥提交到仓库或发送给其他人。重启后端后访问 `/api/v1/image/destination`。API 的额度、署名和使用规范以 Unsplash 官方文档为准。该功能需要联网；正式发布前应复核素材和平台使用条件。
