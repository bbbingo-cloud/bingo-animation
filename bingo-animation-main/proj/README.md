# 基于鲲鹏云的智能动漫推荐平台

本项目根据项目文档实现前后端分离的智能动漫推荐与运营平台。

## 技术栈

- 后端：FastAPI + SQLite + JWT + PBKDF2 密码哈希
- 前端：Vue 3 + Vite + 原生 CSS
- 部署：Docker Compose，兼容 ARM64/openEuler 环境

## 默认账号

- 管理员：admin / 123456
- 普通用户：demo / 123456

## 本地启动

### 后端

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 前端

```bash
cd frontend
npm install
npm run dev
```

前端默认访问 `http://localhost:5173`，后端接口默认访问 `http://localhost:8000`。

## 主要功能

- 用户注册、登录、兴趣标签选择
- 动漫发现、搜索、筛选、详情
- 五星评分、短评发布
- 追番清单：想看、在看、看过、进度打卡
- 首页个性化推荐与详情页相似推荐
- 管理端数据看板、内容 CRUD
- 推荐参数、外部集成任务、审计日志
