"""
统一站点适配器基类
定义所有站点适配器必须实现的接口
"""
from abc import ABC, abstractmethod
from typing import List, Optional
import logging
from datetime import datetime
from models.article import Article

logger = logging.getLogger(__name__)


class BaseSiteAdapter(ABC):
    """站点适配器抽象基类"""

    def __init__(self, keywords: List[str], max_articles: int = 50, min_date: str = "2026-05-27", date_mode: str = "yesterday", max_date: str = None):
        """
        初始化适配器
        
        Args:
            keywords: 关键词列表
            max_articles: 最大抓取文章数量
            min_date: 最小日期（格式：YYYY-MM-DD）
            date_mode: 日期筛选模式
                - "yesterday": 只保留 min_date 当天的文章（精确匹配）
                - "last_30_days": 保留 >= min_date 的所有文章（范围匹配）
                - "last_week": 保留 min_date ~ max_date 范围内的文章（上周一到上周日）
            max_date: 最大日期（格式：YYYY-MM-DD），仅在 last_week 模式下使用
        """
        self.keywords = keywords
        self.max_articles = max_articles
        self.min_date = min_date
        self.date_mode = date_mode
        self.max_date = max_date
        self.session = None  # 由子类初始化 requests.Session

    @property
    @abstractmethod
    def site_name(self) -> str:
        """返回站点名称标识"""
        pass

    @abstractmethod
    def fetch_article_list(self) -> List[Article]:
        """
        抓取文章列表（元数据）
        
        Returns:
            文章对象列表（至少包含 title, url, publish_time）
        """
        pass

    @abstractmethod
    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """
        抓取文章详情（正文内容）
        
        Args:
            article: 文章对象（已有标题、URL等元数据）
            
        Returns:
            填充了正文内容的文章对象，失败返回 None
        """
        pass

    def run(self) -> List[Article]:
        """
        执行完整的爬取流程
        
        Returns:
            爬取到的文章列表
        """
        logger.info(f"开始爬取站点: {self.site_name}")
        articles = []
        
        try:
            # 1. 获取文章列表
            raw_articles = self.fetch_article_list()
            logger.info(f"获取到 {len(raw_articles)} 篇候选文章")
            
            # 2. 逐个获取详情
            for idx, article in enumerate(raw_articles):
                if len(articles) >= self.max_articles:
                    logger.info(f"已达到最大文章数限制: {self.max_articles}")
                    break
                
                logger.info(f"正在处理第 {idx + 1}/{len(raw_articles)} 篇文章: {article.title}")
                
                try:
                    detailed_article = self.fetch_article_detail(article)
                    if detailed_article and detailed_article.content:
                        # 日期过滤
                        if self.min_date:
                            publish_date = detailed_article.parse_publish_date()
                            if publish_date:
                                target_date = datetime.strptime(self.min_date, "%Y-%m-%d")
                                publish_date_date = publish_date.date()
                                target_date_date = target_date.date()
                                
                                if self.date_mode == "last_30_days":
                                    # 范围模式：保留 >= min_date 的文章
                                    if publish_date_date < target_date_date:
                                        logger.debug(f"文章日期 {detailed_article.publish_time} 早于 {self.min_date}，跳过")
                                        continue
                                elif self.date_mode == "last_week":
                                    # 上周范围模式：保留 min_date <= 日期 <= max_date 的文章
                                    if publish_date_date < target_date_date:
                                        logger.debug(f"文章日期 {detailed_article.publish_time} 早于 {self.min_date}，跳过")
                                        continue
                                    if self.max_date:
                                        max_date_obj = datetime.strptime(self.max_date, "%Y-%m-%d").date()
                                        if publish_date_date > max_date_obj:
                                            logger.debug(f"文章日期 {detailed_article.publish_time} 晚于 {self.max_date}，跳过")
                                            continue
                                else:
                                    # 精确模式：只保留 min_date 当天的文章
                                    if publish_date_date != target_date_date:
                                        logger.debug(f"文章日期 {detailed_article.publish_time} 不是 {self.min_date}，跳过")
                                        continue
                        
                        articles.append(detailed_article)
                        logger.debug(f"成功获取正文: {detailed_article.title[:50]}...")
                    else:
                        logger.warning(f"未能获取正文: {article.title}")
                except Exception as e:
                    logger.error(f"获取文章详情失败: {article.url}, 错误: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"站点 {self.site_name} 爬取过程出错: {e}")
        
        logger.info(f"站点 {self.site_name} 爬取完成，共获取 {len(articles)} 篇有效文章")
        return articles
