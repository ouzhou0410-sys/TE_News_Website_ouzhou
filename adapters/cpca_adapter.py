"""
乘联会 (CPCA) 适配器
针对 https://www.cpcaauto.com/ 的 PHP HTML 解析
基于 URL 语义查找 newslist.php 链接
"""
import requests
import logging
from typing import List, Optional
from datetime import datetime
import time
import random
from bs4 import BeautifulSoup

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class CpcaAdapter(BaseSiteAdapter):
    """乘联会站点适配器"""

    @property
    def site_name(self) -> str:
        return "cpca"

    def __init__(self, keywords: List[str], max_articles: int = 100, min_date: str = "2026-05-27", max_pages: int = 20):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "https://www.cpcaauto.com"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.categories = [
            "/news.php?types=news&anid=10",
            "/news.php?types=bgzl&anid=123",
        ]
        self.max_pages = max_pages  # 每个栏目最大爬取页数
        self.consecutive_empty_pages = 0  # 连续空页计数器
        self.max_consecutive_empty = 3  # 最大连续空页数，超过则停止

    def _extract_links_from_list_area(self, soup) -> list:
        """
        从列表区域提取新闻链接（避免侧边栏干扰）
        
        Args:
            soup: BeautifulSoup对象
            
        Returns:
            新闻链接列表
        """
        news_links = []
        
        # 【主要策略】直接从 <div class="list_d"> 中提取
        # 这是CPCA网站的标准列表容器
        list_div = soup.find('div', class_='list_d')
        if list_div:
            # 在list_d中查找所有 <li class="q">
            items = list_div.find_all('li', class_='q')
            logger.debug(f"从 <div class='list_d'> 中找到 {len(items)} 个 <li class='q'>")
            
            for item in items:
                link = item.find('a', href=True)
                if link:
                    href = link.get('href', '')
                    if 'newslist.php' in href:
                        news_links.append(link)
            
            if news_links:
                return news_links
        
        # 【备用策略】如果没找到list_d，尝试从 <ul> 中提取
        logger.warning("未找到 <div class='list_d'>，尝试从 <ul> 中提取")
        ul_lists = soup.find_all('ul')
        for ul in ul_lists:
            items = ul.find_all('li', class_='q')
            if not items:
                items = ul.find_all('li')
            
            for item in items:
                link = item.find('a', href=True)
                if link:
                    href = link.get('href', '')
                    if 'newslist.php' in href:
                        news_links.append(link)
        
        # 【兜底方案】查找整个页面（但记录警告）
        if not news_links:
            logger.warning("未找到明确的列表区域，使用全页面搜索（可能包含侧边栏链接）")
            all_links = soup.find_all('a', href=True)
            for link in all_links:
                href = link.get('href', '')
                if 'newslist.php' in href:
                    news_links.append(link)
        
        return news_links
    
    def _extract_date_from_list_page(self, link_element) -> Optional[str]:
        """
        从列表页的元素中提取日期
        
        HTML结构示例:
        <li class="q">
            <span>2026-05-06 </span>    ← 日期在这里
            <a href="newslist.php?...">标题</a>  ← link_element
        </li>
        
        Args:
            link_element: BeautifulSoup的<a>元素
            
        Returns:
            日期字符串 (YYYY-MM-DD) 或 None
        """
        import re
        
        # 【主要策略】直接从父 <li class="q"> 中提取 <span>
        # 这是最可靠的方法，因为日期一定在<li>下的<span>中
        parent_li = link_element.find_parent('li', class_='q')
        if parent_li:
            span = parent_li.find('span')
            if span:
                span_text = span.get_text(strip=True)
                date_match = re.search(r'(\d{4}-\d{2}-\d{2})', span_text)
                if date_match:
                    date_str = date_match.group(1)
                    logger.debug(f"从 <li class='q'> 的 <span> 提取到日期: {date_str}")
                    return date_str
        
        # 【备用策略1】查找兄弟元素 <span>
        prev_sibling = link_element.previous_sibling
        while prev_sibling:
            if hasattr(prev_sibling, 'name') and prev_sibling.name == 'span':
                span_text = prev_sibling.get_text(strip=True)
                date_match = re.search(r'(\d{4}-\d{2}-\d{2})', span_text)
                if date_match:
                    date_str = date_match.group(1)
                    logger.debug(f"从兄弟<span>元素提取到日期: {date_str}")
                    return date_str
            prev_sibling = prev_sibling.previous_sibling
        
        # 【备用策略2】查找父元素 <li>，然后在其中找 <span>
        parent = link_element.parent
        for _ in range(3):  # 向上最多3层
            if not parent or parent.name == 'body':
                break
            
            # 在父元素中查找所有 <span>
            spans = parent.find_all('span')
            for span in spans:
                span_text = span.get_text(strip=True)
                date_match = re.search(r'(\d{4}-\d{2}-\d{2})', span_text)
                if date_match:
                    date_str = date_match.group(1)
                    logger.debug(f"从父元素<{parent.name}>的<span>提取到日期: {date_str}")
                    return date_str
            
            parent = parent.parent
        
        # 【兜底方案】直接在父元素文本中查找日期
        parent = link_element.parent
        for _ in range(5):
            if not parent or parent.name == 'body':
                break
            
            parent_text = parent.get_text()
            date_match = re.search(r'(\d{4}-\d{2}-\d{2})', parent_text)
            if date_match:
                date_str = date_match.group(1)
                logger.debug(f"从列表页<{parent.name}>元素文本提取到日期: {date_str}")
                return date_str
            
            parent = parent.parent
        
        logger.debug(f"未从列表页提取到日期，标题: {link_element.get_text(strip=True)[:30]}")
        return None
    
    def _extract_date_from_detail(self, url: str) -> Optional[str]:
        """
        从详情页提取发布日期
        
        Args:
            url: 文章URL
            
        Returns:
            日期字符串 (YYYY-MM-DD) 或 None
        """
        try:
            resp = self.session.get(url, timeout=10)
            resp.encoding = 'utf-8'
            
            import re
            html_text = resp.text
            
            # 尝试多种日期格式
            date_patterns = [
                r'(\d{4}-\d{2}-\d{2})',  # 2024-01-15
                r'(\d{4}/\d{2}/\d{2})',   # 2024/01/15
                r'(\d{4}年\d{1,2}月\d{1,2}日)',  # 2024年1月15日
            ]
            
            for pattern in date_patterns:
                match = re.search(pattern, html_text)
                if match:
                    date_str = match.group(1)
                    # 统一转换为 YYYY-MM-DD 格式
                    if '/' in date_str:
                        date_str = date_str.replace('/', '-')
                    elif '年' in date_str:
                        date_str = re.sub(r'(\d{4})年(\d{1,2})月(\d{1,2})日', r'\1-\2-\3', date_str)
                    return date_str
            
            return None
        except Exception as e:
            logger.warning(f"提取日期失败 {url}: {e}")
            return None
    
    def _is_date_valid(self, date_str: str) -> bool:
        """
        检查日期是否符合要求
        
        Args:
            date_str: 日期字符串
            
        Returns:
            True 如果日期 >= min_date
        """
        if not date_str:
            return False
        
        try:
            article_date = datetime.strptime(date_str, "%Y-%m-%d")
            min_date_obj = datetime.strptime(self.min_date, "%Y-%m-%d")
            return article_date >= min_date_obj
        except ValueError:
            logger.warning(f"日期格式错误: {date_str}")
            return False

    def fetch_article_list(self) -> List[Article]:
        articles = []
        logger.info(f"开始从 {len(self.categories)} 个栏目抓取文章列表")
        
        for cat_idx, cat_path in enumerate(self.categories, 1):
            category_articles = []
            self.consecutive_empty_pages = 0  # 重置计数器
            
            logger.info(f"\n{'='*60}")
            logger.info(f"开始处理第 {cat_idx}/{len(self.categories)} 个栏目: {cat_path}")
            logger.info(f"{'='*60}")
            
            # 遍历多个页面
            for page_num in range(1, self.max_pages + 1):
                # 检查是否达到总数量限制
                if len(articles) >= self.max_articles:
                    logger.info(f"✓ 已达到总目标数量 {self.max_articles}，停止所有爬取")
                    return articles[:self.max_articles]
                
                # 检查是否达到最大尝试页数
                if self.consecutive_empty_pages >= self.max_consecutive_empty:
                    logger.warning(f" 连续 {self.max_consecutive_empty} 页无有效文章，停止爬取此栏目")
                    break
                
                # 构建分页URL - 确保URL正确拼接
                if '?' in cat_path:
                    page_url = f"{cat_path}&page={page_num}"
                else:
                    page_url = f"{cat_path}?page={page_num}"
                
                # base_url不带尾部斜杠，page_url带前导斜杠
                url = f"{self.base_url}{page_url}"
                
                logger.info(f"正在处理栏目第 {page_num}/{self.max_pages} 页: {url}")
                
                try:
                    resp = self.session.get(url, timeout=10)
                    resp.encoding = 'utf-8'
                    
                    # 检查是否被反爬
                    if "请使用浏览器访问" in resp.text:
                        logger.error(f" 第 {page_num} 页触发反爬虫机制，停止此栏目")
                        break
                    
                    soup = BeautifulSoup(resp.text, 'html.parser')
                    
                    # 从列表区域提取链接
                    news_links = self._extract_links_from_list_area(soup)
                    
                    logger.info(f"第 {page_num} 页找到 {len(news_links)} 个新闻链接")
                    
                    if not news_links:
                        self.consecutive_empty_pages += 1
                        logger.info(f"⚠ 第 {page_num} 页没有新闻链接（连续空页: {self.consecutive_empty_pages}/{self.max_consecutive_empty}）")
                        time.sleep(random.uniform(1.0, 2.0))
                        continue
                    
                    new_count = 0
                    skipped_count = 0
                    date_skip_count = 0
                    
                    for link in news_links:
                        # 检查总数量限制
                        if len(articles) >= self.max_articles:
                            logger.info(f"✓ 已达到总目标数量 {self.max_articles}，停止爬取")
                            return articles[:self.max_articles]
                        
                        title = link.get_text(strip=True)
                        href = link.get('href')
                        
                        if not title or not href:
                            continue
                        
                        # 处理相对链接
                        if href.startswith('/'):
                            href = self.base_url + href
                        elif not href.startswith('http'):
                            href = f"{self.base_url}/{href}"
                        
                        # 简单去重（基于URL）
                        if any(a.url == href for a in articles):
                            logger.debug(f"跳过重复文章: {title[:30]}...")
                            continue
                        
                        # 【关键】直接从列表页提取日期
                        article_date = self._extract_date_from_list_page(link)
                        
                        # 如果列表页没有日期，尝试从详情页提取
                        if not article_date:
                            logger.debug(f"列表页无日期，尝试从详情页提取: {title[:30]}...")
                            article_date = self._extract_date_from_detail(href)
                        
                        if not article_date:
                            logger.warning(f"⚠ 无法提取日期，跳过: {title[:40]}...")
                            skipped_count += 1
                            date_skip_count += 1
                            continue
                        
                        if not self._is_date_valid(article_date):
                            logger.debug(f"⚠ 日期不符合要求 ({article_date} < {self.min_date})，跳过: {title[:40]}...")
                            skipped_count += 1
                            continue
                        
                        article = Article(
                            title=title,
                            publish_time=article_date,
                            url=href,
                            category="市场资讯",
                            source="乘联会"
                        )
                        category_articles.append(article)
                        articles.append(article)
                        new_count += 1
                        
                        logger.info(f"✓ 获取文章 [{article_date}] {title[:50]}...")
                    
                    # 更新连续空页计数器
                    if new_count > 0:
                        self.consecutive_empty_pages = 0  # 重置
                        logger.info(f"✓ 第 {page_num} 页新增 {new_count} 篇有效文章（跳过 {skipped_count} 篇，其中{date_skip_count}篇无日期），栏目累计 {len(category_articles)} 篇，总计 {len(articles)} 篇")
                    else:
                        self.consecutive_empty_pages += 1
                        logger.info(f"⚠ 第 {page_num} 页无有效文章（跳过 {skipped_count} 篇，其中{date_skip_count}篇无日期），连续空页: {self.consecutive_empty_pages}/{self.max_consecutive_empty}")
                    
                    if new_count == 0 and skipped_count == 0:
                        logger.info(f"⚠ 第 {page_num} 页没有任何文章，可能已到末尾")
                    
                    time.sleep(random.uniform(1.0, 2.0))
                    
                except Exception as e:
                    logger.error(f"✗ 抓取栏目第 {page_num} 页失败: {e}")
                    break
            
            logger.info(f"\n✓ 栏目 {cat_path} 完成: 共抓取 {len(category_articles)} 篇有效文章")
            time.sleep(random.uniform(1.0, 2.0))

        logger.info(f"\n{'='*60}")
        logger.info(f"所有栏目爬取完成！总计 {len(articles)} 篇文章")
        logger.info(f"{'='*60}")
        return articles[:self.max_articles]



    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页HTML中提取真实日期
            import re
            html_text = resp.text
            date_match = re.search(r'(\d{4}-\d{2}-\d{2})', html_text)
            if date_match:
                article.publish_time = date_match.group(1)
            
            # 查找正文容器（根据实际网站结构调整）
            content_div = soup.find('div', class_='content') or \
                          soup.find('div', id='content') or \
                          soup.find('div', class_='article-body')
            
            if content_div:
                article.content = content_div.get_text(separator='\n', strip=True)
                return article
            else:
                article.content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
                return article
                
        except Exception as e:
            logger.error(f"获取详情失败 {article.url}: {e}")
            return None
