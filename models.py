"""
数据模型模块
定义新闻文章的数据结构
"""
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class Article:
    """新闻文章数据模型"""
    
    # 新闻标题
    title: str
    
    # 发布时间
    publish_time: Optional[str] = None
    
    # 作者（可选）
    author: Optional[str] = None
    
    # 新闻正文纯文本
    content: Optional[str] = None
    
    # 新闻原始URL
    url: Optional[str] = None
    
    # 爬取时间
    crawl_time: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    
    def to_dict(self) -> dict:
        """转换为字典格式，用于JSON序列化"""
        return {
            "title": self.title,
            "publish_time": self.publish_time,
            "author": self.author,
            "content": self.content,
            "url": self.url,
            "crawl_time": self.crawl_time
        }
    
    def is_valid(self) -> bool:
        """验证文章数据是否有效"""
        return bool(self.title and self.url)
