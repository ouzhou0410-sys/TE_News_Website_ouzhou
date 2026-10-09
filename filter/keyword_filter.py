"""
关键词过滤模块
负责判断新闻是否匹配关键词和时间范围
"""
import logging
from datetime import datetime
from typing import List, Optional
from models.article import Article

logger = logging.getLogger(__name__)


class KeywordFilter:
    """关键词过滤器"""
    
    def __init__(self, keywords: List[str], min_date: Optional[str] = None):
        """
        初始化过滤器
        
        Args:
            keywords: 关键词列表
            min_date: 最小日期（格式：YYYY-MM-DD），只保留此日期之后的文章
        """
        self.keywords = [kw.strip() for kw in keywords if kw.strip()]
        self.min_date = min_date
        
        # 解析最小日期
        if self.min_date:
            try:
                self.min_datetime = datetime.strptime(self.min_date, "%Y-%m-%d")
                logger.info(f"初始化关键词过滤器，关键词: {self.keywords}, 最小日期: {self.min_date}")
            except ValueError:
                logger.warning(f"日期格式错误: {min_date}，将使用默认格式 YYYY-MM-DD")
                self.min_datetime = None
        else:
            self.min_datetime = None
            logger.info(f"初始化关键词过滤器，关键词: {self.keywords}")
    
    def is_match(self, article: Article) -> bool:
        """
        判断文章是否匹配任一关键词且在时间范围内
        
        Args:
            article: 文章对象
        
        Returns:
            True表示匹配
        """
        # 首先检查时间过滤
        if not self._is_within_time_range(article):
            return False
        
        # 然后检查关键词匹配
        if not self.keywords:
            return True
        
        # 在标题中搜索
        if article.title:
            title_lower = article.title.lower()
            for keyword in self.keywords:
                if keyword.lower() in title_lower:
                    logger.debug(f"标题匹配关键词 '{keyword}': {article.title}")
                    return True
        
        # 在正文中搜索
        if article.content:
            content_lower = article.content.lower()
            for keyword in self.keywords:
                if keyword.lower() in content_lower:
                    logger.debug(f"正文匹配关键词 '{keyword}'")
                    return True
        
        return False
    
    def _is_within_time_range(self, article: Article) -> bool:
        """
        检查文章是否在时间范围内
        
        Args:
            article: 文章对象
        
        Returns:
            True表示在时间范围内
        """
        if not self.min_datetime:
            return True
        
        if not article.publish_time:
            # 如果没有发布时间，默认保留
            return True
        
        try:
            # 尝试解析发布时间（支持多种格式）
            publish_str = article.publish_time.strip()
            
            # 尝试格式1: "2026-04-24 17:07"
            if len(publish_str) >= 10:
                publish_date = datetime.strptime(publish_str[:10], "%Y-%m-%d")
            # 尝试格式2: "2026-04-24"
            elif len(publish_str) == 10:
                publish_date = datetime.strptime(publish_str, "%Y-%m-%d")
            else:
                # 无法解析，默认保留
                return True
            
            # 比较日期
            if publish_date >= self.min_datetime:
                return True
            else:
                logger.debug(f"文章发布时间 {publish_str} 早于最小日期 {self.min_date}，已过滤")
                return False
                
        except (ValueError, AttributeError) as e:
            # 日期解析失败，默认保留
            logger.debug(f"日期解析失败: {article.publish_time}, 错误: {e}")
            return True
    
    def get_matched_keywords(self, article: Article) -> List[str]:
        """
        获取文章中匹配的所有关键词
        
        Args:
            article: 文章对象
        
        Returns:
            匹配的关键词列表
        """
        matched = []
        
        text_to_search = ""
        if article.title:
            text_to_search += article.title + " "
        if article.content:
            text_to_search += article.content
        
        text_lower = text_to_search.lower()
        
        for keyword in self.keywords:
            if keyword.lower() in text_lower:
                matched.append(keyword)
        
        return matched
