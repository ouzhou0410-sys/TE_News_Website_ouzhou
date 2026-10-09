"""
新浪财经个股资讯适配器 (vip.stock.finance.sina.com.cn)
针对特定股票代码的个股相关资讯栏目的爬取
支持分页爬取，每个栏目可配置不同页数
"""
import requests
import logging
from typing import List, Optional, Dict
from datetime import datetime
import time
import random
import re
from bs4 import BeautifulSoup

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class SinaFinanceStockAdapter(BaseSiteAdapter):
    """新浪财经个股资讯站点适配器"""

    @property
    def site_name(self) -> str:
        return "sina_finance_stock"

    def __init__(self, keywords: List[str], max_articles: int = 50, min_date: str = "2026-05-27", date_mode: str = "yesterday", 
                 stock_configs: Optional[Dict[str, int]] = None):
        """
        初始化适配器
        
        Args:
            keywords: 关键词列表
            max_articles: 最大抓取文章数量
            min_date: 最小日期
            date_mode: 日期筛选模式
            stock_configs: 股票代码和页数的配置字典，如 {"sz001365": 5, "sz002179": 5}
        """
        super().__init__(keywords, max_articles, min_date, date_mode)
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        
        # 默认配置：4个股票栏目及其页数
        self.stock_configs = stock_configs or {
            "sz001365": 1,  # 天海电子 - 5页
            "sz002179": 1,  # 中航光电 - 5页
            "sz300679": 1,  # 电连技术 - 5页
            "sz002475": 2,  # 立讯精密 - 10页
        }
        
        self.base_url = "https://vip.stock.finance.sina.com.cn"

    def fetch_article_list(self) -> List[Article]:
        """从所有股票栏目爬取文章列表"""
        all_articles = []
        
        for symbol, max_pages in self.stock_configs.items():
            logger.info(f"开始爬取股票 {symbol}，共 {max_pages} 页")
            articles = self._fetch_stock_articles(symbol, max_pages)
            all_articles.extend(articles)
            logger.info(f"股票 {symbol} 获取 {len(articles)} 篇文章")
            
            # 不同股票之间添加延迟
            time.sleep(random.uniform(2.0, 3.0))
        
        # 按总数量限制
        return all_articles[:self.max_articles]

    def _fetch_stock_articles(self, symbol: str, max_pages: int) -> List[Article]:
        """爬取单个股票栏目的文章"""
        articles = []
        seen_urls = set()
        
        for page in range(1, max_pages + 1):
            # 构建分页URL
            if page == 1:
                url = f"{self.base_url}/corp/go.php/vCB_AllNewsStock/symbol/{symbol}.phtml"
            else:
                url = f"{self.base_url}/corp/view/vCB_AllNewsStock.php?symbol={symbol}&Page={page}"
            
            logger.info(f"  正在抓取 {symbol} 第 {page} 页: {url}")
            
            try:
                resp = self.session.get(url, timeout=10)
                # 新浪财经列表页使用 GBK 编码
                resp.encoding = 'gbk'
                
                if resp.status_code != 200:
                    logger.warning(f"列表页返回状态码 {resp.status_code}")
                    break
                
                soup = BeautifulSoup(resp.text, 'html.parser')
                
                # 查找新闻列表容器
                # 根据HTML结构，新闻在 div#con02-7 下的 datelist 中
                news_container = soup.find('div', class_='datelist')
                if not news_container:
                    # 尝试其他可能的容器
                    news_container = soup.find('div', id='con02-7')
                
                if not news_container:
                    logger.warning(f"第 {page} 页未找到新闻列表容器")
                    break
                
                # 提取所有新闻链接
                news_links = news_container.find_all('a', href=True)
                
                page_articles = 0
                for link in news_links:
                    if len(articles) >= self.max_articles:
                        break
                    
                    href = link.get('href', '')
                    if not href:
                        continue
                    
                    # 构建完整URL
                    if href.startswith('/'):
                        full_url = self.base_url + href
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = f"{self.base_url}/{href}"
                    
                    # 去重
                    if full_url in seen_urls:
                        continue
                    
                    # 只保留新浪财经的新闻链接（过滤掉其他无关链接）
                    if 'finance.sina.com.cn' not in full_url and 'stock.finance.sina.com.cn' not in full_url:
                        continue
                    
                    seen_urls.add(full_url)
                    
                    # 提取标题
                    title = link.get_text(strip=True)
                    if not title or len(title) < 5:
                        continue
                    
                    # 创建文章对象（日期在详情页提取）
                    article = Article(
                        title=title,
                        publish_time=datetime.now().strftime("%Y-%m-%d"),
                        url=full_url,
                        category="个股资讯",
                        source=f"新浪财经-{symbol}"
                    )
                    articles.append(article)
                    page_articles += 1
                
                logger.info(f"  第 {page} 页解析 {page_articles} 篇新文章")
                
                # 如果本页没有文章，停止爬取
                if page_articles == 0:
                    logger.info(f"  第 {page} 页无文章，停止爬取 {symbol}")
                    break
                
                # 随机延迟
                time.sleep(random.uniform(1.0, 2.0))
                
            except Exception as e:
                logger.error(f"抓取 {symbol} 第 {page} 页失败: {e}")
                break
        
        return articles

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """获取详情页正文和日期"""
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页提取日期
            # 新浪财经个股资讯详情页的日期在 span.date 中，格式如 "2026年06月04日 16:02"
            date_element = soup.find('span', class_='date')
            
            if date_element:
                date_text = date_element.get_text(strip=True)
                # 处理中文日期格式：2026年06月04日 -> 2026-06-04
                date_match = re.search(r'(\d{4})年(\d{2})月(\d{2})日', date_text)
                if date_match:
                    year, month, day = date_match.groups()
                    article.publish_time = f"{year}-{month}-{day}"
            
            # 查找正文容器
            content_div = soup.find('div', class_='artibody') or \
                          soup.find('div', id='artibody') or \
                          soup.find('div', class_='content') or \
                          soup.find('div', class_='main-content') or \
                          soup.find('div', class_='article-content')
            
            if content_div:
                # 移除不需要的元素
                for unwanted in content_div.find_all(['script', 'style', 'iframe']):
                    unwanted.decompose()
                article.content = content_div.get_text(separator='\n', strip=True)
            else:
                # 尝试从 body 中提取
                article.content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
            
            return article
        except Exception as e:
            logger.error(f"获取详情失败 {article.url}: {e}")
            return None
