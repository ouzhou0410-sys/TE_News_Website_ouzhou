"""
配置管理模块
"""
import os
from dotenv import load_dotenv
from typing import Dict

# 加载环境变量
load_dotenv()


class Config:
    """工作流配置类"""
    
    # 硅基流动 API 配置（默认使用）
    SILICONFLOW_API_KEY = os.getenv("SILICONFLOW_API_KEY", "")
    SILICONFLOW_API_URL = os.getenv("SILICONFLOW_API_URL", "https://api.siliconflow.cn/v1/chat/completions")
    SILICONFLOW_MODEL = os.getenv("SILICONFLOW_MODEL", "deepseek-ai/DeepSeek-V3")
    
    # DeepSeek API 配置（备用）
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_API_URL = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/v1/chat/completions")
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    
    # 当前使用的 API 配置（默认使用硅基流动）
    LLM_API_KEY = SILICONFLOW_API_KEY if SILICONFLOW_API_KEY else DEEPSEEK_API_KEY
    LLM_API_URL = SILICONFLOW_API_URL if SILICONFLOW_API_KEY else DEEPSEEK_API_URL
    LLM_MODEL = SILICONFLOW_MODEL if SILICONFLOW_API_KEY else DEEPSEEK_MODEL
    
    # 数据库推送配置（从 .env / GitHub Secrets 读取）
    DB_ENDPOINT = os.getenv("DB_ENDPOINT", "")
    DB_API_KEY = os.getenv("DB_API_KEY", "")
    
    # 工作流配置
    OUTPUT_FOLDER = os.getenv("OUTPUT_FOLDER", "output")
    MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", "5"))
    REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "60"))
    RETRY_TIMES = int(os.getenv("RETRY_TIMES", "3"))
    
    # 日志配置
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE = os.getenv("LOG_FILE", "workflow.log")
    
    # 分类与提示词文件映射
    CATEGORY_PROMPT_MAP = {
        "tier1": "config/prompts/tier1.txt",
        "policy": "config/prompts/policy.txt",
        "competitor": "config/prompts/competitor.txt",
        "technique": "config/prompts/technique.txt",
        "市场类": "config/prompts/market.txt",
        "技术类": "config/prompts/tech.txt",
        "企业类": "config/prompts/company.txt"
    }
    
    @classmethod
    def validate(cls):
        """验证必要配置是否存在"""
        if not cls.LLM_API_KEY:
            raise ValueError("LLM API KEY 未配置（请配置 SILICONFLOW_API_KEY 或 DEEPSEEK_API_KEY）")
        
        # 数据库配置暂时不强制要求
        if cls.DB_ENDPOINT:
            print("✅ 配置验证通过（数据库已配置）")
        else:
            print("✅ 配置验证通过（数据库未配置，仅输出到控制台）")


# 便捷访问
config = Config()
