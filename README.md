# 汽车新闻爬虫 & AI 自动化工作流系统

多网站汽车新闻与数据爬取 + DeepSeekAI 自动总结 + Supabase 多分类数据库推送，支持手动运行与 Windows 任务计划定时触发。

## 系统架构

```
爬虫层                     工作流层                    输出层
┌──────────────────┐   ┌─────────────────────┐   ┌──────────────┐
│ 适配器        │   │ watchdog 文件监控    │   │ DeepSeek 总结 │
│ 并行爬取            │──►│ 监听 output/        │──►│ 多库推送      │
│ 高级关键词过滤      │   │ 自动触发 AI + 推送   │   │ 文件清理      │
│ Selenium 动态渲染  │   │ 单次运行:auto_run.py │   │ 日志归档      │
└──────────────────┘   └─────────────────────┘   └──────────────┘
        │                                              │
        ▼                                              ▼
   output/*.json                          Supabase / 外部 API 接口
```

## 支持的站点

| 站点 | 适配器 | 是否需要 Selenium |
|------|--------|-------------------|
| 中国汽车网 | `cnautonews_adapter` | 否 |
| 盖世汽车 | `gasgoo_adapter` | 否 |
| 中国汽车工业协会 | `caam_adapter` | 否 |
| 乘联会 | `cpca_adapter` | 否 |
| 腾讯新闻汽车 | `tencent_auto_adapter` | 是 |
| INABR（汽车商业评论） | `inabr_adapter` | 是 |
| KR36 Travel | `kr36_travel_adapter` | 是 |
| 新浪汽车 | `sina_auto_adapter` | 否 |
| 第一财经汽车 | `yicai_adapter` | 否 |
| 财联社深度 | `cls_adapter` | 否 |
| 中国证券网汽车 | `cnstock_adapter` | 是 |
| 大宗商品数据 | `commodities_adapter` | 否 |
| 汇率数据 | `exchange_adapter` | 否 |
| 乘用车零售数据 | `retail_adapter` | 否 |
| 国内政策数据 | `domestic_policy_adapter` | 否 |
| 微信文章 | `wechat_adapter` | 否 |
| 搜狐汽车 | `sohu_auto_adapter` | 否 |
| 新浪财经个股 | `sina_finance_stock_adapter` | 否 |
| BigBit（汽车资讯） | `bigbit_adapter` | 否 |

> Selenium 未安装时，对应站点自动降级为普通请求模式。

## 数据库推送分类（6 类）

| 分类 | 端点配置 | 用途 |
|------|----------|------|
| Tier1 | `DB_ENDPOINT` / `DB_API_KEY` | 主流汽车新闻主库（必填） |
| Competitor | `COMPETITOR_DB_*` | 竞品数据（不设置则复用 Tier1） |
| Technique | `TECHNIQUE_DB_*` | 技术类资讯 |
| Commodities | `COMMODITIES_DB_*` | 大宗商品价格 |
| Exchange | `EXCHANGE_DB_*` | 汇率数据 |
| Retail | `RETAIL_DB_*` | CPCA 乘用车零售 |
| Policy | `POLICY_DB_*` | 政策类资讯 |

## 项目结构

```
pythonProject4/
├── main_unified_search_v2.py   # 多站点爬虫主入口
├── auto_run.py                 # 全自动一次性入口（爬虫→AI→推送→清理）
├── workflow_manager.py         # 工作流常驻监听（watchdog + AI + 推送）
├── crawler.py                  # 旧版单次爬虫入口
├── filters.py                  # 高级关键词过滤器
├── main.py                     # 旧版主入口
├── run_scheduled_task.bat      # Windows 任务计划程序入口
├── run_weekly_task.bat         # 周任务入口
│
├── adapters/                   # 站点适配器（19 个，对应上表）
│   ├── base_adapter.py         # 适配器基类（requests / aiohttp 并行）
│   ├── ...
│
├── config/
│   ├── settings.py             # 全局配置（API Key、并发数、提示词映射）
│   └── prompts/                # AI 提示词模板
│       ├── tier1.txt
│       ├── policy.txt
│       ├── competitor.txt
│       └── technique.txt
│
├── filter/                     # 关键词过滤（AND/OR/NOT 布尔逻辑）
├── models/                     # 数据模型（Article）
├── monitor/                    # watchdog 文件监控
├── parser/                     # HTML 解析工具
├── processor/
│   ├── summary_processor.py    # AI 总结（硅基流动/DeepSeek）
│   └── db_pusher.py            # 多分类数据库推送
├── storage/                    # JSON 存储层
├── workflow_utils/             # 日志、文件处理工具
├── output/                     # 爬虫输出 → 工作流输入
│
├── .env                        # 环境变量（真实 API Key，勿提交）
├── .env_example                # 环境变量示例（提交到仓库）
├── requirements.txt            # Python 依赖
└── README.md                   # 本文件
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env_example` 为 `.env`，填入真实 API Key 与数据库端点：

