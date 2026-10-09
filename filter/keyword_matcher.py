"""
关键词匹配与评分模块
负责计算文章与关键词的匹配度，支持标题权重
支持中英文同义关键词扩展（在配置层处理）
"""
import logging
from typing import List, Dict
from models.article import Article

logger = logging.getLogger(__name__)

# 中英文同义词映射表（示例，可根据需要扩展）
SYNONYM_MAP = {
    # 新能源汽车相关
    "新能源汽车": ["新能源汽车", "新能源车", "electric vehicle", "EV", "new energy vehicle"],
    "电动车": ["电动车", "电动汽车", "electric car", "e-car"],
    "电池": ["电池", "battery", "动力电池", "power battery"],
    
    # 自动驾驶相关
    "自动驾驶": ["自动驾驶", "无人驾驶", "autonomous driving", "self-driving", "auto-pilot"],
    "智能驾驶": ["智能驾驶", "intelligent driving", "smart driving"],
    "辅助驾驶": ["辅助驾驶", "ADAS", "advanced driver assistance"],
    
    # 政策与贸易相关
    "政策": ["政策", "policy", "policies", "regulation"],
    "国内政策": ["国内政策", "domestic policy", "national policy"],
    "补贴": ["补贴", "subsidy", "subsidies", "incentive"],
    "法规": ["法规", "regulation", "regulations", "law", "legal"],
    "关税": ["关税", "tariff", "tariffs", "customs duty"],
    "贸易": ["贸易", "trade", "trading", "import", "export"],
    
    # 通用词汇
    "汽车": ["汽车", "车辆", "car", "vehicle", "automobile"],
    "销量": ["销量", "销售量", "sales", "sales volume"],
    "市场": ["市场", "market"],
    
    # 出海/国际化相关
    "出海": ["出海", "国际化", "海外", "global", "overseas", "international"],
    "海外布局": ["海外布局", "全球化", "全球布局", "国际布局"],
    "本地化": ["本地化", "本土化", "localization", "local"],
    
    # 投资/建厂相关
    "投资": ["投资", "invest", "investment", "增资", "注资"],
    "建厂": ["建厂", "工厂", "生产基地", "制造基地", "factory", "plant"],
    "产能": ["产能", "产量", "capacity", "production capacity"],
    "国内扩产": ["扩产", "增产", "扩建", "产能扩张"],
    
    # 合作相关
    "战略合作": ["战略合作", "战略协议", "strategic cooperation", "partnership"],
    "合资": ["合资", "joint venture", "JV", "合营"],
    "联合开发": ["联合开发", "共同研发", "协同开发", "joint development"],
    "垂直整合": ["垂直整合", "产业链整合", "vertical integration"],
    
    # 产品发布相关
    "新品发布": ["新品发布", "新车发布", "上市", "launch", "release"],
    "技术发布": ["技术发布", "新技术", "技术创新", "technology"],
    
    # 量产/定点相关
    "项目定点": ["项目定点", "定点", "中标", "供货", "nomination"],
    "量产": ["量产", "规模化生产", "mass production", "批量生产"],
    
    # IPO相关
    "IPO": ["IPO", "上市", "招股", "initial public offering", "挂牌"],
}


def expand_keywords(keywords: List[str]) -> List[str]:
    """
    扩展关键词为中英文同义词集合
    
    Args:
        keywords: 用户输入的原始关键词列表
        
    Returns:
        扩展后的关键词列表（包含所有同义词）
    """
    expanded = set()
    
    for keyword in keywords:
        keyword_lower = keyword.strip().lower()
        if not keyword_lower:
            continue
        
        # 添加原始关键词
        expanded.add(keyword_lower)
        
        # 查找同义词
        for original, synonyms in SYNONYM_MAP.items():
            if keyword_lower == original.lower() or keyword_lower in [s.lower() for s in synonyms]:
                # 如果关键词在映射表中，添加所有同义词
                for synonym in synonyms:
                    expanded.add(synonym.lower())
                break
    
    return list(expanded)


class KeywordMatcher:
    """关键词匹配器"""

    def __init__(self, keywords: List[str], title_weight: float = 2.0, expand_synonyms: bool = True):
        """
        初始化匹配器
        
        Args:
            keywords: 关键词列表
            title_weight: 标题权重（正文权重为 1.0）
            expand_synonyms: 是否扩展同义词（默认 True）
        """
        # 如果需要扩展同义词
        if expand_synonyms:
            self.keywords = expand_keywords(keywords)
        else:
            self.keywords = [kw.strip().lower() for kw in keywords if kw.strip()]
        
        self.title_weight = title_weight

    def calculate_score(self, article: Article) -> float:
        """
        计算文章的匹配分数
        
        Args:
            article: 文章对象
            
        Returns:
            匹配分数（越高越相关）
        """
        if not self.keywords:
            return 0.0

        score = 0.0
        title_lower = article.title.lower() if article.title else ""
        content_lower = article.content.lower() if article.content else ""

        for keyword in self.keywords:
            # 标题匹配
            title_count = title_lower.count(keyword)
            if title_count > 0:
                score += title_count * self.title_weight
            
            # 正文匹配
            content_count = content_lower.count(keyword)
            if content_count > 0:
                score += content_count * 1.0

        return score

    def is_match(self, article: Article, min_score: float = 1.0) -> bool:
        """
        判断文章是否达到最低匹配分数
        
        Args:
            article: 文章对象
            min_score: 最低分数线
            
        Returns:
            True 表示匹配
        """
        return self.calculate_score(article) >= min_score

    def get_matched_keywords(self, article: Article) -> List[str]:
        """
        获取文章中实际命中的关键词
        
        Args:
            article: 文章对象
            
        Returns:
            命中的关键词列表
        """
        matched = []
        text = (article.title or "") + " " + (article.content or "")
        text_lower = text.lower()
        
        for keyword in self.keywords:
            if keyword in text_lower:
                matched.append(keyword)
        
        return matched
