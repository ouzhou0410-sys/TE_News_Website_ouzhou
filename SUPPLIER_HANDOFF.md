# 供应商交接说明

## 当前本地配置

- `.env.example` 和 `.env_example` 均为本地 `.env` 的脱敏配置样例：保留模型、接口地址与运行参数，所有 API 密钥留空。
- 部署时复制其中一份为 `.env`，通过安全渠道配置所需密钥。不要提交真实 `.env`。
- 本地请求 DeepSeek 官方接口，模型请求名称为 `deepseek-v4-flash`；该名称不等于固定的后台模型版本。
- `config/settings.py` 仍支持硅基流动：若运行环境中存在非空 `SILICONFLOW_API_KEY`，将优先选择硅基流动。复现本地配置时请勿设置该变量；已有系统环境变量可能覆盖 `.env`。

## 本次同步

- `adapters/retail_adapter.py`：兼容句号和分号，保留全部句子，单句同样添加数据标记，并支持四位数销量。
- `tests/test_retail_text.py`：对应离线回归测试。运行 `python -m unittest discover -s tests -p 'test_retail_text.py'`。
- 安装依赖：`python -m pip install -r requirements.txt`；浏览器相关依赖另见 README。
- 全流程入口为 `python auto_run.py`，可能调用付费 AI 接口并写入数据库，请使用测试密钥、测试端点，并先检查 `output/` 中是否存在遗留数据。

## 尚未统一的云端配置

`.github/workflows/auto_crawl.yml` 仍是原有的硅基流动 V3 配置，会在 GitHub 运行时重新生成 `.env`，不会自动使用这些样例。本次仅同步交接文件，未修改云端定时任务、GitHub Secrets 或本机定时任务，也未验证云端任务是否正常运行。

## 不包含

真实密钥、虚拟环境、浏览器驱动缓存、日志、抓取结果、备份文件、个人办公文档。原本地 `.env` 保持不变。