```bash
cp .env_example .env       # Linux / macOS
copy .env_example .env     # Windows
```

至少需要配置：
- `SILICONFLOW_API_KEY`（推荐）或 `DEEPSEEK_API_KEY`（备用）
- `DB_ENDPOINT` + `DB_API_KEY`（Tier1 主库）

其他分类数据库端点可选填，不填则默认复用 Tier1 配置。

### 3. 运行爬虫（手动）

```bash
python main_unified_search_v2.py
```

关键词在 `main_unified_search_v2.py` 顶部的 `CODE_KEYWORD_CATEGORIES` 中配置：

```python
CODE_KEYWORD_CATEGORIES = {
    "tier1": "(南通港首次承接)",
    "市场类": "(销量 OR 出口) AND (新能源)",
}
```

### 4. 运行工作流（监听模式）

终端 1 启动常驻监听，终端 2 触发爬虫：

```bash
# 终端 1：常驻监听 output/ 文件夹
python workflow_manager.py

# 终端 2：触发爬虫
python main_unified_search_v2.py
```

爬虫产出 → 工作流自动 AI 总结 → 推送数据库 → 清理文件。

### 5. 全自动一次运行

```bash
python auto_run.py
```

一次完成：爬虫 → AI 总结 → 多库推送 → 清理。

## 关键词过滤语法

支持 AND / OR / NOT 布尔逻辑：

```
(工信部 OR 发改委 OR 财政部)          ← 第一组（OR 表示组内任一匹配）
AND
(发布 OR 通知 OR 公告)               ← 第二组
AND
(新能源汽车 OR 电动汽车)             ← 第三组
NOT
(商用车 OR 重卡)                     ← 排除包含这些词的文章
```

**规则**：文章必须匹配所有 AND 条件组，且不包含 NOT 中的任何关键词。

相似度计算加权方式（去除重复文章）：字符级 Jaccard 30% + 分词 Jaccard 40% + LCS 30%。

## 定时自动运行

### Windows 任务计划程序

1. `Win+R` → `taskschd.msc` → 回车
2. 创建基本任务，操作选「启动程序」
3. 程序填：`项目绝对路径\run_scheduled_task.bat`
4. 设置触发时间（如每天 08:00）

### 修改定时时间（避免 schtasks 密码问题）

```powershell
$t = Get-ScheduledTask -TaskName '汽车新闻自动调度'
$t.Triggers[0].StartBoundary = '2026-07-25T08:00:00'
Set-ScheduledTask $t
```

## 部署到 Linux 服务器

```bash
# 每天早上 8:00 自动运行（服务器时区）
0 8 * * * cd /path/to/project && /usr/bin/python3 auto_run.py >> auto_run.log 2>&1
```

服务器上 Selenium 站点需安装 Chrome + ChromeDriver，或使用 headless 模式。

## 工作流参数

通过 `.env` 调优（默认值见 `config/settings.py`）：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `MAX_CONCURRENT_REQUESTS` | 5 | 全局最大并发请求数 |
| `REQUEST_TIMEOUT` | 60 | HTTP 请求超时（秒） |
| `RETRY_TIMES` | 3 | 失败重试次数 |
| `LOG_LEVEL` | INFO | 日志级别 |
| `LOG_FILE` | workflow.log | 日志文件名 |

## 注意事项

- 遵守网站 robots.txt，程序已内置随机延时（1-3秒）
- Selenium 未安装时，对应站点自动降级为普通 requests 模式
- `.env` 包含 API Key，**请勿提交到 Git**
- `output/` 目录下的文件在工作流处理完成后会自动清理
- 适配器基类已支持 aiohttp 异步并行（适用于 requests 类型适配器），Selenium 适配器仍建议控制并发在 3-5

## 许可证

MIT License
