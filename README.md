# 海洋世界水族馆

一个面向水族馆访客的全栈网站，提供馆内导览、海洋生物图鉴、参观预约和物种资料管理。

## 功能

- **参观导览**：浏览展区、参观指南、场馆资讯和海洋生物图鉴。
- **参观预约**：按日期选择入馆场次和人数，登录后确认预约，并在「我的预约」查看本人记录。
- **物种管理**：按中英文名或学名搜索物种、按展区筛选。拥有编辑权限的账号可以更新物种资料。

## 技术栈

展示页使用 HTML、CSS 和 JavaScript。预约和物种管理使用 Vue 3、TypeScript 与 Vite。FastAPI 提供 API，SQLite 存储账号、会话、预约和物种资料。

## 本地运行

已在 Windows PowerShell、Node.js 26 和 Python 3.14 下验证。

### 1. 进入项目目录

把下面的示例路径换成你本机的项目目录。

```powershell
cd 'C:\path\to\aquarium'
```

### 2. 安装依赖并构建前端

首次运行时执行以下命令。之前已经完成安装和构建，可直接进入第 3 步。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
```

### 3. 启动网站服务

在同一个 PowerShell 窗口中执行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

看到 `Uvicorn running on http://127.0.0.1:8000` 后，保持窗口开启。

### 4. 在浏览器打开水族馆网页

在 Edge 或 Chrome 的地址栏输入 `http://127.0.0.1:8000/`，然后回车。这里使用启动命令指定的端口 `8000`。通过浏览器地址访问，网站才能加载样式、图片和预约接口。直接双击项目里的 `index.html` 会以本地文件方式打开。

| 页面 | 本地地址 |
| --- | --- |
| 首页 | [打开首页](http://127.0.0.1:8000/) |
| 参观预约 | [打开参观预约](http://127.0.0.1:8000/booking/) |
| 我的预约 | [查看个人记录](http://127.0.0.1:8000/my-reservations/) |
| 物种管理 | [打开物种管理](http://127.0.0.1:8000/species-management/) |
| API 文档 | [打开 Swagger UI](http://127.0.0.1:8000/docs) |

程序启动时自动初始化数据库、生成未来三天的演示场次，并加载 13 条物种资料。默认数据库为 `data/aquarium.sqlite3`。需要独立的演示数据时，在启动前设置 `$env:AQUARIUM_DB = "$PWD\data\demo.sqlite3"`。

## 使用

**参观预约**。选好场次和人数后核对信息。访客可在确认时注册或登录，网站会保留刚才填写的预约信息。提交成功后进入「我的预约」。预约用于保留入馆名额，无需付款。留言和新闻订阅为展示表单。

**物种管理**。访客可直接浏览和搜索资料。若要启用编辑，先注册账号，再在 PowerShell 的项目根目录执行以下命令，将 `your_username` 替换为已注册的用户名。若服务设置了 `AQUARIUM_DB`，授权命令需指向同一个数据库。

```powershell
.venv\Scripts\python.exe server.py grant-species-editor your_username
```

登录后可搜索 `Mobula` 找到蝠鲼，修改简介并刷新确认保存结果。管理页使用数据库中的资料，公开海洋图鉴使用独立的静态数据。

## 项目结构

| 路径 | 用途 |
| --- | --- |
| `site/` | 访客展示页、账号页面、共享样式与素材 |
| `booking/` | 预约和个人预约页面 |
| `catalog/` | 物种管理界面和初始化数据 |
| `server.py`、`species_catalog.py` | FastAPI 路由、账号会话、预约和物种数据 |
| `tests/` | HTTP 集成测试 |

## 测试

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

测试使用临时数据库，覆盖预约名额并发扣减、重复提交、账号数据隔离，以及物种筛选、权限校验、编辑冲突和服务重启后的数据读取。前端类型检查随 `npm.cmd run build` 执行。
