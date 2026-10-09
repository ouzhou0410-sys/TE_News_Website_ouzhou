"""
结果合并与去重模块
负责将多个站点的抓取结果进行统一处理
支持智能去重（基于标题相似度、发布时间、目标实体）
"""
import logging
from typing import List, Dict
from datetime import datetime
from models.article import Article
from filter.keyword_matcher import KeywordMatcher
from filter.smart_deduplicator import SmartDeduplicator

logger = logging.getLogger(__name__)


class ResultMerger:
    """结果合并器"""

    def __init__(self, keywords: List[str], max_results: int = 50, expand_synonyms: bool = False, 
                 enable_smart_dedup: bool = True, similarity_threshold: float = 0.85, time_window_days: int = 5):
        """
        初始化合并器
        
        Args:
            keywords: 关键词列表
            max_results: 最终输出的最大文章数量
            expand_synonyms: 是否扩展同义词（默认 False，使用精确匹配）
            enable_smart_dedup: 是否启用智能去重（默认 True）
            similarity_threshold: 标题相似度阈值（默认 0.85）
            time_window_days: 时间窗口天数（默认 5 天）
        """
        self.keywords = keywords
        self.max_results = max_results
        self.matcher = KeywordMatcher(keywords, expand_synonyms=expand_synonyms)
        self.enable_smart_dedup = enable_smart_dedup
        
        if enable_smart_dedup:
            self.smart_dedup = SmartDeduplicator(
                similarity_threshold=similarity_threshold,
                time_window_days=time_window_days
            )

    def merge(self, all_articles: List[Article]) -> List[Dict]:
        """
        合并并处理所有站点的文章
        
        Args:
            all_articles: 来自所有站点的原始文章列表
            
        Returns:
            经过评分、去重、排序后的文章字典列表
        """
        logger.info(f"开始合并 {len(all_articles)} 篇原始文章")
        
        # 1. 过滤掉无效文章
        valid_articles = [a for a in all_articles if a.is_valid()]
        logger.info(f"有效文章数量: {len(valid_articles)}")
        
        # 2. URL 去重（基础去重）
        unique_articles = self._deduplicate_by_url(valid_articles)
        logger.info(f"URL去重后文章数量: {len(unique_articles)}")
        
        # 3. 计算匹配分数（阈值：score >= 1.0）
        scored_articles = []
        for article in unique_articles:
            score = self.matcher.calculate_score(article)
            if score >= 1.0:  # 至少匹配1次才算有效
                matched_kws = self.matcher.get_matched_keywords(article)
                # 为 Article 动态添加 score 和 matched_keywords 属性用于输出
                article.score = score
                article.matched_keywords = matched_kws
                scored_articles.append(article)
        
        logger.info(f"匹配到关键词的文章数量: {len(scored_articles)}")
        
        # 4. 智能去重（基于标题相似度、时间、实体）
        if self.enable_smart_dedup and len(scored_articles) > 1:
            logger.info("\n" + "="*60)
            logger.info("执行智能去重（标题相似度 + 时间窗口 + 实体一致性）")
            logger.info("="*60)
            scored_articles = self.smart_dedup.deduplicate(scored_articles)
            logger.info(f"智能去重后文章数量: {len(scored_articles)}")
        
        # 5. 按分数降序排序
        scored_articles.sort(key=lambda x: x.score, reverse=True)
        
        # 6. 截取前 N 篇
        final_articles = scored_articles[:self.max_results]
        
        # 7. 转换为字典格式
        result_data = []
        for article in final_articles:
            data = article.to_dict()
            data['match_score'] = getattr(article, 'score', 0)
            data['matched_keywords'] = getattr(article, 'matched_keywords', [])
            result_data.append(data)
            
        logger.info(f"最终输出文章数量: {len(result_data)}")
        return result_data

    def _deduplicate_by_url(self, articles: List[Article]) -> List[Article]:
        """
        根据 URL 进行去重，保留第一篇出现的
        
        Args:
            articles: 文章列表
            
        Returns:
            去重后的文章列表
        """
        seen_urls = set()
        unique_list = []
        
        for article in articles:
            if article.url and article.url not in seen_urls:
                seen_urls.add(article.url)
                unique_list.append(article)
                
        return unique_list
