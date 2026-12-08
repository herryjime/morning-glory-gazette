# 晨光早报公网部署指南（GitHub + 托管 PostgreSQL）

本项目已内置用户任务隔离（本机独立空间 + 账号密码跨端同步）、`psycopg` PostgreSQL 驱动转换（自动将 `postgres://` 与 `postgresql://` 转为 `postgresql+psycopg://`）、动态 `$PORT` 端口监听以及 `/health` 健康检查，可直接部署到 **Render**、**Zeabur** 或 **Railway**。

---

## 方式一：Render 一键部署（推荐，已内置 `render.yaml`）

仓库根目录已提供 `render.yaml` Blueprint 配置文件，会自动创建 **免费托管 PostgreSQL 数据库** + **Python Web 服务** 并自动绑定 `DATABASE_URL` 和随机 `SECRET_KEY`：

1. 登录 [Render Dashboard](https://dashboard.render.com/)，绑定你的 GitHub 账号（`herryjime`）。
2. 点击右上角 **New +** -> 选择 **Blueprint**。
3. 选择 GitHub 仓库 **`herryjime/morning-glory-gazette`**，点击 **Apply**。
4. 等待 2~3 分钟构建完成，点击生成的 `https://morning-glory-gazette.onrender.com` 即可公网访问（任务、单词词库、2026-2027 节假日数据都会自动建表初始化在 PostgreSQL 中，容器休眠或重启不会丢失任务数据）。

> 可选环境变量：如需开启 Unsplash 地点照片或接口盒子天气，可在 Render 服务 **Environment** 中额外添加 `UNSPLASH_ACCESS_KEY` 或 `APIHZ_ID` / `APIHZ_KEY`。

---

## 方式二：Zeabur / Railway 部署（国内访问更稳）

1. 在 **Zeabur** 或 **Railway** 新建 Project：
   - 点击 **Add Service -> Database -> PostgreSQL**（创建托管 PostgreSQL 数据库）。
   - 点击 **Add Service -> GitHub**，选择 **`herryjime/morning-glory-gazette`**（平台会自动识别 `Dockerfile` 或 `Procfile` 启动服务）。
2. 在 Web 服务的 **Variables（环境变量）** 中配置：
   - `DATABASE_URL`：填入同项目下 PostgreSQL 服务提供的连接串（Railway / Zeabur 支持一键引用 `${POSTGRES_URI}` 或 `${DATABASE_URL}`）。
   - `SECRET_KEY`：填入任意一段随机长字符串（用于任务账号登录令牌签名）。
3. 在 **Networking / Domain** 中点击 **Generate Domain** 生成免费 HTTPS 公网域名即可分享给同学访问。

---

## 方式三：Linux 云服务器 Docker Compose 部署

在安装 Docker Compose 的 Linux 服务器上执行：

```bash
docker compose up -d --build
curl http://127.0.0.1:8000/health
```

Docker 命名卷 `morning_data` 会持久化保存 `/data/app.db`，配合 Caddy / Nginx 反向代理即可提供 HTTPS 公网访问。
