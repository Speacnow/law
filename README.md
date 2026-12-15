# 法律法规汇编

按学科分类的法律法规站点：左侧目录，右侧全文阅读。基础数据来自
[竹马 · 法律法规汇编](https://www.zhumavip.com/w/fvhuibian?businessType=104&legalQuestionType=1&mineType=)，公安 / 信访新增数据来自全国人大国家法律法规数据库、中国政府网、国务院公报和国家信访局，支持一键 / 定时同步。

当前收录：**10 个学科 / 295 部法律法规 / 约 232 万字**（基础 8 学科 247 部 + 公安 33 部 + 信访 15 部）。

![首页](docs/preview-home.png)

## 快速开始（本机）

```bat
start.bat          :: 或 python server.py
```

浏览器打开 `http://127.0.0.1:8123`。服务自带后台同步线程：启动补跑一次，之后每天检查一次版本。

手机访问：start.bat 启动时已监听局域网，用它打印的「手机用这个」地址在手机浏览器打开即可（详见 [DEPLOY.md](DEPLOY.md#15-手机访问局域网--外网)）。

![阅读器](docs/preview-reader.png)

## 部署到手机 / 线上

完整步骤见 **[DEPLOY.md](DEPLOY.md)**，三种方式共用同一套同步逻辑：

| 方式 | 页面 | 更新触发 | 点击更新 | 费用 |
| --- | --- | --- | --- | --- |
| 本机 | `server.py` | 服务内置定时 | ✅ | 0 |
| GitHub + Pages | Pages | GitHub Actions（每天 06:07，可能延后） | 需配 Worker | 0 |
| Cloudflare Pages + Worker | Pages | Actions + Worker 兜底 | ✅ | 0 |

## 安装成手机 App（PWA）

已按 PWA 做好：不用上架应用商店，也不用装 APK，装上后桌面出现红色「法」图标，点击就是独立窗口、没有浏览器地址栏。

1. 手机浏览器打开 <https://speacnow.github.io/law/>（安卓建议 Chrome / Edge；iPhone 用 Safari）。
2. 首页点「安装到手机」；没有出现按钮时，用浏览器菜单选「安装应用」或「添加到主屏幕」。
3. iPhone 没有安装按钮：Safari 点分享 → 「添加到主屏幕」。

装好后和普通 App 一样从桌面打开。联网时自动拿到最新页面和法规数据；离线能打开首页和之前读过的法律。以后要真正的 `.apk` 安装包，可以再基于此页面包一层 WebView。

## 架构：一个核心 + 三个入口

```
tools/sync.py                      基础数据：查版本 → 拉目录 → diff → 拉正文 → 写盘
tools/official_sync.py             官方数据：公安 / 信访 48 部，按来源同步并缓存未变 docx
   ├─ 入口 1  python tools/sync.py --once          ← 计划任务 / GitHub Actions / 任何 CI
   ├─ 入口 1b python tools/official_sync.py --once ← 官方数据同步（与基础同步串行）
   ├─ 入口 2  POST /api/update                     ← server.py（本机、VPS，两个脚本一起跑）
   └─ 入口 3  Cloudflare Worker                    ← 静态托管下的按钮（转触发 Actions）
```

同步逻辑与触发方式解耦：换部署平台只改「谁调用它」，基础与官方同步脚本不动。

一次同步做什么：

1. 基础数据查 `lawVersion`，和 `data/sync-state.json` 比 —— **没变就跳过下载**；
2. 变了才拉目录 `listV2`，按 `id` 比出新增 / 下架 / 改名 / 换学科；
3. 拉正文（8 个学科各 1 次请求，约 3 秒），按法律拆成 `data/laws/<id>.json`；
4. 原子写入，写 `last-update.json` 与 `changelog/YYYY-MM-DD.json`；
5. 失败则整批放弃，不会留下半套数据。

官方数据（`tools/official_sync.py`）每次同步会按标题查询国家法律法规数据库确认版本；bbbs / 公布日期 / 施行日期都没变时复用本地 docx 解析结果，变了的才重新下载；中国政府网、国务院公报、国家信访局的页面每次核对，只有正文哈希变化才重写文件。48 部中任何一部缺失且无旧数据时整批不发布，避免半套数据上线。

## 目录结构

```
law/
├─ index.html                  页面骨架
├─ manifest.webmanifest        PWA 清单（名称、图标、独立窗口启动）
├─ sw.js                       Service Worker（在线优先、离线回退缓存）
├─ server.py                   本地服务 + /api/status、/api/update + 后台定时
├─ start.bat                   一键启动（本机 + 局域网，手机可访问）
├─ assets/
│  ├─ config.js                站点配置（同步接口地址、轮询时长）
│  ├─ app.js                   目录、搜索、阅读器、同步交互
│  ├─ icons/                   PWA / 桌面图标（由 tools/make_icons.py 生成）
│  └─ styles.css
├─ data/
│  ├─ catalog.json / catalog.js        目录：学科 → 法律 → 章节数
│  ├─ official-catalog.json / .js      公安 / 信访官方目录（前端合并显示）
│  ├─ laws/<lawId>.json                正文：章节 + 条文
│  ├─ official-laws/<lawId>.json       公安 / 信访正文
│  ├─ content-manifest.json            正文清单（哈希 / 章节 / 字数）
│  ├─ official-manifest.json           官方正文清单（版本 / 哈希 / 字数）
│  ├─ sync-state.json                  上次同步的版本号
│  ├─ last-update.json                 上次同步结果
│  ├─ official-sync-state.json         官方同步状态
│  ├─ official-last-check.json         官方核对记录
│  ├─ changelog/YYYY-MM-DD.json        变更记录
│  ├─ official-changelog/              官方变更记录
│  ├─ heartbeat.json                   心跳时间戳（防 60 天无提交被暂停）
│  └─ source-listV2.json               目录原始树（含编 / 分编）
├─ tools/
│  ├─ sync.py                  核心同步（目录 + 正文）
│  ├─ official_sync.py         官方来源同步（公安 / 信访）
│  ├─ fetch_source.py          只抓原始目录树
│  ├─ build_catalog.py         构建 / 比对 / 写盘
│  └─ heartbeat.py             每月写一次时间戳，保持仓库活跃
├─ cloudflare/
│  ├─ worker.js                按钮代理 → GitHub Actions
│  └─ wrangler.toml
├─ .github/workflows/sync.yml  每天自动同步
└─ docs/                       预览截图
```

## 功能

- **目录**：10 学科手风琴，记住展开状态；「全部展开 / 收起」
- **阅读器**：细体正文、无首行缩进，章节标题加粗；右侧悬浮「目录」按钮弹出 编 / 分编 / 章 结构，支持 `#/law/1806/ch/1855` 深链定位
- **搜索**：首页过滤法律名称；进入法律后自动切换为**正文检索**（条文 + 章节标题 + 条号），命中高亮、顶部工具栏显示「第 N / M 处」并可上下切换，输入 `563` 直接定位「第五百六十三条」；左侧目录在法律页不再过滤
- **同步**：一键 / 定时；有更新时按钮亮红点；同步后自动刷新数据与「详情」中的更新时间
- **条文复制**：点条文编号（如「第五百六十三条」）自动复制「法名 + 编/章/节 + 条号 + 原文 + 一句提问」，粘到任意 AI 对话框即可问（不跳转、不调用 API）
- **移动端**：≤860px 侧栏转抽屉，正文按需加载单部法；搜索框聚焦时自动展开

![目录抽屉](docs/preview-toc-drawer.png)

## 数据来源

```
GET  /api/laws/listV2                        目录树
POST /api/laws/info   {"id": 学科id}          该学科全部章节正文（纯文本）
GET  /api/office/laws/lawVersion             目录版本号
```

节点类型：`0` 学科、`1` 法律（带编章）、`2` 编、`3` 分编、`4` 章（正文挂在叶子上）。
深度为 1 且 `type=4` 的是不分章节的单篇法律（如《反分裂国家法》）。

> 实测 `businessType`、`legalQuestionType`、`mineType` 传任何值返回都相同，均为这 8 个学科。

官方补充数据来源：

```
全国人大国家法律法规数据库  https://flk.npc.gov.cn/     （40 部，按标题和版本同步 docx）
中国政府网 / 国家规章库     https://www.gov.cn/          （4 部）
国务院公报                  http://www.gov.cn/gongbao/  （机动车驾驶证申领和使用规定，2024 年修正）
国家信访局                  https://www.gjxfj.gov.cn/    （信访工作条例、依法分类处理规则、满意度评价办法）
```

公安 33 部、信访 15 部均使用 9xxxxx 编号，与基础目录的 1xxx–4xxx 编号不冲突；更新时分别生成 `data/official-*`，不覆盖基础同步产物。

## 命令行速查

```bat
python server.py                       :: 启动（含后台自动同步）
python server.py --no-auto-sync        :: 不自动同步
python server.py --bind 0.0.0.0        :: 允许局域网访问
python server.py --update-only         :: 同步一次后退出

python tools/sync.py --once            :: 同上（CI / 计划任务）
python tools/sync.py --check           :: 只比较版本号
python tools/sync.py --once --force    :: 忽略版本号强制重抓
python tools/sync.py --once --dry-run  :: 抓取但不写盘

python tools/official_sync.py --once         :: 只同步公安 / 信访官方数据
python tools/official_sync.py --once --force :: 忽略缓存，全部重新下载
python tools/official_sync.py --once --dry-run :: 只抓取校验，不写盘

python tools/heartbeat.py --force      :: 手动更新心跳（防定时任务被暂停）
```

## 注意

- 基础正文为源站公开条文文本，公安 / 信访数据来自上述官方网站；同步流程会核对这些官方来源的版本 / 正文，仍建议正式引用前到 [国家法律法规数据库](https://flk.npc.gov.cn/) 核对。
- 部署细节、故障排查、Worker 配置见 [DEPLOY.md](DEPLOY.md)。




