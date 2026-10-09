"""
大比特资讯适配器 (conn.big-bit.com)
针对 https://conn.big-bit.com/news/list-0.html 资讯栏目的爬取
支持分页爬取前三页，每页12条资讯新闻
"""
import requests
import logging
from typing import List, Optional
from datetime import datetime
import time
import random
import re
from bs4 import BeautifulSoup

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class BigBitAdapter(BaseSiteAdapter):
    """大比特资讯站点适配器"""

    @property
    def site_name(self) -> str:
        return "bigbit"

    def __init__(self, keywords: List[str], max_articles: int = 50, min_date: str = "2026-05-27", date_mode: str = "yesterday"):
        super().__init__(keywords, max_articles, min_date, date_mode)
        self.base_url = "https://conn.big-bit.com"
        self.target_url = "https://conn.big-bit.com/news/list-0.html"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.max_pages = 3  # 只爬取前三页

    def fetch_article_list(self) -> List[Article]:
        """从资讯列表页 HTML 解析文章，支持分页"""
        articles = []
        seen_urls = set()
        
        logger.info(f"开始从大比特资讯栏目抓取文章列表，共 {self.max_pages} 页")
        
        for page in range(1, self.max_pages + 1):
            # 构建分页URL
            if page == 1:
                url = self.target_url
            else:
                url = f"{self.target_url}?page={page}"
            
            logger.info(f"正在抓取第 {page} 页: {url}")
            
            try:
                resp = self.session.get(url, timeout=10)
                resp.encoding = 'utf-8'
                
                if resp.status_code != 200:
                    logger.warning(f"列表页返回状态码 {resp.status_code}")
                    break
                
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # 查找新闻列表容器: div.list-news > div.list-news-item
                list_news = soup.find('div', class_='list-news')
                if not list_news:
                    logger.warning(f"第 {page} 页未找到新闻列表容器")
                    break
                
                news_items = list_news.find_all('div', class_='list-news-item')
                logger.info(f"第 {page} 页找到 {len(news_items)} 条新闻")
                
                if len(news_items) == 0:
                    logger.info(f"第 {page} 页无新闻，停止爬取")
                    break
                
                for item in news_items:
                    if len(articles) >= self.max_articles:
                        break
                    
                    # 提取新闻链接和标题
                    # 结构: a.news-img (图片链接) 和 a.news-txt (标题链接)
                    news_img_link = item.find('a', class_='news-img')
                    news_txt_link = item.find('a', class_='news-txt')
                    
                    # 优先使用 news-txt 链接
                    link = news_txt_link or news_img_link
                    if not link:
                        logger.debug("未找到新闻链接，跳过")
                        continue
                    
                    href = link.get('href', '')
                    if not href:
                        continue
                    
                    # 构建完整 URL
                    if href.startswith('/'):
                        full_url = self.base_url + href
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = f"{self.base_url}/{href}"
                    
                    # 去重
                    if full_url in seen_urls:
                        continue
                    seen_urls.add(full_url)
                    
                    # 提取标题
                    title = link.get('title', '') or link.get_text(strip=True)
                    if not title or len(title) < 5:
                        # 尝试从 h3 标签获取标题
                        h3_tag = link.find('h3')
                        if h3_tag:
                            title = h3_tag.get_text(strip=True)
                    
                    if not title or len(title) < 5:
                        logger.debug(f"标题为空或太短，跳过: {full_url}")
                        continue
                    
                    # 提取摘要（可选）
                    summary = ''
                    p_tag = link.find('p')
                    if p_tag:
                        summary = p_tag.get_text(strip=True)
                    
                    # 尝试从页面提取日期（列表页可能没有日期，需要在详情页提取）
                    publish_time = None
                    
                    article = Article(
                        title=title,
                        publish_time=publish_time or datetime.now().strftime("%Y-%m-%d"),
                        url=full_url,
                        category="行业资讯",
                        source="大比特资讯"
                    )
                    articles.append(article)
                
                logger.info(f"第 {page} 页成功解析 {len([a for a in articles if a.url.startswith('https://conn.big-bit.com/news/') and str(page) in a.url or page == 1])} 篇新文章")
                
                # 随机延迟，避免被封
                time.sleep(random.uniform(1.0, 2.0))
                
            except Exception as e:
                logger.error(f"抓取第 {page} 页失败: {e}")
                break
        
        logger.info(f"成功解析 {len(articles)} 篇文章")
        return articles[:self.max_articles]

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """获取详情页正文"""
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页HTML中提取真实日期
            # 日期在 div.main-top-info > span.pull-left 中，格式如 2026-06-04 15:12:54
            date_div = soup.find('div', class_='main-top-info')
            if date_div:
                date_span = date_div.find('span')
                if date_span:
                    date_text = date_span.get_text(strip=True)
                    # 提取日期部分（去掉时间）
                    import re
                    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', date_text)
                    if date_match:
                        article.publish_time = date_match.group(1)
            
            # 查找正文容器
            # 根据实际HTML结构，正文在 div.main-content 或 div.content 中
            content_div = soup.find('div', class_='main-content') or \
                          soup.find('div', class_='content') or \
                          soup.find('div', id='content') or \
                          soup.find('div', class_='news-content') or \
                          soup.find('article')
            
            if content_div:
                # 移除不需要的元素
                for unwanted in content_div.find_all(['script', 'style', 'iframe', 'img']):
                    unwanted.decompose()
                article.content = content_div.get_text(separator='\n', strip=True)
            else:
                # 如果找不到特定容器，尝试获取 body 文本
                article.content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
            
            return article
        except Exception as e:
            logger.error(f"获取详情失败 {article.url}: {e}")
            return None
