"""
新浪汽车站点适配器
针对 https://auto.sina.com.cn/ 的爬取
支持新闻栏目文章抓取
"""
import requests
import logging
from typing import List, Optional
from datetime import datetime
import time
import re
from bs4 import BeautifulSoup

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class SinaAutoAdapter(BaseSiteAdapter):
    """新浪汽车站点适配器"""

    @property
    def site_name(self) -> str:
        return "sina_auto"

    def __init__(self, keywords: List[str], max_articles: int = 200, min_date: str = "2026-05-27"):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "https://auto.sina.com.cn"
        self.news_url = "https://auto.sina.com.cn/news/"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def fetch_article_list(self) -> List[Article]:
        """从新浪汽车新闻栏目抓取文章列表"""
        articles = []
        logger.info(f"开始从新浪汽车新闻栏目抓取文章列表: {self.news_url}")
        
        try:
            # 获取新闻页面
            resp = self.session.get(self.news_url, timeout=30)
            resp.encoding = 'utf-8'
            
            if resp.status_code != 200:
                logger.error(f"请求失败，状态码: {resp.status_code}")
                return articles
            
            logger.info(f"成功获取页面，内容长度: {len(resp.text)}")
            
            # 解析文章列表
            articles = self._parse_articles_from_html(resp.text)
            logger.info(f"成功解析 {len(articles)} 篇文章")
            
        except Exception as e:
            logger.error(f"抓取新浪汽车新闻栏目失败: {e}", exc_info=True)
        
        return articles[:self.max_articles * 3]  # 返回3倍数量，提供更多候选文章
    
    def _parse_articles_from_html(self, html_content: str) -> List[Article]:
        """从HTML中解析文章列表"""
        articles = []
        seen_urls = set()
        
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 查找所有新闻链接
            all_links = soup.find_all('a', href=True)
            
            for link in all_links:
                if len(articles) >= self.max_articles * 2:
                    break
                
                href = link.get('href', '')
                text = link.get_text(strip=True)
                
                # 过滤有效的文章链接
                if not self._is_valid_article_link(href, text):
                    continue
                
                # 构建完整URL
                full_url = self._build_full_url(href)
                if not full_url:
                    continue
                
                # 去重
                if full_url in seen_urls:
                    continue
                seen_urls.add(full_url)
                
                # 清理标题
                title = self._clean_title(text)
                if not title or len(title) < 5:
                    continue
                
                # 从URL中提取日期（格式：/news/2026-05-28/detail-xxx.shtml）
                publish_time = self._extract_date_from_url(full_url)
                
                article = Article(
                    title=title[:200],
                    publish_time=publish_time or datetime.now().strftime("%Y-%m-%d"),
                    url=full_url,
                    category="汽车",
                    source="新浪汽车"
                )
                articles.append(article)
                
        except Exception as e:
            logger.error(f"解析HTML失败: {e}")
        
        return articles
    
    def _is_valid_article_link(self, href: str, text: str) -> bool:
        """判断是否是有效的文章链接"""
        if not href or not text:
            return False
        
        # 检查URL格式 - 新浪汽车文章链接格式：/news/YYYY-MM-DD/detail-xxx.shtml
        if '/news/' not in href and 'auto.sina.com.cn/news/' not in href:
            return False
        
        # 必须包含 detail 关键字
        if 'detail' not in href:
            return False
        
        # 必须以 .shtml 结尾
        if not href.endswith('.shtml'):
            return False
        
        # 检查文本长度和内容
        if len(text) < 5 or len(text) > 200:
            return False
        
        # 排除非文章链接（如首页、列表页等）
        exclude_patterns = ['/news/index', '/news/list', '/news/channel']
        if any(pattern in href for pattern in exclude_patterns):
            return False
        
        return True
    
    def _build_full_url(self, href: str) -> Optional[str]:
        """构建完整的URL"""
        if not href:
            return None
        
        # 已经是完整URL
        if href.startswith('http'):
            return href
        
        # 相对路径（以 // 开头）
        if href.startswith('//'):
            return f"https:{href}"
        
        # 相对路径（以 / 开头）
        if href.startswith('/'):
            return f"{self.base_url}{href}"
        
        # 其他情况
        return f"{self.base_url}/{href}"
    
    def _clean_title(self, title: str) -> str:
        """清理标题文本"""
        if not title:
            return ""
        
        # 去除多余空白
        title = ' '.join(title.split())
        
        # 去除常见的前缀/后缀
        title = re.sub(r'^[\[\(【（].*?[\]\)】）]\s*', '', title)
        title = re.sub(r'\s*-?\s*新浪汽车$', '', title)  # 去除"新浪汽车"后缀
        
        return title.strip()
    
    def _extract_date_from_url(self, url: str) -> Optional[str]:
        """从URL中提取发布日期"""
        # URL格式：/news/2026-05-28/detail-xxx.shtml
        date_pattern = r'/news/(\d{4}-\d{2}-\d{2})/'
        match = re.search(date_pattern, url)
        if match:
            return match.group(1)
        return None

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """获取文章详情内容"""
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            
            if resp.status_code != 200:
                logger.warning(f"获取文章详情失败，状态码: {resp.status_code}, URL: {article.url}")
                return None
            
            html_content = resp.text
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页HTML中提取真实日期
            date_match = re.search(r'(\d{4}-\d{2}-\d{2})\s*(\d{2}:\d{2}(:\d{2})?)?', html_content)
            if date_match:
                article.publish_time = date_match.group(0)
            
            # 查找正文容器 - 新浪汽车通常使用 artibody 或 article-content
            content_div = soup.find('div', id='artibody') or \
                          soup.find('div', class_='article-content') or \
                          soup.find('article') or \
                          soup.find('div', class_='main-content')
            
            if content_div:
                # 提取正文文本
                paragraphs = content_div.find_all('p')
                if paragraphs:
                    article.content = '\n'.join([p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)])
                else:
                    article.content = content_div.get_text(separator='\n', strip=True)
                
                # 如果内容为空或太短，尝试其他方式
                if not article.content or len(article.content) < 100:
                    article.content = content_div.get_text(separator='\n', strip=True)
                
                return article
            else:
                # 如果找不到特定容器，尝试获取 body 文本
                if soup.body:
                    article.content = soup.body.get_text(separator='\n', strip=True)
                    return article
                else:
                    logger.warning(f"未找到文章内容容器: {article.url}")
                    return None
                
        except Exception as e:
            logger.error(f"获取新浪汽车文章详情失败 {article.url}: {e}")
            return None
