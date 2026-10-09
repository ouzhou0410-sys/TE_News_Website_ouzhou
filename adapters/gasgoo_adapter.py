"""
盖世汽车适配器 (auto.gasgoo.com)
针对 https://auto.gasgoo.com/auto-news/C-103-106-107-108-109-110-303-409-501-601 栏目的爬取
支持中英文关键词匹配（在配置层扩展同义词）
"""
import requests
import logging
from typing import List, Optional
from datetime import datetime
import time
import random
from bs4 import BeautifulSoup

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class GasgooAdapter(BaseSiteAdapter):
    """盖世汽车站点适配器"""

    @property
    def site_name(self) -> str:
        return "gasgoo"

    def __init__(self, keywords: List[str], max_articles: int = 200, min_date: str = None):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "https://auto.gasgoo.com"
        # 指定单一栏目URL
        self.target_url = "https://auto.gasgoo.com/auto-news/C-103-106-107-108-109-110-303-409-501-601"
        self.session = requests.Session()
        # 设置完整的浏览器headers以避免WAF拦截
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Referer': 'https://auto.gasgoo.com/',
            'Connection': 'keep-alive',
        })

    def fetch_article_list(self) -> List[Article]:
        """从指定栏目的列表页 HTML 解析文章"""
        articles = []
        logger.info(f"开始从盖世汽车指定栏目抓取文章列表: {self.target_url}")
        
        page_index = 1
        while page_index <= 30 and len(articles) < self.max_articles:
            # 构建分页URL
            if page_index == 1:
                url = self.target_url
            else:
                url = f"{self.target_url}/{page_index}"
            
            logger.info(f"正在抓取第 {page_index} 页: {url}")
            
            try:
                resp = self.session.get(url, timeout=10, verify=False)
                resp.encoding = 'utf-8'
                
                if resp.status_code != 200:
                    logger.warning(f"列表页返回状态码 {resp.status_code}")
                    break
                
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # 找到所有包含 /news/ 且以 .shtml 结尾的链接
                all_links = soup.find_all('a', href=True)
                seen_urls = set()
                
                for link in all_links:
                    if len(articles) >= self.max_articles:
                        break
                    
                    href = link.get('href', '')
                    
                    # 过滤条件：
                    # 1. 包含 /news/
                    # 2. 以 .shtml 结尾
                    # 3. 不包含锚点(#)
                    if '/news/' not in href or not href.endswith('.shtml'):
                        continue
                    if '#' in href:
                        continue
                    
                    # 提取标题
                    title = link.get_text(strip=True)
                    if not title or len(title) < 5:
                        continue
                    
                    # 过滤掉重复出现的相同标题（如"[详细]"等）
                    if title in ['[详细]', '[详情]', '详细', '详情']:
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
                    
                    # 在父节点或下一个兄弟节点中找日期 <span>
                    publish_time = self._extract_date(link)
                    
                    article = Article(
                        title=title,
                        publish_time=publish_time or datetime.now().strftime("%Y-%m-%d"),
                        url=full_url,
                        category="综合资讯",
                        source="盖世汽车"
                    )
                    articles.append(article)
                
                page_index += 1
                time.sleep(random.uniform(1.5, 3.0))
                
            except Exception as e:
                logger.error(f"抓取第 {page_index} 页失败: {e}")
                break
        
        logger.info(f"成功解析 {len(articles)} 篇文章")
        return articles[:self.max_articles]

    def _extract_date(self, link_element) -> Optional[str]:
        """从链接的父节点或兄弟节点中提取日期"""
        # 先在父节点中查找 <span> 包含日期
        parent = link_element.parent
        if parent:
            date_span = parent.find('span')
            if date_span:
                date_text = date_span.get_text(strip=True)
                # 尝试提取日期格式 (如: Apr 28, 2026 或 2026-04-28)
                if date_text:
                    return self._parse_date_string(date_text)
        
        # 在下一个兄弟节点中查找
        next_sibling = link_element.find_next_sibling()
        if next_sibling:
            if hasattr(next_sibling, 'find'):
                date_span = next_sibling.find('span')
                if date_span:
                    date_text = date_span.get_text(strip=True)
                    if date_text:
                        return self._parse_date_string(date_text)
            elif next_sibling.name == 'span':
                date_text = next_sibling.get_text(strip=True)
                if date_text:
                    return self._parse_date_string(date_text)
        
        return None
    
    def _parse_date_string(self, date_str: str) -> Optional[str]:
        """解析日期字符串为标准格式"""
        # 尝试常见日期格式
        import re
        
        # 匹配 2026-04-28 格式
        match = re.search(r'(\d{4}-\d{2}-\d{2})', date_str)
        if match:
            return match.group(1)
        
        # 匹配 Apr 28, 2026 格式
        months = {
            'Jan': '01', 'Feb': '02', 'Mar': '03', 'Apr': '04',
            'May': '05', 'Jun': '06', 'Jul': '07', 'Aug': '08',
            'Sep': '09', 'Oct': '10', 'Nov': '11', 'Dec': '12'
        }
        match = re.search(r'([A-Za-z]{3})\s+(\d{1,2}),?\s+(\d{4})', date_str)
        if match:
            month_str, day, year = match.groups()
            month = months.get(month_str.capitalize())
            if month:
                return f"{year}-{month}-{day.zfill(2)}"
        
        return None

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """获取详情页正文"""
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页HTML中提取真实日期（优先使用列表页提取的日期，如果没有则从详情页提取）
            if not article.publish_time or article.publish_time == datetime.now().strftime("%Y-%m-%d"):
                import re
                html_text = resp.text
                date_match = re.search(r'(\d{4}-\d{2}-\d{2})', html_text)
                if date_match:
                    article.publish_time = date_match.group(1)
            
            # 查找正文容器（根据实际网站结构调整）
            # 优先级：id="ArticleContent" > class包含"contentDetailed" > class="article-content" > class="news-content" > <article>
            content_div = soup.find('div', id='ArticleContent') or \
                          soup.find('div', class_=lambda x: x and 'contentDetailed' in str(x)) or \
                          soup.find('div', class_='article-content') or \
                          soup.find('div', class_='news-content') or \
                          soup.find('article')
            
            if content_div:
                article.content = content_div.get_text(separator='\n', strip=True)
            else:
                # 如果找不到特定容器，尝试获取 body 文本
                article.content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
            
            return article
        except Exception as e:
            logger.error(f"获取详情失败 {article.url}: {e}")
            return None
