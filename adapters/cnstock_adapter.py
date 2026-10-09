"""
中国证券网汽车频道适配器
URL: https://www.cnstock.com/channel/10006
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

# 导入Selenium
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    logger.warning("未安装selenium，部分功能可能无法使用")

from utils import create_chrome_driver


class CnstockAdapter(BaseSiteAdapter):
    """中国证券网汽车频道适配器"""
    
    @property
    def site_name(self) -> str:
        return "cnstock"
    
    def __init__(self, keywords: List[str], max_articles: int = 50, min_date: str = "2026-05-27", use_selenium: bool = True):
        super().__init__(keywords, max_articles, min_date)
        self.news_url = "https://www.cnstock.com/channel/10006"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Referer': 'https://www.cnstock.com/',
        })
        
        # Selenium配置（用于访问详情页，绕过WAF）
        self.use_selenium = use_selenium and SELENIUM_AVAILABLE
        self.driver = None
        if self.use_selenium:
            self._init_selenium()
    
    def _init_selenium(self):
        """初始化Selenium WebDriver"""
        try:
            self.driver = create_chrome_driver(headless=True)
            if self.driver:
                logger.info("Selenium WebDriver 初始化成功")
            else:
                logger.error("Selenium WebDriver 初始化返回 None")
                self.use_selenium = False
        except Exception as e:
            logger.error(f"Selenium初始化失败: {e}")
            self.use_selenium = False
            self.driver = None
    
    def fetch_article_list(self) -> List[Article]:
        """抓取文章列表"""
        articles = []
        
        try:
            logger.info(f"访问中国证券网汽车频道: {self.news_url}")
            response = self.session.get(self.news_url, timeout=30)
            response.raise_for_status()
            response.encoding = 'utf-8'
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 中国证券网汽车频道的文章链接通常在 <a> 标签中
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
            
            logger.info(f"从中国证券网汽车频道找到 {len(articles)} 篇候选文章")
            
        except Exception as e:
            logger.error(f"抓取中国证券网汽车频道文章列表失败: {e}")
        
        return articles
    
    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """抓取文章详情"""
        try:
            logger.info(f"获取中国证券网文章详情: {article.url}")
            
            # 优先使用Selenium（绕过WAF）
            if self.use_selenium and self.driver:
                return self._fetch_detail_with_selenium(article)
            
            # 备用方案：requests（可能无法绕过WAF）
            return self._fetch_detail_with_requests(article)
            
        except Exception as e:
            logger.error(f"获取中国证券网文章详情失败: {article.url}, 错误: {e}")
            return None
    
    def _fetch_detail_with_selenium(self, article: Article) -> Optional[Article]:
        """使用Selenium获取文章详情（绕过WAF）"""
        try:
            logger.info(f"使用Selenium访问: {article.url}")
            self.driver.get(article.url)
            
            # 等待页面加载完成（等待__NEXT_DATA__出现）
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, '__NEXT_DATA__'))
            )
            
            # 获取页面HTML
            html = self.driver.page_source
            soup = BeautifulSoup(html, 'html.parser')
            
            # 从__NEXT_DATA__提取数据
            return self._parse_next_data(soup, article)
            
        except Exception as e:
            logger.error(f"Selenium访问失败: {e}")
            return None
    
    def _fetch_detail_with_requests(self, article: Article) -> Optional[Article]:
        """使用requests获取文章详情（备用方案）"""
        try:
            response = self.session.get(article.url, timeout=30)
            response.raise_for_status()
            response.encoding = 'utf-8'
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 尝试从__NEXT_DATA__提取
            next_data = soup.find('script', id='__NEXT_DATA__')
            if next_data:
                return self._parse_next_data(soup, article)
            
            # 备用：传统方式提取
            return self._parse_traditional(soup, article)
            
        except Exception as e:
            logger.error(f"requests访问失败: {e}")
            return None
    
    def _parse_next_data(self, soup: BeautifulSoup, article: Article) -> Optional[Article]:
        """从__NEXT_DATA__ JSON中提取数据"""
        try:
            import json
            next_data = soup.find('script', id='__NEXT_DATA__')
            if not next_data:
                return None
            
            logger.info("找到__NEXT_DATA__")
            data = json.loads(next_data.string)
            page_data = data.get('props', {}).get('pageProps', {})
            
            # 数据可能在pageProps.data中
            article_data = page_data.get('data', page_data)
            logger.info(f"article_data keys: {list(article_data.keys())[:15]}")
            
            # 提取发布时间 - 优先使用 pubTime，其次从 shareInfo.dateInfo 提取
            if not article.publish_time:
                # 方案1: 直接从 data.pubTime 提取（最可靠）
                pub_time = article_data.get('pubTime')
                if pub_time:
                    logger.info(f"找到 pubTime: {pub_time}")
                    # 格式: "2026-05-30 16:03"
                    article.publish_time = pub_time.split(' ')[0]
                    logger.info(f"从 pubTime 提取到日期: {article.publish_time}")
                
                # 方案2: 从 shareInfo.dateInfo 提取（备用）
                if not article.publish_time:
                    share_info = article_data.get('shareInfo', {})
                    date_info = share_info.get('dateInfo')
                    if date_info and isinstance(date_info, dict):
                        logger.info(f"找到 shareInfo.dateInfo: {date_info}")
                        year = date_info.get('year')
                        month = date_info.get('month')
                        day = date_info.get('day')
                        if year and month and day:
                            article.publish_time = f"{year}-{month.zfill(2)}-{day.zfill(2)}"
                            logger.info(f"从 dateInfo 提取到日期: {article.publish_time}")
            
            # 提取文章内容
            text_info = article_data.get('textInfo', {})
            content_html = text_info.get('content', '')
            
            if content_html:
                logger.info(f"提取到内容HTML，长度: {len(content_html)}")
                # 解析HTML内容
                content_soup = BeautifulSoup(content_html, 'html.parser')
                content = content_soup.get_text(strip=True)
                article.content = content
                logger.info(f"成功从JSON提取内容，长度: {len(content)}")
                return article
            else:
                logger.warning("未找到textInfo.content")
                return None
                
        except Exception as e:
            logger.error(f"解析__NEXT_DATA__失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None
    
    def _parse_traditional(self, soup: BeautifulSoup, article: Article) -> Optional[Article]:
        """传统方式提取文章内容（备用）"""
        try:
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
                '.news-content',
                '.channel-content'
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
            logger.error(f"传统方式解析失败: {e}")
            return None
    
    def _is_valid_article_link(self, href: str, text: str) -> bool:
        """判断是否是有效的文章链接"""
        if not href or not text:
            return False
        
        # 中国证券网文章链接使用 /commonDetail/ 格式
        if '/commonDetail/' not in href:
            return False
        
        # 排除非文章链接
        exclude_patterns = ['/video/', '/photo/', '/special/', '/subject/', '/tag/', '/list/']
        if any(pattern in href for pattern in exclude_patterns):
            return False
        
        # 文本长度检查
        if len(text) < 5 or len(text) > 200:
            return False
        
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
            return urljoin('https://www.cnstock.com', href)
        
        # 其他情况返回None
        return None
    
    def _extract_date_from_url(self, href: str) -> Optional[str]:
        """从URL中提取日期"""
        # 中国证券网URL格式: /commonDetail/721942
        # 日期不在URL中，需要在页面中提取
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
            '.create-time',
            '.news-time'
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
                        "%Y.%m.%d",
                        "%Y-%m-%d %H:%M"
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