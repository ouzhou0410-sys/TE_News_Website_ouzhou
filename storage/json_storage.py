"""
存储模块
负责将爬取结果保存到 JSON 文件
"""
import json
import logging
from typing import List
from models.article import Article

logger = logging.getLogger(__name__)


class JsonStorage:
    def __init__(self, filename: str = "news_results.json"):
        self.filename = filename

    def save(self, articles: List[Article]):
        data = [art.to_dict() for art in articles]
        try:
            with open(self.filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"成功保存 {len(data)} 条数据到 {self.filename}")
        except Exception as e:
            logger.error(f"保存文件失败: {e}")
