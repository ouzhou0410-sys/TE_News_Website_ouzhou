"""
财联社深度适配器
URL: https://www.cls.cn/depth?id=1005
"""
from typing import List, Optional
import logging
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article

logger = logging.getLogger(__name__)


class ClsAdapter(BaseSiteAdapter):
    """财联社深度适配器"""
    
    @property
    def site_name(self) -> str:
        return "cls"
    
    def __init__(self, keywords: List[str], max_articles: int = 50, min_date: str = "2026-05-27"):
        super().__init__(keywords, max_articles, min_date)
        # 使用深度栏目API获取更多文章
        self.api_url = "https://www.cls.cn/v3/depth/home/assembled/1005?app=CailianpressWeb&os=web&sv=8.7.9&sign=b02d8f7bc4c45eeb3e86904203597da2"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36',
            'Referer': 'https://www.cls.cn/depth?id=1005',
            'Cookie': 'HWWAFSESID=ac3ce7f9e781c4414e; HWWAFSESTIME=1780148609768; Hm_lvt_fa5455bb5e9f0f260c32a1d45603ba3e=1780148610; HMACCOUNT=6793ED046ADC05D7; hasTelegraphSound=off; hasTelegraphRemind=off; hasTelegraphNotification=off; vipNotificationState=off; Hm_lpvt_fa5455bb5e9f0f260c32a1d45603ba3e=1780148790',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Content-Type': 'application/json'
        })
    
    def fetch_article_list(self) -> List[Article]:
        """抓取文章列表"""
        articles = []
            
        try:
            logger.info(f"访问财联社深度栏目 API: {self.api_url}")
            response = self.session.get(self.api_url, timeout=30)
            response.raise_for_status()
                
            # 解析JSON数据
            data = response.json()
                
            if data.get('errno') != 0:
                logger.error(f"API返回错误: {data.get('msg')}")
                return articles
            
            data_obj = data.get('data', {})
            
            # 合并多个文章列表：top_article + depth_list + roll_scroll
            all_items = []
            for key in ['top_article', 'depth_list', 'roll_scroll']:
                if key in data_obj and isinstance(data_obj[key], list):
                    all_items.extend(data_obj[key])
            
            logger.info(f"从 API 获取到 {len(all_items)} 篇文章 (top_article + depth_list + roll_scroll)")
                
            # 转换为Article对象
            seen_ids = set()  # 用于去重
            for item in all_items:
                article_id = item.get('id')
                title = item.get('title', '')
                ctime = item.get('ctime', 0)  # Unix时间戳
                author = item.get('author', '')
                brief = item.get('brief', '')
                    
                if not article_id or not title:
                    continue
                
                # 去重
                if article_id in seen_ids:
                    continue
                seen_ids.add(article_id)
                    
                # 构建文章URL
                url = f"https://www.cls.cn/detail/{article_id}"
                    
                # 转换时间戳为日期字符串
                publish_time = None
                if ctime:
                    from datetime import datetime
                    dt = datetime.fromtimestamp(ctime)
                    publish_time = dt.strftime("%Y-%m-%d")
                    
                article = Article(
                    title=title,
                    url=url,
                    publish_time=publish_time,
                    source=self.site_name
                )
                # 保存摘要作为额外信息
                article.brief = brief
                article.author = author
                    
                articles.append(article)
                
            logger.info(f"成功构建 {len(articles)} 篇候选文章（去重后）")
                
        except Exception as e:
            logger.error(f"抓取财联社文章列表失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            
        return articles
    
    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """抓取文章详情"""
        try:
            logger.info(f"获取财联社文章详情: {article.url}")
            response = self.session.get(article.url, timeout=30)
            response.raise_for_status()
            response.encoding = 'utf-8'
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 尝试从__NEXT_DATA__ JSON中提取数据
            next_data = soup.find('script', id='__NEXT_DATA__')
            if next_data:
                import json
                try:
                    data = json.loads(next_data.string)
                    page_data = data.get('props', {}).get('pageProps', {})
                    article_data = page_data.get('data', {})
                    
                    # 提取文章内容
                    content = article_data.get('content', '') or article_data.get('brief', '')
                    
                    if content:
                        # 如果是HTML，解析为纯文本
                        if '<' in content:
                            content_soup = BeautifulSoup(content, 'html.parser')
                            content = content_soup.get_text(strip=True)
                        
                        article.content = content
                        logger.info(f"成功从JSON提取内容，长度: {len(content)}")
                        return article
                except Exception as e:
                    logger.error(f"解析__NEXT_DATA__失败: {e}")
            
            # 备用方案：传统方式提取
            content = ""
            
            # 尝试多个可能的正文容器
            content_selectors = [
                '.article-content',
                '.content',
                '.article-body',
                '.main-content',
                'article',
                '.txt',
                '.text',
                '.detail-content',
                '.depth-content'
            ]
            
            for selector in content_selectors:
                content_elem = soup.select_one(selector)
                if content_elem:
                    content = content_elem.get_text(strip=True)
                    break
            
            # 如果没找到特定选择器，尝试获取整个页面的主要文本
            if not content:
                # 移除脚本、样式等
                for script in soup(["script", "style", "nav", "header", "footer", "aside"]):
                    script.decompose()
                
                # 获取主体文本
                content = soup.get_text(strip=True)
                # 截取合理长度
                if len(content) > 5000:
                    content = content[:5000]
            
            article.content = content
            return article
            
        except Exception as e:
            logger.error(f"获取财联社文章详情失败: {article.url}, 错误: {e}")
            return None
    
    def _is_valid_article_link(self, href: str, text: str) -> bool:
        """判断是否是有效的文章链接"""
        if not href or not text:
            return False
        
        # 财联社文章链接通常包含 /detail/ 或 /article/
        # 注意：这里应该是 OR 逻辑，不是 AND
        if '/detail/' not in href and '/article/' not in href:
            return False
        
        # 排除非文章链接
        exclude_patterns = ['/video/', '/photo/', '/special/', '/subject/', '/tag/']
        if any(pattern in href for pattern in exclude_patterns):
            return False
        
        # 文本长度检查
        if len(text) < 5 or len(text) > 200:
            return False
        
        # 检查是否是深度分析文章（可选）
        # 财联社深度页面可能包含各种类型的文章
        
        return True
    
    def _build_full_url(self, href: str) -> Optional[str]:
        """构建完整的URL"""
        if not href:
            return None
        
        # 如果已经是完整URL
        if href.startswith('http'):
            return href
        
        # 相对路径处理
        if href.startswith('/'):
            return urljoin('https://www.cls.cn', href)
        
        # 其他情况返回None
        return None
    
    def _extract_date_from_url(self, href: str) -> Optional[str]:
        """从URL中提取日期"""
        # 财联社URL格式示例: /detail/1234567
        # 日期通常不在URL中，需要在页面中提取
        return None
    
    def _extract_date_from_page(self, soup: BeautifulSoup) -> Optional[str]:
        """从页面中提取发布日期"""
        # 尝试多个可能的日期选择器
        date_selectors = [
            '.time',
            '.date',
            '.publish-time',
            '.article-time',
            'time',
            '.info span',
            '.source',
            '.pub-time',
            '.create-time'
        ]
        
        for selector in date_selectors:
            date_elem = soup.select_one(selector)
            if date_elem:
                date_text = date_elem.get_text(strip=True)
                # 尝试解析日期
                try:
                    # 多种日期格式
                    date_formats = [
                        "%Y-%m-%d",
                        "%Y/%m/%d",
                        "%Y年%m月%d日",
                        "%Y-%m-%d %H:%M:%S",
                        "%m-%d %H:%M",
                        "%Y.%m.%d"
                    ]
                    
                    for fmt in date_formats:
                        try:
                            dt = datetime.strptime(date_text, fmt)
                            return dt.strftime("%Y-%m-%d")
                        except ValueError:
                            continue
                except Exception:
                    continue
        
        return None