"""
高级关键词过滤器 - 支持 AND/OR/NOT 布尔逻辑
支持复杂的关键词组合，如：
(工信部 OR 发改委) AND (发布 OR 通知) AND (新能源汽车) NOT (商用车)
"""
import logging
import re
from typing import List, Dict, Optional, Set
from models.article import Article

logger = logging.getLogger(__name__)


class AdvancedKeywordFilter:
    """
    高级关键词过滤器
    
    支持的语法：
    - OR: 任一匹配即可（同组内）
    - AND: 所有组都必须匹配
    - NOT: 排除包含特定关键词的文章
    
    示例配置：
    {
        "must_have": [
            ["工信部", "发改委", "财政部"],  # 第一组：OR关系
            ["发布", "印发", "通知"],         # 第二组：OR关系
        ],
        "must_not_have": ["商用车", "重卡"]   # 排除词
    }
    """
    
    def __init__(self, config: Dict):
        """
        初始化高级过滤器
        
        Args:
            config: 过滤配置字典
                - must_have: List[List[str]] - 必须匹配的关键词组（组间AND，组内OR）
                - must_not_have: List[str] - 必须不包含的关键词
        """
        self.must_have_groups = config.get("must_have", [])
        self.must_not_have = [kw.lower() for kw in config.get("must_not_have", [])]
        
        logger.info(f"初始化高级关键词过滤器:")
        logger.info(f"  必须匹配组数: {len(self.must_have_groups)}")
        for i, group in enumerate(self.must_have_groups, 1):
            logger.info(f"    组{i}: {' OR '.join(group)}")
        if self.must_not_have:
            logger.info(f"  排除关键词: {', '.join(self.must_not_have)}")
    
    def is_match(self, article: Article) -> bool:
        """
        判断文章是否匹配过滤条件
        
        Args:
            article: 文章对象
            
        Returns:
            True表示匹配
        """
        # 准备文本（标题+正文）
        title = article.title or ""
        content = article.content or ""
        full_text = f"{title} {content}".lower()
        
        # 1. 检查排除词（NOT）
        if self.must_not_have:
            for keyword in self.must_not_have:
                if keyword in full_text:
                    logger.debug(f"文章包含排除词 '{keyword}'，已过滤: {article.title[:50]}")
                    return False
        
        # 2. 检查必须匹配的词组（AND + OR）
        if not self.must_have_groups:
            return True
        
        for group_idx, group in enumerate(self.must_have_groups):
            # 每组内是OR关系，只要有一个匹配即可
            group_matched = False
            for keyword in group:
                if keyword.lower() in full_text:
                    group_matched = True
                    logger.debug(f"组{group_idx+1}匹配关键词: '{keyword}'")
                    break
            
            # 如果某组没有匹配，则整体不匹配（AND关系）
            if not group_matched:
                logger.debug(f"组{group_idx+1}未匹配任何关键词，文章被过滤")
                return False
        
        return True
    
    def get_match_details(self, article: Article) -> Dict:
        """
        获取详细的匹配信息
        
        Args:
            article: 文章对象
            
        Returns:
            匹配详情字典
        """
        title = article.title or ""
        content = article.content or ""
        full_text = f"{title} {content}".lower()
        
        details = {
            "matched": False,
            "excluded_by": [],
            "matched_groups": {},
            "all_keywords_found": []
        }
        
        # 检查排除词
        for keyword in self.must_not_have:
            if keyword in full_text:
                details["excluded_by"].append(keyword)
        
        # 如果被排除，直接返回
        if details["excluded_by"]:
            return details
        
        # 检查每个组
        all_matched = True
        for group_idx, group in enumerate(self.must_have_groups):
            matched_keywords = []
            for keyword in group:
                if keyword.lower() in full_text:
                    matched_keywords.append(keyword)
            
            details["matched_groups"][f"group_{group_idx+1}"] = matched_keywords
            
            if not matched_keywords:
                all_matched = False
        
        details["matched"] = all_matched and not details["excluded_by"]
        
        # 收集所有找到的关键词
        for keywords in details["matched_groups"].values():
            details["all_keywords_found"].extend(keywords)
        
        return details


