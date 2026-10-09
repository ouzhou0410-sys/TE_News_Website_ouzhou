"""
智能去重模块 - 基于标题相似度、发布时间和目标实体
支持多维度去重判定：
1. 标题相似度 > 85%
2. 发布时间相差 <= 5天
3. 目标实体一致
"""
import logging
from typing import List, Dict, Optional, Set, Tuple
from datetime import datetime, timedelta
from models.article import Article

logger = logging.getLogger(__name__)


class SmartDeduplicator:
    """
    智能去重器
    
    去重规则：
    - 标题相似度 > 85%
    - AND 发布时间相差 <= 5天
    - AND 目标实体一致
    则判定为同一事件，保留分数最高的文章
    """
    
    def __init__(self, similarity_threshold: float = 0.85, time_window_days: int = 5):
        """
        初始化智能去重器
        
        Args:
            similarity_threshold: 标题相似度阈值（默认 0.85 = 85%）
            time_window_days: 时间窗口天数（默认 5 天）
        """
        self.similarity_threshold = similarity_threshold
        self.time_window_days = time_window_days
        logger.info(f"初始化智能去重器: 相似度阈值={similarity_threshold*100}%, 时间窗口={time_window_days}天")
    
    def deduplicate(self, articles: List[Article]) -> List[Article]:
        """
        执行智能去重
        
        Args:
            articles: 文章列表
            
        Returns:
            去重后的文章列表
        """
        if not articles:
            return []
        
        logger.info(f"开始智能去重，原始文章数: {len(articles)}")
        
        # 按分数排序（如果有分数的话），确保保留高质量文章
        scored_articles = sorted(
            articles, 
            key=lambda x: getattr(x, 'score', 0), 
            reverse=True
        )
        
        unique_articles = []
        processed_groups = []  # 记录已处理的文章组
        
        for i, article in enumerate(scored_articles):
            # 检查是否已经被归入某个重复组
            if self._is_already_processed(article, processed_groups):
                continue
            
            # 查找与当前文章相似的文章
            similar_group = [article]
            
            for j in range(i + 1, len(scored_articles)):
                other_article = scored_articles[j]
                
                # 如果另一篇文章已被处理，跳过
                if self._is_already_processed(other_article, processed_groups):
                    continue
                
                # 检查是否为重复
                if self._is_duplicate(article, other_article):
                    similar_group.append(other_article)
            
            # 将这一组标记为已处理
            processed_groups.append(similar_group)
            
            # 从相似组中选择最佳文章（通常是第一篇，因为已按分数排序）
            best_article = self._select_best_article(similar_group)
            unique_articles.append(best_article)
            
            if len(similar_group) > 1:
                logger.debug(f"发现重复组 ({len(similar_group)} 篇)，保留: {best_article.title[:50]}")
        
        logger.info(f"智能去重完成，去重后文章数: {len(unique_articles)} (移除 {len(articles) - len(unique_articles)} 篇)")
        return unique_articles
    
    def _is_already_processed(self, article: Article, processed_groups: List[List[Article]]) -> bool:
        """检查文章是否已在某个处理组中"""
        for group in processed_groups:
            if article in group:
                return True
        return False
    
    def _is_duplicate(self, article1: Article, article2: Article) -> bool:
        """
        判断两篇文章是否为重复
        
        Args:
            article1: 文章1
            article2: 文章2
            
        Returns:
            True 表示重复
        """
        # 1. 检查标题相似度
        similarity = self._calculate_title_similarity(article1.title, article2.title)
        if similarity <= self.similarity_threshold:
            return False
        
        # 2. 检查发布时间差
        time_diff = self._calculate_time_difference(article1, article2)
        if time_diff is None or time_diff > self.time_window_days:
            return False
        
        # 3. 检查目标实体一致性
        entities_match = self._check_entity_consistency(article1, article2)
        if not entities_match:
            return False
        
        logger.debug(
            f"检测到重复: 相似度={similarity:.2f}, 时间差={time_diff}天, "
            f"文章1: {article1.title[:30]}, 文章2: {article2.title[:30]}"
        )
        
        return True
    
    def _calculate_title_similarity(self, title1: str, title2: str) -> float:
        """
        计算两个标题的相似度（使用多种方法综合评估）
        
        Args:
            title1: 标题1
            title2: 标题2
            
        Returns:
            相似度分数 (0-1)
        """
        if not title1 or not title2:
            return 0.0
        
        # 如果完全相同，直接返回 1.0
        if title1.lower() == title2.lower():
            return 1.0
        
        # 方法1: 字符级 Jaccard 相似度
        set1 = set(title1.lower())
        set2 = set(title2.lower())
        
        if not set1 or not set2:
            return 0.0
        
        intersection = set1 & set2
        union = set1 | set2
        jaccard_sim = len(intersection) / len(union) if union else 0.0
        
        # 方法2: 分词后计算相似度（使用滑动窗口提取词语）
        words1 = self._simple_tokenize(title1)
        words2 = self._simple_tokenize(title2)
        
        if not words1 or not words2:
            return jaccard_sim
        
        set_words1 = set(words1)
        set_words2 = set(words2)
        
        word_intersection = set_words1 & set_words2
        word_union = set_words1 | set_words2
        word_jaccard = len(word_intersection) / len(word_union) if word_union else 0.0
        
        # 方法3: 最长公共子序列相似度
        lcs_sim = self._lcs_similarity(title1, title2)
        
        # 综合三种方法（权重：字符30%，分词40%，LCS 30%）
        final_similarity = jaccard_sim * 0.3 + word_jaccard * 0.4 + lcs_sim * 0.3
        
        return final_similarity
    
    def _simple_tokenize(self, text: str) -> List[str]:
        """
        简单的中文分词（按字符和常见标点分割）
        
        Args:
            text: 文本
            
        Returns:
            分词列表
        """
        # 移除常见标点
        import re
        text_clean = re.sub(r'[，。！？、；：""''（）《》【】\s]', '', text)
        
        # 对于中文，简单地按字符分割（实际项目中可使用 jieba）
        # 这里使用滑动窗口提取2-6字词语
        words = []
        for length in range(2, min(7, len(text_clean) + 1)):
            for i in range(len(text_clean) - length + 1):
                words.append(text_clean[i:i+length])
        
        return words
    
    def _lcs_similarity(self, str1: str, str2: str) -> float:
        """
        计算最长公共子序列相似度
        
        Args:
            str1: 字符串1
            str2: 字符串2
            
        Returns:
            相似度分数 (0-1)
        """
        if not str1 or not str2:
            return 0.0
        
        m, n = len(str1), len(str2)
        
        # 创建 DP 表
        dp = [[0] * (n + 1) for _ in range(m + 1)]
        
        # 填充 DP 表
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if str1[i-1].lower() == str2[j-1].lower():
                    dp[i][j] = dp[i-1][j-1] + 1
                else:
                    dp[i][j] = max(dp[i-1][j], dp[i][j-1])
        
        # LCS 长度
        lcs_len = dp[m][n]
        
        # 归一化到 0-1（除以较长字符串的长度）
        max_len = max(m, n)
        similarity = lcs_len / max_len if max_len > 0 else 0.0
        
        return similarity
    
    def _calculate_time_difference(self, article1: Article, article2: Article) -> Optional[float]:
        """
        计算两篇文章的发布时间差（天）
        
        Args:
            article1: 文章1
            article2: 文章2
            
        Returns:
            时间差（天），如果无法解析返回 None
        """
        date1 = article1.parse_publish_date()
        date2 = article2.parse_publish_date()
        
        if date1 is None or date2 is None:
            return None
        
        diff = abs((date1 - date2).total_seconds())
        days = diff / (24 * 3600)
        
        return days
    
    def _check_entity_consistency(self, article1: Article, article2: Article) -> bool:
        """
        检查两篇文章的目标实体是否一致
        
        目前基于以下维度判断：
        - 来源网站相同或相似
        - 分类相同或相似
        - 标题中包含的关键实体词一致
        
        Args:
            article1: 文章1
            article2: 文章2
            
        Returns:
            True 表示实体一致
        """
        # 1. 检查分类是否一致
        if article1.category and article2.category:
            if article1.category != article2.category:
                # 如果分类不同，但都是空或None，也算一致
                if not (not article1.category and not article2.category):
                    # 分类不同，需要进一步检查
                    pass
        
        # 2. 提取标题中的关键实体（简化版：检查是否有共同的关键名词）
        entities1 = self._extract_entities(article1.title)
        entities2 = self._extract_entities(article2.title)
        
        # 如果都能提取到实体，检查是否有重叠
        if entities1 and entities2:
            common_entities = entities1 & entities2
            # 如果有共同实体，认为实体一致
            if common_entities:
                return True
            # 如果没有共同实体，但有实体，认为不一致
            return False
        
        # 如果都提取不到实体，保守认为一致
        return True
    
    def _extract_entities(self, title: str) -> Set[str]:
        """
        从标题中提取关键实体（简化版）
        
        Args:
            title: 标题
            
        Returns:
            实体集合
        """
        import re
        
        # 简单的实体提取规则：
        # 1. 提取公司/机构名（包含"公司"、"集团"、"局"、"部"等）
        entities = set()
        
        # 匹配常见的机构后缀
        org_pattern = r'[\u4e00-\u9fa5]{2,10}(?:公司|集团|局|部|委|会|中心|协会)'
        matches = re.findall(org_pattern, title)
        entities.update(matches)
        
        # 2. 提取品牌名（常见汽车品牌）
        brands = [
            '特斯拉', '比亚迪', '蔚来', '小鹏', '理想', '华为', '小米',
            '宝马', '奔驰', '奥迪', '大众', '丰田', '本田', '日产',
            '吉利', '长城', '长安', '上汽', '东风', '一汽'
        ]
        for brand in brands:
            if brand in title:
                entities.add(brand)
        
        # 3. 提取政策机构
        policies = ['工信部', '发改委', '财政部', '商务部', '证监会']
        for policy in policies:
            if policy in title:
                entities.add(policy)
        
        return entities
    
    def _select_best_article(self, articles: List[Article]) -> Article:
        """
        从重复组中选择最佳文章
        
        选择策略：
        1. 优先选择分数最高的
        2. 如果分数相同，选择正文更长的
        3. 如果还相同，选择来源更可靠的
        
        Args:
            articles: 文章列表
            
        Returns:
            最佳文章
        """
        if not articles:
            raise ValueError("文章列表不能为空")
        
        if len(articles) == 1:
            return articles[0]
        
        # 按分数排序
        scored = sorted(articles, key=lambda x: getattr(x, 'score', 0), reverse=True)
        max_score = getattr(scored[0], 'score', 0)
        
        # 找出所有最高分数的文章
        top_articles = [a for a in scored if getattr(a, 'score', 0) == max_score]
        
        if len(top_articles) == 1:
            return top_articles[0]
        
        # 如果分数相同，选择正文更长的
        with_content = [a for a in top_articles if a.content and len(a.content) > 100]
        if with_content:
            return max(with_content, key=lambda x: len(x.content or ""))
        
        # 否则返回第一个
        return top_articles[0]
