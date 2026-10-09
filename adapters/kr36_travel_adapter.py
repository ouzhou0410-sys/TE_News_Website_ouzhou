"""
36氪 (36Kr) 出行栏目适配器
针对 https://www.36kr.com/information/travel/ 的爬取
支持滚动加载动态内容
"""
import requests
import logging
import re
from typing import List, Optional
from datetime import datetime, timedelta
import time
import random
from bs4 import BeautifulSoup

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)

# 尝试导入 Selenium
try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
    from selenium.webdriver.chrome.service import Service
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    logger.warning("Selenium 未安装，将使用普通请求模式（不支持滚动加载）")

from utils import create_chrome_driver


class Kr36TravelAdapter(BaseSiteAdapter):
    """36氪出行栏目站点适配器"""

    @property
    def site_name(self) -> str:
        return "36kr_travel"

    def __init__(self, keywords: List[str], max_articles: int = 50, min_date: str = "2026-05-27", use_selenium: bool = True, scroll_times: int = 20):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "https://www.36kr.com"
        self.target_url = "https://www.36kr.com/information/travel/"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        
        # Selenium 配置
        self.use_selenium = use_selenium and SELENIUM_AVAILABLE
        self.scroll_times = scroll_times  # 滚动次数
        self.driver = None

    def fetch_article_list(self) -> List[Article]:
        """从36氪出行栏目列表页解析文章"""
        articles = []
        seen_urls = set()  # 用于URL去重
        logger.info(f"开始从36氪出行栏目抓取文章列表: {self.target_url}")
        logger.info(f"Selenium模式: {self.use_selenium}, 滚动次数: {self.scroll_times if self.use_selenium else 'N/A'}")
        
        try:
            if self.use_selenium:
                html_content = self._scroll_and_load_page()
            else:
                logger.info("使用普通请求模式（不滚动）")
                resp = self.session.get(self.target_url, timeout=10)
                resp.encoding = 'utf-8'
                html_content = resp.text
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 保存HTML用于调试
            with open('kr36_debug.html', 'w', encoding='utf-8') as f:
                f.write(html_content)
            logger.info(f"已保存HTML到 kr36_debug.html")
            
            # 36kr列表页结构：每篇文章容器内有多个<a>（pic/title/description）
            # 使用 article-item-title 作为主入口
            title_links = soup.find_all('a', class_=lambda x: x and 'article-item-title' in x)
            if not title_links:
                title_links = soup.find_all('a', href=lambda x: x and '/p/' in x)
            
            logger.info(f"找到 {len(title_links)} 个候选文章元素")
            
            for item in title_links:
                if len(articles) >= self.max_articles * 2:
                    break
                
                try:
                    href = item.get('href', '')
                    if not href:
                        continue
                    
                    if href.startswith('/'):
                        full_url = self.base_url + href
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = f"{self.base_url}/{href}"
                    
                    if '/p/' not in full_url:
                        continue
                    
                    if full_url in seen_urls:
                        continue
                    seen_urls.add(full_url)
                    
                    title = item.get_text(strip=True)
                    if not title or len(title) < 5 or len(title) > 200:
                        continue
                    
                    title = ' '.join(title.split())
                    
                    # 从父容器中提取相对时间 <span class="kr-flow-bar-time">
                    publish_time = self._extract_relative_time(item)
                    
                    article = Article(
                        title=title[:200],
                        publish_time=publish_time or datetime.now().strftime("%Y-%m-%d"),
                        url=full_url,
                        category="出行",
                        source="36氪"
                    )
                    articles.append(article)
                    
                except Exception as e:
                    logger.debug(f"处理单个文章项失败: {e}")
                    continue
            
            logger.info(f"成功解析 {len(articles)} 篇文章（去重后）")
            time.sleep(random.uniform(1.0, 2.0))
            
        except Exception as e:
            logger.error(f"抓取36氪出行栏目失败: {e}", exc_info=True)
        finally:
            if self.driver:
                try:
                    self.driver.quit()
                except:
                    pass
        
        return articles
    
    def _extract_relative_time(self, link_element) -> Optional[str]:
        """从列表页的链接元素或其父容器中提取并解析相对时间"""
        current = link_element
        for _ in range(5):  # 最多向上找5层
            parent = current.parent
            if parent is None:
                break
            time_span = parent.find('span', class_=lambda x: x and 'kr-flow-bar-time' in x)
            if time_span:
                time_text = time_span.get_text(strip=True)
                return self._parse_relative_time(time_text)
            current = parent
        return None
    
    def _parse_relative_time(self, time_text: str) -> str:
        """将相对时间文本解析为日期字符串 YYYY-MM-DD"""
        now = datetime.now()
        time_text = time_text.strip()
        
        # "X分钟前"
        m = re.search(r'(\d+)\s*分钟前', time_text)
        if m:
            dt = now - timedelta(minutes=int(m.group(1)))
            return dt.strftime("%Y-%m-%d")
        
        # "X小时前"
        m = re.search(r'(\d+)\s*小时前', time_text)
        if m:
            dt = now - timedelta(hours=int(m.group(1)))
            return dt.strftime("%Y-%m-%d")
        
        # "昨天"
        if '昨天' in time_text:
            dt = now - timedelta(days=1)
            return dt.strftime("%Y-%m-%d")
        
        # "前天"
        if '前天' in time_text:
            dt = now - timedelta(days=2)
            return dt.strftime("%Y-%m-%d")
        
        # "X天前"
        m = re.search(r'(\d+)\s*天前', time_text)
        if m:
            dt = now - timedelta(days=int(m.group(1)))
            return dt.strftime("%Y-%m-%d")
        
        # 已经是具体日期格式
        m = re.search(r'(\d{4}-\d{2}-\d{2})', time_text)
        if m:
            return m.group(1)
        
        m = re.search(r'(\d{1,2})-(\d{1,2})', time_text)
        if m:
            return now.strftime("%Y") + f"-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
        
        return now.strftime("%Y-%m-%d")
    
    def _scroll_and_load_page(self) -> str:
        """使用 Selenium 滚动页面并加载动态内容"""
        logger.info(f"启动浏览器进行滚动加载，计划滚动 {self.scroll_times} 次")
        
        try:
            self.driver = create_chrome_driver(headless=True)
            if not self.driver:
                raise RuntimeError("无法创建 Chrome WebDriver")
            
            logger.info(f"正在加载页面: {self.target_url}")
            self.driver.get(self.target_url)
            time.sleep(3)  # 等待初始加载
            
            last_height = self.driver.execute_script("return document.body.scrollHeight")
            logger.info(f"初始页面高度: {last_height}")
            
            for i in range(self.scroll_times):
                logger.info(f"第 {i+1}/{self.scroll_times} 次滚动")
                
                # 滚动到页面底部
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                
                # 等待新内容加载
                time.sleep(2 + i * 0.5)  # 逐步增加等待时间
                
                new_height = self.driver.execute_script("return document.body.scrollHeight")
                logger.info(f"滚动后页面高度: {new_height} (增加了 {new_height - last_height})")
                
                if new_height == last_height:
                    logger.info("已到达页面底部，没有更多内容")
                    break
                
                last_height = new_height
            
            html_content = self.driver.page_source
            logger.info(f"滚动加载完成，获取到 {len(html_content)} 字符的HTML")
            
            return html_content
            
        except Exception as e:
            logger.error(f"Selenium 滚动加载失败: {e}，将回退到普通请求", exc_info=True)
            resp = self.session.get(self.target_url, timeout=10)
            resp.encoding = 'utf-8'
            return resp.text

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """获取文章详情内容"""
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页提取真实发布日期 - 优先使用 item-time 元素
            # 该元素格式为 "·2026年05月25日 09:12"
            real_date = None
            time_element = soup.find(class_=lambda x: x and 'item-time' in x)
            if time_element:
                time_text = time_element.get_text(strip=True)
                date_match = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日', time_text)
                if date_match:
                    y, m, d = date_match.groups()
                    real_date = f"{y}-{int(m):02d}-{int(d):02d}"
                    logger.debug(f"从 item-time 元素提取到日期: {real_date}")
            
            # 备选：从 class="time item" 元素提取
            if not real_date:
                time_items = soup.find_all(class_=lambda x: x and 'time' in x and 'item' in x)
                for ti in time_items:
                    ti_text = ti.get_text(strip=True)
                    date_match = re.search(r'(\d{4}-\d{2}-\d{2})', ti_text)
                    if date_match:
                        real_date = date_match.group(1)
                        logger.debug(f"从 time item 元素提取到日期: {real_date}")
                        break
            
            if real_date:
                article.publish_time = real_date
            
            # 查找正文容器
            content_div = soup.find('div', class_='article-content') or \
                          soup.find('div', class_='content') or \
                          soup.find('article') or \
                          soup.find('div', id='content')
            
            if content_div:
                article.content = content_div.get_text(separator='\n', strip=True)
                return article
            else:
                article.content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
                return article
                
        except Exception as e:
            logger.error(f"获取36氪文章详情失败 {article.url}: {e}")
            return None