def parse_keyword_expression(expression: str) -> Dict:
    """
    解析关键词表达式字符串为配置字典
    
    支持的格式示例：
    "(工信部 OR 发改委 OR 财政部) AND (发布 OR 通知) AND (新能源汽车) NOT (商用车 OR 重卡)"
    
    Args:
        expression: 关键词表达式字符串
        
    Returns:
        配置字典，适合传递给 AdvancedKeywordFilter
    """
    config = {
        "must_have": [],
        "must_not_have": []
    }
    
    # 清理表达式
    expression = expression.strip()
    
    # 提取 NOT 部分
    not_pattern = r'NOT\s*\(([^)]+)\)'
    not_matches = re.findall(not_pattern, expression, re.IGNORECASE)
    
    for match in not_matches:
        # 分割 OR 连接的关键词
        keywords = [kw.strip() for kw in match.split('OR')]
        config["must_not_have"].extend(keywords)
    
    # 移除 NOT 部分，处理剩余的 AND 部分
    remaining = re.sub(r'NOT\s*\([^)]+\)', '', expression, flags=re.IGNORECASE)
    
    # 提取所有括号内的组（AND 连接）
    group_pattern = r'\(([^)]+)\)'
    groups = re.findall(group_pattern, remaining)
    
    for group_str in groups:
        # 分割 OR 连接的关键词
        keywords = [kw.strip() for kw in group_str.split('OR')]
        # 过滤空字符串
        keywords = [kw for kw in keywords if kw]
        if keywords:
            config["must_have"].append(keywords)
    
    logger.info(f"解析关键词表达式:")
    logger.info(f"  原始表达式: {expression}")
    logger.info(f"  必须匹配组: {len(config['must_have'])} 组")
    logger.info(f"  排除关键词: {len(config['must_not_have'])} 个")
    
    return config


# 预定义的过滤配置模板
FILTER_TEMPLATES = {
    "policy_ev": {
        "description": "新能源汽车政策相关",
        "config": {
            "must_have": [
                ["工信部", "发改委", "财政部", "商务部", "欧盟委员会", "USTR"],
                ["发布", "印发", "通知", "公告", "征求意见", "标准", "细则", "方案"],
                ["乘用车", "新能源汽车", "智能网联汽车", "电动汽车", "动力电池", "充电桩"],
                ["补贴", "购置税", "双积分", "准入", "AEB", "关税", "反补贴", "出口退税"]
            ],
            "must_not_have": ["商用车", "重卡", "货车", "客车", "牵引车", "工程机械"]
        }
    },
    
    "trade_policy": {
        "description": "贸易政策相关",
        "config": {
            "must_have": [
                ["关税", "贸易", "出口", "进口", "制裁"],
                ["汽车", "电动车", "新能源"]
            ],
            "must_not_have": ["食品", "药品", "服装"]
        }
    }
}


if __name__ == "__main__":
    # 测试示例
    test_expression = """
    (工信部 OR 发改委 OR 财政部 OR 商务部 OR 欧盟委员会 OR USTR) 
    AND 
    (发布 OR 印发 OR 通知 OR 公告 OR 征求意见 OR 标准 OR 细则 OR 方案) 
    AND 
    (乘用车 OR 新能源汽车 OR 智能网联汽车 OR 电动汽车 OR 动力电池 OR 充电桩) 
    AND 
    (补贴 OR 购置税 OR 双积分 OR 准入 OR AEB OR 关税 OR 反补贴 OR 出口退税) 
    NOT 
    (商用车 OR 重卡 OR 货车 OR 客车 OR 牵引车 OR 工程机械)
    """
    
    # 解析表达式
    config = parse_keyword_expression(test_expression)
    
    # 创建过滤器
    filter_instance = AdvancedKeywordFilter(config)
    
    # 测试文章
    test_article = Article(
        title="工信部发布新能源汽车补贴政策调整通知",
        content="工业和信息化部发布了关于调整新能源汽车购置补贴政策的最新通知...",
        url="https://example.com/test",
        source="test",
        category="policy"
    )
    
    # 测试匹配
    result = filter_instance.is_match(test_article)
    print(f"\n文章匹配结果: {result}")
    
    # 获取详细信息
    details = filter_instance.get_match_details(test_article)
    print(f"匹配详情: {details}")
