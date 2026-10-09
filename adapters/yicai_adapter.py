"""
第一财经汽车频道适配器
URL: https://www.yicai.com/news/automobile/
"""
from typing import List, Optional
import logging
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from datetime import datetime

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article

logger = logging.getLogger(__name__)


class YicaiAdapter(BaseSiteAdapter):
    """第一财经汽车频道适配器"""
    
    @property
    def site_name(self) -> str:
        return "yicai"
    
    def __init__(self, keywords: List[str], max_articles: int = 50, min_date: str = "2026-05-27"):
        super().__init__(keywords, max_articles, min_date)
        self.news_url = "https://www.yicai.com/news/automobile/"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        })
    
    def fetch_article_list(self) -> List[Article]:
        """抓取文章列表"""
        articles = []
        
        try:
            logger.info(f"访问第一财经汽车频道: {self.news_url}")
            response = self.session.get(self.news_url, timeout=30)
            response.raise_for_status()
            response.encoding = 'utf-8'
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 第一财经汽车频道的文章链接通常在 <a> 标签中
            # 查找所有可能的文章链接
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                text = link.get_text(strip=True)
                
                if self._is_valid_article_link(href, text):
                    full_url = self._build_full_url(href)
                    if not full_url:
                        continue
                    
                    # 尝试从链接中提取日期
                    publish_time = self._extract_date_from_url(href)
                    
                    article = Article(
                        title=text,
                        url=full_url,
                        publish_time=publish_time,
                        source=self.site_name
                    )
                    articles.append(article)
            
            logger.info(f"从第一财经汽车频道找到 {len(articles)} 篇候选文章")
            
        except Exception as e:
            logger.error(f"抓取第一财经汽车频道文章列表失败: {e}")
        
        return articles
    
    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """抓取文章详情"""
        try:
            logger.info(f"获取第一财经文章详情: {article.url}")
            response = self.session.get(article.url, timeout=30)
            response.raise_for_status()
            response.encoding = 'utf-8'
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 提取文章内容
            content = ""
            
            # 尝试多个可能的正文容器
            content_selectors = [
                '.article-content',
                '.content',
                '.article-body',
                '.main-content',
                'article',
                '.txt',
                '.text'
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
            
            # 如果没有发布时间，尝试从页面提取
            if not article.publish_time:
                publish_time = self._extract_date_from_page(soup)
                if publish_time:
                    article.publish_time = publish_time
            
            article.content = content
            return article
            
        except Exception as e:
            logger.error(f"获取第一财经文章详情失败: {article.url}, 错误: {e}")
            return None
    
    def _is_valid_article_link(self, href: str, text: str) -> bool:
        """判断是否是有效的文章链接"""
        if not href or not text:
            return False
        
        # 第一财经文章链接通常包含 /news/
        if '/news/' not in href:
            return False
        
        # 排除非文章链接
        exclude_patterns = ['/video/', '/photo/', '/special/', '/subject/']
        if any(pattern in href for pattern in exclude_patterns):
            return False
        
        # 文本长度检查
        if len(text) < 5 or len(text) > 200:
            return False
        
        # 必须包含汽车相关关键词（可选）
        # 这里可以添加关键词过滤，但为了通用性暂时不添加
        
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
            return urljoin('https://www.yicai.com', href)
        
        # 其他情况返回None
        return None
    
    def _extract_date_from_url(self, href: str) -> Optional[str]:
        """从URL中提取日期"""
        # 第一财经URL格式示例: /news/2026/05/28/1234567.html
        import re
        pattern = r'/news/(\d{4})/(\d{2})/(\d{2})/'
        match = re.search(pattern, href)
        if match:
            year, month, day = match.groups()
            return f"{year}-{month}-{day}"
        return None
    
    def _extract_date_from_page(self, soup: BeautifulSoup) -> Optional[str]:
        """从页面中提取发布日期"""
        import re
        
        # 方法1: 尝试多个可能的日期选择器
        date_selectors = [
            '.time',
            '.date',
            '.publish-time',
            '.article-time',
            'time',
            '.info span',
            '.source',
            '.author-info',
            '.article-header .info',
            '[class*="time"]',
            '[class*="date"]',
        ]
        
        for selector in date_selectors:
            date_elem = soup.select_one(selector)
            if date_elem:
                date_text = date_elem.get_text(strip=True)
                # 尝试解析日期
                try:
                    # 多种日期格式，包括第一财经的特殊格式
                    date_formats = [
                        "%Y-%m-%d %H:%M:%S",
                        "%Y-%m-%d",
                        "%Y/%m/%d",
                        "%Y年%m月%d日",
                    ]
                    
                    for fmt in date_formats:
                        try:
                            dt = datetime.strptime(date_text, fmt)
                            return dt.strftime("%Y-%m-%d")
                        except ValueError:
                            continue
                    
                    # 特殊处理：第一财经格式 "第一财经2026-05-18 15:45:10"
                    if "第一财经" in date_text:
                        # 提取日期部分
                        pattern = r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})'
                        match = re.search(pattern, date_text)
                        if match:
                            dt = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S")
                            return dt.strftime("%Y-%m-%d")
                            
                except Exception:
                    continue
        
        # 方法2: 在整个页面文本中搜索日期模式
        all_text = soup.get_text()
        # 匹配 YYYY-MM-DD HH:MM:SS 或 YYYY-MM-DD 格式
        pattern = r'(\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2}:\d{2})?)'
        matches = re.findall(pattern, all_text)
        
        if matches:
            # 取第一个匹配的日期
            date_str = matches[0]
            try:
                # 尝试解析
                if ' ' in date_str:
                    dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
                else:
                    dt = datetime.strptime(date_str, "%Y-%m-%d")
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                pass
        
        return None
